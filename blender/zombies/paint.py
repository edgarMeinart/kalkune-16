"""Paints the atlas of a zombie from the baked maps, in numpy (no Blender needed): dead skin, veins, dirt, blood, torn
cloth. Colours are sRGB 0 .. 1; the rows of all arrays start at v = 0.

  python3 blender/zombies/paint.py <look> ...     paints again without a new bake
"""
import json
import os
import struct
import sys
import zlib

import numpy as np

if __package__:
    from . import noise as N
else:
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from zombies import noise as N

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CACHE = os.path.join(ROOT, 'data', 'glb', 'zombies')
MASKS = os.path.join(ROOT, '.blender-user', 'extensions', 'user_default', 'mpfb', 'data', 'textures')
rgb = lambda *c: np.array(c, np.float32)
# the dead tones of the skin: base, second tone of the patches, where the blood sank
TONES = {
    'grey': (rgb(.64, .63, .57), rgb(.48, .51, .44), rgb(.42, .29, .33)),
    'green': (rgb(.58, .61, .50), rgb(.43, .48, .38), rgb(.36, .28, .27)),
    'pale': (rgb(.77, .76, .72), rgb(.60, .62, .60), rgb(.50, .37, .45)),
    'purple': (rgb(.61, .55, .56), rgb(.47, .43, .48), rgb(.37, .21, .28)),
    'yellow': (rgb(.66, .61, .47), rgb(.51, .50, .38), rgb(.44, .28, .26)),
    'drowned': (rgb(.62, .68, .67), rgb(.45, .53, .53), rgb(.36, .34, .42)),
}
DRY, WET, FAT = rgb(.17, .035, .025), rgb(.30, .012, .012), rgb(.62, .50, .27)
_tex = {}


def load(path):
    """An image as (h, w, 4) floats 0 .. 1."""
    if path not in _tex:
        try:
            from PIL import Image
            a = np.asarray(Image.open(path).convert('RGBA'), np.float32)[::-1] / 255
        except ImportError:
            import bpy
            img = bpy.data.images.load(path)
            img.colorspace_settings.name = 'Non-Color'
            a = np.empty(img.size[0] * img.size[1] * 4, np.float32)
            img.pixels.foreach_get(a)
            a = a.reshape(img.size[1], img.size[0], 4)
            bpy.data.images.remove(img)
        _tex[path] = a
    return _tex[path]


def sample(path, uv):
    a = load(path)
    h, w = a.shape[:2]
    x, y = (uv[:, 0] % 1) * w - .5, (uv[:, 1] % 1) * h - .5
    i, j = np.floor(x).astype(int), np.floor(y).astype(int)
    fx, fy = (x - i)[:, None].astype(np.float32), (y - j)[:, None].astype(np.float32)
    g = lambda jj, ii: a[jj % h, ii % w]
    return ((g(j, i) * (1 - fx) + g(j, i + 1) * fx) * (1 - fy) + (g(j + 1, i) * (1 - fx) + g(j + 1, i + 1) * fx) * fy)


def save_png(path, a):
    a = (np.clip(a, 0, 1)[::-1] * 255 + .5).astype(np.uint8)
    h, w, c = a.shape
    raw = np.concatenate([np.zeros((h, 1), np.uint8), a.reshape(h, -1)], 1).tobytes()
    chunk = lambda t, d: struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d))
    with open(path, 'wb') as f:
        f.write(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, {3: 2, 4: 6}[c], 0, 0, 0))
                + chunk(b'IDAT', zlib.compress(raw, 4)) + chunk(b'IEND', b''))


class Texels:
    """The texels of one part: colour, roughness, height (metres) and alpha that the painters change."""

    def __init__(self, info, maps, part):
        self.i = info['order'].index(part)
        self.on = maps['part'] == self.i
        self.p = maps['pos'][self.on].astype(np.float32)
        self.uv = maps['uv'][self.on].astype(np.float32)
        m = maps['mask'][self.on].astype(np.float32)
        self.wound, self.blood, self.alpha, self.dark = m.T
        self.ao = maps['ao'][self.on].astype(np.float32)
        n = len(self.p)
        self.c = np.full((n, 3), .5, np.float32)
        self.r = np.full(n, .7, np.float32)
        self.h = np.zeros(n, np.float32)
        self.seed = info['seed'] + 100 * self.i
        self.cfg = info['paint']
        self.info = info
        self.S = info['size']

    def mix(self, col, k):
        self.c = N.mix(self.c, col, np.clip(k, 0, 1))


def streaks(t, reach=0.5):
    """Blood that ran down from the wounds."""
    p, out = t.p, np.zeros(len(t.p), np.float32)
    lane = N.fbm(p, (55, 55, 3.0), t.seed + 60, 3)
    for c, _, r, amount in t.info['marks']:
        d = p - np.array(c, np.float32)
        side = np.hypot(d[:, 0], d[:, 1]) / (r * 1.05)
        down = -d[:, 2]
        ln = reach * amount * (r / 0.05) ** .5 * (0.55 + 0.6 * N.fbm(p, (40, 40, .5), t.seed + 61, 2))
        k = N.step(1.15, .5, side) * N.step(-.02, .02, down) * N.step(ln, ln * .35, down)
        out = np.maximum(out, k * N.step(-.02, .25, lane) * min(1, amount))
    return out


