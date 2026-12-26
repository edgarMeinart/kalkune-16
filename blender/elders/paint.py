"""Paints the atlas of an old person from the baked maps, in numpy (no Blender needed). Colours are sRGB 0 .. 1.

  python3 blender/elders/paint.py <look> ...      paints again without a new bake
"""
import json
import os
import sys

import numpy as np

if not __package__:
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from elders import face                                        # noqa: E402
from zombies import noise as N                                 # noqa: E402
from zombies.paint import MASKS, _tex, sample, save_png, spread    # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CACHE = os.path.join(ROOT, 'data', 'glb', 'elders')
rgb = lambda *c: np.array(c, np.float32)
hx = lambda s: rgb(*(int(s[i:i + 2], 16) / 255 for i in (0, 2, 4)))
unit = lambda v: v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-9)


class Texels:
    def __init__(self, info, maps, part):
        self.i = info['order'].index(part)
        self.on = maps['part'] == self.i
        self.p = maps['pos'][self.on].astype(np.float32)
        self.uv = maps['uv'][self.on].astype(np.float32)
        self.ao = maps['ao'][self.on].astype(np.float32)
        n = len(self.p)
        self.c, self.r, self.h = np.full((n, 3), .5, np.float32), np.full(n, .85, np.float32), np.zeros(n, np.float32)
        self.info, self.S, self.seed = info, info['S'], info['seed'] * 13 + self.i * 7
        self.H = {k: np.array(v, np.float32) for k, v in info['H'].items()}

    def mix(self, col, k):
        self.c = N.mix(self.c, col, np.clip(k, 0, 1))

    def dark(self, k):
        self.c = self.c * (1 - np.clip(k, 0, 1))[:, None]

    def cloth(self):
        """(along, round, arm): metres along a sleeve or up the trunk, metres round it, True on a sleeve."""
        p, H = self.p, self.H
        cy = H['spine_02'][1]
        s, t = np.arctan2(p[:, 0], -(p[:, 1] - cy)) * .17, p[:, 2].copy()
        arm = np.zeros(len(p), bool)
        for sd, k in (('l', 1), ('r', -1)):
            a, b, c = H['upperarm_' + sd], H['lowerarm_' + sd], H['hand_' + sd]
            on = (p[:, 0] * k > abs(a[0]) - .02) & (p[:, 2] > c[2] - .05)
            first = ((p - b) @ unit(b - a) < 0)
            for q, (u, v, off) in ((first, (a, b, 0)), (~first, (b, c, np.linalg.norm(b - a)))):
                m = on & q
                ax = unit(v - u)
                d = p[m] - u
                x = unit(np.cross(ax, rgb(0, 1, 0)))
                y = np.cross(ax, x)
                t[m] = d @ ax + off
                s[m] = np.arctan2(d @ x, d @ y) * .055
            arm |= on
        return t, s, arm


def saw(x):
    return x - np.floor(x)


def bump(x, w):
    """1 at the whole numbers, 0 further than w."""
    d = np.abs(x - np.round(x))
    return np.clip(1 - d / w, 0, 1)


# ---------------------------------------------------------------------------------------------------------------------
# skin

