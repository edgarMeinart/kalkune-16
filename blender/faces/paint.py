"""Paints the atlas of a young man in numpy: the MakeHuman skin (CC0) in the tone of the portrait, the marks of the face from the
portrait of the menu without its light, the brows, the eyes, the hair on the head. Never from a photo. sRGB 0 .. 1."""
import os

import numpy as np
from scipy.ndimage import gaussian_filter, map_coordinates

from zombies import noise as N
from zombies.paint import MASKS, sample, save_png, spread

from . import base as B, hair

RES = 1024
SKINS = {k: os.path.join(B.ASSETS, 'skins', *v) for k, v in dict(man=('young_caucasian_male', 'young_lightskinned_male_diffuse.png'), woman=('young_caucasian_female', 'young_lightskinned_female_diffuse.png'),
         older=('middleage_caucasian_female', 'middleage_lightskinned_female_diffuse.png')).items()}
rgb = lambda *c: np.array(c, np.float32)


def raster(a, res):
    """(triangle, weights) of each texel; -1 = none."""
    tri, bar = np.full((res, res), -1, np.int32), np.zeros((res, res, 3), np.float32)
    uv = a['uv'] * res - .5
    for t, f in enumerate(a['f']):
        q = uv[f]
        lo = np.maximum(np.floor(q.min(0)).astype(int), 0)
        hi = np.minimum(np.ceil(q.max(0)).astype(int), res - 1)
        d = (q[1, 0] - q[0, 0]) * (q[2, 1] - q[0, 1]) - (q[1, 1] - q[0, 1]) * (q[2, 0] - q[0, 0])
        if abs(d) < 1e-9 or (hi < lo).any():
            continue
        x, y = np.meshgrid(np.arange(lo[0], hi[0] + 1), np.arange(lo[1], hi[1] + 1))
        v = ((x - q[0, 0]) * (q[2, 1] - q[0, 1]) - (y - q[0, 1]) * (q[2, 0] - q[0, 0])) / d
        w = ((q[1, 0] - q[0, 0]) * (y - q[0, 1]) - (q[1, 1] - q[0, 1]) * (x - q[0, 0])) / d
        on = (v >= -1e-4) & (w >= -1e-4) & (v + w <= 1 + 1e-4)
        tri[y[on], x[on]] = t
        bar[y[on], x[on]] = np.stack([1 - v - w, v, w], -1)[on]
    return tri, bar


def portrait(man, frame):
    """The luminance of the portrait against its surroundings: marks without light. 1 = nothing."""
    from PIL import Image
    im = Image.open(os.path.join(B.ART, f"look_{man.look['no']}.webp")).convert('RGB')
    im = np.asarray(im.resize((90, 90), Image.NEAREST), np.float32) / 255
    lum = im @ rgb(.35, .5, .15)
    p, n = man.dense(man.rest, man.tri[(man.of('head')[man.tri] > .5).all(1)], .0016)
    see = ((n * (man.eyepoint - p)).sum(1) > .25) & (man.depth(p) < -.004)
    q = np.round(man.pixel(p[see])).astype(int)
    q = q[((q >= 0) & (q < 90)).all(1)]
    face = np.zeros((90, 90), np.float32)
    face[q[:, 1], q[:, 0]] = 1
    if frame is not None:
        y, x = np.mgrid[0:90, 0:90]
        near = np.full((90, 90), 9.)
        for a in frame:
            near = np.minimum(near, np.hypot(x - a[0], y - a[1]))
        face[near < 1.9] = 0
    # the free skin alone gives the mean light
    s = 4.5
    soft = gaussian_filter(lum * face, s) / np.maximum(gaussian_filter(face, s), 1e-3)
    r = np.where(face > 0, lum / np.maximum(soft, .05), 1)
    fine = gaussian_filter(r * face, .45) / np.maximum(gaussian_filter(face, .45), 1e-3)
    return np.where(face > 0, np.clip(fine, .35, 1.4), 1), gaussian_filter(face, .8)