def bleed(t, soak=False):
    """Dried and wet blood by the mask, the streaks under the wounds."""
    p = t.p
    f = N.fbm(p, 26, t.seed + 50, 4)
    k = N.step(.42, .62, t.blood + .30 * f) if not soak else N.step(.28, .7, t.blood + .22 * f)
    s = streaks(t)
    if t.cfg.get('decay'):
        s *= .49 if soak else .70
    wet = N.step(.68, 1.0, t.blood + .25 * N.fbm(p, 18, t.seed + 51, 3)) * t.cfg.get('fresh', .7) * (.45 if soak else 1)
    old = N.mix(DRY, rgb(.24, .05, .03), N.step(-.3, .5, f))
    if soak:
        t.c = N.mix(t.c, t.c * rgb(.33, .13, .10) + old * .28, k * (.80 + .2 * np.clip(f, -1, 1)))
        t.c = N.mix(t.c, t.c * rgb(.38, .13, .11) + old * .25, s * .8)
    else:
        t.mix(old, k * .92)
        t.mix(DRY * 1.1, s * .85)
    t.mix(WET, wet * .8)
    t.r = N.mix(t.r, .55, np.maximum(k, s) * .7)
    t.r = N.mix(t.r, .46 if soak else .22, wet)
    t.h += .0004 * (k + s) * (f + 1)


def dirt(t, k):
    t.c = N.mix(t.c, t.c * .45 + rgb(.16, .12, .075) * .55, np.clip(k, 0, 1))
    t.r = N.mix(t.r, .93, np.clip(k, 0, 1) * .7)


def raw_flesh(t, k, fat=True):
    """Torn muscle where k = 1."""
    p = t.p
    f = N.fbm(p, (70, 70, 30), t.seed + 40, 4)
    g = N.fbm(p, 16, t.seed + 41, 3)
    col = N.mix(rgb(.20, .012, .015), rgb(.50, .06, .05), N.step(-.6, .7, f))
    col = N.mix(col, rgb(.10, .008, .012), N.step(.1, .75, g))
    col = N.mix(col, rgb(.66, .42, .34), N.step(.55, .9, N.fbm(p, (120, 40, 40), t.seed + 42, 2)) * .5)
    if fat:
        rim = k * (1 - k) * 4
        col = N.mix(col, FAT * (.8 + .25 * f)[:, None], rim * N.step(-.1, .4, g) * .8)
    if t.cfg.get('decay') and fat:
        # Bundles of muscle read across the torso. On the thinner tissue
        # of the scalp they break up and give way to the exposed bone.
        skull = N.step(t.info['head'][2], t.info['head'][2] + .043, p[:, 2])
        fibre = np.sin(p[:, 2] * 876 + p[:, 0] * 408 + f * 4) * (1 - .86 * skull)
        col *= (1 + .28 * fibre)[:, None]
        t.h += .0009 * k * fibre
        col = N.mix(col, FAT, N.step(.2, .75, f) * N.step(1, .55, k))
    t.mix(col, N.step(.15, .6, k))
    t.r = N.mix(t.r, .36 + .16 * np.clip(f, -1, 1), N.step(.2, .7, k))
    t.h += .0006 * f * k