def skin(t, name):
    I, p = t.info, t.p
    man = I['body'] == 'm'
    L = I['face']
    src = sample(I['files']['body'][0], t.uv)[:, :3]
    lum = src @ rgb(.3, .59, .11)
    head = N.step(t.H['neck_01'][2] - .01, t.H['neck_01'][2] + .03, p[:, 2]) * (np.abs(p[:, 0]) < .12)
    e, m = np.array(I['eye']['l'], np.float32), np.array(I['lips'], np.float32)
    mid, big = N.fbm(p, 40, t.seed + 1, 4), N.fbm(p, 13, t.seed, 3)
    base = hx('cf9f82') if man else hx('d8ac92')
    med = np.median(src[head > .5], 0) if (head > .5).any() else np.median(src, 0)
    # the photo gives the detail, the tone is ours: thin, sallow, blotchy
    q = np.clip(src / med, .3, 1.45)
    g = (q @ rgb(.35, .5, .15))[:, None]
    c = base * (g + (q - g) * .35) ** .9
    c = N.mix(c, c.mean(1, keepdims=True) * rgb(1.10, 1.0, .88), .14)
    c = N.mix(c, c * rgb(1.05, .87, .84), N.step(-.1, .6, big) * .45)
    c = N.mix(c, c * rgb(1.0, .96, .86), N.step(.1, .7, -big) * .4)
    t.c = c * (1 + .05 * mid)[:, None]
    x, z, y = np.abs(p[:, 0]), p[:, 2] - e[2], p[:, 1] - e[1]
    n = np.array(I['nose'], np.float32)
    # red cheeks, nose, ears; blue-grey round the eyes; small vessels
    d = lambda c, r: np.exp(-(((np.stack([x, p[:, 1], p[:, 2]], 1) - np.array(c, np.float32)) / np.array(r, np.float32)) ** 2).sum(1))
    red = .75 * d((.040, e[1] + .012, n[2] + .006), (.018, .03, .017)) + (1.0 if man else .6) * d((0, n[1], n[2]), (.013, .018, .012)) + .5 * d((.075, e[1] + .092, e[2] - .012), (.02, .025, .03))
    t.c = N.mix(t.c, t.c * rgb(1.04, .74, .70), np.clip(red, 0, 1) * (.75 + .35 * mid))
    vess = N.ridge(p + .003 * np.stack([mid, big, -mid], 1), 120, t.seed + 2, 2) ** 1.5
    t.mix(rgb(.60, .24, .22), vess * red * .45)
    sock = d((e[0], e[1] - .008, e[2] - .008), (.021, .03, .016))
    t.c = N.mix(t.c, t.c * rgb(.80, .70, .72), sock * .55)
    rim = np.exp(-((np.linalg.norm((np.stack([x, p[:, 1], p[:, 2]], 1) - e) * rgb(1, .5, 1.25), axis=1) - I['er'] * .97) / .0022) ** 2)
    t.mix(rgb(.62, .33, .30), rim * .5)
    lips = sample(os.path.join(MASKS, 'mpfb_lips.jpg'), t.uv)[:, 0]
    t.mix(rgb(.63, .40, .37), lips * .55)
    t.r = .52 + .08 * mid + .06 * np.clip(big, -1, 1)
    # age spots and moles
    hand = N.step(abs(t.H['hand_l'][0]) - .03, abs(t.H['hand_l'][0]) + .02, x)
    face_side = head * N.step(.025, .055, x) + head * N.step(.045, .065, z) * .8
    for f, k, sd in ((78, .42, 3), (160, .36, 5)):
        dd, _, rnd = N.cells(p + .004 * np.stack([mid, big, mid], 1), f, t.seed + sd)
        sp = N.step(.34 * rnd + .10, .10 * rnd, dd) * (rnd > .72 - .22 * hand) * np.clip(face_side + hand, 0, 1)
        t.mix(rgb(.47, .29, .19), sp * k)
    # wrinkles
    h, dk = face.relief(p, L, 1.0)
    t.h += h * head
    wr = rgb(.54, .35, .28)
    t.c = N.mix(t.c, t.c * wr * 1.25, dk * head * 1.0)
    nk = N.step(t.H['neck_01'][2] - .05, t.H['neck_01'][2] - .02, p[:, 2]) * N.step(m[2] - .035, m[2] - .055, p[:, 2]) * (x < .12)
    h, dk = face.neck(p, nk, t.seed + 20)
    t.h += h
    t.c = N.mix(t.c, t.c * wr * 1.3, dk)
    kn = [t.H[f'{f}_0{i}_{s}'] for f in ('index', 'middle', 'ring', 'pinky') for i in (1, 2, 3) for s in 'lr'] + [t.H[f'thumb_0{i}_{s}'] for i in (2, 3) for s in 'lr']
    h, v, dk = face.hand(p, hand, kn, t.seed + 30)
    t.h += h
    t.c = N.mix(t.c, t.c * rgb(.80, .82, .95), v * .5)
    t.c = N.mix(t.c, t.c * wr * 1.3, dk)
    t.c = N.mix(t.c, t.c * rgb(1.0, .84, .80), hand * .35)
    # pores, the relief of the photo
    t.h += .00010 * N.fbm(p, 620, t.seed + 40, 2) + .0007 * np.clip(lum / np.median(lum) - 1, -.4, .3) * head
    # the hair on the scalp: grey stubble, thin
    grey = rgb(*I['hair'])
    if head.any():
        scalp = head * N.step(.052 - .5 * np.clip(x - .02, 0, .06), .068 - .5 * np.clip(x - .02, 0, .06), np.maximum(z, 0) * 1.0) * (z > .01) + head * N.step(.046, .062, y) * (z > -.050 - .030 * man * (y > .1))
        ear = np.exp(-(((y - .090) / .022) ** 2 + ((z + .012) / .032) ** 2))
        scalp = np.clip(scalp, 0, 1) * (1 - N.step(.35, .5, ear) * (x > .055))
        st = .5 + .5 * N.fbm(p, (420, 200, 200), t.seed + 41, 2)
        t.c = N.mix(t.c, grey * (.55 + .4 * st)[:, None] * rgb(1, .97, .93), scalp * .85)
        t.r = N.mix(t.r, .7, scalp)
        if man:         # shaved some days ago
            beard = head * (z < L['lips'] + .022) * N.step(.022, .012, z - L['lips'] - .30 * np.clip(y - .01, 0, .2)) * (p[:, 2] > I['chin'][2] - .02) * N.step(.105, .085, y)
            dot = N.step(.25, .75, N.value(p, 900, t.seed + 42)) * .6 + .25
            full = 1.0 if I['id'] == 'e11' else .55
            t.c = N.mix(t.c, grey * .80, beard * dot * full * (1 - lips))
            # under the cards of the beard and the moustache the skin is grey too
            tash = head * (x < .031) * N.step(-.005, -.011, z - L['nose'] + .10 * x) * N.step(-.001, .004, z - L['lips'] + .18 * x) * (y < .02)
            t.mix(grey * .72, np.maximum(tash * .75, beard * .45 * (I['id'] == 'e11')) * (1 - lips * .7))
    # stockings of the women
    if not man:
        leg = p[:, 2] < t.H['calf_l'][2] + .22
        knit = hx('5b4636') if I['id'] == 'e8' else hx('4a3b34')
        k = saw(np.arctan2(p[:, 0] - np.sign(p[:, 0]) * abs(t.H['calf_l'][0]), p[:, 1] - t.H['calf_l'][1]) * .05 / .0042)
        t.c = np.where(leg[:, None], knit * (.80 + .25 * np.sin(k * np.pi) + .10 * big)[:, None], t.c)
        t.r = np.where(leg, .9, t.r)
        t.h = np.where(leg, .0005 * np.sin(k * np.pi) + .0004 * N.fbm(p, 200, 3, 2), t.h)
    nails = sample(os.path.join(MASKS, 'mpfb_fingernails.jpg'), t.uv)[:, 0]
    t.mix(rgb(.72, .56, .45), nails * .55)
    t.r = N.mix(t.r, .38, nails)
    # a worker's hands
    soil = hand * N.step(.0, .8, N.fbm(p, 90, t.seed + 43, 4)) * (.35 if man else .15)
    t.c = N.mix(t.c, t.c * rgb(.62, .52, .44), soil)


