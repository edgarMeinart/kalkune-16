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
    for c, n, r, amount in t.info['marks']:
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
    t.mix(col, N.step(.15, .6, k))
    t.r = N.mix(t.r, .36 + .16 * np.clip(f, -1, 1), N.step(.2, .7, k))
    t.h += .0006 * f * k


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
    d1, d2, rnd = N.cells(p + .012 * np.stack([mid, N.fbm(p, 30, t.seed + 19, 3), -mid], 1), 30, t.seed + 10)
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
    bleed(t)
    raw_flesh(t, t.wound)
    hole = N.step(.3, .9, t.dark)       # empty sockets, the scalp
    t.mix(rgb(.045, .02, .02), hole * .9)
    t.r = N.mix(t.r, .85, hole)
    bare = N.step(.25, .6, -t.dark + .18 * mid)
    t.mix(N.mix(rgb(.74, .66, .49), rgb(.42, .24, .14), N.step(-.2, .7, N.fbm(p, 45, t.seed + 17, 4))), bare)
    t.mix(rgb(.25, .03, .02), bare * N.step(.1, .6, N.fbm(p, 24, t.seed + 18, 4)) * .8)
    t.r = N.mix(t.r, .45, bare)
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
        far = np.abs(col - base).sum(1)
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
    big, mid = N.fbm(p, 4.2, t.seed, 4), N.fbm(p, 24, t.seed + 1, 4)
    col = col * (1 + .13 * mid)[:, None]
    t.c = np.clip(col, 0, 1)
    t.r = .86 + .06 * mid
    grime = cfg.get('grime', .7)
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
    bleed(t, soak=True)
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


def hair(t, name):
    s = sample(t.info['files'][name][0], t.uv)
    cfg = t.cfg.get('hair', {})
    lum = s[:, :3].mean(1)
    lum = lum / max(np.median(lum[s[:, 3] > .5]) if (s[:, 3] > .5).any() else .3, .05)
    t.c = rgb(*cfg.get('colour', (.17, .14, .11))) * (.45 + .6 * np.clip(lum, 0, 2.2))[:, None]
    clump = N.fbm(t.p, (70, 70, 8), t.seed, 3)
    dirt(t, .4 * N.step(0, .7, N.fbm(t.p, 14, t.seed + 1, 3)))
    t.r = np.full(len(t.p), cfg.get('rough', .6), np.float32) + .08 * clump
    bleed(t, True)
    keep = cfg.get('thin', .25)
    t.alpha = s[:, 3] * N.step(-1.0 + keep, -.7 + keep * 1.2, N.fbm(t.p, (85, 85, 12), t.seed + 2, 3)) * N.step(.2, .5, t.alpha)
    t.h += .0004 * clump


def locks(t, name):
    """The ribbons of long hair: strands along v, the ends are thin."""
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
    else:
        gum = N.step(.10, .25, s[:, 0] - s[:, 1])
        t.c = N.mix(s * rgb(.72, .60, .38), rgb(.27, .07, .07), gum)
        t.mix(rgb(.15, .09, .04), N.step(-.1, .6, n) * .75)
    t.mix(WET, N.step(.1, .6, N.fbm(t.p, 45, t.seed + 2, 3)) * .65)
    t.r[:] = .3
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
    t.alpha[:] = 1


def bone(t, name):
    p = t.p
    n = N.fbm(p, 60, t.seed, 4)
    t.c = N.mix(rgb(.72, .64, .47), rgb(.52, .40, .24), N.step(-.4, .6, n))
    t.mix(rgb(.30, .05, .035), N.step(-.15, .5, N.fbm(p, 30, t.seed + 1, 4) + t.cfg.get('bone_blood', .15)) * .85)
    t.r = .5 + .12 * n
    t.h += .0007 * n
    t.alpha[:] = 1


PAINT = dict(skin=lambda t, n: skin(t), cloth=cloth, gown=cloth, shoes=shoes, hair=hair, locks=locks, eyes=eyes, teeth=teeth, tongue=teeth,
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
        ao = np.clip(t.ao, 0, 1) ** t.cfg.get('ao', 1.0)
        # a part of the occlusion goes into the colour: the game has no light that shows it at night
        t.c = t.c * (.55 + .45 * ao)[:, None]
        col[on] = np.c_[np.clip(t.c, 0, 1), np.clip(t.alpha, 0, 1)]
        orm[on] = np.c_[ao, np.clip(t.r, .05, 1), np.zeros(len(ao))]
        hgt[on] = t.h
        f = info['files'].get(name)
        if f and f[1] and kd == 'cloth':
            s = sample(f[1], t.uv)[:, :3] * 2 - 1
            nrm[on, :2] += s[:, :2] * .9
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
    k = max(res // 256, 1)
    glow = np.zeros((res, res, 3), np.float32)
    if 'eyes' in info['order']:
        e = part == info['order'].index('eyes')
        glow[e] = col[e][:, :3]
        glow = spread(glow, e, 3) * spread(e[..., None].astype(np.float32), e, 3)
        glow[~e & (np.abs(glow - glow[0, 0]).sum(-1) < 1e-6)] = 0
    save_png(os.path.join(CACHE, f'{look}_emi.png'), glow.reshape(res // k, k, res // k, k, 3).max((1, 3)))
    _tex.clear()        # up to 270 MB for each source texture


if __name__ == '__main__':
    for a in sys.argv[1:]:
        paint(a)
        print('painted', a)