def weathered(t):
    """Cold pooling at the extremities, bruising in hollows, worn skin over bone."""
    p = t.p
    s = t.S / 1.77
    x, y, z = ((p - np.asarray(t.info['head'], np.float32)) / s).T
    u = np.abs(x)
    f = N.fbm(p, 32, t.seed + 74, 4)
    detail = N.fbm(p, 136, t.seed + 71, 3)
    pore = N.value(p, 590, t.seed + 72)
    hollow = N.step(.98, .18, t.ao)
    hand = N.step(.397, .52, u)
    pool = np.maximum(hand, N.step(.58, .14, p[:, 2] / s))
    bruise = N.step(.12, .65, N.fbm(p, 11, t.seed + 73, 4) + .29 * f + .31 * hollow)
    t.mix(rgb(.34, .215, .265), (.34 + .36 * pool) * bruise + .27 * pool)
    t.mix(rgb(.38, .32, .195), N.step(.25, .66, f) * .54)
    t.mix(rgb(.22, .21, .235), N.step(-.28, -.75, f + .28 * detail) * .45)
    t.mix(rgb(.20, .123, .11), hollow * .38)
    t.r = .72 + .11 * f + .065 * detail
    bell = lambda a, w: np.exp(-(a / w) ** 2)
    face = N.step(-.035, -.095, y) * N.step(-.13, -.06, z)
    orbit = np.hypot((u - .032) / .028, (z - .039) / .021)
    t.mix(rgb(.195, .108, .122), face * N.step(1.48, .55, orbit + .16 * f) * .85)
    brow = bell(z - .059 - .16 * (u - .024) + .002 * detail, .004) * bell(u - .034, .023)
    t.mix(rgb(.095, .067, .055), face * brow * .92)
    cheek = bell(u - .046, .016) * bell(z + .016 - .4 * (u - .044), .025)
    t.mix(rgb(.245, .165, .16), cheek * face * .68)
    wrinkle = np.zeros(len(x), np.float32)
    for i, h in enumerate((.078, .087, .094, .106)):
        line = z - h + .006 * np.cos(46 * x + i * .42) + .0015 * detail
        wrinkle += bell(line, .00095) * bell(x + .012 * np.sin(i), .048)
    wrinkle += bell(orbit - 1.06 + .047 * detail, .068) * (z < .033)
    wrinkle += bell(u - .022 + .45 * (z + .01) + .001 * detail, .0017) * bell(z + .024, .022)
    wrinkle *= face
    t.c *= (1 - .32 * wrinkle + .11 * detail + .085 * pore)[:, None]
    t.h += .00034 * pore - .00092 * wrinkle + .00033 * detail
    grease = face * bell(x, .022) * bell(z - .026, .056)
    t.r -= .37 * grease
    beard = face * N.step(.008, -.037, z + .009 * f) * N.step(-.112, -.078, z)
    if t.cfg.get('stubble', True):
        t.mix(rgb(.12, .102, .084), beard * (.22 + .48 * N.step(.16, .7, pore)))
    # Short stubble visible in the gaps. Use the actual roots, including
    # bald patches and the hairline of the individual head.
    roots = t.info['notes'].get('locks', {}).get('roots')
    if roots:
        scalp = (z > -.084) & (u < .16)
        pts = p[scalp]
        nearest = np.full(len(pts), .1, np.float32)
        for root in np.asarray(roots, np.float32):
            d = pts - root
            np.minimum(nearest, np.einsum('ij,ij->i', d, d), out=nearest)
        cover = np.zeros(len(p), np.float32)
        cover[scalp] = N.step(.029, .009, np.sqrt(nearest) / s + .004 * detail[scalp])
        tint = rgb(*t.cfg['hair']['colour'])
        t.mix(tint * (1.04 + .36 * pore)[:, None], cover * (.86 + .10 * f))
    lips = sample(os.path.join(MASKS, 'mpfb_lips.jpg'), t.uv)[:, 0]
    t.mix(rgb(.265, .13, .14), lips * .82)
    t.r = N.mix(t.r, .88, lips)
    t.mix(rgb(.10, .061, .031), hand * N.step(.37, .88, .63 * hollow + .48 * f + .39 * detail))


def canvas(t):
    p, uv = t.p, t.uv
    x, y, z = (p / (t.S / 1.77)).T
    f = N.fbm(p, 39, t.seed + 22, 4)
    lint = N.fbm(p, 240, t.seed + 23, 2)
    knee = np.exp(-((z - .518 + .038 * x) / .098) ** 2) * N.step(-.014, -.096, y)
    seat = np.exp(-((z - .869) / .108) ** 2) * N.step(.055, .155, y)
    edge = N.step(.98, .6, t.alpha)
    cuff = N.step(.207, .31, abs(x)) * N.step(1.46, 1.27, z)
    scuff = np.maximum.reduce((knee, seat * .78, cuff * .65, edge, N.step(.31, .13, z + .041 * f)))
    worn = N.step(.80, .99, t.ao) * (.12 + scuff * .56) * N.step(-.32, .62, f + .28 * lint)
    t.c = N.mix(t.c, t.c * .68 + rgb(.32, .30, .27), worn)
    grime = N.step(.88, .37, t.ao) * (.42 + .18 * f)
    dirt(t, grime + scuff * (.37 + .15 * f))
    t.c *= (1 + .064 * lint - .19 * grime)[:, None]
    mud = scuff * N.step(-.45, .40, f + .36 * lint)
    t.mix(rgb(.165, .109, .058), mud * .88)
    t.r -= .26 * np.clip(mud * N.step(-.1, .6, f), 0, 1)
    weave = np.sin(uv[:, 0] * 2280) * np.sin(uv[:, 1] * 2150)
    t.h += .00035 * weave + .00043 * lint
    t.h += .0028 * N.step(.68, .93, t.alpha) * N.step(1, .94, t.alpha)
    t.alpha += (.51 * lint + .29 * np.sin(uv[:, 0] * 1710)) * N.step(.49, .14, np.abs(t.alpha - .5))


def runoff(t, soak):
    p = t.p
    speck = N.fbm(p, 190, t.seed + 87, 2)
    flow = np.zeros(len(p), np.float32)
    pool = flow.copy()
    for i, (c, normal, r, amount) in enumerate(t.info['marks']):
        x, y, down = (p - np.array(c, np.float32)).T
        down = -down
        dist = np.hypot(x, y)
        close = N.step(r * 1.85, .55 * r, dist + .12 * r * speck)
        pool = np.maximum(pool, close * N.step(1.72 * r, .57 * r, abs(down) + .21 * r * speck))
        for j in range(5):
            lane = x + r * ((-.73, -.39, -.13, .06, .52)[j] + .067 * np.sin(45 * down + j * 7 + i)) + .0026 * speck
            length = min(.39, r * (2.65 + 1.83 * np.cos(j * 13.7 + i))) * amount
            width = (.0011 + .022 * r) * (1.8 if soak else 1) * (1 + .38 * np.sin(j * 8 + i))
            drip = N.step(width * 1.55, width * .38, abs(lane)) * N.step(length, length - .013, down)
            flow = np.maximum(flow, drip * N.step(.0, .018, down) * N.step(r + .062, r * .8, abs(y)))
    f = N.fbm(p, 35, t.seed + 91, 4)
    rim = N.step(.22, .78, pool + .33 * f + .17 * speck) * N.step(.04, .35, pool)
    t.mix(rgb(.29, .065, .038), rim * .77)
    t.mix(rgb(.138, .023, .017), np.maximum(flow * N.step(-.64, .1, f + .6 * speck), rim * N.step(-.32, .37, f)) * .9)
    t.r = N.mix(t.r, .57 if soak else .37, np.maximum(flow, rim))
    t.h += .0007 * flow + .00042 * rim * speck


