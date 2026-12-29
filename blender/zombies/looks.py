"""The looks of the zombies: a dictionary (body, clothes, paint) and a function that wounds the body for each one."""
import math

import numpy as np

from . import noise as N, quat as Q, sculpt
from .stage import BLOOD, DARK, WOUND, X, Y, Z

FRONT, BACK, LEFT, RIGHT = -Y, Y, X, -X      # of the zombie
MAN = dict(gender=1.0)
# the body of each rig; `size` = height of the MPFB body before `bones` = {bone: (girth, length)}
RIGS = {
    'thin': dict(MAN, muscle=.22, weight=0.0, height=.5, size=1.77, r=.28,
                 bones={'hand': (1.0, 1.06), 'neck_01': (.88, 1.06)}),
    'avg': dict(MAN, muscle=.5, weight=.45, height=.5, size=1.77, r=.32),
    'fat': dict(MAN, muscle=.35, weight=1.0, height=.45, size=1.76, r=.46),
    'fem': dict(gender=0.0, muscle=.4, weight=.38, height=.45, size=1.67, r=.28),
    'brute': dict(MAN, muscle=1.0, weight=.72, height=.6, size=2.52, r=.75,
                  bones={'upperarm_r': (1.42, 1.16), 'lowerarm_r': (1.75, 1.22), 'hand_r': (1.62, 1.5), 'thumb_01_r': (1.6, 1.5),
                         'thumb_02_r': (1.6, 1.5), 'thumb_03_r': (1.6, 1.5), **{f'{f}_0{i}_r': (1.6, 1.45) for f in
                         ('index', 'middle', 'ring', 'pinky') for i in (1, 2, 3)}, 'clavicle_r': (1.35, 1.1),
                         'upperarm_l': (1.12, 1.04), 'lowerarm_l': (1.15, 1.04), 'neck_01': (1.25, .62), 'head': (.8, .8),
                         'spine_03': (1.1, 1.04), 'thigh': (1.05, .97), 'calf': (1.12, .95)}),
    'siren': dict(gender=0.0, muscle=.2, weight=.0, height=.6, size=2.0, r=.4,
                  bones={'upperarm': (.82, 1.22), 'lowerarm': (.78, 1.36), 'hand': (.95, 1.22), 'neck_01': (.82, 1.25),
                         **{f'{f}_0{i}': (.82, 1.6) for f in ('index', 'middle', 'ring', 'pinky', 'thumb') for i in (1, 2, 3)},
                         'spine_01': (.95, 1.08), 'spine_02': (.95, 1.08), 'thigh': (.92, 1.04), 'calf': (.92, 1.05)}),
    'glutton': dict(MAN, muscle=.4, weight=1.0, height=.5, size=2.36, r=.85,
                    bones={'head': (.62, .62), 'neck_01': (1.2, .5), 'upperarm': (1.35, .96), 'lowerarm': (1.3, .92),
                           'hand': (1.25, 1.1), 'thigh': (1.28, .84), 'calf': (1.3, .84), 'foot': (1.15, 1.1),
                           'spine_01': (1.1, 1.1), 'spine_02': (1.12, 1.06)}),
}

def both(name, w):
    a, b = name.split('*')
    return {f'{a}l-{b}': w, f'{a}r-{b}': w}


GAUNT = {**both('cheek/*cheek-volume-decr', 1.0), **both('cheek/*cheek-inner-decr', .9), **both('cheek/*cheek-bones-incr', .8),
         'head/head-fat-decr': 1.0, 'forehead/forehead-temple-decr': 1.0, **both('eyes/*eye-bag-incr', .8),
         'stomach/stomach-tone-decr': .0, 'neck/neck-scale-horiz-decr': .4}


# ---------------------------------------------------------------------------------------------------------------------
# shapes that several looks use

def bony(st, k=1.0):
    """Limbs without flesh: thin shafts, thick joints."""
    st.girth('upperarm', lambda t, a: 1 - .30 * k * np.sin(np.pi * np.clip(t * 1.05, 0, 1)) ** .8)
    st.girth('lowerarm', lambda t, a: 1 - .27 * k * np.sin(np.pi * np.clip(t * .95 + .05, 0, 1)) ** .8)
    st.girth('thigh', lambda t, a: 1 - .30 * k * np.sin(np.pi * np.clip(t * .85 + .12, 0, 1)) ** .8)
    st.girth('calf', lambda t, a: 1 - .28 * k * np.sin(np.pi * np.clip(t, 0, 1)) ** .8)


def hollow(st, k=1.0):
    """The belly sinks in under the ribs, the hip bones stand out."""
    c = (st.H['spine_01'] + st.H['spine_02']) / 2

    def fn(co, part):
        w = st.weight(part, 'spine', 'pelvis')
        d = (co - c) / (.13, .14, .115)
        g = np.exp(-(d[:, 0] ** 2 + d[:, 2] ** 2)) * (co[:, 1] < c[1]) * np.clip((c[1] - co[:, 1]) / .05, 0, 1)
        co = co.copy()
        co[:, 1] += .042 * k * g * w
        side = np.exp(-(d[:, 2] * 1.1) ** 2) * w
        co[:, 0] *= 1 - .13 * k * side
        return co
    st.shape(fn)


def rib_relief(st, amp=.006, spine=.007):
    """Ribs, collar bones and the spine show under the skin."""
    co, nr = st.co['body'], st.nr['body']
    s = st.S / 1.77
    w = np.clip(st.weight('body', 'spine') - 1.4 * st.weight('body', 'upperarm'), 0, 1)
    c = (st.H['spine_02'] + st.H['spine_03']) / 2
    a = np.arctan2(co[:, 0], -(co[:, 1] - c[1]))
    z0 = st.H['spine_03'][2] + .085 * s
    drop = .055 * s * (np.cos(a) + 1) * .5
    ph = (z0 - co[:, 2] - drop) / (.031 * s)
    band = N.step(-.3, .8, ph) * N.step(8.2, 7.0, ph)
    front = N.step(.10, .32, np.abs(a)) * N.step(3.0, 2.55, np.abs(a))
    wave = np.cos(2 * np.pi * ph)
    go = amp * s * (np.minimum(wave, .35) - .35) * band * front * w
    back = np.exp(-(co[:, 0] / (.012 * s)) ** 2) * (co[:, 1] > c[1])
    zz = (co[:, 2] - st.H['pelvis'][2]) / (.034 * s)
    span = N.step(-1, 1, zz) * N.step(st.H['neck_01'][2] + .03, st.H['neck_01'][2] - .03, co[:, 2])
    knob = spine * s * back * span * (.5 + .5 * np.cos(2 * np.pi * zz)) * (st.weight('body', 'spine', 'pelvis', 'neck') > .5)
    st.co['body'] = co + nr * (go + knob)[:, None]
    st.push('body')


def swell(st, bone, k, sides='lr'):
    st.girth(bone, lambda t, a: 1 + k * np.sin(np.pi * np.clip(t, .02, .98)) ** .7, sides)


def rags(st, part, up=None, hem=None, sleeve=None, legs=None, holes=(), seed=1, rough=.05):
    """Tears a suit. `up`: False takes the upper garment off, 'z' value cuts it off below; `hem`: the upper garment ends
    here (part of the height); `sleeve` = (left, right): 0 .. 2, where the sleeve ends (1 = elbow); `legs` = (left,
    right) the height where a trouser leg ends (part of the height); `holes` = [(point, radius)]."""
    co, S = st.co[part], st.S
    top = st.pieces(part)
    n = N.fbm(co, 11 / st.S * 1.77, seed, 5)
    fine = N.fbm(co, (60, 60, 14), seed + 3, 3) * .018
    d = np.full(len(co), 1.0)
    if up is False:
        d = np.where(top, -1.0, d)
    if hem is not None:
        d = np.where(top, np.minimum(d, co[:, 2] - hem * S + rough * 1.2 * n + fine), d)
    if sleeve:
        for s, end in zip('lr', sleeve):
            if end is None:
                continue
            b = f'upperarm_{s}' if end <= 1 else f'lowerarm_{s}'
            a, e = st.H[b], st.end(b)
            ax = Q.unit(e - a)
            t = (co - a) @ ax - np.linalg.norm(e - a) * (end if end <= 1 else end - 1)
            on = st.weight(part, 'upperarm_' + s, 'lowerarm_' + s, 'hand_' + s, 'clavicle_' + s) > .3
            d = np.where(top & on, np.minimum(d, -t + rough * n + fine), d)
    if legs:
        for sg, end in zip((1, -1), legs):
            if end is None:
                continue
            on = ~top & (co[:, 0] * sg > 0)
            d = np.where(on, np.minimum(d, co[:, 2] - end * S + rough * 1.6 * n + fine), d)
    for i, h in enumerate(holes):
        c, r = np.array(h[0]), h[1]
        e = np.linalg.norm((co - c) / (h[2] if len(h) > 2 else (1, 1, 1)), axis=1)
        d = np.minimum(d, e - r * (1 + .5 * N.fbm(co, 1.6 / r, seed + 11 + i, 4)))
    st.tear(part, d)