def eyes(t, name):
    # the iris by the place on the ball, not by the picture
    e = np.stack([np.array(t.info['eye'][k], np.float32) for k in 'lr'])
    q = t.p - np.where((t.p[:, 0] > 0)[:, None], e[0], e[1])
    a = np.hypot(q[:, 0], q[:, 2]) / t.info['er']
    a = np.where(q[:, 1] < 0, a, 2)
    col = {'e8': hx('5c6a6c'), 'e9': hx('666a58'), 'e10': hx('56666f'), 'e11': hx('7a6a55')}[t.info['id']]
    white = hx('cfc4b6') * (1 + .05 * N.fbm(t.p, 200, 3, 3))[:, None]
    t.c = white
    ves = N.ridge(t.p, 260, t.seed, 2) ** 1.6 * N.step(.5, 1.0, a)
    t.mix(rgb(.62, .25, .22), ves * .55)
    t.mix(rgb(.66, .45, .40), N.step(.75, 1.1, a) * .5)
    ring = np.arctan2(q[:, 2], q[:, 0])
    iris = N.step(.46, .43, a)
    ray = .78 + .30 * N.value(np.stack([np.cos(ring) * 9, np.sin(ring) * 9, a * 2], 1), 1, 4)
    t.c = N.mix(t.c, col * ray[:, None], iris)
    t.mix(hx('9aa3a4'), np.exp(-((a - .42) / .035) ** 2) * .55)        # the pale ring of age round the iris
    t.c = N.mix(t.c, t.c * .35, np.exp(-((a - .455) / .02) ** 2) * .5)
    t.mix(rgb(.03, .03, .035), N.step(.19, .16, a))
    t.r[:] = .12


# ---------------------------------------------------------------------------------------------------------------------
# cloth

def worn(t, dirt=.25, fade=.25, dust=rgb(.42, .37, .31), hem=.35):
    """Age: bleached ridges, dark hollows, dust low down."""
    p = t.p
    b, m = N.fbm(p, 5, t.seed + 70, 4), N.fbm(p, 26, t.seed + 71, 4)
    t.c = N.mix(t.c, t.c.mean(1, keepdims=True) * .35 + t.c * .75, fade * N.step(-.3, .7, b))
    t.c = t.c * (1 + .10 * m + .05 * b)[:, None]
    t.mix(dust, dirt * N.step(.05, .9, m * .6 + b * .6) * .6)
    low = N.step(hem * t.S, .02 * t.S, p[:, 2] + .06 * b)
    t.mix(dust * .85, low * .40 * N.step(-.5, .6, m))
    t.c = t.c * (.80 + .20 * np.clip(t.ao, 0, 1))[:, None]


def seam(t, d, w=.0011, deep=.0012, dark=.35):
    """A sewn line where the distance `d` (m) is 0."""
    k = np.exp(-(d / w) ** 2)
    t.h -= deep * k
    t.dark(dark * k)


def yarn(t, s, a, col, pitch=.0052, dark=.30, deep=.0011):
    """Stocking stitch: columns of V."""
    u, v = s / pitch, a / (pitch * .78)
    x = saw(u) - .5
    q = saw(v + np.abs(x) * 1.15)
    k = np.sin(np.pi * q) ** .7 * (1 - (np.abs(x) * 2) ** 3) * (1 - .8 * np.exp(-(x / .10) ** 2))
    fade = 1.0
    t.h += deep * k * fade
    t.c = col * (1 - dark + dark * 1.25 * k + .05 * N.value(np.stack([np.floor(u), np.floor(v), u * 0], 1), 1.7, t.seed))[:, None]
    fuzz = N.fbm(t.p, 340, t.seed + 9, 2)
    t.c = t.c * (1 + .07 * fuzz)[:, None]
    t.h += .00025 * fuzz
    t.r[:] = .95


def rib(t, s, col, pitch=.0085, deep=.0022):
    k = np.abs(np.sin(np.pi * s / pitch)) ** .8
    t.h += deep * k
    t.c = col * (.62 + .45 * k + .05 * N.fbm(t.p, 200, t.seed, 2))[:, None]
    t.r[:] = .95