def skin(t):
    p, cfg = t.p, t.cfg
    src = sample(t.info['files']['body'][0], t.uv)[:, :3]
    a, b, sunk = TONES[cfg.get('tone', 'grey')]
    lum = src @ rgb(.3, .59, .11)
    lum = lum / np.median(lum)
    big = N.fbm(p, 5.0, t.seed, 4)
    mid = N.fbm(p, 21, t.seed + 1, 4)
    base = N.mix(a, b, N.step(-.35, .5, big + .35 * mid))
    t.c = base * (np.clip(lum, .25, 1.35) ** 1.1)[:, None]
    chroma = src / np.maximum(src.mean(1, keepdims=True), .05)
    t.c = t.c * N.mix(rgb(1, 1, 1), chroma, .16)
    t.h += .0011 * np.clip(lum - 1, -.5, .5)           # the wrinkles of the photo
    # the blood sank into the parts that hang
    z = p[:, 2] / t.S
    low = N.step(.34, .02, z) + cfg.get('sink', .5) * N.step(.35, .9, N.fbm(p, 3.1, t.seed + 2, 3))
    t.mix(sunk * (.9 + .25 * mid)[:, None], low * (.55 + .4 * N.step(-.2, .5, mid)) * .8)
    # veins under the skin
    w = p + .012 * np.stack([N.value(p, 30, t.seed + s) for s in (3, 4, 5)], 1)
    v = N.ridge(w, 9, t.seed + 6, 2) ** 2 * N.step(-.25, .35, N.fbm(p, 4, t.seed + 7, 2))
    fine = N.ridge(w, 27, t.seed + 8, 2) ** 2 * N.step(0, .5, N.fbm(p, 6, t.seed + 9, 2))
    vk = cfg.get('veins', .5)
    t.mix(rgb(.19, .20, .25), v * vk * .75)
    t.mix(rgb(.30, .15, .20), fine * vk * .55)
    t.h += .0009 * v * vk
    # marbling, sores, places where the skin came off
    d1, _, rnd = N.cells(p + .012 * np.stack([mid, N.fbm(p, 30, t.seed + 19, 3), -mid], 1), 30, t.seed + 10)
    face = N.step(t.info['head'][2] + .02, t.info['head'][2] + .06, p[:, 2])
    sore = N.step(.18 + .22 * rnd, .05 + .12 * rnd, d1) * (1 - .55 * face) * (rnd > 1 - .45 * cfg.get('sores', .5)) * N.step(-.1, .3, N.fbm(p, 5, t.seed + 11, 2))
    t.mix(rgb(.36, .10, .09), N.step(.0, .5, sore) * .75)
    t.mix(rgb(.12, .03, .03), N.step(.55, 1, sore) * .9)
    t.h += .0012 * (N.step(.1, .4, sore) - 1.6 * N.step(.5, .9, sore))
    peel = N.step(.50, .56, N.fbm(p, 9, t.seed + 12, 5) - (1 - cfg.get('peel', .4)) * .28)
    edge = peel * (1 - peel) * 4
    t.mix(rgb(.33, .10, .09) * (.8 + .5 * N.step(-.5, .5, mid))[:, None], peel * .85)
    t.mix(rgb(.66, .62, .5), edge * .4)
    t.r = N.mix(.62 + .1 * mid, .38, peel)
    t.h -= .0011 * peel
    # the eyes, the mouth, the nails
    for e in t.info.get('eyes') or ():
        d = np.linalg.norm((p - np.array(e, np.float32)) * rgb(.8, .6, 1.0), axis=1)
        t.mix(rgb(.15, .08, .09), N.step(.036, .012, d + .005 * mid) * cfg.get('sockets', .85))
    uvm = lambda f: sample(os.path.join(MASKS, f), t.uv)[:, 0]
    lips = uvm('mpfb_lips.jpg')
    t.mix(rgb(.23, .11, .12), lips * .85)
    t.h += .0012 * lips * N.fbm(p, (260, 260, 60), t.seed + 13, 2)
    inner = uvm('mpfb_inside-mouth.jpg')
    t.mix(rgb(.10, .015, .018), inner * .95)
    t.r = N.mix(t.r, .5, inner)
    nails = np.maximum(uvm('mpfb_fingernails.jpg'), uvm('mpfb_toenails.jpg'))
    t.mix(rgb(.17, .13, .09), nails * .9)
    # dirt: feet, knees, hands
    hand = N.step(.32, .43, np.abs(p[:, 0]) / t.S)
    ground = N.step(.12, .0, z) + .5 * hand + .35 * N.step(.35, .24, np.abs(z - .27) * 4)
    dirt(t, (ground * cfg.get('dirt', .7) + .30) * N.step(-.1, .75, N.fbm(p, 13, t.seed + 14, 5) + .35 * ground))
    t.h += .00022 * N.fbm(p, 420, t.seed + 15, 2) + .0005 * N.fbm(p, 95, t.seed + 16, 2)
    t.mix(rgb(.055, .03, .03), N.step(0, .8, t.dark + .35 * mid * (t.dark > .02)) * .9)
    if cfg.get('decay'):
        weathered(t)
        t.mix(rgb(.14, .085, .047), nails * .85)
        t.h += .0009 * nails
        t.r = N.mix(t.r, .49, nails)
        runoff(t, False)
    bleed(t)
    raw_flesh(t, t.wound)
    hole = N.step(.05, .5, t.dark)       # empty sockets, the scalp
    t.mix(rgb(.045, .02, .02), hole * .9)
    t.r = N.mix(t.r, .85, hole)
    bare = N.step(.25, .6, -t.dark + .18 * mid)
    t.mix(N.mix(rgb(.74, .66, .49), rgb(.42, .24, .14), N.step(-.2, .7, N.fbm(p, 45, t.seed + 17, 4))), bare)
    t.mix(rgb(.25, .03, .02), bare * N.step(.1, .6, N.fbm(p, 24, t.seed + 18, 4)) * .8)
    t.r = N.mix(t.r, .67, bare)
    t.h *= 1 - .78 * bare
    t.alpha[:] = 1