def face_hole(st, c, r, seed=0, squash=(1, 1, 1), thick=.004):
    """Opens the skin of the face round c, so that the teeth show."""
    q = np.array(squash)
    st.hole(lambda co: (np.linalg.norm((co - c) / q, axis=1) - r * (1 + .42 * N.fbm(co, 1.1 / r, seed, 4))) * (st.weight(
        'body', 'head', 'neck') > .5) + 1.0 * (st.weight('body', 'head', 'neck') <= .5), thick=thick)
    st.marks.append((np.array(c), FRONT, r, .8))
    st.show['teeth'] = st.show['tongue'] = True


def mouth(st):
    """The middle of the lips."""
    t = st.co['teeth'] if st.fine else None
    y = t[:, 1].min()
    return np.array([0, y, np.median(t[:, 2])])


def bare_skull(st, c, n, r, seed=0):
    """The scalp is torn off: bone with a bloody edge."""
    k = st.crater(c, n, r, .004, seed, rough=.4, rim=.35)
    st.m['body'][:, DARK] = np.where(k > .35, -N.step(.35, .7, k), st.m['body'][:, DARK])


def guts(st, c, way, seed=0, coils=3, r=.017, drop=.25, spread=.07, weights=None, name='guts'):
    """Loops of the bowel that hang out of a wound."""
    rng = np.random.default_rng(seed)
    side = Q.unit(np.cross(way, Z))
    for i in range(coils):
        n = 26
        t = np.linspace(0, 1, n)
        ph, k = rng.random() * 6, 2 + rng.random() * 2
        ln = drop * (.45 + .55 * rng.random())
        path = c + np.outer(np.sin(np.pi * np.minimum(t * 1.4, 1)) * .05 - .02, way) \
            + np.outer(spread * np.sin(k * np.pi * t + ph) * (.3 + t) + (i - (coils - 1) / 2) * spread * .7, side) \
            - np.outer(ln * np.sin(np.pi * t * .85) ** 1.2 + .01 * np.sin(20 * t + ph), Z)
        rad = r * (1 + .22 * np.sin(np.arange(n) * 1.9 + ph)) * np.where(t > .93, .6, 1)
        st.tube(name, 'flesh', path, rad, weights or 'skin', seed + i, 8, .12)


def plate(st, c, n, w, h, seed=0, bones='skin', thick=.022, up=Z):
    """A plate of bone that broke through the skin: a ragged shield."""
    u = Q.unit(np.cross(up, n))
    v = np.cross(n, u)
    K, J = 7, 7
    vs, fs = [], []
    for side in (1, 0):
        for i in range(K):
            for j in range(J):
                a, b = (j / (J - 1) - .5) * 2, (i / (K - 1) - .5) * 2
                edge = max(abs(a), abs(b))
                k = np.hypot(a, b) / max(edge, 1e-6) if edge > 0 else 1
                a2, b2 = a / k, b / k
                q = np.array([a2 * w, b2 * h, 0]) * .5
                r = 1 + .28 * float(N.fbm(np.array([[a2, b2, seed]]), 2.1, seed, 3)[0]) * edge
                p = c + (u * q[0] + v * q[1]) * r
                dome = (1 - .8 * (a2 ** 2 + b2 ** 2))
                p = p + n * (dome * .30 * min(w, h) * .5 + (thick if side else -.012) * (1 if edge < .99 or not side else .25))
                vs.append(p)
    I = lambda s, i, j: s * K * J + i * J + j
    for i in range(K - 1):
        for j in range(J - 1):
            fs.append((I(0, i, j), I(0, i, j + 1), I(0, i + 1, j + 1), I(0, i + 1, j)))
            fs.append((I(1, i, j), I(1, i + 1, j), I(1, i + 1, j + 1), I(1, i, j + 1)))
    ring = [(0, j) for j in range(J)] + [(i, J - 1) for i in range(1, K)] + [(K - 1, j) for j in range(J - 2, -1, -1)] + [(i, 0) for i in range(K - 2, 0, -1)]
    for (a, b), (d, e) in zip(ring, ring[1:] + ring[:1]):
        fs.append((I(0, a, b), I(1, a, b), I(1, d, e), I(0, d, e)))
    st.add('bone', 'bone', vs, fs, bones)


def flay(st, test, seed=0, depth=.004):
    """The skin is gone where test(co, normal) > 0 (0 .. 1): red muscle with long fibres."""
    co, nr, m = st.co['body'], st.nr['body'], st.m['body']
    k = np.clip(test(co, nr) + .45 * N.fbm(co, 8 / st.S * 1.77, seed, 4), 0, 1)
    w = N.step(.48, .56, k)
    st.co['body'] = co + nr * (-depth * w + depth * .9 * w * N.fbm(co, (60, 60, 12), seed + 1, 3))[:, None]
    m[:, WOUND] = np.maximum(m[:, WOUND], w)
    m[:, BLOOD] = np.maximum(m[:, BLOOD], N.step(.30, .5, k) * .8)
    st.push('body')


def gown_tears(st, hem, slits, holes, seed):
    """A dress in rags: `hem` = the height of its end (part of the height), `slits` = (angle from the front, width)."""
    co, S, s = st.co['gown'], st.S, st.S / 1.77
    f = N.fbm(co, 7, seed, 5)
    fine = N.fbm(co, (45, 45, 6), seed + 1, 3)
    d = co[:, 2] - hem * S + .10 * f + .035 * fine
    d = np.minimum(d, st.H['neck_01'][2] - .035 * s + .015 * f - co[:, 2])       # the neck
    for ang, w in slits:
        an = np.arctan2(co[:, 0], -(co[:, 1] - st.H['pelvis'][1]))
        up = N.step(.55 * S, .20 * S, co[:, 2] + .04 * f)
        gap = np.abs((an - ang + np.pi) % (2 * np.pi) - np.pi) * .2 - w * up * 2.2 * (1 + .6 * fine)
        d = np.where(up > .02, np.minimum(d, gap), d)
    for p, r in holes:
        d = np.minimum(d, np.linalg.norm(co - p, axis=1) - r * (1 + .5 * f))
    st.tear('gown', d)


def scalp(st, front=.0, low=.0):
    """Where hair grows: the head over the ears, behind the forehead."""
    h, s = st.H['head'], st.S / 1.77

    def fn(co, nr):
        z, y = (co[:, 2] - h[2]) / s, (co[:, 1] - h[1]) / s
        return (z > .115 - front + np.clip(-y, -.02, .2) * .55 + low) & (z > .03)
    return fn


# ---------------------------------------------------------------------------------------------------------------------
# the looks

LOOKS = {}


def look(**kw):
    def add(fn):
        kw['wound'] = fn
        kw['id'] = fn.__name__
        kw.setdefault('seed', len(LOOKS) * 7 + 3)
        if 'posture' in kw:
            kw.setdefault('soles', 'crawler' not in kw['kinds'])
            kw.setdefault('hem', .004)
            kw.setdefault('density', dict(body=1.22, teeth=1.4))
            kw['paint'].update(decay=True, stubble=bool(RIGS[kw['rig']]['gender']))
        LOOKS[fn.__name__] = kw
        return fn
    return add


@look(rig='thin', kinds=['runner'], skin='middleage_caucasian_male', age=.62, clothes=['male_casualsuit04'],
      targets={**GAUNT, 'nose/nose-hump-incr': .9, 'nose/nose-scale-vert-incr': .5, 'chin/chin-prominent-incr': .7,
               'head/head-rectangular': .8, 'asym/asym-jaw-1-l': .9, 'ears/l-ear-wing-incr': .8},
      posture=(1.79, .041, 8, -9),
      budget=dict(body=8400, cloth=1810, locks=1730, teeth=650, tongue=60, bone=750),
      paint=dict(tone='grey', veins=.8, sores=.6, peel=.5, sink=.7, sockets=1, dirt=.9,
                 cloth=dict(legs=(.49, .31, .19), grime=.75, mud=.46, contrast=.62), hair=dict(colour=(.13, .085, .06), rough=.82)))