def felt(t, col, grain=.12, freq=260, rough=.93):
    n, m = N.fbm(t.p, freq, t.seed + 1, 3), N.fbm(t.p, 60, t.seed + 2, 3)
    t.c = col * (1 + grain * n + .07 * m)[:, None]
    t.h += .00035 * n + .0002 * m
    t.r = rough + .03 * n


def twill(t, s, a, col, pitch=.0024, amount=.10):
    k = np.sin(2 * np.pi * (s + a) / pitch)
    t.c = col * (1 + amount * k + .06 * N.fbm(t.p, 300, t.seed + 1, 2))[:, None]
    t.h += .00012 * k
    t.r[:] = .9


def flowers(t, uv, ground, cols, size=.036, leaf='3f5a35', dense=.8):
    """A print of roses with leaves on `ground`."""
    c = np.tile(ground, (len(uv), 1))
    for lay, (k, sc) in enumerate(((dense, 1.0), (dense * .8, .62))):
        g = uv / (size * sc) + lay * 7.31
        i0 = np.floor(g)
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                i = i0 + (dx, dy)
                R = [N.value(np.stack([i[:, 0], i[:, 1], i[:, 0] * 0 + j + lay * 9], 1), .731, 60 + j) for j in range(5)]
                ctr = i + .5 + .32 * np.stack([R[0], R[1]], 1)
                q = g - ctr
                r, a = np.hypot(q[:, 0], q[:, 1]), np.arctan2(q[:, 1], q[:, 0]) + 3 * R[2]
                on = R[3] > .75 - 1.5 * k
                pr = .30 + .07 * R[4]
                for w in (.9, 3.2, 5.0):            # leaves behind the flower
                    da = np.angle(np.exp(1j * (a - w)))
                    lf = (np.abs(da * r) < .11 * np.sin(np.pi * np.clip((r - pr * .8) / .30, 0, 1))) & on
                    c = np.where(lf[:, None], hx(leaf) * (.85 + .3 * (np.abs(da * r) < .015))[:, None], c)
                pet = pr * (.86 + .14 * np.cos(5 * a))
                fl = (r < pet) & on
                pick = np.clip(((R[2] + 1) / 2 * len(cols)).astype(int), 0, len(cols) - 1)
                col = np.array([hx(x) for x in cols])[pick]
                sh = .72 + .38 * np.abs(np.sin(r / pr * 7 + 1.2 * np.sin(a * 2.5))) - .25 * np.exp(-(r / (pr * .25)) ** 2)
                c = np.where(fl[:, None], np.clip(col * sh[:, None], 0, 1), c)
    return c


def scarf(t, name):
    uv = t.uv
    p = t.p
    ground = hx('7a1f24')
    warp_ = uv + .0010 * np.stack([N.value(p, 60, 1), N.value(p, 60, 2)], 1)
    c = flowers(t, warp_, ground, ('c9ab98', 'b8564a', 'c9ab98'), .088, dense=.62)      # large: a texel of the game is 4 mm
    t.c = c.astype(np.float32)
    n = np.sin(2 * np.pi * uv[:, 0] / .0011) * np.sin(2 * np.pi * uv[:, 1] / .0011)
    t.h += .00006 * n + .0009 * N.fbm(p, (30, 30, 16), t.seed, 3)
    t.r[:] = .80
    worn(t, .10, .30, hem=0)


def cardigan(t, name):
    a, s, arm = t.cloth()
    col = hx('70545a')
    yarn(t, s, a, col)
    z = t.p[:, 2]
    H = t.H
    la = np.linalg.norm(H['lowerarm_l'] - H['upperarm_l']) + np.linalg.norm(H['hand_l'] - H['lowerarm_l'])
    cuff = arm & (a > la * .965 - .055)
    hem = ~arm & (z < .455 * t.S + .060)
    keep = t.c.copy(), t.h.copy()
    rib(t, s, col * .95, .0078)
    m = (cuff | hem)
    t.c, t.h = np.where(m[:, None], t.c, keep[0]), np.where(m, t.h, keep[1])
    # the band with the buttons
    front = (~arm) & (t.p[:, 1] < H['spine_02'][1]) & (z < H['neck_01'][2])
    d = np.abs(t.p[:, 0] - .004)
    band = front & (d < .017)
    keep = t.c.copy(), t.h.copy()
    rib(t, z, col * .93, .0062, .0014)
    t.c, t.h = np.where(band[:, None], t.c, keep[0]), np.where(band, t.h + .0012, keep[1])
    seam(t, np.where(front, d - .0175, 1), .0013, .0014, .5)
    # patch pockets
    for k in (1, -1):
        qx, qz = t.p[:, 0] - k * .098, z - .545 * t.S
        e = np.maximum(np.abs(qx) - .052, np.abs(qz) - .055)
        seam(t, np.where(front, e, 1), .0016, .0018, .5)
        t.h += .0012 * (front & (e < 0))
    worn(t, .18, .22, hem=0)