def cloth(t, name):
    p, cfg = t.p, dict(t.cfg.get('cloth', {}), **t.cfg.get(name, {}))
    f = t.info['files'].get(name)
    if f and f[0]:
        s = sample(f[0], t.uv)
        col = s[:, :3]
        t.alpha = t.alpha * 1.0
    else:
        col = np.ones((len(p), 3), np.float32) * rgb(*cfg.get('colour', (.4, .4, .4)))
    if cfg.get('logo'):         # the print of the source: saturated pixels take the common colour of the cloth
        base = np.median(col, 0)
        sat = col.max(1) - col.min(1)
        if cfg['logo'] == 'tint':       # the whole upper garment gets one colour, its folds stay
            up = p[:, 2] > cfg.get('logo_z', .54) * t.S
            blue = (col[:, 2] - col[:, 0] > .12) | (sat > .35) | (col.min(1) > .6)
            col = np.where((up & blue)[:, None], .55 + .10 * N.fbm(p, 9, t.seed + 8, 3)[:, None], col)
        elif cfg['logo'] == 'white':
            lit = np.clip(col.mean(1), .45, 1)
            out = N.step(.05, .12, sat)
            col = N.mix(np.repeat(lit[:, None], 3, 1), np.full_like(col, .8), out)
        else:
            up = p[:, 2] > cfg.get('logo_z', .56) * t.S
            col = np.where((up & ((col[:, 0] > col[:, 2] * .9) | (sat < .22)))[:, None], base, col)
    grey = col.mean(1, keepdims=True)
    col = N.mix(col, grey * rgb(*cfg.get('tint', (1, .97, .88))), cfg.get('fade', .45)) * cfg.get('light', 1.0)
    upper = t.dark > .5
    for key, on in (('top', upper), ('legs', ~upper)):     # the garment in one new colour, its folds and prints stay
        if key in cfg and on.any():
            lum = grey[on] / max(float(np.median(grey[on])), .03)
            col[on] = rgb(*cfg[key]) * 1.12 * np.clip(lum, .25, 2.6) ** cfg.get('contrast', .55)
    if cfg.get('safety'):
        # The bands follow the folds all the way round the shirt, including
        # the two short sleeves. Scuff the exposed glass beads first.
        x, y, z = (p * (1.77 / t.S)).T
        height = z - .32 * x*x + .094 * y + .009 * N.fbm(p, 14, t.seed, 3)
        strap = np.abs(np.abs(x) - (.094 + .087 * (z - 1.17) + .13 * y))
        width = np.minimum(np.abs(height - 1.136), np.abs(height - 1.226))
        distance = np.minimum(width, strap + .08 * N.step(1.23, 1.17, height))
        ink = N.step(.031, .025, distance) * upper
        tape = N.step(.019, .015, distance) * upper
        wear = N.step(-.82, -.22, N.fbm(p, 84, t.seed + 8, 3))
        col = N.mix(col, rgb(.96, .72, .12), ink * wear)
        col = N.mix(col, rgb(.79, .84, .795), tape * wear * .89)
    if 'bands' in cfg:
        # The dye follows the sag of a wide jersey. The thin line wears away first.
        x, y, z = p.T
        phase = (z + .076 * y - .38 * x*x + .009 * N.fbm(p, 8, t.seed, 3)) / .102
        stripe = np.abs((phase + .5) % 1 - .5)
        dye = N.step(.125, .088, stripe) + .57 * N.step(.044, .014, np.abs(stripe - .22))
        col = N.mix(col, rgb(*cfg['bands']), dye * upper * .79)
    big, mid = N.fbm(p, 4.2, t.seed, 4), N.fbm(p, 24, t.seed + 1, 4)
    col = col * (1 + .13 * mid)[:, None]
    t.c = np.clip(col, 0, 1)
    t.r = .86 + .06 * mid
    grime = cfg.get('grime', .7)
    if t.cfg.get('decay'):
        grime *= .21
    dirt(t, grime * N.step(-.35, .8, big + .4 * mid))
    dust = N.fbm(p, 8.5, t.seed + 9, 5)
    t.c = N.mix(t.c, t.c * .62 + rgb(.30, .265, .20) * .38, np.clip(grime * N.step(-.15, .55, dust), 0, 1))
    t.c = t.c * (1 - .24 * N.step(.1, .6, N.fbm(p, 31, t.seed + 10, 4)) * grime)[:, None]
    z = p[:, 2] / t.S
    mud = N.step(cfg.get('mud', .22), .0, z + .05 * big) + .6 * N.step(.05, .0, np.abs(z - .29) - .02 * big) * N.step(0, .4, big)
    dirt(t, mud * N.step(-.45, .3, mid + big * .4) * 1.0)
    damp = N.step(.15, .8, N.fbm(p, 3.0, t.seed + 3, 4)) * cfg.get('damp', .5)
    t.c = t.c * (1 - .38 * damp)[:, None]
    t.r = N.mix(t.r, .5, damp * .7)
    if t.cfg.get('decay'):
        canvas(t)
        runoff(t, True)
    bleed(t, soak=True)
    if cfg.get('acid'):
        # Dried bile around the collar. Fresh rivulets cut a glossier
        # path down the front, tapering into a few thin drops on the belly.
        x, y, z = (p * (1.77 / t.S)).T
        warp = N.fbm(p, (46, 22, 8), t.seed + 11, 3)
        trail = N.fbm(p, (229, 24, 9), t.seed + 13, 3)
        edge = np.abs(x - .026 + .04 * warp) + .38 * (1.51 - z) - .06 * mid
        bib = N.step(.246, .094, edge) * N.step(-.076, -.182, y) * upper
        wet = N.step(-.21, .22, trail + .45 * warp) * bib
        t.mix(rgb(.302, .196, .05), .75 * bib)
        t.mix(rgb(.374, .373, .115), .87 * wet)
        t.h += .0009 * wet
        t.r = N.mix(t.r, .27, wet)
    # the torn edge: threads
    a = t.alpha + .34 * N.fbm(p, (140, 140, 300), t.seed + 5, 3) * (1 - np.abs(t.alpha - .5) * 2)
    fray = N.step(.95, .6, a) * (t.alpha < .999)
    t.mix(t.c * .55 + rgb(.12, .10, .08) * .3, fray)
    t.alpha = N.step(.42, .58, a)
    t.h += .0002 * N.fbm(p, 330, t.seed + 6, 2) + .0012 * N.fbm(p, 17, t.seed + 7, 3)