def thin_ribs(st):
    """Bare chest, the ribs open on the left flank, no left cheek, torn trousers, barefoot."""
    bony(st)
    hollow(st, 1.2)
    st.jaw(9, 4)
    sculpt.tailor(st)
    rib_relief(st, .0075)
    st.keep_skin()
    st.locks(142, scalp(st, .025), .064, .013, 7, 3, start=(.65, .18, -.4), stick=.005)
    c, n = st.at('spine_03', -.25, (.95, -.42, 0))
    st.crater(c, n, .088, .030, 5, stretch=(Z, 1.25), limb='spine')
    st.rib_cage(c, side=1, rows=range(1, 6), top=st.H['spine_03'][2] + .075, gap=.033)
    m = mouth(st)
    face_hole(st, m + (.039, .010, .010), .019, 4, (1, 1.3, 1))
    c, n = st.at('upperarm_r', .45, (-.6, -.7, .3))
    st.crater(c, n, .034, .013, 9, stretch=(st.T['upperarm_r'] - st.H['upperarm_r'], 1.5), limb='upperarm_r')
    c, n = st.at('thigh_r', .55, (-.4, -.9, 0))
    st.crater(c, n, .045, .014, 12, stretch=(Z, 1.6), limb='thigh_r')
    k, _ = st.at('calf_l', .02, FRONT)
    rags(st, 'male_casualsuit04', up=False, legs=(.27, .13), holes=[(c, .075), (k, .05)], seed=3, rough=.07)


@look(rig='thin', kinds=['runner'], skin='old_caucasian_male', age=.8, clothes=['male_casualsuit02', 'shoes01'],
      targets={**GAUNT, 'head/head-oval': .9, 'nose/nose-hump-decr': .7, 'nose/nose-width1-incr': .8, 'nose/nose-point-down': .8,
               'chin/chin-prognathism-incr': .9, 'chin/chin-triangle': .8, 'eyebrows/eyebrows-angle-down': .7, 'asym/asym-nose-2-r': .9,
               'mouth/mouth-scale-horiz-incr': .8},
      posture=(1.80, .017, -6, 14),
      budget=dict(socket=170, body=5700, cloth=3540, shoes=900, locks=1700, teeth=760, tongue=110, bone=320, flesh=300),
      paint=dict(tone='purple', veins=.7, sores=.5, peel=.35, sink=.6, dirt=.8, sockets=.95,
                 cloth=dict(top=(.39, .46, .31), legs=(.26, .30, .30), grime=.75, mud=.35, logo='tint', contrast=.4), hair=dict(colour=(.48, .45, .405), rough=.7)))
def thin_jaw(st):
    """A ragged jersey, the jaw hangs torn off on one side, the bones of the right forearm are bare."""
    bony(st, .9)
    hollow(st, .9)
    st.jaw(27, 11, .008)
    sculpt.tailor(st, sleeve=True)
    rib_relief(st, .0065)
    st.keep_skin()
    # A receding, uneven widow’s peak and a longer fringe behind the ears.
    hairline = scalp(st, .032)

    def fringe(p, n):
        x, y, z = (p - st.H['head']).T
        edge = .61 + .22 * np.cos(x * 91 + z * 35) + .17 * N.fbm(p, 18, 19, 3)
        return hairline(p, n) & ((n[:, 2] < edge) | (y > .046))

    st.locks(141, fringe, .071, .011, 15, 3, start=(-.51, .38, -.7), stick=.0048)
    st.eye_out(1, 15)
    m = mouth(st)
    face_hole(st, m + (-.040, .022, -.012), .024, 14, (1, 1.5, 1.2))
    c, n = st.at('neck_01', .35, (.8, -.6, 0))
    st.crater(c, n, .042, .016, 6, limb=('neck', 'spine_03', 'head'))
    c, n = st.at('lowerarm_r', .5, (-.5, -.8, .2))
    ax = Q.unit(st.H['hand_r'] - st.H['lowerarm_r'])
    st.crater(c, n, .036, .019, 21, stretch=(ax, 2.4), limb='lowerarm_r')
    for o, r in ((-.007, .0062), (.007, .0072)):
        side = np.cross(ax, n)
        pts = [st.H['lowerarm_r'] + ax * t + side * o - n * .001 for t in np.linspace(.02, np.linalg.norm(st.H['hand_r'] - st.H['lowerarm_r']) - .02, 9)]
        st.tube('bone', 'bone', pts, r, {'lowerarm_r': 1.0}, 5, 6, .15)
    c, n = st.at('spine_01', .5, (.5, -.85, 0))
    st.crater(c, n, .055, .020, 23, limb=('spine', 'pelvis'))
    rags(st, 'male_casualsuit02', hem=.60, sleeve=(1.25, .55), legs=(.10, .22), holes=[(c, .09), (st.at('spine_03', .2, (-.5, -.8, 0))[0], .045),
         (st.at('thigh_l', .75, FRONT)[0], .05, (1, 1, 1.6)), (st.at('spine_03', .1, BACK)[0], .07, (1.5, 1, .8))], seed=8, rough=.07)
    st.stain(m + (0, -.02, -.10), .10, 1.0)


@look(rig='thin', kinds=['lurker'], skin='young_caucasian_male', age=.5, clothes=['male_casualsuit06'],
      targets={**GAUNT, 'head/head-invertedtriangular': 1.0, 'head/head-back-scale-depth-incr': .9, 'eyes/l-eye-scale-incr': 1.0,
               'eyes/r-eye-scale-incr': 1.0, 'nose/nose-volume-decr': 1.0, 'nose/nose-compression-compress': .9,
               'ears/l-ear-shape-pointed': 1.0, 'ears/r-ear-shape-pointed': 1.0, 'ears/l-ear-scale-decr': .6, 'chin/chin-width-decr': .9,
               **both('hands/*hand-fingers-length-incr', 1.0), 'mouth/mouth-scale-horiz-incr': 1.0},
      posture=(1.79, .061, -10, -16),
      budget=dict(body=11100, cloth=1360, teeth=380, tongue=60),
      paint=dict(tone='pale', veins=1.0, sores=.25, peel=.2, sink=.35, dirt=.55, sockets=1.0, eyes=dict(black=True),
                 cloth=dict(legs=(.36, .44, .48), grime=.7, mud=.46)))
def thin_lurker(st):
    """A taut white scalp, deep sockets and a clenched, asymmetric mouth."""
    bony(st, 1.15)
    hollow(st, 1.5)
    sculpt.tailor(st)
    sculpt.clench(st, mouth(st), -.009)
    rib_relief(st, .0085, .011)
    st.keep_skin()
    st.nose_out(31)
    # Scalp missing in an arc towards the ear, the face almost intact.
    c, n = st.at('head', .55, (.85, -.2, .3))
    bare_skull(st, c, n, .031, 34)
    c, n = st.at('spine_02', .6, (-.8, .5, 0))
    st.crater(c, n, .045, .012, 32, limb='spine')
    c, n = st.at('thigh_l', .35, (.8, -.5, 0))
    st.crater(c, n, .040, .012, 33, stretch=(Z, 1.8), limb='thigh_l')
    rags(st, 'male_casualsuit06', up=False, legs=(.40, .355), holes=[(st.at('pelvis', .2, (.9, -.5, 0))[0], .05)], seed=12, rough=.05)


@look(rig='avg', kinds=['walker'], skin='middleage_caucasian_male', age=.7, clothes=['male_worksuit01', 'shoes03'],
      targets={**GAUNT, 'head/head-square': .85, 'nose/nose-width2-incr': .7, 'nose/nose-hump-incr': .8,
               'eyebrows/eyebrows-trans-down': .85, 'asym/asym-brown-1-l': .9, 'asym/asym-jaw-1-l': .85,
               'asym/asym-nose-2-r': .85, 'mouth/mouth-angles-down': .8, 'mouth/mouth-scale-horiz-incr': .8,
               **both('hands/*hand-fingers-diameter-decr', .7)},
      budget=dict(socket=165, body=5190, cloth=4460, shoes=740, locks=1260, teeth=720, tongue=70, flesh=560),
      hem=.006, soles=True, density=dict(body=1.27, teeth=1.5),
      paint=dict(tone='grey', veins=.78, sores=.67, peel=.48, sockets=.94, decay=True,
                 cloth=dict(top=(.55, .50, .395), legs=(.25, .315, .34), contrast=.75, grime=.86, mud=.30),
                 hair=dict(colour=(.14, .108, .08), thin=.08, rough=.69)))