def skirt(t, name):
    a, s, _ = t.cloth()
    felt(t, hx('383b49'), .10)
    t.mix(hx('4b4350'), (np.abs(saw(s / .034) - .5) > .46) * .55 + (np.abs(saw(a / .034) - .5) > .46) * .55)
    worn(t, .22, .15, hem=.32)


def apron(t, name):
    uv = t.uv
    a, b = saw(uv[:, 0] / .026) < .5, saw(uv[:, 1] / .026) < .5        # a checked cotton
    t.c = N.mix(np.tile(hx('8d949b'), (len(uv), 1)), hx('36475f'), (a * .5 + b * .5))
    t.c = t.c * (1 + .06 * np.sin(2 * np.pi * uv[:, 0] / .0016) * np.sin(2 * np.pi * uv[:, 1] / .0016))[:, None]
    t.h += .0007 * N.fbm(t.p, (24, 24, 10), t.seed, 3)
    u = uv[:, 0]
    e = np.minimum(u - u.min(), u.max() - u)
    v = uv[:, 1].max() - uv[:, 1]
    seam(t, np.minimum(e, v) - .010, .0010, .0006, .22)
    worn(t, .32, .30, hem=.45)


def wool(t, name, base, fleck, cfg):
    a, s, arm = t.cloth()
    p, z, H = t.p, t.p[:, 2], t.H
    felt(t, base, .14, 210)
    if cfg.get('bone'):         # herringbone
        w = .011
        u = s / w
        zig = np.abs(saw(u) - .5) * 2
        k = np.sin(2 * np.pi * (a / .0052 + zig * 1.05))
        t.c = N.mix(t.c, fleck * np.ones_like(t.c), np.clip(k, 0, 1) * .42)
        t.h += .00015 * k
    else:
        t.mix(fleck, N.step(.35, .7, N.fbm(p, 620, t.seed + 3, 2)) * .28)
    if name == 'collar':
        worn(t, .02, cfg.get('fade', .2), hem=0)
        return
    front = (~arm) & (p[:, 1] < H['spine_02'][1]) & (z < H['neck_01'][2] + .02)
    x0 = cfg.get('edge', .045)
    d = np.where(front, p[:, 0] + x0, 1)
    t.dark(.55 * np.exp(-np.clip(-d, 0, 1) / .004) * (d < 0))        # the lap of the front throws a shadow
    seam(t, d, .0016, .0024, .55)
    seam(t, np.where(front, d - .008, 1), .0007, .0005, .15)
    for k in (1, -1):           # pockets with flaps
        qx, qz = p[:, 0] - k * .115, z - .555 * t.S
        e = np.maximum(np.abs(qx) - .062, np.abs(qz) - .022)
        t.h += .0016 * N.step(.0012, -.0012, e) * front
        seam(t, np.where(front, e, 1), .0013, .0014, .5)
        t.dark(.30 * front * np.exp(-np.clip(-qz - .022, 0, 1) / .006) * (qz < -.022) * (np.abs(qx) < .062))
    for sd, k in (('l', 1), ('r', -1)):         # the seams of the sleeves
        c = H['upperarm_' + sd] + (-.028 * k, 0, 0)
        ax = unit(H['upperarm_' + sd] - H['clavicle_' + sd])
        seam(t, np.where((np.abs(p[:, 0]) > .10) & (z > H['spine_02'][2] - .02), (p - c) @ ax, 1), .0012, .0014, .35)
    seam(t, np.where(~arm & (p[:, 1] > H['spine_02'][1]), p[:, 0], 1), .0011, .0012, .3)
    worn(t, cfg.get('dirt', .22), cfg.get('fade', .2), hem=.40)


def quilted(t, name):
    """The padded cotton jacket: upright rows of stitches, soft tubes between them."""
    a, s, arm = t.cloth()
    p, z, H = t.p, t.p[:, 2], t.H
    felt(t, hx('5d6253'), .10, 330)
    front = (~arm) & (p[:, 1] < H['spine_02'][1]) & (z < H['neck_01'][2] + .02)
    if name == 'collar':
        u = t.uv[:, 0] / .036
    else:
        u = np.where(arm, s / .040, s / .040 + .5)
    k = saw(u) - .5
    puff = np.sqrt(np.clip(1 - (2 * k) ** 2, 0, 1))
    pull = N.fbm(np.stack([np.floor(u) * 3.1, a * 26, k * 2], 1), 1, t.seed + 5, 3)
    lay = 1.0 if name == 'collar' else 1 - .9 * np.exp(-(np.where(front, (p[:, 0] - .012) / .020, 9)) ** 4)
    t.h += (.0080 * puff + .0016 * pull * (1 - puff)) * lay
    line = np.exp(-(((1 - 2 * np.abs(k)) * .020) / .0014) ** 2) * lay
    t.dark(.30 * line)
    st = (saw(a / .0065) > .35) * np.exp(-(((1 - 2 * np.abs(k)) * .020) / .0007) ** 2) * lay
    t.mix(hx('8c8f80'), st * .35)
    t.dark(.16 * (1 - puff) * lay)
    if name != 'collar':
        d = np.where(front, p[:, 0] + .010, 1)
        t.dark(.6 * np.exp(-np.clip(-d, 0, 1) / .004) * (d < 0))
        seam(t, d, .0016, .0024, .55)
        seam(t, np.where(front, p[:, 0] - .034, 1), .0009, .0008, .3)
        for q in (1, -1):
            qx, qz = p[:, 0] - q * .110, z - .545 * t.S
            e = np.maximum(np.abs(qx) - .070, np.abs(qz) - .075)
            seam(t, np.where(front, e, 1), .0013, .0022, .5)
            t.dark(.4 * front * np.exp(-((qz - .075) / .002) ** 2) * (np.abs(qx) < .07))
        # a patch on the elbow, oil and wear
        for sd in 'lr':
            c = H['lowerarm_' + sd] + (0, .055, 0)
            q = p - c
            e = np.maximum(np.maximum(np.abs(q[:, 0]) - .045, np.abs(q[:, 2]) - .050), np.abs(q[:, 1]) - .06)
            pt = N.step(.002, -.002, e)
            t.mix(hx('3b4048') * (1 + .10 * N.fbm(p, 240, 8, 2))[:, None], pt)
            seam(t, e + .004, .001, .001, .3)
    worn(t, .32, .34, hem=.5)
    t.mix(rgb(.16, .14, .11), N.step(.25, .8, N.fbm(p, 9, t.seed + 9, 4)) * .35)