def shoes(t, name):
    s = sample(t.info['files'][name][0], t.uv)
    col = s[:, :3]
    t.c = N.mix(col, col.mean(1, keepdims=True) * rgb(1, .93, .82), .5) * .62
    t.r[:] = .7
    n = N.fbm(t.p, 19, t.seed, 5)
    dirt(t, N.step(.12, .0, t.p[:, 2] - .03 * n) * .9 + .35 * N.step(-.2, .6, n))
    bleed(t, True)
    t.alpha[:] = 1
    t.h += .0004 * n
    if t.cfg.get('decay'):
        z = t.p[:, 2]
        grit = N.fbm(t.p, 134, t.seed + 7, 3)
        mud = N.step(.17, .03, z + .037 * n) * N.step(-.29, .45, .68 * n + grit)
        t.mix(rgb(.34, .24, .136), mud * .93)
        t.r = N.mix(.49 + .19 * n, .82, mud)
        t.h += .0016 * mud + .0005 * grit


def locks(t, name):
    """Fibres follow v from root (1) to matted, split tip (0)."""
    cfg = t.cfg.get('hair', {})
    u, v = t.uv[:, 0], t.uv[:, 1]
    no = np.floor(u / 1.5 + .01)
    w = u - no * 1.5
    w = w / max(float(w.max()), 1e-4)       # 0 .. 1 over the strand
    q = np.stack([w * 13 + no * 13.7 + .8 * np.sin(v * 5 + no), v * 1.6 + no * 3.1, no], 1)
    fine, thick = N.value(q, 1, t.seed), N.value(q * rgb(.38, .8, 1), 1, t.seed + 1)
    t.c = rgb(*cfg.get('colour', (.05, .045, .04))) * (1 + .55 * fine + .3 * thick)[:, None]
    dirt(t, .3 * N.step(0, .7, N.fbm(t.p, 14, t.seed + 2, 3)))
    t.r = np.full(len(u), cfg.get('rough', .38), np.float32) + .1 * fine
    end = N.step(.45, .0, v)
    t.alpha = N.step(.05, .35, .52 + .75 * fine + .5 * thick - 1.25 * end - 1.1 * np.abs(w * 2 - 1) ** 3 - .1 - .5 * cfg.get('thin', 0))
    if t.cfg.get('decay'):
        t.r = cfg.get('rough', .74) + .07 * fine
        edge = np.abs(2 * w - 1 + .095 * np.sin(5 * v + no))
        fibre = np.sin(62 * w + no * 3.2 + 1.8 * np.sin(4 * v + no))
        t.ridge = (w - .5) * 1.48 + .21 * fine + .13 * fibre
        length = .12 + .14 * edge + .10 * thick + .075 * fine + .04 * fibre
        density = .78 - edge ** 2 + .34 * fine + .11 * thick + .26 * fibre
        t.alpha = N.step(.08, .31, density) * N.step(length - .08, length + .07, v)
        t.alpha *= N.step(1, .75, edge) * N.step(1, .82, v)
        t.alpha *= N.step(-.96, -.31, .76 * fibre + .34 * fine)
        t.c *= (.57 + .39 * (1 - v) + .12 * (no % 3) + .25 * fibre)[:, None]
        if t.info['notes'].get(name, {}).get('solid'):
            # Break up the tip and split each matted bundle into fine
            # trailing hairs without perforating the root.
            t.alpha = N.step(-.04, .065, v - .11 + .16 * fibre + .19 * fine - .11 * edge)
            t.ridge = .26 * fibre + .23 * fine
            t.r = .83 + .06 * fine
            t.c *= (.85 + .25 * fine + .24 * fibre)[:, None]
    t.h += .0005 * fine
    bleed(t, True)