def avg_worker(st):
    """Overalls of a worker, the belly is torn open."""
    st.jaw(12, -4)
    st.refine(105000)
    sculpt.anatomy(st)
    sculpt.under_sleeve(st)
    sculpt.drape(st, 'male_worksuit01')
    sculpt.footwear(st, 'shoes03')
    sculpt.snarl(st, mouth(st), 40)
    st.keep_skin()
    sculpt.crop(st, .071, 45, 1.803)
    st.eye_out(-1, 46)
    c, n = st.at('spine_01', .7, (.10, -1, 0))
    st.crater(c, n, .085, .045, 41, stretch=(X, 1.3), limb=('spine', 'pelvis'))
    guts(st, c + (0, -.006, -.01), n, 4, 2, .016, .145, .044)
    f, n = st.at('head', .45, (-.75, -.7, .15), outside=True)
    bare_skull(st, f, n, .029, 42)
    c2, n = st.at('upperarm_l', .7, (.5, -.8, .3))
    st.crater(c2, n, .040, .014, 43, limb='upperarm_l')
    rags(st, 'male_worksuit01', holes=[(c, .106, (1.23, 1, 1)), (st.at('calf_r', .02, FRONT)[0], .055), (st.at('spine_03', .1, (-.6, .8, 0))[0], .05),
         (st.at('calf_l', .6, (.6, .6, 0))[0], .05, (1, 1, 2))], legs=(.118, .092), seed=17, rough=.032)
    st.stain(mouth(st) + (0, -.01, -.13), .10, .9)


@look(rig='avg', kinds=['walker'], skin='young_caucasian_male', age=.55, clothes=['male_casualsuit05', 'shoes02'],
      targets={'head/head-rectangular': 1.0, 'nose/nose-scale-vert-incr': .9, 'nose/nose-hump-incr': .8, 'nose/nose-point-width-decr': .8,
               **both('cheek/*cheek-bones-incr', .9), **both('cheek/*cheek-volume-decr', .8), 'asym/asym-eye-3-r': .8, 'eyebrows/eyebrows-angle-up': .8},
      posture=(1.79, .027, -5, -12),
      budget=dict(body=4870, cloth=4660, shoes=820, locks=1164, teeth=920, flesh=1000),
      paint=dict(tone='grey', veins=.6, sores=.4, peel=.4, sockets=.9,
                 cloth=dict(top=(.50, .226, .13), legs=(.27, .285, .29), grime=.65, mud=.43, contrast=.76), hair=dict(colour=(.10, .085, .07), thin=.2)))
def avg_jacket(st):
    """A man in a jacket: the lower jaw is gone, the tongue hangs on the throat."""
    sculpt.tailor(st, sleeve=True)
    st.keep_skin()
    st.locks(97, scalp(st, .026), .097, .019, 55, 3, start=(-.8, .51, .08), stick=.006)
    t = st.co['teeth']
    m = mouth(st)
    st.show['teeth'] = st.show['tongue'] = True
    mid = m[2]

    def gone(p):        # the lower face under the bite line, ahead of the ears
        up = p[:, 2] - (mid - .002 + .018 * np.clip((p[:, 1] - m[1]) / .07, 0, 1))
        down = (mid - .072) - p[:, 2]
        rear = p[:, 1] - (m[1] + .072)
        d = np.maximum(np.maximum(up, down), rear) + .011 * N.fbm(p, 40, 51, 4)
        return np.where((np.abs(p[:, 0]) < .085) & (st.weight('body', 'head', 'neck') > .4), d, 1.0)
    st.hole(gone, thick=.005)
    st.cut('teeth', t[:, 2] > mid - .001)
    st.push('teeth')
    # the throat and the root of the tongue close the hole
    a = np.arange(14) / 14 * 2 * np.pi
    rows = [(-.020, .052), (-.034, .047), (-.050, .038), (-.060, .022)]
    base = np.array([0, m[1] + .058, 0])
    vs = [np.array([math.cos(w) * r * 1.0, base[1] + .012 + math.sin(w) * r * .82, mid + dz + .010 * math.sin(3 * w)]) for dz, r in rows for w in a]
    vs = [v + .004 * N.fbm(np.array([v]), 60, 5, 3)[0] for v in vs] + [np.array([0, base[1] + .012, mid - .056])]
    fs = [(i * 14 + j, i * 14 + (j + 1) % 14, (i + 1) * 14 + (j + 1) % 14, (i + 1) * 14 + j) for i in range(3) for j in range(14)]
    fs += [(3 * 14 + j, 3 * 14 + (j + 1) % 14, len(vs) - 1) for j in range(14)]
    st.add('flesh', 'flesh', vs, fs, {'head': 1.0})
    p = [(0.0, .050, -.026), (.002, .022, -.030), (.006, .000, -.046), (.010, -.010, -.072), (.012, -.012, -.100), (.010, -.010, -.122)]
    st.tube('flesh', 'flesh', [np.array([x, m[1] + y, mid + z]) for x, y, z in p], np.array([.017, .018, .017, .015, .012, .006]),
            {'head': 1.0}, 52, 9, .12, .5)
    st.show['tongue'] = False
    for i in range(4):
        w = (i - 1.5) / 1.5
        p0 = np.array([.045 * w, m[1] + .030 + .03 * abs(w), mid - .030])
        ln = .035 + .022 * ((i * 7) % 3)
        st.tube('flesh', 'flesh', [p0 + np.array([.004 * math.sin(4 * x + i), -.010 * x, -ln * x]) for x in np.linspace(0, 1, 5)],
                np.array([.015, .014, .011, .010, .005]), {'head': 1.0}, 60 + i, 6, .4, .35)
    st.marks.append((np.array([0, m[1] + .03, mid - .05]), FRONT, .06, 1.0))
    st.stain(np.array([0, m[1] + .02, mid - .20]), .13, 1.0)
    c, n = st.at('spine_02', .3, (-.7, -.8, 0))
    st.crater(c, n, .06, .02, 54, limb='spine')
    rags(st, 'male_casualsuit05', sleeve=(None, 1.45), holes=[(c, .075), (st.at('calf_l', .02, FRONT)[0], .06), (st.at('spine_03', .3, (.4, 1, 0))[0], .06),
         (st.at('thigh_r', .6, (-.4, -1, 0))[0], .05, (1, 1, 1.7))], legs=(.05, .12), seed=23)


@look(rig='avg', kinds=['walker'], skin='middleage_caucasian_male', age=.6, clothes=['male_casualsuit06'],
      targets={'head/head-round': 1.0, 'head/head-fat-incr': .3, 'nose/nose-curve-concave': 1.0, 'nose/nose-point-up': .8, 'nose/nose-scale-vert-decr': .7,
               'chin/chin-prominent-decr': .9, 'chin/chin-height-decr': .6, 'eyes/l-eye-trans-down': .5, 'ears/r-ear-wing-incr': 1.0, 'ears/l-ear-wing-incr': 1.0,
               'asym/asym-cheek-1-l': .8, 'mouth/mouth-lowerlip-volume-incr': .9},
      posture=(1.78, -.013, 6, 8),
      budget=dict(body=8180, cloth=3650, locks=864, bone=780),
      paint=dict(tone='yellow', veins=.9, sores=.8, peel=.5, sockets=.9,
                 cloth=dict(top=(.78, .71, .52), legs=(.47, .42, .34), grime=.7, mud=.35, logo='white'), hair=dict(colour=(.24, .20, .15), thin=.5)))
def avg_vest(st):
    """A torn white undershirt, the shoulder bitten to the bone, ribs on the right side, barefoot."""
    sculpt.tailor(st)
    sculpt.clench(st, mouth(st), .007)
    rib_relief(st, .003, .003)
    st.keep_skin()
    # A balding close crop with a horseshoe of hair around the ears.
    h = st.H['head']
    st.tufts(lambda p, n: (p[:, 2] > h[2] + .034) & (p[:, 1] > h[1] - .009)
             & (p[:, 2] < h[2] + .108), 72, .031, 65, .014)
    c, n = st.at('spine_02', .55, (-.95, -.45, 0))
    st.crater(c, n, .080, .030, 61, stretch=(Z, 1.15), limb='spine')
    st.rib_cage(c, side=-1, rows=range(2, 6), top=st.H['spine_03'][2] + .07, gap=.034, r=.0068)
    s, n = st.at('upperarm_l', .08, (.45, -.35, .8))
    st.crater(s, n, .058, .022, 62, limb=('upperarm_l', 'clavicle_l', 'spine_03'))
    a, b = st.H['clavicle_l'] + (.03, -.012, .012), st.H['upperarm_l'] + (.01, -.012, .012)
    st.tube('bone', 'bone', [a + (b - a) * t for t in np.linspace(0, 1.1, 7)], .0085, 'skin', 63, 7, .2)
    f, n = st.at('head', .30, (.8, -.55, 0), outside=True)
    st.crater(f, n, .028, .009, 64, limb='head')
    st.stain(mouth(st) + (.024, .002, -.012), .029, .58)
    rags(st, 'male_casualsuit06', hem=.565, sleeve=(.12, .16), holes=[(c, .10), (s, .085), (st.at('spine_01', .4, (.6, -.8, 0))[0], .045),
         (st.at('calf_r', .05, FRONT)[0], .06), (st.at('spine_02', .3, BACK)[0], .06, (1, 1, 1.6))], legs=(.13, .06), seed=29, rough=.045)
    st.stain(mouth(st) + (.01, -.01, -.12), .11, 1.0)


