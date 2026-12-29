"""The clothes of the portraits: the suits of the body file with other colours (the same points, a texture more), and the quilted
jacket of the grandfather with an open collar."""
import os

import numpy as np

from . import base as B

# name -> (mesh of the body file, that is also the name of its picture in MakeHuman,)
SUITS = {'cloth_y0': ('male_casualsuit05',), 'cloth_y1': ('male_casualsuit03',), 'cloth_y2': ('male_casualsuit01',), 'cloth_y3': ('male_casualsuit06',), 'cloth_y4': ('male_worksuit01',),
         'cloth_y12': ('male_casualsuit06',)}
JACKET = 'cloth_e10'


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


def collar():
    """The jacket of the grandfather for a young neck: the collar is lower and stands open."""
    m = dict(B.published()['mesh'](JACKET))
    p, n = m['p'].copy(), m['n']
    near = (np.abs(p[:, 0]) < .105) & (p[:, 2] > 1.40)
    top = p[near][:, 2].max()
    # the ring of the collar: its middle and its lower edge, that lies higher at the back
    c = np.array([0, (p[near & (p[:, 2] > top - .03)][:, 1].min() + p[near & (p[:, 2] > top - .03)][:, 1].max()) / 2])
    d = p[:, :2] - c
    r = np.linalg.norm(d, axis=1)
    front = step(-.03, .06, -d[:, 1])
    low = top - .050 - .018 * front
    up = np.clip(p[:, 2] - low, 0, None) * (r < .115)
    k = step(0, .030, up)
    p[:, 2] -= up * (.30 + .28 * front)
    p[:, :2] += d / np.maximum(r, 1e-4)[:, None] * (k * (.004 + .010 * front))[:, None]
    m.update(p=p, n=n)
    return m