def eyes(t, name):
    s = sample(t.info['files'][name][0], t.uv)[:, :3]
    cfg = t.cfg.get('eyes', {})
    d = np.linalg.norm(t.uv % 1 - .5, axis=1)
    if cfg.get('black'):
        t.c = s * .05 + rgb(.012, .01, .012)
        t.mix(rgb(.25, .03, .03), N.step(.2, .42, d) * .6)
        t.r[:] = .12
    else:
        fog = cfg.get('fog', .72)
        t.c = N.mix(s, rgb(*cfg.get('colour', (.70, .71, .62))), fog)
        red = N.ridge(np.c_[t.uv, t.uv[:, :1] * 0], 16, t.seed, 2) * N.step(.15, .34, d)
        t.mix(rgb(.45, .08, .06), red * .7)
        t.mix(rgb(.38, .22, .12), N.step(.25, .48, d) * .6)
        t.r[:] = .2
    t.alpha[:] = 1


def teeth(t, name):
    s = sample(t.info['files'][name][0], t.uv)[:, :3]
    n = N.fbm(t.p, 90, t.seed, 4)
    if name == 'tongue':
        t.c = s.mean(1, keepdims=True) * rgb(.55, .22, .24) + .04 * n[:, None]
        if t.cfg.get('decay'):
            t.c *= rgb(.57, .70, .83)
            t.h += .0011 * n
    else:
        gum = N.step(.10, .25, s[:, 0] - s[:, 1])
        t.c = N.mix(s * rgb(.72, .60, .38), rgb(.27, .07, .07), gum)
        t.mix(rgb(.15, .09, .04), N.step(-.1, .6, n) * .75)
    t.mix(WET, N.step(.1, .6, N.fbm(t.p, 45, t.seed + 2, 3)) * .65)
    t.r[:] = .48
    t.alpha[:] = 1


def flesh(t, name):
    t.wound[:] = 1
    raw_flesh(t, np.ones(len(t.p), np.float32), False)
    if name != 'guts':
        t.c = t.c * rgb(.80, .85, .85)
    if name == 'guts':
        n = N.fbm(t.p, 40, t.seed, 3)
        t.c = N.mix(rgb(.50, .27, .24), rgb(.33, .10, .12), N.step(-.5, .5, n)) * (.9 + .2 * n)[:, None]
        t.mix(rgb(.30, .08, .12), N.ridge(t.p, 45, t.seed + 1, 2) ** 2 * .7)
        t.mix(FAT, N.step(.35, .7, N.fbm(t.p, 22, t.seed + 2, 3)) * .6)
        t.mix(WET, N.step(.25, .7, N.fbm(t.p, 14, t.seed + 3, 3)) * .6)
        t.r[:] = .2
    t.mix(rgb(.035, .012, .012), N.step(0, .8, t.dark))
    t.r = N.mix(t.r, .8, N.step(0, .8, t.dark))
    t.alpha[:] = 1


def bone(t, name):
    p = t.p
    n = N.fbm(p, 60, t.seed, 4)
    t.c = N.mix(rgb(.72, .64, .47), rgb(.52, .40, .24), N.step(-.4, .6, n))
    t.mix(rgb(.30, .05, .035), N.step(-.15, .5, N.fbm(p, 30, t.seed + 1, 4) + t.cfg.get('bone_blood', .15)) * .85)
    t.r = .5 + .12 * n
    t.h += .0007 * n
    t.alpha[:] = 1