@look(rig='avg', kinds=['walker'], skin='old_caucasian_male', age=.9, clothes=['male_elegantsuit01', 'shoes03'],
      targets={'head/head-oval': 1.0, 'head/head-fat-decr': .8, 'nose/nose-hump-incr': 1.0, 'nose/nose-point-down': 1.0, **both('cheek/*cheek-volume-decr', 1.0),
               'chin/chin-prominent-incr': .9, 'forehead/forehead-scale-vert-incr': .9, 'forehead/forehead-temple-decr': 1.0, **both('eyes/*eye-bag-incr', 1.0),
               'asym/asym-mouth-1-r': 1.0},
      posture=(1.83, .038, 3, 10),
      budget=dict(body=5410, cloth=4920, shoes=780, locks=1176, teeth=850, tongue=90),
      paint=dict(tone='purple', veins=.7, sores=.5, peel=.7, sink=.9, sockets=1.0,
                 cloth=dict(top=(.21, .235, .29), legs=(.23, .24, .26), grime=.75, mud=.5, damp=.6, contrast=.45), hair=dict(colour=(.42, .41, .38), thin=.5)))
def avg_suit(st):
    """Buried in his suit: the skull is bare on one side, no lips, earth all over."""
    st.jaw(7, -5)
    sculpt.tailor(st, sleeve=True)
    st.keep_skin()
    f, n = st.at('head', .72, (.75, -.45, .45), outside=True)
    bare_skull(st, f, n, .062, 71)
    grow = scalp(st, .032)
    st.locks(98, lambda p, n: grow(p, n) & (np.linalg.norm(p - f, axis=1) > .070),
             .082, .016, 75, 3, start=(1.1, .06, -.06), stick=.008)
    st.nose_out(76)
    m = mouth(st)
    face_hole(st, m + (.016, .004, -.002), .025, 72, (1.35, 1.3, 1.0), .003)
    c, n = st.at('spine_03', .1, (-.35, -.95, 0))
    st.crater(c, n, .05, .02, 73, limb='spine')
    rags(st, 'male_elegantsuit01', sleeve=(1.5, None), holes=[(c, .06), (st.at('calf_l', .0, FRONT)[0], .055), (st.at('spine_02', .5, (-.4, 1, 0))[0], .075, (1, 1, 1.5)),
         (st.at('upperarm_r', .5, (-.4, -.9, 0))[0], .045)], legs=(.06, .10), seed=37)


@look(rig='avg', kinds=['maimed'], skin='young_caucasian_male2', age=.6, clothes=['male_casualsuit03', 'shoes05'],
      targets={'head/head-diamond': 1.0, 'nose/nose-width1-incr': 1.0, 'nose/nose-flaring-incr': .9, 'nose/nose-base-down': .7, 'chin/chin-cleft-incr': 1.0,
               'chin/chin-height-incr': .8, 'eyes/l-eye-corner1-down': .9, 'asym/asym-jaw-2-r': 1.0, 'asym/asym-eye-5-l': .9, 'mouth/mouth-cupidsbow-incr': .8},
      posture=(1.79, .019, 9, -15),
      budget=dict(body=5540, cloth=4260, shoes=810, locks=1260, flesh=900, bone=310),
      paint=dict(tone='grey', veins=.7, sores=.6, peel=.5, sockets=.85, fresh=.9,
                 cloth=dict(tint=(1, .90, .80), fade=.35, light=1.55, legs=(.44, .48, .54), grime=.65, mud=.3), hair=dict(colour=(.23, .15, .085), thin=.35)))
def avg_maimed(st):
    """The left arm is torn off over the elbow."""
    sculpt.tailor(st, sleeve=True)
    sculpt.clench(st, mouth(st), -.009)
    st.keep_skin()
    st.locks(105, scalp(st, .040), .118, .021, 85, 3, start=(-.18, -.90, .10), stick=.007)
    st.stump('upperarm_l', .62, 81, .055, 8, .11)
    f, n = st.at('head', .40, (.7, -.7, 0), outside=True)
    st.crater(f, n, .034, .016, 82, limb='head')
    st.stain(mouth(st) + (-.016, .008, -.003), .022, .72)
    c, n = st.at('spine_02', .2, (.75, -.6, 0))
    st.crater(c, n, .065, .024, 83, limb='spine')
    rags(st, 'male_casualsuit03', sleeve=(None, 1.3), holes=[(c, .085), (st.at('thigh_r', .8, (-.3, -1, 0))[0], .06, (1, 1, 1.5)),
         (st.at('spine_03', .0, BACK)[0], .055)], legs=(.12, .05), seed=43)
    st.stain(st.H['upperarm_l'] + (0, 0, -.10), .20, 1.0)
    st.stain(mouth(st) + (0, -.01, -.12), .08, .9)


@look(rig='avg', kinds=['crawler'], skin='old_caucasian_male', age=.7, clothes=['male_casualsuit01'],
      targets={'head/head-triangular': 1.0, 'nose/nose-greek-incr': 1.0, 'nose/nose-scale-horiz-incr': .9, 'chin/chin-width-incr': 1.0, 'chin/chin-jaw-drop-incr': .8,
               **both('cheek/*cheek-volume-decr', .9), 'eyebrows/eyebrows-angle-down': 1.0, 'asym/asym-brown-2-r': 1.0, 'forehead/forehead-nubian-incr': 1.0,
               'neck/neck-scale-horiz-decr': .6},
      posture=(1.82, .032, -7, 12),
      budget=dict(socket=170, body=4870, cloth=3180, locks=864, teeth=880, tongue=100, flesh=1630, bone=420, guts=1280),
      paint=dict(tone='green', veins=.7, sores=.8, peel=.6, sockets=1.0, fresh=.9, dirt=1.0,
                 cloth=dict(top=(.52, .47, .30), legs=(.40, .38, .35), grime=.8, mud=.45), hair=dict(colour=(.12, .10, .08), thin=.45)))
def avg_crawler(st):
    """The legs are torn off, one in the thigh, one at the knee; the flesh and the bowels trail behind."""
    st.jaw(21, -6)
    sculpt.tailor(st, sleeve=True)
    st.keep_skin()
    st.locks(72, scalp(st, .029), .046, .016, 96, 3, start=(.44, .6, .9), stick=.009)
    st.eye_out(1, 97)
    st.stump('thigh_r', .52, 91, .07, 9, .20)
    st.stump('calf_l', .16, 92, .05, 8, .17, bones=2)
    m = mouth(st)
    face_hole(st, m + (-.034, .012, .004), .020, 93, (1, 1.4, 1))
    c, n = st.at('pelvis', .7, (-.25, -1, 0))
    st.crater(c, n, .075, .035, 94, stretch=(X, 1.4), limb=('spine', 'pelvis'))
    guts(st, c + (0, .01, -.01), n, 7, 3, .0145, .46, .05, {'pelvis': 1.0})
    c2, n = st.at('spine_03', .2, (.45, 1, 0))
    st.crater(c2, n, .055, .016, 95, limb='spine')
    rags(st, 'male_casualsuit01', hem=.55, sleeve=(1.2, 1.5), holes=[(c, .11, (1.3, 1, 1)), (c2, .075), (st.at('spine_02', .4, (-.7, .7, 0))[0], .05)], seed=47,
         rough=.06)


@look(rig='fem', kinds=['walker'], skin='middleage_caucasian_female', age=.6, clothes=['female_elegantsuit01', 'shoes04'],
      targets={'head/head-oval': .9, 'nose/nose-curve-concave': .8, 'nose/nose-scale-vert-decr': .5, **both('cheek/*cheek-bones-incr', .9),
               **both('cheek/*cheek-volume-decr', .8), 'mouth/mouth-scale-horiz-decr': .6, 'chin/chin-triangle': .7, 'asym/asym-eye-2-l': .9},
      posture=(1.70, .024, 6, 12),
      budget=dict(body=5650, cloth=3460, shoes=740, locks=1920, teeth=690, tongue=80, flesh=300),
      paint=dict(tone='green', veins=.7, sores=.6, peel=.5, sockets=1.0, hair=dict(colour=(.27, .165, .094), rough=.75),
                 cloth=dict(top=(.72, .60, .55), legs=(.34, .18, .24), grime=.6, mud=.3, contrast=.8)))