def trousers(t, name):
    a, s, _ = t.cloth()
    twill(t, s, a, hx('34343a') if t.info['id'] == 'e10' else hx('3a3630'))
    worn(t, .35, .22, hem=.42)
    t.mix(rgb(.45, .40, .33), N.step(.05, .0, np.abs(t.p[:, 2] - t.H['calf_l'][2] - .01) - .03) * N.step(0, .7, N.fbm(t.p, 30, 3, 4)) * .35)


def boots(t, name):
    p, z = t.p, t.p[:, 2]
    n, m = N.fbm(p, 24, t.seed, 4), N.fbm(p, 120, t.seed + 1, 3)
    i = t.info['id']
    if i == 'e8':       # felt boots in rubber galoshes
        felt(t, hx('5d5750'), .16, 160)
        t.h += .0009 * n
        t.mix(hx('78726a'), N.step(.1, .7, n) * .35)
        fy = p[:, 1] - t.H['foot_l'][1]
        top = .062 - .012 * N.step(-.02, -.09, fy) + .010 * N.step(.03, .06, fy)
        g = N.step(top + .001, top - .001, z)
        t.c = N.mix(t.c, hx('1d1c1d') * (1 + .15 * m)[:, None], g)
        t.r = N.mix(t.r, .30 + .10 * n, g)
        t.h = N.mix(t.h, .0035 + .0002 * m, g)
        seam(t, z - top + .007, .0012, .0010, .2)
        mud = g * N.step(.05, .0, z - .018 * n)
    else:
        col = {'e9': hx('3a2a24'), 'e10': hx('232021'), 'e11': hx('33271f')}[i]
        t.c = col * (1 + .16 * n + .08 * m)[:, None]
        t.r = .46 + .12 * n
        crk = N.ridge(p * rgb(.6, .6, 1.3), 42, t.seed + 2, 2) ** 1.5 * np.exp(-((z - .10) / .05) ** 2)
        t.h += .0006 * n - .0010 * crk
        t.c = N.mix(t.c, col * 2.0 + .06, N.step(.35, .8, m + n * .6) * .22 + .20 * crk)
        sole = N.step(.0205, .0190, z)
        t.c = N.mix(t.c, hx('17161a'), sole)
        t.r = N.mix(t.r, .8, sole)
        seam(t, z - .021, .0014, .0022, .5)
        if i == 'e9':
            seam(t, np.where(p[:, 0] * np.sign(p[:, 0]) < abs(t.H['foot_l'][0]) - .02, p[:, 1] - t.H['foot_l'][1] + .01, 1), .0014, .0012, .4)
        mud = N.step(.09, .01, z - .03 * n)
    t.mix(rgb(.37, .31, .24), mud * N.step(-.5, .5, n) * (.45 if i in ('e8', 'e9') else .6))
    t.r = N.mix(t.r, .92, mud * .6)
    t.c = t.c * (.8 + .2 * t.ao)[:, None]


def cap(t, name):
    zig = np.abs(saw(t.p[:, 0] / .010) - .5) * 2
    felt(t, hx('4a4640'), .12, 300)
    k = np.sin(2 * np.pi * (t.p[:, 1] / .0046 + t.p[:, 2] / .0046 + zig))
    t.c = N.mix(t.c, hx('6d675c') * np.ones_like(t.c), np.clip(k, 0, 1) * .38)
    band = t.info['hat'] + .027
    seam(t, t.p[:, 2] - band + .026 * (1 + np.sin(np.arctan2(t.p[:, 1] - t.H['head'][1], t.p[:, 0]))) / 2, .0012, .0012, .3)
    worn(t, .20, .25, hem=0)
    t.mix(rgb(.20, .17, .14), N.step(.2, .8, N.fbm(t.p, 22, 5, 4)) * .30)