def paint(man, a):
    L = man.look
    tri, bar = raster(a, RES)
    on = tri >= 0
    f = a['f'][tri[on]]
    at = lambda k: (a[k][f] * bar[on][..., None]).sum(1).astype(np.float32)
    r, n, mh = at('r'), at('n'), at('mh')
    kind = a['v'][f[:, 0]]
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-6)
    seed = L['seed'] * 17
    skin = kind >= 0
    c, rough = np.zeros((len(r), 3), np.float32), np.full(len(r), .52, np.float32)
    head = N.step(.25, .75, at('w')[:, [i for i, b in enumerate(man.joints) if b in ('head', 'neck_01')]].sum(1)) * skin

    # ---- the skin
    src = sample(SKINS[L.get('skin', 'man')], mh)[:, :3]
    front = (head > .5) & (n[:, 1] < -.3)
    med = np.median(src[front], 0)
    q = np.clip(src / med, .3, 1.35)
    g = q @ rgb(.35, .5, .15)
    tone = rgb(*L['tone']) * rgb(.985, .945, .885)            # warm, as in the light of the stairs
    c[:] = tone * (g[:, None] + (q - g[:, None]) * .7) ** .85
    mid, big = N.fbm(r, 60, seed + 1, 3), N.fbm(r, 14, seed + 2, 3)
    c *= (1 + .025 * mid + .02 * big)[:, None]
    e = (man.eye[0] + man.eye[1]) / 2
    x, z = np.abs(r[:, 0]), r[:, 2] - e[2]
    nose = man.rest[5054]
    spot = lambda p, s: np.exp(-(((np.stack([x, r[:, 1], r[:, 2]], 1) - np.array(p, np.float32)) / np.array(s, np.float32)) ** 2).sum(1))
    red = .45 * spot((.042, e[1] + .012, nose[2] + .008), (.018, .03, .018)) + .30 * spot((0, nose[1], nose[2]), (.012, .018, .012)) + .6 * spot((.078, e[1] + .092, e[2] - .012), (.02, .03, .032))
    c = N.mix(c, c * rgb(1.03, .83, .80), np.clip(red, 0, 1) * head)
    # the marks of the portrait, the mean of both sides: the light came from one
    frame = None
    if 'glasses' in L:
        frame = man.pixel(a['r'][a['v'] == -2])
    marks, sure = portrait(man, frame)
    look = lambda im, p: map_coordinates(im, man.pixel(p).T[::-1], order=1, mode='nearest')
    val, wgt = np.zeros(len(r), np.float32), np.full(len(r), 1e-3, np.float32)
    for s in (1, -1):
        p, m = r * (s, 1, 1), n * (s, 1, 1)
        face = m @ rgb(0, -1, 0)
        w = N.step(.30, .9, face) * look(sure, p) * (1.0 if s > 0 else .8)
        val += w * (look(marks, p) - 1)
        wgt += w
    d = man.depth(r.astype(float))
    chin = man.rest[5296][2]
    k = 1 + val / wgt * N.step(0, 1.1, wgt) * L['detail'] * head * N.step(-.003, -.018, d) * N.step(chin - .012, chin + .004, r[:, 2])
    c *= np.clip(k, .3, 1.35)[:, None] ** rgb(.80, 1.02, 1.12)
    lips = sample(os.path.join(MASKS, 'mpfb_lips.jpg'), mh)[:, 0] * head
    c = N.mix(c, c * rgb(.93, .80, .78), lips * .6)
    rough -= .08 * lips + .07 * np.clip(red, 0, 1)
    # shaved this morning
    low = man.rest[474][2] - e[2]
    jaw = head * N.step(.020, .006, z - low - .30 * np.clip(r[:, 1] - nose[1] - .03, 0, .2)) * N.step(e[1] + .105, e[1] + .050, r[:, 1]) * N.step(chin - .028, chin - .006, r[:, 2])
    dot = .6 + .4 * N.value(r, 800, seed + 5)
    c = N.mix(c, c * rgb(.62, .64, .68), jaw * dot * L['stubble'] * (1 - lips))
    # under the chin and round the eyes
    er = man.er
    for p in man.eye:
        t = np.linalg.norm((r - p) * rgb(1, .5, 1.2), axis=1)
        c = N.mix(c, c * rgb(.55, .42, .40), np.exp(-((t - er * 1.0) / .0021) ** 2) * (.35 + .5 * (r[:, 2] > p[2])) * skin)
    # ---- the brows
    dark, light = (rgb(*t) for t in L['hair'])
    bc = dark * .75 + light * .25 if L['flow'] != 'crown' else dark * 1.35
    for line in L['brows']:
        t = np.linspace(0, len(line) - 1, 13)           # close together: the brow follows the round of the temple
        q3 = man.lift(np.stack([np.interp(t, np.arange(len(line)), [p[k] for p in line]) for k in (0, 1)], 1))
        best, along = np.full(len(r), 9.), np.zeros(len(r))
        cum = np.r_[0, np.cumsum(np.linalg.norm(np.diff(q3, axis=0), axis=1))]
        for i in range(len(q3) - 1):
            u = q3[i + 1] - q3[i]
            t = np.clip((r - q3[i]) @ u / (u @ u), 0, 1)
            dd = np.linalg.norm(r - q3[i] - t[:, None] * u, axis=1)
            along = np.where(dd < best, (cum[i] + t * (cum[i + 1] - cum[i])) / cum[-1], along)
            best = np.minimum(best, dd)
        inner = along if line[-1][0] < man.pixel(man.rest[[5054]])[0, 0] else 1 - along          # 1 at the nose
        half = L['browwide'] * (.55 + .55 * N.step(.0, .5, inner))
        hairs = .75 + .25 * N.value(r * rgb(1, 1, 2.2), 420, seed + 8)
        c = N.mix(c, np.tile(bc, (len(r), 1)), N.step(half * 1.25, half * .45, best) * hairs * .92 * head)
    for m3 in man.lift(L['moles']) if 'moles' in L else ():
        c = N.mix(c, c * rgb(.45, .36, .34), np.exp(-(np.linalg.norm(r - m3, axis=1) / .0028) ** 2))
    # ---- the hair
    edge = d + .0012 * N.value(r, 260, seed + 9) + .0012 * N.value(r, 90, seed + 10)
    hk = N.step(-.0012, .0022, edge) * head
    c = N.mix(c, c * rgb(.72, .66, .64), N.step(-.012, 0, d) * (1 - hk) * .55 * head)
    s1, s2 = hair.strands(man, r.astype(np.float32), n, seed + 11)
    t = np.clip(.40 + .42 * s1 + .25 * s2, 0, 1)
    if L['flow'] == 'crown':
        t = np.clip(.10 + .20 * s1 + N.step(.045, .004, d) * (.25 + .9 * np.clip(s2 + .5 * s1, 0, 1)), 0, .85)
    hc = dark + (light - dark) * t[:, None]
    hc = hc * (.80 + .20 * N.step(.0, .012, d))[:, None]
    fade = 1.0
    if L['side'] < .011:        # clipped sides: the skin shows through
        pq = man.polar(r.astype(float))
        fade = 1 - (.30 if L['side'] < .008 else .15) * N.step(.085, .110, np.abs(pq[:, 0])) * N.step(.055, .005, pq[:, 1])
    c = N.mix(c, hc, hk * fade)
    rough = N.mix(rough, .62, hk)
    # ---- the eyes
    on_e = kind == -1
    if on_e.any():
        p = r[on_e]
        o = np.where((p[:, 0] < 0)[:, None], man.eye[0], man.eye[1])
        b = p - o
        t = np.hypot(b[:, 0], b[:, 2]) / er
        t = np.where(b[:, 1] < 0, t, 2)
        w = np.tile(rgb(.70, .66, .62), (len(p), 1))
        w = N.mix(w, rgb(.62, .44, .40), N.step(.70, 1.05, t) * .6)
        w = w * (1 - .60 * N.step(-.15, .55, b[:, 2] / er))[:, None]            # the shadow of the lid
        ir = rgb(*L['iris'])
        w = N.mix(w, ir * (.6 + .4 * N.step(.2, .4, t))[:, None], N.step(.54, .50, t))
        w = N.mix(w, ir * .3, np.exp(-((t - .51) / .035) ** 2) * .7)
        w = N.mix(w, np.tile(rgb(.02, .02, .025), (len(p), 1)), N.step(.27, .22, t))
        c[on_e], rough[on_e] = w, .14
    col, orm = np.zeros((RES, RES, 3), np.float32), np.zeros((RES, RES, 3), np.float32)
    col[on], orm[on] = np.clip(c, 0, 1), np.stack([np.ones(len(r)), rough, np.zeros(len(r))], 1)
    if frame is not None:       # one flat patch for the whole frame
        y, x = np.mgrid[0:RES, 0:RES]
        k = (np.abs((x + .5) / RES - man.patch[0]) < man.patchsize) & (np.abs((y + .5) / RES - man.patch[1]) < man.patchsize)
        col[k], orm[k], on[k] = L['glasses']['col'], (1, .32, 0), True
    half = lambda im: (im[::2, ::2] + im[1::2, ::2] + im[::2, 1::2] + im[1::2, 1::2]) / 4
    save_png(os.path.join(B.CACHE, man.id + '_col.png'), half(spread(col, on, 24)))
    save_png(os.path.join(B.CACHE, man.id + '_orm.png'), half(half(spread(orm, on, 24))))
    save_png(os.path.join(B.CACHE, man.id + '_hair.png'), hair.strip(L))