def fem_blouse(st):
    """A torn blouse and skirt, the cheek and the side of the neck are eaten away."""
    st.jaw(10, -5)
    sculpt.tailor(st, sleeve=True)
    st.keep_skin()
    m = mouth(st)
    st.locks(156, scalp(st, .023), .219, .023, 101, 6, start=(1.0, .35, -.15), stick=.006)
    sculpt.parting(st, -.032, .046, 6, 105)
    face_hole(st, m + (-.040, .014, .015), .020, 101, (1, 1.4, 1.2))
    c, n = st.at('neck_01', .3, (-.8, -.5, 0))
    st.crater(c, n, .042, .017, 102, limb=('neck', 'spine_03', 'head', 'clavicle'))
    t, n = st.at('thigh_l', .62, (.3, -1, 0))
    st.crater(t, n, .05, .018, 103, stretch=(Z, 1.6), limb='thigh_l')
    b, n = st.at('spine_01', .6, (.3, -.9, 0))
    st.crater(b, n, .05, .02, 104, limb=('spine', 'pelvis'))
    rags(st, 'female_elegantsuit01', hem=.585, sleeve=(.7, 1.4), legs=(.30, .36), holes=[(b, .075), (c, .06), (t, .07, (1, 1, 1.6)),
         (st.at('spine_03', .1, BACK)[0], .06, (1.4, 1, .8))], seed=53, rough=.055)
    st.stain(m + (-.02, -.01, -.13), .11, 1.0)


@look(rig='fem', kinds=['walker', 'runner'], skin='young_caucasian_female2', age=.45, clothes=['female_sportsuit01', 'shoes06'],
      targets={'head/head-round': .8, 'nose/nose-hump-decr': .9, 'nose/nose-point-up': .9, 'nose/nose-width2-decr': .7, 'mouth/mouth-scale-horiz-incr': .7,
               'chin/chin-prominent-decr': .7, 'eyes/l-eye-scale-incr': .8, 'eyes/r-eye-scale-incr': .8, 'forehead/forehead-scale-vert-incr': .8, 'asym/asym-jaw-1-r': 1.0},
      posture=(1.72, .042, -7, -7),
      budget=dict(body=6610, cloth=3290, shoes=820, locks=1890, teeth=600, tongue=60, bone=580),
      paint=dict(tone='grey', veins=.8, sores=.4, peel=.4, sockets=.95, hair=dict(colour=(.045, .04, .04), rough=.5),
                 cloth=dict(top=(.63, .18, .135), legs=(.25, .31, .40), contrast=.45, grime=.65, mud=.3, logo='tint', logo_z=.6)))
def fem_sport(st):
    """Sports clothes; ribs on the left side, a chewed forearm, half of the scalp is gone."""
    sculpt.tailor(st, sleeve=True)
    sculpt.clench(st, mouth(st), .008)
    rib_relief(st, .004, .004)
    st.keep_skin()
    f, n = st.at('head', .75, (-.75, -.15, .5), outside=True)
    grow = scalp(st, .027)
    st.locks(152, lambda p, n: grow(p, n) & (np.linalg.norm(p - f, axis=1) > .07),
             .098, .017, 111, 3, start=(.81, .75, .08), stick=.006)
    bare_skull(st, f, n, .060, 112)
    c, n = st.at('spine_02', .35, (.9, -.55, 0))
    st.crater(c, n, .068, .028, 113, limb='spine')
    st.rib_cage(c, side=1, rows=range(3, 7), top=st.H['spine_03'][2] + .065, gap=.030, r=.0055)
    a, n = st.at('lowerarm_l', .45, (.6, -.7, .2))
    st.crater(a, n, .030, .012, 114, stretch=(st.H['hand_l'] - st.H['lowerarm_l'], 1.8), limb='lowerarm_l')
    st.stain(mouth(st) + (.034, -.003, .016), .043, .7)
    rags(st, 'female_sportsuit01', holes=[(st.at('thigh_r', .6, (-.4, -1, 0))[0], .07, (1, 1, 1.5)), (st.at('calf_l', .35, (.7, -.6, 0))[0], .05, (1, 1, 2)),
         (st.at('spine_03', .2, (.7, .8, 0))[0], .05)], legs=(.12, .20), sleeve=(None, .25), seed=59)
    st.stain(mouth(st) + (0, -.01, -.10), .09, 1.0)


@look(rig='fem', kinds=['screamer'], skin='old_caucasian_female', age=.75, clothes=[], gown=True,
      targets={**{k: v for k, v in GAUNT.items() if 'stomach' not in k}, 'head/head-scale-vert-incr': .9, 'nose/nose-volume-decr': .8, 'nose/nose-hump-incr': .6,
               'eyes/l-eye-scale-incr': 1.0, 'eyes/r-eye-scale-incr': 1.0, 'mouth/mouth-scale-horiz-decr': .5, 'chin/chin-width-decr': 1.0},
      posture=(1.70, .056, 11, -14),
      budget=dict(body=7080, gown=2330, locks=2520, teeth=1080, tongue=180),
      paint=dict(tone='pale', veins=1.0, sores=.4, peel=.35, sockets=1.0, sink=.7, eyes=dict(fog=.95, colour=(.80, .80, .74)), hair=dict(colour=(.44, .41, .38), rough=.78),
                 gown=dict(colour=(.75, .79, .71), fade=.32, grime=.55, mud=.35, damp=.4)))
def fem_scream(st):
    """The jaw is torn wide open, the cheeks are split up to the ears; grey hair, thin arms."""
    bony(st, .75)
    hollow(st, .7)
    st.jaw(37, 3, .011)
    sculpt.tailor(st)
    rib_relief(st, .005, .006)
    st.keep_skin()
    st.locks(178, scalp(st, .020), .328, .020, 121, 7, start=(-.53, .53, -.27), stick=.0055)
    sculpt.parting(st, .019, .073, 7, 126)
    m = mouth(st)
    face_hole(st, m + (0, .012, -.006), .026, 120, (1.09, 1.6, 1.36), .003)
    for side in (1, -1):
        face_hole(st, m + (side * .035, .031, -.013), .022, 122 + side, (.85, 1.5, 1.25), .003)
    c, n = st.at('neck_01', .2, (.2, -1, 0))
    st.crater(c, n, .030, .010, 124, limb=('neck', 'spine_03'))
    b, n = st.at('spine_01', .5, (-.6, -.7, 0))
    st.crater(b, n, .05, .016, 125, limb=('spine', 'pelvis'))
    gown_tears(st, .34, ((2.2, .030), (-.9, .034), (.9, .022)), ((b, .07), (st.at('spine_03', .25, (.35, -1, 0))[0], .05), (st.at('spine_02', .5, BACK)[0], .075)), 63)
    st.stain(m + (0, -.01, -.16), .12, 1.0)


@look(rig='fat', kinds=['fat'], skin='middleage_caucasian_male', age=.65, clothes=['male_casualsuit04', 'shoes02'],
      targets={'head/head-fat-incr': 1.0, 'neck/neck-double-incr': 1.0, **both('cheek/*cheek-volume-incr', 1.0), 'nose/nose-volume-incr': 1.0,
               'eyes/l-eye-scale-decr': .8, 'eyes/r-eye-scale-decr': .8, 'mouth/mouth-lowerlip-volume-incr': 1.0, 'asym/asym-cheek-2-r': 1.0},
      posture=(1.78, .032, -9, 8),
      budget=dict(socket=175, body=6480, cloth=3860, shoes=785, locks=1260, teeth=650, tongue=60, flesh=510),
      paint=dict(tone='green', veins=1.0, sores=1.0, peel=.4, sockets=.8, sink=.8,
                 cloth=dict(top=(.61, .398, .219), bands=(.124, .14, .16), legs=(.24, .28, .34), grime=.81, mud=.42, logo='tint', contrast=.38),
                 hair=dict(colour=(.235, .18, .155), thin=.28, rough=.82)))
def fat_shirt(st):
    """The shirt burst over the swollen belly."""
    st.bloat(.321, .377, .35, .239, face=.137)
    swell(st, 'upperarm', .26)
    swell(st, 'lowerarm', .20)
    swell(st, 'thigh', .30)
    swell(st, 'calf', .22)
    sculpt.tailor(st, sleeve=True)
    sculpt.belly(st)
    sculpt.clench(st, mouth(st), .011)
    st.keep_skin()
    # A wet comb-over leaves the front of the scalp visible.
    st.locks(146, scalp(st, .034), .063, .013, 138, 3, start=(.54, .87, .04), stick=.004)
    st.eye_out(-1, 139)
    for i, (b, t, w, r) in enumerate((('spine_01', .4, (.45, -.9, 0), .050), ('spine_01', .0, (-.35, -1, 0), .038), ('spine_02', .4, (-.75, -.6, 0), .042),
                                      ('pelvis', .5, (.1, -1, 0), .030), ('spine_01', .8, (-.05, -1, 0), .026))):
        c, n = st.at(b, t, w)
        st.crater(c, n, r, .012, 131 + i, rim=.45, limb=('spine', 'pelvis'))
    f, n = st.at('head', .35, (.74, -.79, -.09), outside=True)
    st.crater(f, n, .026, .009, 137, limb='head')
    rags(st, 'male_casualsuit04', hem=.637, sleeve=(.72, .4), holes=[(st.at('spine_03', .2, (.2, -1, 0))[0], .05), (st.at('spine_02', .5, (-.4, 1, 0))[0], .09, (1, 1, 1.4)),
         (st.at('calf_r', .05, FRONT)[0], .07)], legs=(.09, .05), seed=67, rough=.075)
    st.stain(mouth(st) + (-.03, -.02, -.19), .095, .83)