def hat(t, name):
    p = t.p
    a = np.arctan2(p[:, 0], -(p[:, 1] - t.H['head'][1] - .01))
    n = a / (2 * np.pi) * 74
    k = np.abs(np.sin(np.pi * n)) ** .8
    up = N.step(.18, .24, p[:, 2] - t.H['head'][2])
    zz = np.sin(np.pi * (p[:, 2] / .0045 + .5 * np.floor(n)))
    t.h += .0024 * k * (1 - up * .7) + .0007 * zz * k
    c = hx('343a46')
    stripe = (np.abs(p[:, 2] - t.info['hat'] - .062 + .030 * (p[:, 1] - t.info['eye']['l'][1]) / .2) < .007)
    c = np.where(stripe[:, None], hx('8d8778'), c)
    t.c = c * (.60 + .42 * k + .08 * zz)[:, None]
    f = N.fbm(p, 330, t.seed, 2)
    t.c, t.r = t.c * (1 + .12 * f)[:, None], np.full(len(p), .96, np.float32)
    t.h += .0003 * f
    worn(t, .06, .30, hem=0)


def shawl(t, name):
    col = hx('7c6a4e') if t.info['id'] == 'e11' else hx('83787f')
    u, v = t.uv[:, 0], t.uv[:, 1]
    u, v = (u, v) if np.ptp(u) > np.ptp(v) else (v, u)
    yarn(t, v, u, col, .0070, .36, .0018)
    worn(t, .12, .2, hem=0)


def buttons(t, name):
    n = N.fbm(t.p, 200, t.seed, 2)
    t.c = {'e8': hx('3a2b28'), 'e9': hx('2a2220'), 'e10': hx('6b6a5e'), 'e11': hx('2b2622')}[t.info['id']] * (1 + .15 * n)[:, None]
    t.r = .35 + .1 * n


def glasses(t, name):
    t.c[:] = hx('4a3a2c')
    t.r[:] = .32


def strands(t, name):
    """Combed hair: strands from the hair line to the knot."""
    p, I = t.p, t.info
    b = np.array(I['bun'], np.float32)
    grey = rgb(*I['hair'])
    if name == 'bun':
        q = p - b
        r = np.hypot(q[:, 0], q[:, 2])
        a = np.arctan2(q[:, 2], q[:, 0])
        k = a / (2 * np.pi) * 3 + r / .030 + .15 * np.sin(3 * a)       # a wound coil
        s = np.stack([saw(k) * 16, np.floor(k), a * .8], 1)
        coil = np.sin(np.pi * saw(k)) ** .5
        t.h += .0030 * coil
        dk = 1 - coil
    else:
        q = p - (b + rgb(0, .01, 0))
        a = np.arctan2(q[:, 2] + .035, np.abs(q[:, 0]))
        s = np.stack([a * 62 + 1.5 * N.value(p, 25, 3), np.linalg.norm(q, axis=1) * 7, np.sign(p[:, 0])], 1)
        w = N.value(s * rgb(.16, .8, 1), 1, t.seed + 3)
        t.h += .0012 * w
        dk = N.step(.2, -.6, w) * .6
    f, g = N.value(s, 1, t.seed), N.value(s * rgb(2.7, 1, 1), 1, t.seed + 1)
    t.c = grey * (.74 + .16 * f + .10 * g)[:, None]
    t.mix(grey * rgb(.50, .48, .46), N.step(.1, .8, N.value(s * rgb(.5, .6, 1), 1, t.seed + 5)) * .34)
    t.dark(dk * .45)
    t.h += .0005 * f + .0003 * g
    t.r = .50 + .08 * f
    t.c = t.c * (.65 + .35 * t.ao)[:, None]


def beard(t, name):
    p = t.p
    a = np.arctan2(p[:, 0], -(p[:, 1] - t.H['head'][1])) * 26
    s = np.stack([a + .8 * N.value(p, 30, 3), p[:, 2] * 12, a * 0], 1)
    f, g = N.value(s, 1, t.seed), N.value(s * rgb(2.9, 1, 1), 1, t.seed + 1)
    t.c = rgb(*t.info['hair']) * (.80 + .17 * f + .10 * g)[:, None]
    t.h += .0012 * f + .0005 * g
    t.r[:] = .62


def body_of(name, i):
    if name in ('coat', 'collar') and i == 'e9':
        return lambda t, n: wool(t, n, hx('51444a'), hx('776a6e'), dict(edge=.052, fade=.15))
    if name in ('coat', 'collar') and i == 'e11':
        return lambda t, n: wool(t, n, hx('5e5950'), hx('918a7a'), dict(edge=.030, bone=True, dirt=.34, fade=.25))
    if name in ('jacket', 'collar') and i == 'e10':
        return quilted
    if name == 'collar':
        return lambda t, n: (rib(t, t.uv[:, 0], hx('70545a'), .0078), worn(t, .1, .2, hem=0))
    return dict(body=skin, eyes=eyes, scarf=scarf, cardigan=cardigan, skirt=skirt, apron=apron, trousers=trousers, boots=boots, cap=cap, hat=hat, shawl=shawl, buttons=buttons,
                glasses=glasses, hairshell=strands, bun=strands, beard=beard)[name]


