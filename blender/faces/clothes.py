"""The clothes of the portraits: the suits of the body file with other colours (the same points, a texture more), and the quilted
jacket of the grandfather with an open collar."""
import os

import numpy as np

from . import base as B

# name -> (mesh of the body file, that is also the name of its picture in MakeHuman,)
SUITS = {'cloth_y0': ('male_casualsuit05',), 'cloth_y1': ('male_casualsuit03',), 'cloth_y2': ('male_casualsuit01',), 'cloth_y3': ('male_casualsuit06',), 'cloth_y4': ('male_worksuit01',),
         'cloth_y12': ('male_casualsuit06',)}
JACKET = 'cloth_e10'
# the stocky man: factors round the bones, metres of the belly
STOCKY = dict(trunk=1.18, neck=1.20, upperarm=1.27, lowerarm=1.17, thigh=1.16, calf=1.10, belly=.050)
OWN = {'cloth_y4': STOCKY}


def step(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def paint(name, res=512):
    from PIL import Image
    src = SUITS[name][0]
    d = os.path.join(B.ASSETS, 'clothes', src)
    file = next(x for x in sorted(os.listdir(d)) if 'diffuse' in x and x.endswith('.png'))
    im = np.asarray(Image.open(os.path.join(d, file)).convert('RGB').resize((1024, 1024), Image.LANCZOS), np.float32) / 255
    y, x = np.mgrid[0:1024, 0:1024] / 1024
    lum = im @ np.array([.3, .55, .15], np.float32)
    r, g, b = im.transpose(2, 0, 1)
    blue = step(.03, .10, b - r)
    red = step(.05, .16, r - g)
    out = im.copy()

    def dye(col, k, mean):
        """The colour `col` with the light and dark of the cloth."""
        nonlocal out
        q = np.clip(lum / mean, 0, 1.6)[..., None] * np.array(col, np.float32)
        out = out * (1 - k[..., None]) + q * k[..., None]
    if name == 'cloth_y0':              # a brown jacket over a dark striped shirt
        dye((.330, .215, .140), (1 - blue) * (1 - red) * (lum > .12), .30)
        dye((.36, .16, .10), red * (1 - blue), .30)
    elif name == 'cloth_y1':            # black with thin orange stripes
        dye((.42, .215, .12), red * (1 - blue), .28)
    elif name == 'cloth_y2':            # black denim
        shirt = ((b - r > .10) & (lum < .45)).astype(np.float32)
        dye((.105, .105, .118), shirt, .27)
    elif name == 'cloth_y3':
        dye((.84, .69, .55), ((lum > .55) & (y < .42) & (np.abs(r - b) < .10)).astype(np.float32), .83)
    elif name == 'cloth_y4':            # overalls of a dark blue over a cream shirt
        dye((.205, .265, .345), blue, max(float(np.median(lum[blue > .9])), .1))
        dye((.88, .79, .68), (1 - blue) * (np.abs(r - b) < .10) * (lum > .55), .90)
    else:                               # white, no print, grey jeans
        top = y < .42
        out[top] = (.90, .88, .855)
        dye((.26, .27, .29), blue * ~top, max(float(np.median(lum[(blue > .9) & ~top])), .1))
    Image.fromarray((np.clip(out, 0, 1) * 255 + .5).astype(np.uint8)).resize((res, res), Image.LANCZOS).save(os.path.join(B.CACHE, name + '_col.png'))


def bulk(p, w, how, body='m'):
    """A stockier figure: the points go away from the axes of the bones (`how` = {part: factor}), the bones stay. Under the plate carrier of
    the game a trunk grows only a little."""
    pub = B.published(body)
    H = {k: np.asarray(v, float) for k, v in pub['head'].items()}
    names = pub['joints']
    out = np.zeros_like(p)
    ends = {'upperarm': 'lowerarm', 'lowerarm': 'hand', 'thigh': 'calf', 'calf': 'foot'}
    # full below the plate carrier, nearly nothing under it: a smooth map, so that shirt and overalls keep their order
    vest = pub['mesh']('vest')['p'][:, 2]
    room = .22 + .78 * step(vest.min() + .05, vest.min() - .07, p[:, 2]) + .5 * step(vest.max() - .08, vest.max() + .02, p[:, 2])
    for k, b in enumerate(names):
        part = b.rsplit('_', 1)[0]
        torso = part in ('spine', 'clavicle') or b == 'pelvis'
        f = how.get('trunk' if torso else 'neck' if part == 'neck' else part, 1) - 1
        on = w[:, k] > 0
        if not f or not on.any():
            continue
        a = H[b]
        ax = H[ends[part] + b[-2:]] - a if part in ends else np.array([0, 0, 1.])
        if torso:
            a = H['spine_02']
        ax = ax / np.linalg.norm(ax)
        d = p[on] - a
        d = d - (d @ ax)[:, None] * ax
        out[on] += w[on, k, None] * d * (f * (room[on] if torso else np.ones(on.sum())))[:, None]
    # the belly
    trunk = sum(w[:, k] for k, b in enumerate(names) if b.startswith(('spine', 'pelvis')))
    g = np.exp(-(((p - (H['spine_01'] + (0, -.11, -.02))) / (.17, .14, .12)) ** 2).sum(1)) * trunk * room
    out[:, 1] -= how.get('belly', 0) * g
    return p + out


def own(name):
    """The clothes that have points of their own: {p, n, uv, f, w, m}."""
    if name == 'cloth_y10':
        return collar()
    m = dict(B.published()['mesh'](SUITS[name][0]))
    m['p'] = bulk(m['p'], m['w'], OWN[name])
    return m


def collar():
    """The jacket of the grandfather for a young neck: the collar is lower and its two ends stand open at the throat."""
    from scipy.sparse import coo_matrix                     # Blender reads this file too, and has no scipy
    from scipy.sparse.csgraph import connected_components
    m = dict(B.published()['mesh'](JACKET))
    p = m['p'].copy()
    # the pieces of the jacket: the collar is the one that goes highest
    _, inv = np.unique(np.round(p * 1e5).astype(int), axis=0, return_inverse=True)
    inv = inv.ravel()
    e = np.concatenate([inv[m['f'][:, [0, 1]]], inv[m['f'][:, [1, 2]]]])
    lab = connected_components(coo_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), shape=(inv.max() + 1,) * 2), False)[1][inv]
    on = lab == lab[np.argmax(p[:, 2] * (np.abs(p[:, 0]) < .105))]
    c3 = p[on]
    top, low = c3[:, 2].max(), c3[:, 2].min()
    c = np.array([0, (c3[:, 1].min() + c3[:, 1].max()) / 2])
    d = c3[:, :2] - c
    r, a = np.linalg.norm(d, axis=1), np.arctan2(d[:, 0], -d[:, 1])            # 0 = the throat
    h = np.clip((c3[:, 2] - low) / (top - low), 0, 1)
    front = step(1.9, .2, np.abs(a))
    gap = .16 + .62 * step(.15, 1, h)
    a2 = np.sign(a) * (gap + np.abs(a) * (np.pi - gap) / np.pi)
    r2 = r + .006 + .014 * front * h
    c3[:, 0], c3[:, 1] = c[0] + np.sin(a2) * r2, c[1] - np.cos(a2) * r2
    c3[:, 2] -= (c3[:, 2] - low) * (.22 + .22 * front)
    # the edge of the jacket under it goes down to a V at the throat, along its own front
    q = p[~on]
    ft = np.nonzero((q[:, 1] < -.05) & (np.abs(q[:, 0]) < .075) & (q[:, 2] > 1.38))[0]
    edge, foot, wide = q[ft][:, 2].max(), 1.40, .052
    x, z = q[ft][:, 0], q[ft][:, 2]
    goal = edge - .070 * np.clip(1 - np.abs(x - .004) / wide, 0, 1)
    z2 = np.where(z > foot, foot + (z - foot) * (goal - foot) / (edge - foot), z)
    dist = ((x[:, None] - x[None]) * 1.4) ** 2 + (z2[:, None] - z[None]) ** 2
    k = np.argsort(dist, 1)[:, :6]
    wk = 1 / (np.take_along_axis(dist, k, 1) + 1e-6)
    y2 = (q[ft][:, 1][k] * wk).sum(1) / wk.sum(1)
    q[ft, 1], q[ft, 2] = np.where(z2 < z - 1e-4, y2, q[ft][:, 1]), z2
    p[~on] = q
    drop = .040 * step(.9, .25, np.abs(a2)) * (1 - .5 * h)
    c3[:, 2] -= drop
    c3[:, 1] -= .35 * drop
    p[on] = c3
    # no cloth between the two ends
    side = np.zeros(len(p))
    side[on] = np.where(np.abs(a) < 1.2, np.sign(a), 0)
    t = side[m['f']]
    lap = np.zeros(len(p), bool)
    lap[on] = np.abs(a) < .15
    m['f'] = m['f'][~(((t > 0).any(1) & (t < 0).any(1)) | lap[m['f']].any(1))]
    m['p'], m['collar'] = p, on
    return m