@look(rig='fat', kinds=['fat'], skin='old_caucasian_male', age=.85, clothes=['male_casualsuit02'],
      targets={'head/head-fat-incr': 1.0, 'head/head-square': 1.0, 'neck/neck-double-incr': 1.0, 'nose/nose-point-down': .9, 'nose/nose-width1-incr': 1.0,
               **both('eyes/*eye-bag-incr', 1.0), 'chin/chin-prognathism-incr': .9, 'mouth/mouth-angles-down': 1.0, 'ears/l-ear-scale-incr': 1.0, 'ears/r-ear-scale-incr': 1.0},
      posture=(1.76, .007, 6, -11),
      budget=dict(body=8850, cloth=2270, teeth=920, tongue=96, flesh=825, locks=430),
      paint=dict(tone='yellow', veins=1.0, sores=1.0, peel=.7, sockets=.9, sink=1.0,
                 cloth=dict(legs=(.31, .33, .18), grime=.72, mud=.56), hair=dict(colour=(.49, .47, .40), thin=.64)))
def fat_bare(st):
    """A balding man with a swollen, marbled torso and a deep sore on the flank."""
    st.bloat(.354, .410, .338, .256, .044, .056, face=.145)
    swell(st, 'upperarm', .45)
    swell(st, 'lowerarm', .25)
    swell(st, 'thigh', .34)
    swell(st, 'calf', .28)
    st.jaw(15, 3)
    sculpt.tailor(st)
    sculpt.belly(st)
    st.keep_skin()
    grow = scalp(st, .013)
    st.tufts(lambda p, n: grow(p, n) & (n[:, 1] > -.04) & (n[:, 2] < .6), 54, .034, 147, .012)
    c, n = st.at('spine_01', .5, (.75, -.7, 0))
    st.crater(c, n, .085, .040, 141, stretch=(Z, 1.3), limb=('spine', 'pelvis'), rim=.5)
    guts(st, c, n, 9, 2, .017, .13, .05, name='flesh')
    for i, (b, t, w, r) in enumerate((('spine_02', .6, (-.55, -.85, 0), .040), ('spine_01', .2, (-.3, -1, 0), .034), ('spine_03', .2, (.5, .9, 0), .045),
                                      ('spine_02', .0, (-.9, .3, 0), .036))):
        a, n = st.at(b, t, w)
        st.crater(a, n, r, .011, 142 + i, rim=.5, limb=('spine', 'pelvis'))
    f, n = st.at('head', .70, (-.6, -.6, .5), outside=True)
    bare_skull(st, f, n, .042, 148)
    m = mouth(st)
    sculpt.snarl(st, m, 149)
    rags(st, 'male_casualsuit02', up=False, legs=(.26, .10), holes=[(st.at('thigh_l', .5, (.5, -.9, 0))[0], .06, (1, 1, 1.5))], seed=71, rough=.07)
    st.stain(m + (.04, -.01, -.113), .068, .72)


@look(rig='brute', kinds=['brute'], skin='middleage_caucasian_male', age=.55, clothes=['male_casualsuit04'], res=1024, tris=(4200, 1300),
      targets={'head/head-square': 1.0, 'chin/chin-width-incr': 1.0, 'chin/chin-prominent-incr': 1.0, 'chin/chin-bones-incr': 1.0, 'eyebrows/eyebrows-trans-down': 1.0,
               'forehead/forehead-nubian-incr': 1.0, 'nose/nose-compression-compress': 1.0, 'nose/nose-volume-decr': .8, 'eyes/l-eye-scale-decr': 1.0,
               'eyes/r-eye-scale-decr': .8, 'torso/torso-muscle-pectoral-incr': 1.0, 'torso/torso-muscle-dorsi-incr': 1.0, 'asym/asym-jaw-1-l': 1.0},
      posture=(2.44, .054, -10, -6),
      budget=dict(body=7790, cloth=2330, teeth=770, tongue=80, bone=1660, flesh=560, locks=780),
      paint=dict(tone='purple', veins=1.0, sores=.7, peel=.8, sockets=1.0, sink=.6, fresh=.9, bone_blood=.22, hair=dict(colour=(.14, .088, .07), thin=.46, rough=.88),
                 cloth=dict(top=(.34, .27, .17), legs=(.164, .212, .24), grime=.9, mud=.4, logo='tint', contrast=.5)))
def brute(st):
    """A mountain of muscle with one huge arm: the skin burst, bone plates grow through it."""
    s = st.S / 1.77
    swell(st, 'upperarm', .43, 'r')
    swell(st, 'lowerarm', .34, 'r')
    swell(st, 'upperarm', .20, 'l')
    swell(st, 'thigh', .10)

    def hump(co, part):         # the right shoulder and the neck swell
        w = np.clip(st.weight(part, 'spine_03', 'clavicle', 'upperarm', 'neck'), 0, 1)
        c = st.H['clavicle_r'] * .35 + st.H['upperarm_r'] * .65 + (0, .06, .04)
        d = (co - c) / (np.array([.26, .24, .20]) * s)
        g = np.exp(-(d ** 2).sum(1)) * w
        return co + (co - c + (0, .02, .06)) * (g * .42)[:, None]
    st.shape(hump)
    st.jaw(17, 7)
    sculpt.tailor(st)
    st.keep_skin()
    grow = scalp(st, .021)
    st.tufts(lambda p, n: grow(p, n) & (n[:, 0] > -.35), 84, .030, 151, .018)

    def raw(co, nr):            # the great arm, the chest on its side and the back have no skin
        arm = st.weight('body', 'upperarm_r', 'lowerarm_r') * .62
        c = st.H['upperarm_r'] * .6 + st.H['spine_03'] * .4
        chest = np.exp(-(np.linalg.norm(co - c, axis=1) / (.26 * s)) ** 2) * .75
        back = np.exp(-(np.linalg.norm((co - st.H['spine_02'] - np.array([.10, .12, .0]) * s) / (1, 1, 1.5), axis=1) / (.17 * s)) ** 2) * .6
        return np.maximum(np.maximum(arm, chest), back)
    flay(st, raw, 151, .007 * s)
    m = mouth(st)
    sculpt.snarl(st, m, 152)
    f, n = st.at('head', .65, (-.9, -.42, .3), outside=True)
    bare_skull(st, f, n, .031 * s, 154)
    c, n = st.at('spine_02', .4, (.8, -.6, 0))
    st.crater(c, n, .075 * s, .035 * s, 153, limb='spine')
    st.rib_cage(c, side=1, rows=range(2, 6), top=st.H['spine_03'][2] + .08 * s, gap=.040 * s, r=.0085 * s, inset=.012 * s)
    tr = st.tree()
    for i, (b, t, w, sz, bn) in enumerate((
            ('upperarm_r', .05, (-.5, .1, 1), (.24, .22), 'skin'), ('upperarm_r', .42, (-.6, .2, .7), (.19, .17), {'upperarm_r': 1.0}),
            ('lowerarm_r', .25, (-.4, .2, .8), (.17, .20), {'lowerarm_r': 1.0}), ('lowerarm_r', .62, (-.3, .1, .9), (.15, .19), {'lowerarm_r': 1.0}),
            ('spine_03', .55, (-.35, 1, .0), (.17, .19), 'skin'), ('spine_03', .0, (.0, 1, 0), (.13, .16), 'skin'),
            ('spine_02', .3, (.0, 1, 0), (.12, .14), 'skin'), ('upperarm_l', .05, (.5, .2, 1), (.15, .14), 'skin'))):
        p, n = st.at(b, t, w, tree=tr)
        st.crater(p, n, max(sz) * .62, .006, 160 + i, rim=1.0, limb=None)
        plate(st, p - n * .004, n, sz[0], sz[1], 170 + i, bn, .030, Q.unit(st.end(b) - st.H[b]) if 'arm' in b else Z)
    for i in range(4):          # spikes on the elbow side and the knuckles
        k = ('index', 'middle', 'ring', 'pinky')[i]
        p = st.H[f'{k}_01_r']
        d = Q.unit(st.H[f'{k}_01_r'] - st.H['hand_r'])
        o = Q.unit(np.cross(d, st.H['index_01_r'] - st.H['pinky_01_r']))
        o = o if o[2] > 0 else -o
        st.tube('bone', 'bone', [p - o * .01, p + o * .035 + d * .02, p + o * .07 + d * .055], np.array([.022, .016, .003]), {f'{k}_01_r': 1.0}, 180 + i, 6, .2)
    rags(st, 'male_casualsuit04', hem=.64, legs=(.20, .11), sleeve=(.10, -.25), holes=[(st.at('thigh_l', .55, (.5, -1, 0))[0], .10, (1, 1, 1.6)),
         (st.at('spine_01', .5, (.2, -1, 0))[0], .16), (st.at('thigh_r', .5, (-.4, .8, 0))[0], .09)], seed=79, rough=.10)
    st.stain(m + (-.042, -.03, -.18), .112, .83)