def paint(look):
    with open(os.path.join(CACHE, f'{look}.json')) as f:
        info = json.load(f)
    for sheet in 'AB':
        atlas(look, info, sheet)
    _tex.clear()


def atlas(look, info, sheet):
    maps = dict(np.load(os.path.join(CACHE, f'{look}_maps{sheet}.npz')))
    part, pos = maps['part'], maps['pos'].astype(np.float32)
    res = part.shape[0]
    col, orm = np.zeros((res, res, 3), np.float32), np.zeros((res, res, 3), np.float32)
    hgt, nrm = np.zeros((res, res), np.float32), maps['nrm'].astype(np.float32) * 2 - 1
    for name in info['order']:
        t = Texels(info, maps, name)
        if not len(t.p):        # a part of the other atlas
            continue
        body_of(name, look)(t, name)
        on = t.on
        ao = np.clip(t.ao, 0, 1)
        k = .30 if name == 'body' else .0 if name == 'eyes' else .15
        col[on] = np.clip(t.c, 0, 1) * (1 - k + k * ao)[:, None]
        # the other looks have no occlusion map: a weak one, and none in the eyes
        orm[on] = np.c_[np.full(len(ao), .9) if name == 'eyes' else .4 + .6 * ao ** .6, np.clip(t.r, .05, 1), np.zeros(len(ao))]
        hgt[on] = t.h
    bad = N.step(.55, .2, nrm[..., 2])[..., None]
    nrm = nrm * (1 - bad) + bad * rgb(0, 0, 1)
    for ax, comp in ((1, 0), (0, 1)):
        same = (part == np.roll(part, -1, ax)) & (part == np.roll(part, 1, ax)) & (part >= 0)
        dp = np.linalg.norm(np.roll(pos, -1, ax) - np.roll(pos, 1, ax), axis=-1)
        slope = np.where(same & (dp < .02) & (dp > 1e-5), (np.roll(hgt, -1, ax) - np.roll(hgt, 1, ax)) / np.maximum(dp, 1e-4), 0)
        nrm[..., comp] -= np.clip(slope, -.8, .8)
    nrm[..., 2] = np.maximum(nrm[..., 2], .15)
    nrm = unit(nrm)
    on = part >= 0
    half = lambda a: (a[::2, ::2] + a[1::2, ::2] + a[::2, 1::2] + a[1::2, 1::2]) / 4
    name = os.path.join(CACHE, look + sheet)
    nrm = half(spread(nrm, on, 24))
    save_png(name + '_col.png', half(spread(col, on, 24)))
    save_png(name + '_nrm.png', unit(nrm if sheet == 'A' else half(nrm)) * .5 + .5)
    save_png(name + '_orm.png', half(half(spread(orm, on, 24))))


def hair_strip(path, res=512):
    """The strands of all hair cards, 4 columns, roots at v = 0; grey, the material gives the colour."""
    out = np.zeros((res, res, 4), np.float32)
    w = res // 4
    y, x = np.mgrid[0:res, 0:w]
    v, u = (y + .5) / res, (x + .5) / w
    for c in range(4):
        rng = np.random.default_rng(c + 3)
        kind = ('long', 'tuft', 'tuft', 'wisp')[c]
        a, l = np.zeros((res, w), np.float32), np.full((res, w), .5, np.float32)
        for i in range({'long': 26, 'tuft': 19, 'wisp': 6}[kind]):
            x0 = rng.uniform(.12, .88)
            end = {'long': rng.uniform(.6, 1.0), 'tuft': rng.uniform(.42, 1.0), 'wisp': rng.uniform(.5, 1.0)}[kind]
            conv = {'long': .15, 'tuft': .45, 'wisp': .1}[kind]
            cx = x0 + (.5 - x0) * conv * v ** 1.5 + .035 * np.sin(v * rng.uniform(3, 8) + rng.uniform(0, 6)) + rng.uniform(-.08, .08) * v
            th = rng.uniform(.036, .058) * np.clip(1.15 - (v / end) ** 2.5, 0, 1) * {'long': 1.3, 'tuft': 1.35, 'wisp': .8}[kind]
            k = np.clip((th - np.abs(u - cx)) * w * .8 + .5, 0, 1) * (v < end) * (th > .002)
            b = rng.uniform(.62, 1.0) * (.80 + .20 * v)
            l = np.where(k > a * .6, b, l)
            a = np.maximum(a, k)
        edge = np.clip(np.minimum(u, 1 - u) * w / 2 - .5, 0, 1)
        a = np.minimum(a * 1.25, 1)
        if kind != 'wisp':          # closed between the strands near the root: the small texture of the game would show the skin through them
            body = np.clip((.36 - np.abs(u - .5) * (1 + .3 * v)) / .08, 0, 1) * np.clip((.72 - v) / .35, 0, 1) * .9
            l = np.where(a < body, .52 + .12 * v, l)
            a = np.maximum(a, body)
        out[:, c * w:(c + 1) * w, :3] = l[..., None]
        out[:, c * w:(c + 1) * w, 3] = a * edge
    save_png(path, out)


if __name__ == '__main__':
    hair_strip(os.path.join(CACHE, 'hair.png'))
    for a in sys.argv[1:]:
        paint(a)
        print('painted', a)