PAINT = dict(skin=lambda t, n: skin(t), cloth=cloth, gown=cloth, shoes=shoes, locks=locks, eyes=eyes, teeth=teeth, tongue=teeth,
             flesh=flesh, bone=bone)


def spread(img, on, steps):
    """Fills the texels outside the islands from their neighbours."""
    img, on = img.copy(), on.copy()
    for _ in range(steps):
        acc, cnt = np.zeros_like(img), np.zeros(on.shape, np.float32)
        for ax, s in ((0, 1), (0, -1), (1, 1), (1, -1)):
            o = np.roll(on, s, ax)
            acc += np.roll(img, s, ax) * o[..., None]
            cnt += o
        new = ~on & (cnt > 0)
        img[new] = acc[new] / cnt[new][:, None]
        on |= new
    img[~on] = img[on].mean(0)
    return img


def paint(look):
    with open(os.path.join(CACHE, f'{look}.json')) as f:
        info = json.load(f)
    maps = dict(np.load(os.path.join(CACHE, f'{look}.npz')))
    res = maps['part'].shape[0]
    col, orm = np.zeros((res, res, 4), np.float32), np.zeros((res, res, 3), np.float32)
    hgt = np.zeros((res, res), np.float32)
    nrm = maps['nrm'].astype(np.float32) * 2 - 1
    pos = maps['pos'].astype(np.float32)
    e = pos[maps['part'] == info['order'].index('eyes')] if 'eyes' in info['order'] else np.zeros((0, 3))
    info['eyes'] = [e[e[:, 0] * s > 0].mean(0).tolist() for s in (1, -1) if (e[:, 0] * s > 0).any()]
    for name in info['order']:
        kd = info['kind'][name]
        t = Texels(info, maps, name)
        if not len(t.p):
            continue
        PAINT[kd](t, name)
        on = t.on
        if kd == 'locks':
            t.ao[:], nrm[on] = .85, (0, 0, 1)
            if t.cfg.get('decay'):
                nrm[on, 0] = t.ridge
        ao = np.clip(t.ao, 0, 1) ** t.cfg.get('ao', 1.0)
        if t.cfg.get('decay') and kd in ('teeth', 'eyes'):
            ao = .67 + .33 * ao
            if kd == 'teeth':
                t.c = np.clip(t.c * 1.31 + .04, 0, 1)
        # a part of the occlusion goes into the colour: the game has no light that shows it at night
        t.c = t.c * (.55 + .45 * ao)[:, None]
        col[on] = np.c_[np.clip(t.c, 0, 1), np.clip(t.alpha, 0, 1)]
        if kd == 'skin':
            k = N.step(.1, .5, t.dark)[:, None]
            nrm[on] = nrm[on] * (1 - k) + k * rgb(0, 0, 1)
        orm[on] = np.c_[ao, np.clip(t.r, .05, 1), np.zeros(len(ao))]
        hgt[on] = t.h
        f = info['files'].get(name)
        if f and f[1] and kd == 'cloth':
            s = sample(f[1], t.uv)[:, :3] * 2 - 1
            nrm[on, :2] += s[:, :2] * .9
    # steep walls of the wounds: the rays of the bake miss there, their normals are noise
    k = N.step(.6, .2, nrm[..., 2])[..., None]
    nrm = nrm * (1 - k) + k * rgb(0, 0, 1)
    # the fine relief: slope of the height over the size of a texel
    part = maps['part']
    for ax, comp in ((1, 0), (0, 1)):
        same = (part == np.roll(part, -1, ax)) & (part == np.roll(part, 1, ax)) & (part >= 0)
        dp = np.linalg.norm(np.roll(pos, -1, ax) - np.roll(pos, 1, ax), axis=-1)
        slope = np.where(same & (dp < .05) & (dp > 1e-5), (np.roll(hgt, -1, ax) - np.roll(hgt, 1, ax)) / np.maximum(dp, 1e-4), 0)
        nrm[..., comp] -= np.clip(slope, -.7, .7)
    nrm[..., 2] = np.maximum(nrm[..., 2], .15)
    nrm /= np.maximum(np.linalg.norm(nrm, axis=-1, keepdims=True), 1e-6)
    on = part >= 0
    save_png(os.path.join(CACHE, f'{look}_col.png'), spread(col, on, 10))
    save_png(os.path.join(CACHE, f'{look}_nrm.png'), spread(nrm * .5 + .5, on, 10))
    save_png(os.path.join(CACHE, f'{look}_orm.png'), spread(orm, on, 10))
    glow = np.zeros((res, res, 3), np.float32)
    lights = info['paint'].get('luminous', ['eyes'])
    indices = [info['order'].index(k) for k in lights if k in info['order']]
    if indices:
        e = np.isin(part, indices)
        glow[e] = col[e][:, :3]
        glow = spread(glow, e, 3) * spread(e[..., None].astype(np.float32), e, 3)
        glow[~e & (np.abs(glow - glow[0, 0]).sum(-1) < 1e-6)] = 0
    save_png(os.path.join(CACHE, f'{look}_emi.png'), glow)
    _tex.clear()        # up to 270 MB for each source texture


if __name__ == '__main__':
    for a in sys.argv[1:]:
        paint(a)
        print('painted', a)