@look(rig='siren', kinds=['siren'], skin='young_caucasian_female', age=.6, clothes=[], gown=True, res=1024, tris=(4000, 1300),
      targets={**{k: v for k, v in GAUNT.items() if 'stomach' not in k}, 'head/head-scale-vert-incr': 1.0, 'head/head-scale-horiz-decr': .8, 'nose/nose-volume-decr': .9,
               'eyes/l-eye-scale-incr': 1.0, 'eyes/r-eye-scale-incr': 1.0, 'mouth/mouth-scale-horiz-incr': 1.0, 'eyes/l-eye-trans-down': .5, 'eyes/r-eye-trans-down': .5,
               **both('hands/*hand-fingers-diameter-decr', .8)},
      posture=(2.12, .048, 8, 12), full_fringe=True,
      budget=dict(body=6400, gown=2780, locks=3040, locks_front=910, teeth=870, tongue=144, bone=280),
      paint=dict(tone='drowned', veins=1.0, sores=.3, peel=.55, sockets=1.0, sink=.6, dirt=.5, eyes=dict(fog=.98, colour=(.86, .87, .83)),
                 hair=dict(colour=(.072, .065, .054), rough=.39),
                 gown=dict(colour=(.52, .635, .64), fade=.16, grime=.73, mud=.265, damp=.83)))
def siren(st):
    """Drowned: very long arms and fingers, a torn grey dress, wet black hair over the face."""
    bony(st, 1.05)
    hollow(st, 1.0)
    st.jaw(33, -4, .009)
    sculpt.tailor(st)
    rib_relief(st, .006, .009)
    st.keep_skin()
    grow = scalp(st, .035)
    st.locks(176, grow, .716, .021, 191, 9, start=(-.53, .59, -.32), stick=.007)
    sculpt.parting(st, -.026, .063, 9, 193)
    h = st.H['head']
    s = st.S / 1.77
    edge = lambda co, nr: grow(co, nr) & (co[:, 1] < h[1] - .035 * s) & (co[:, 2] < h[2] + .19 * s)
    st.locks(44, edge, .56, .014, 192, 10, start=(1.34, -.73, .04), stick=.008, name='locks_front')
    sculpt.parting(st, -.04, .058, 10, 192, 'locks_front')
    m = mouth(st)
    face_hole(st, m + (-.016, .006, -.012), .023, 193, (1.2, 1.15, 1.24), .003)
    c, n = st.at('spine_03', .0, (.45, -.9, 0))
    st.crater(c, n, .06, .018, 194, limb='spine')
    a, n = st.at('lowerarm_r', .3, (-.6, -.6, .3))
    st.crater(a, n, .030, .010, 195, stretch=(st.H['hand_r'] - st.H['lowerarm_r'], 2.5), limb='lowerarm_r')
    gown_tears(st, .13, ((-1.9, .030), (.5, .036), (2.5, .028), (-.7, .02)),
               ((c, .075), (st.at('spine_01', .5, (-.7, -.6, 0))[0], .07), (st.at('spine_02', .5, BACK)[0], .10)), 83)
    st.stain(m + (.031, -.01, -.19), .073, .68)


@look(rig='glutton', kinds=['glutton'], skin='old_caucasian_male', age=.7, clothes=['male_casualsuit04'], res=1024, tris=(4200, 1300),
      targets={'head/head-fat-incr': 1.0, 'neck/neck-double-incr': 1.0, 'head/head-round': 1.0, 'eyes/l-eye-scale-decr': 1.0, 'eyes/r-eye-scale-decr': 1.0,
               'nose/nose-compression-compress': 1.0, 'mouth/mouth-scale-horiz-incr': 1.0, **both('cheek/*cheek-volume-incr', 1.0), 'asym/asym-jaw-3-l': 1.0},
      posture=(2.07, .018, -6, -8),
      budget=dict(body=7410, cloth=1740, teeth=766, tongue=106, bone=872, guts=2310, flesh=505, locks=892),
      paint=dict(tone='yellow', veins=1.0, sores=1.0, peel=.6, sockets=.68, sink=1.0, fresh=1.0,
                 cloth=dict(legs=(.32, .25, .17), grime=.91, mud=.46), hair=dict(colour=(.223, .199, .162), thin=.28, rough=.82)))
def glutton(st):
    """A colossal belly that split from the chest to the groin: ribs like teeth, the bowels fall out."""
    s = st.S / 1.77
    st.bloat(.42, .515, .395, .30, .044, .062, .128)
    swell(st, 'thigh', .12)
    swell(st, 'upperarm', .25)
    st.jaw(18, -5, .0045)
    sculpt.tailor(st)
    sculpt.belly(st)
    st.keep_skin()
    # The head is much smaller than its proportions in an ordinary body.
    # A thin fringe remains behind the ears, below the bald crown.
    eye = st.co['eyes'].mean(0)
    def fringe(p, n):
        x, y, z = (p - eye).T
        fuzz = .012 * N.fbm(p, 32, 219, 4)
        return (z + fuzz > -.032) & (y + fuzz > .043 - .14 * x) & (n[:, 2] + 8 * fuzz < .74)

    st.locks(76, fringe, .043, .014, 230, 3, start=(.08, .73, -.53), stick=.005)
    st.m['body'][:, DARK] *= .45
    c, n = st.at('spine_01', .35, (.03, -1, 0))
    st.crater(c, n, .165 * s, .16 * s, 201, rough=.28, stretch=(Z, 1.75), limb=('spine', 'pelvis'), rim=1.3)
    tr = st.skin0
    for sd in (1, -1):          # broken ribs along both edges
        for i in range(6):
            z = c[2] + (.24 - .085 * i) * s
            w = .165 * s * math.sqrt(max(1 - ((z - c[2]) / (.165 * s * 1.75)) ** 2, .1)) * 1.02
            hit = tr.ray_cast((sd * w + c[0], c[1] - 1, z), (0, 1, 0))
            if hit[0] is None:
                continue
            p = np.array(hit[0])
            inn = np.array([-sd, 0, -.12])
            st.tube('bone', 'bone', [p + np.array([sd * .05, .07, .02]) * s, p + (0, .012 * s, 0), p + inn * .045 * s + np.array([0, -.035, 0]) * s,
                                     p + inn * .10 * s + np.array([0, -.040, 0]) * s], np.array([.016, .015, .012, .003]) * s, 'skin', 210 + i, 7, .25)
    guts(st, c + np.array([0, .05, -.02]) * s, n, 3, 6, .026 * s, .34 * s, .045 * s, {'spine_01': .6, 'pelvis': .4})
    guts(st, c + np.array([0, .06, .13]) * s, n, 8, 3, .022 * s, .20 * s, .05 * s, {'spine_01': 1.0})
    for i, (b, t, w, r) in enumerate((('spine_02', .5, (-.8, -.6, 0), .06), ('spine_02', .3, (.85, -.4, 0), .055), ('spine_03', .1, (.4, 1, 0), .07),
                                      ('thigh_r', .3, (-.5, -.8, 0), .05), ('upperarm_l', .5, (.5, -.7, .4), .045))):
        a, n = st.at(b, t, w)
        st.crater(a, n, r * s, .014, 220 + i, rim=.5)
    m = mouth(st)
    face_hole(st, m + (.006, .002, .003), .017, 230, (1.51, 1.43, 1.02), .003)
    # The upper row shows on the drawn side of the lip.
    teeth = st.co['teeth']
    teeth[:, 1] -= .008 * N.step(-.036, .01, teeth[:, 0])
    teeth[:, 2] -= .005 * (teeth[:, 2] > m[2])
    st.push('teeth')
    f, n = st.at('head', .43, (.88, -.56, .16), outside=True)
    st.crater(f, n, .028, .009, 232, limb='head')
    rags(st, 'male_casualsuit04', up=False, legs=(.22, .13), holes=[(c + (0, 0, -.30 * s), .20 * s), (st.at('thigh_l', .6, (.4, -1, 0))[0], .09)], seed=89, rough=.10)
    st.stain(c + (0, -.05, -.25 * s), .30 * s, 1.0)
    st.stain(m + (-.028, -.034, -.13), .13, .82)
