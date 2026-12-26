"""The materials and textures of the detail layer (`k16_dt_*`), used by build_detail.py.

One material = one texture set; the colour of a face is its COLOR_0 (linear, 0..1, multiplies the map). `alias` gives
the name of a (material, colour) pair for `Geo.poly`; the vertex colour = linear target / linear mean of the map, so a
wall gets the colour of the photo whatever its texture is. The means come from blender/tex/detail/means.json, written
with the textures (`build_detail.py --parts`).
"""
import json
import math
import os

import bpy
import numpy as np

# name: (tile (m) along u and v or 'fit', roughness, metallic, size of the colour map, size of the normal map)
MATS = {
    'ex_brick_red': ((1.56, 1.386), 0.88, 0, 512, 512),
    'ex_brick_old': ((2.6, 2.08), 0.92, 0, 1024, 512),
    'ex_brick_silicate': ((1.04, 0.924), 0.88, 0, 512, 512),
    'ex_plaster': ((2.5, 2.5), 0.92, 0, 512, 256),
    'ex_plaster_worn': ((3.0, 3.0), 0.92, 0, 512, 256),
    'ex_panel': ((3.0, 3.0), 0.9, 0, 512, 256),
    'ex_boards_h': ((1.2, 1.2), 0.85, 0, 512, 512),
    'ex_boards_v': ((1.2, 1.2), 0.85, 0, 512, 512),
    'ex_boards_peel': ((1.4, 1.4), 0.85, 0, 512, 256),
    'ex_boards_green': ((0.9, 0.9), 0.75, 0, 512, 256),
    'ex_log': ((2.6, 2.6), 0.88, 0, 512, 256),
    'ex_plinth': ((2.5, 2.5), 0.92, 0, 512, 256),
    'ex_trim': ((1.0, 1.0), 0.55, 0, 256, 256),
    'ex_metal': ((1.5, 1.5), 0.55, 0.4, 256, 256),
    'ex_roof_slate': ((1.2, 1.2), 0.88, 0, 512, 512),
    'ex_roof_tile': ((3.8, 3.8), 0.85, 0, 512, 256),
    'ex_roof_metal': ((1.2, 1.2), 0.5, 0.5, 512, 256),
    'ex_roof_felt': ((2.0, 2.0), 0.95, 0, 512, 256),
    'ex_concrete': ((3.0, 3.0), 0.88, 0, 512, 256),
    'ex_props': ((1.0, 1.0), 0.75, 0, 512, 256),
    'in_wall_stripe': ((0.53, 0.53), 0.9, 0, 512, 0),
    'in_wall_rhomb': ((0.53, 0.53), 0.9, 0, 512, 0),
    'in_wall_floral': ((0.53, 0.53), 0.9, 0, 512, 0),
    'in_wall_herring': ((0.53, 0.53), 0.9, 0, 512, 0),
    'in_plaster': ((2.5, 2.5), 0.95, 0, 512, 256),
    'in_whitewash': ((2.0, 2.0), 0.95, 0, 512, 0),
    'in_paint': ((2.0, 2.0), 0.5, 0, 512, 256),
    'in_tile': ((0.6, 0.6), 0.3, 0, 512, 256),
    'in_floor_planks': ((1.2, 1.2), 0.45, 0, 512, 256),
    'in_floor_parquet': ((1.4, 1.4), 0.5, 0, 512, 256),
    'in_floor_lino': ((0.6, 0.6), 0.45, 0, 512, 0),
    'in_floor_lino_brown': ((1.0, 1.0), 0.5, 0, 512, 0),
    'in_floor_tile': ((1.2, 1.2), 0.45, 0, 512, 256),
    'in_concrete': ((3.0, 3.0), 0.88, 0, 512, 256),
    'in_wood': ((1.0, 1.0), 0.55, 0, 256, 0),
    'in_wood_dark': ((1.0, 1.0), 0.38, 0, 256, 0),
    'in_fabric': ((0.5, 0.5), 0.95, 0, 256, 0),
    'in_carpet': ('fit', 0.95, 0, 256, 0),
    'in_carpet_wall': ('fit', 0.95, 0, 256, 0),
    'in_metal': ((0.5, 0.5), 0.35, 0.8, 256, 0),
    'in_enamel': ((1.0, 1.0), 0.28, 0, 256, 0),
    'in_misc': ((0.5, 0.5), 0.35, 0, 256, 0),
    'in_props': ((1.0, 1.0), 0.5, 0, 512, 256),
    'glass': (None, 0.05, 0, 0, 0),
    'blind': ((0.6, 1.2), 0.95, 0, 256, 0),
    'rubble': ((1.0, 1.0), 0.95, 0, 512, 256),
    'decal': ((1.0, 1.0), 0.95, 0, 1024, 0),
    'rd_asphalt': ((2.1, 2.1), 0.95, 0, 512, 512),
    'rd_asphalt_old': ((2.5, 2.5), 0.95, 0, 512, 256),
    'rd_gravel': ((2.0, 2.0), 1.0, 0, 512, 512),
    'rd_dirt': ((3.0, 3.0), 1.0, 0, 512, 512),
    'rd_mud': ((2.0, 2.0), 0.55, 0, 512, 256),
    'rd_concrete_slab': ((2.0, 2.0), 0.92, 0, 512, 256),
    'rd_sett': ((1.5, 1.5), 0.85, 0, 512, 256),
    'rd_puddle': ((4.0, 4.0), 0.05, 0, 256, 0),
    'rd_tar': ((2.0, 2.0), 0.93, 0, 1024, 512),
    'rd_paver': ((1.6, 1.6), 0.85, 0, 1024, 512),
    'rd_curb': ((1.0, 1.0), 0.9, 0, 512, 256),
    'st_sign': (None, 0.45, 0, 2048, 0),
    'st_lamp': ((1.0, 1.0), 0.4, 0, 256, 0),
    'rd_stubble': ((2.0, 2.0), 1.0, 0, 512, 256),
    'rd_ploughed': ((2.0, 2.0), 1.0, 0, 512, 256),
    'rd_winter': ((2.0, 2.0), 1.0, 0, 512, 256),
    'st_hay': ((1.0, 1.0), 1.0, 0, 256, 256),
    'st_rust': ((1.0, 1.0), 0.85, 0.3, 256, 256),
    'st_wood': ((1.0, 1.0), 0.88, 0, 256, 256),
    'st_metal': ((1.0, 1.0), 0.55, 0.4, 256, 0),
    'st_concrete': ((2.0, 2.0), 0.9, 0, 256, 256),
    'st_brick': ((1.0, 1.0), 0.9, 0, 256, 256),
    'st_mesh': ((0.5, 0.5), 0.6, 0.5, 256, 0),
    'st_wire': ((1.0, 1.0), 0.7, 0.3, 256, 0),
    'st_film': ((1.0, 1.0), 0.35, 0, 256, 0),
    'st_shrub': ((1.0, 1.0), 0.8, 0, 512, 0),
}
MODE = {'glass': 'blend', 'decal': 'blend', 'st_mesh': 'clip', 'st_film': 'blend', 'st_shrub': 'clip'}
GLASS = ('#7c95a0', 0.32)

k = None                # the module build_k16.py (build_detail.py sets it with `init`)
OUT = None
MEANS = {}
COLOURS = {}            # alias -> (material, linear vertex colour)


def init(k16):
    global k, OUT
    k = k16
    OUT = os.path.join(k.ROOT, 'blender', 'tex', 'detail')
    os.makedirs(OUT, exist_ok=True)
    p = os.path.join(OUT, 'means.json')
    if os.path.exists(p):
        MEANS.update(json.load(open(p, encoding='utf-8')))
    for name, row in MATS.items():
        k.MATDEF['dt_' + name] = ('#ffffff', row[0], row[1], row[2], None, None)
        COLOURS['dt_' + name] = ('dt_' + name, (1.0, 1.0, 1.0))


def alias(mat, colour=None):
    """The name for `Geo.poly` of the material `mat` (without dt_) in the mean colour `colour` (sRGB hex)."""
    if colour is None:
        return 'dt_' + mat
    key = f'dt_{mat}|{colour}'
    if key not in COLOURS:
        t = k.srgb_to_linear(k.rgb(colour)) / np.maximum(np.array(MEANS.get(mat, (0.7, 0.7, 0.7))), 1e-3)
        COLOURS[key] = ('dt_' + mat, tuple(float(v) for v in np.clip(t, 0.0, 1.0)))
        k.MATDEF[key] = k.MATDEF['dt_' + mat]
    return key


# ----------------------------------------------------------------------------- textures

def _lin2srgb(c):
    c = np.clip(c, 0, 1)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - 0.055)


def _photo(pid):
    f = os.path.join(k.PH, 'textures', pid)
    px = k.load_pixels(f + '_diff_1k.jpg')[1][..., :3].copy()
    pn = k.load_pixels(f + '_nor_gl_1k.jpg')[1][..., :3].copy()
    pr = k.load_pixels(f + '_rough_1k.jpg')[1][..., 0]
    pn[..., 2] = np.clip(0.5 * pr / pr.mean(), 0, 1)        # the roughness in blue (k16_nr, autumn.js)
    return px, pn


def _turn(px, pn):
    """The photo turned by 90 degrees (vertical boards -> horizontal boards), with its normals."""
    q, n = np.rot90(px).copy(), np.rot90(pn).copy()
    x, y = n[..., 0].copy(), n[..., 1].copy()
    n[..., 0], n[..., 1] = 1 - y, x             # rot90 of the rows (bottom first) turns the picture clockwise
    return q, n


def _even(px, sigma):
    """The photo without its clouds: the brightness over about `sigma` pixels is the same everywhere."""
    c = k.srgb_to_linear(np.clip(px, 0, 1))
    fy, fx = np.fft.fftfreq(c.shape[0])[:, None], np.fft.fftfreq(c.shape[1])[None]
    b = np.fft.ifft2(np.fft.fft2(c.mean(2)) * np.exp(-2 * (math.pi * sigma) ** 2 * (fx ** 2 + fy ** 2))).real
    return _lin2srgb(c * (b.mean() / np.maximum(b, 1e-3))[..., None])


def _put(T, name, px, pn=None, mode='natural', contrast=1.0, top=0.95, alpha=None, nr=False):
    """neutral: each channel scaled to the same mean, so that a tint gives any colour; natural: the colours of the
    photo. Both are made as bright as the map allows (the vertex colour can only darken)."""
    size, nsize = MATS[name][3], MATS[name][4]
    c = k.srgb_to_linear(np.clip(px, 0, 1))
    mean = c.reshape(-1, 3).mean(0)
    c = mean + (c - mean) * contrast
    if mode == 'neutral':
        c = c / np.maximum(mean, 1e-4) * mean.mean()
        g = c.mean(2, keepdims=True)
        c = g + (c - g) * 0.5
    if mode != 'raw':
        c = c * (top / max(1e-4, np.percentile(c.max(2), 99)))
    c = np.clip(c, 0, 1)
    MEANS[name] = [round(float(v), 4) for v in c.reshape(-1, 3).mean(0)]
    s = _lin2srgb(c)
    if alpha is not None:
        img = np.concatenate([s, alpha[..., None]], 2)
        T[name] = _save_rgba('dt_' + name, img, size)
    else:
        T[name] = k.save_image('dt_' + name, s, jpeg=size)
    if pn is not None and nsize:
        T[name + '_n'] = k.save_image('dt_' + name + '_normal', pn, True, size=nsize)
        T[name + '_nr'] = nr
        MEANS['_nr'] = sorted({*MEANS.get('_nr', ()), name} if nr else {*MEANS.get('_nr', ())} - {name})


def _save_rgba(name, arr, size):
    h, w = arr.shape[:2]
    path = os.path.join(k.TEX_OUT, name + '.png')
    tmp = bpy.data.images.new('_tmp_' + name, w, h, alpha=True)
    tmp.alpha_mode = 'STRAIGHT'
    tmp.pixels.foreach_set(np.clip(arr, 0, 1).astype(np.float32).ravel())
    if size != w:
        tmp.scale(size, size)
    tmp.filepath_raw = path
    tmp.file_format = 'PNG'
    tmp.save()
    bpy.data.images.remove(tmp)
    img = bpy.data.images.load(path)
    img.alpha_mode = 'CHANNEL_PACKED'       # keep the colour under alpha 0: no dark fringe
    return img


def _brick(seed, tone, mortar, courses=12, across=4, dark=0.0, S=1024):
    """Running bond: `across` bricks of 0.25 m and `courses` courses of 65 mm, joints of 10-12 mm. The tone changes from
    brick to brick, not in clouds, and the joints are pale: from 20 m the small mips still show a bond (a photo of 2 m
    loses its joints there and keeps only its tone bands). dark: the part of overburnt bricks."""
    yy, xx = np.mgrid[0:S, 0:S] / S
    r = np.floor(yy * courses).astype(int)
    fy = (yy * courses) % 1
    xs = xx * across + 0.5 * (r % 2)
    ci = np.floor(xs).astype(int) % across
    fx = xs % 1
    j = np.minimum(np.minimum(fx, 1 - fx) * 0.26, np.minimum(fy, 1 - fy) * 0.077)      # metres to the brick edge
    edge = np.clip((j - 0.005) / 0.003, 0, 1)
    rng = k.rng_for(seed)
    shade = rng.random((courses, across))[r, ci]
    f = k.fbm(S, S, 6, 5, seed=seed + ':0')
    g = k.fbm(S, S, 48, 3, seed=seed + ':1')
    t = np.clip(0.45 * shade + 0.35 * f + 0.2 * g, 0, 1)
    c = k.colorize(t, k.rgb(tone[0]), k.rgb(tone[1])) * np.where(rng.random((courses, across))[r, ci] < dark, 0.86, 1.0)[..., None]
    m = k.colorize(g, k.rgb(mortar[0]), k.rgb(mortar[1]))
    c = m * (1 - edge[..., None]) + c * edge[..., None]
    return c, k.height_to_normal(edge * 0.8 + 0.25 * g, 2.2)


def _old_brick(S=1024):
    """Hand-made bricks of about 1890, 2.6 x 2.08 m: no two have one tone (red, orange, burnt violet, grey-green glaze), the edges are
    round and broken, the lime of the joints is washed out."""
    rows, cols = 26, 10
    yy, xx = np.mgrid[0:S, 0:S] / S
    wob = [(k.fbm(S, S, 20, 4, seed=f'dt_old:{q}') - 0.5) for q in range(2)]
    y, x = yy * rows + 0.16 * wob[0], xx * cols + 0.055 * wob[1]
    r = np.floor(y).astype(int) % rows
    x = x + 0.5 * (r % 2)
    c = np.floor(x).astype(int) % cols
    rng = k.rng_for('dt_old')
    size = rng.uniform(0.0, 0.05, (rows, cols, 4))[r, c]
    fx, fy = x % 1, y % 1
    j = np.minimum(np.minimum(fx - size[..., 0], 1 - size[..., 1] - fx) * 0.26, np.minimum(fy - 1.6 * size[..., 2], 1 - 1.6 * size[..., 3] - fy) * 0.08)
    f, g = k.fbm(S, S, 40, 4, seed='dt_old:2'), k.fbm(S, S, 9, 5, seed='dt_old:3')
    edge = np.clip((j - 0.0045 - 0.004 * (f - 0.4)) / 0.005, 0, 1)
    tones = np.array([k.rgb(q) for q in ('#ab6444', '#a55c3f', '#b26b49', '#a0573d', '#b47552', '#96503c', '#a86d53', '#a17a62', '#855345', '#b17e60')])
    pick = rng.choice(len(tones), (rows, cols), p=(0.22, 0.20, 0.16, 0.14, 0.09, 0.06, 0.05, 0.02, 0.03, 0.03))[r, c]
    tones = tones.mean(0) + 0.55 * (tones - tones.mean(0))            # from 20 m the wall has one colour
    tone = tones[pick] * (0.93 + 0.13 * rng.random((rows, cols))[r, c])[..., None]
    pits = np.clip((k.fbm(S, S, 90, 2, seed='dt_old:4') - 0.66) * 6, 0, 1)
    b = tone * (0.90 + 0.20 * f)[..., None] * (1 - 0.30 * pits)[..., None]
    lime = k.colorize(np.clip(0.6 * f + 0.4 * g, 0, 1), k.rgb('#8d7f6c'), k.rgb('#b9ab95'))
    lime = lime * (0.66 + 0.40 * np.clip((g - 0.30) * 2.0, 0, 1))[..., None]                 # deep dark joints where the lime is gone
    out = lime * (1 - edge[..., None]) + b * edge[..., None]
    return np.clip(out, 0, 1), k.height_to_normal(edge * 0.9 + 0.22 * f - 0.4 * pits * edge, 3.0)


def _tar(S=1024):
    """Worn asphalt, 2 m: stones of 4 to 12 mm in a dark binder. Nothing in it is larger than a hand, so it does not show
    where it repeats; cracks, patches and the tracks of the wheels are vertex colours and decals."""
    rng = k.rng_for('dt_tar')
    best, shade = np.zeros((S, S)), np.zeros((S, S))
    ii, jj = np.mgrid[0:S, 0:S]
    for cell, fill, lo, hi in ((7, 0.55, 0.28, 0.46), (4, 0.75, 0.30, 0.50), (3, 0.60, 0.30, 0.50)):       # pixels of 2 mm
        n = S // cell if S % cell == 0 else S // cell + 1
        cs = S / n
        gi, gj = np.floor(ii / cs).astype(int), np.floor(jj / cs).astype(int)
        cx, cy, rad = rng.random((n, n)), rng.random((n, n)), rng.uniform(lo, hi, (n, n))
        on, tone = rng.random((n, n)) < fill, rng.random((n, n))
        for di in (-1, 0, 1):
            for dj in (-1, 0, 1):
                a, b = gi + di, gj + dj
                m, q = a % n, b % n
                d = np.hypot(ii / cs - a - 0.2 - 0.6 * cy[m, q], (jj / cs - b - 0.2 - 0.6 * cx[m, q]) * (0.75 + 0.5 * tone[m, q]))
                h = np.where(on[m, q], np.clip((rad[m, q] - d) / 0.16, 0, 1), 0)
                new = h > best
                best, shade = np.where(new, h, best), np.where(new, tone[m, q], shade)
    f, g = k.fbm(S, S, 24, 4, seed='dt_tar:0'), k.fbm(S, S, 128, 3, seed='dt_tar:1')
    binder = 0.30 + 0.06 * f + 0.07 * g
    stone = 0.37 + 0.20 * shade ** 1.8 + 0.05 * g
    c = binder * (1 - best) + stone * best
    warm = 0.03 * (shade - 0.5) * best
    c = np.stack([c * (1.02 + warm), c, c * (0.97 - warm)], 2)
    return np.clip(c, 0, 1), k.height_to_normal(best ** 0.7 * 0.8 + 0.2 * g, 1.2)


def _pavers(S=1024):
    """Concrete pavers of 0.20 x 0.10 m in herringbone, 1.6 m: each stone has its own tone, the joints hold sand."""
    n = 16                                                     # units of 0.10 m
    X, Y = np.meshgrid((np.arange(S) + 0.5) / S * n, (np.arange(S) + 0.5) / S * n)
    i, j = np.floor(X).astype(int), np.floor(Y).astype(int)
    q = (i - j) % 4                                            # 0, 1: the two halves of a lying stone; 2, 3: of a standing one
    lying = q < 2
    ox, oy = np.where(lying, i - q, i), np.where(lying, j, j - (3 - q))
    fx, fy = X - ox, Y - oy
    w, h = np.where(lying, 2.0, 1.0), np.where(lying, 1.0, 2.0)
    d = np.minimum(np.minimum(fx, w - fx), np.minimum(fy, h - fy)) * 0.1          # metres to the edge of the stone
    rng = k.rng_for('dt_paver')
    tone = rng.random((n, n))[oy % n, ox % n]
    f, g = k.fbm(S, S, 10, 4, seed='dt_paver:0'), k.fbm(S, S, 80, 3, seed='dt_paver:1')
    e = np.clip((d - 0.0025) / 0.003, 0, 1)
    c = (0.62 + 0.20 * tone + 0.10 * f + 0.10 * g) * e + (0.30 + 0.12 * g) * (1 - e)
    height = np.clip(d / 0.009, 0, 1) ** 0.5 * 0.8 + 0.12 * g + 0.10 * tone
    return np.repeat(np.clip(c, 0, 1)[..., None], 3, 2), k.height_to_normal(height, 3.0)


def _curb_stone(S=1024):
    """Curb stones of 1 m, u along them: cast concrete with pores, a dark joint, chipped corners."""
    U, V = np.meshgrid((np.arange(S) + 0.5) / S, (np.arange(S) + 0.5) / S)
    f, g, p = k.fbm(S, S, 5, 5, seed='dt_curb:0'), k.fbm(S, S, 60, 3, seed='dt_curb:1'), k.fbm(S, S, 30, 2, seed='dt_curb:2')
    joint = np.minimum(U, 1 - U)
    e = np.clip((joint - 0.004 - 0.010 * np.clip(f - 0.5, 0, 1)) / 0.004, 0, 1)
    c = (0.70 + 0.16 * (f - 0.5) + 0.14 * (g - 0.5) - 0.18 * (p > 0.72)) * (0.45 + 0.55 * e)
    c = c[..., None] * np.array([1.0, 0.985, 0.95])
    return np.clip(c, 0, 1), k.height_to_normal(0.8 * e + 0.15 * g - 0.2 * (p > 0.72), 2.0)


def _wallpapers(T):
    S = 1024
    u = (np.arange(S) + 0.5) / S
    U, V = np.meshgrid(u, u)
    fib = k.fbm(S, S, 24, 3, aniso=(1, 3), seed='dt_paper:0')
    base = lambda a, b, t: k.colorize(np.clip(t, 0, 1), k.rgb(a), k.rgb(b)) * (0.96 + 0.06 * fib)[..., None]
    # stripes: 6 broad bands with thin gold lines
    s = (U * 6) % 1
    band = ((s > 0.1) & (s < 0.55)).astype(float)
    line = ((np.abs(s - 0.68) < 0.02) | (np.abs(s - 0.97) < 0.02)).astype(float)
    c = k.stain(base('#efe6cf', '#dccfae', band), line, '#a98a4e', 0.7)
    _put(T, 'in_wall_stripe', c)
    # rhombi with a small cross in each
    a, b = (U * 4 + V * 4) % 1, (U * 4 - V * 4) % 1
    d = np.minimum(np.minimum(a, 1 - a), np.minimum(b, 1 - b))
    cross = (np.abs(a - 0.5) + np.abs(b - 0.5) < 0.16).astype(float)
    c = k.stain(base('#ece3cf', '#e0d3b4', d * 2), np.clip(1 - d / 0.035, 0, 1), '#a08a5e', 0.8)
    _put(T, 'in_wall_rhomb', k.stain(c, cross, '#8d5b43', 0.7))
    # flowers: a head of 6 petals with 2 leaves, in a half drop
    c = base('#f0e7d3', '#e6d9bd', fib)
    for (cx, cy, rad, rot, col) in ((0.25, 0.25, 0.085, 0.3, '#b0584f'), (0.75, 0.75, 0.085, 0.9, '#b0584f'), (0.75, 0.25, 0.05, 0.1, '#c08a4a'), (0.25, 0.75, 0.05, 0.6, '#c08a4a')):
        x, y = U - cx, V - cy
        r, th = np.hypot(x, y), np.arctan2(y, x)
        for q in (-1, 1):
            lx, ly = x - q * rad * 1.35, y + rad * 0.75
            e = (lx * math.cos(0.6 * q) + ly * math.sin(0.6 * q)) ** 2 / (rad * 0.75) ** 2 + (-lx * math.sin(0.6 * q) + ly * math.cos(0.6 * q)) ** 2 / (rad * 0.28) ** 2
            c = k.stain(c, np.clip((1 - e) * 6, 0, 1), '#75805a', 0.85)
        pet = rad * (0.72 + 0.28 * np.cos(6 * th + rot * 6))
        c = k.stain(c, np.clip((pet - r) / 0.006, 0, 1), col, 0.85)
        c = k.stain(c, np.clip((rad * 0.3 - r) / 0.006, 0, 1), '#e2c36c', 0.9)
    _put(T, 'in_wall_floral', c)
    # herringbone
    n = 8
    col = np.floor(U * n).astype(int)
    fu = (U * n) % 1
    w = (V * n * 2 + np.where(col % 2 == 0, fu, 1 - fu)) % 1
    c = base('#eae2cc', '#cfc09b', (w < 0.45).astype(float) * 0.8)
    _put(T, 'in_wall_herring', k.stain(c, ((fu < 0.03) | (fu > 0.97)).astype(float), '#a39168', 0.5))


def textures(T):
    """All textures into blender/tex/detail and means.json."""
    old, k.TEX_OUT = k.TEX_OUT, OUT
    try:
        _textures(T)
    finally:
        k.TEX_OUT = old
    json.dump(dict(sorted(MEANS.items())), open(os.path.join(OUT, 'means.json'), 'w'), indent=0)


def _tex(name):
    """A texture of blender/tex that another build script made: colour and normal map."""
    d = os.path.join(k.ROOT, 'blender', 'tex')
    f = next(p for p in (os.path.join(d, name + e) for e in ('.jpg', '.png')) if os.path.exists(p))
    n = next((p for p in (os.path.join(d, name + '_normal' + e) for e in ('.png', '.jpg')) if os.path.exists(p)), None)
    return k.load_pixels(f)[1][..., :3].copy(), k.load_pixels(n)[1][..., :3].copy() if n else None


def _textures(T):
    S = 1024
    ph = lambda name, pid, mode='natural', turn=False, **kw: _put(T, name, *(_turn(*_photo(pid)) if turn else _photo(pid)), mode, nr=True, **kw)
    c, n = _brick('dt_red', ('#8a4430', '#bd6e50'), ('#b3aa9c', '#cfc7ba'), 18, 6, 0.06)
    _put(T, 'ex_brick_red', c, n)
    c, n = _old_brick()
    _put(T, 'ex_brick_old', c, n)
    c, n = _brick('dt_silicate', ('#c9c5b8', '#e6e2d6'), ('#9d998e', '#b3afa3'))
    _put(T, 'ex_brick_silicate', c, n)
    ph('ex_plaster', 'painted_plaster_wall', 'neutral', contrast=0.8)
    ph('ex_plaster_worn', 'rough_plaster_broken', 'neutral', contrast=0.45)
    ph('ex_panel', 'concrete_wall_008', 'neutral')
    px, pn = _photo('brown_planks_03')
    px = _even(px, 70)
    _put(T, 'ex_boards_v', px, pn, 'neutral', contrast=0.8, nr=True)
    _put(T, 'ex_boards_h', *_turn(px, pn), 'neutral', contrast=0.8, nr=True)
    ph('ex_boards_peel', 'weathered_peeling_timber')
    ph('ex_boards_green', 'green_rough_planks')
    ph('ex_log', 'weathered_plank_siding', 'neutral')
    ph('ex_plinth', 'concrete_wall_006', 'neutral', contrast=0.8)
    ph('ex_metal', 'green_metal_rust', 'neutral', contrast=0.7)
    ph('ex_roof_tile', 'ceramic_roof_01')
    ph('ex_roof_metal', 'rusty_corrugated_iron', 'neutral', contrast=0.8)
    c, n = _tex('town_roof_slate')
    _put(T, 'ex_roof_slate', c, n)
    c, n = _tex('town_roof_felt')
    _put(T, 'ex_roof_felt', c, n, top=0.35)
    ph('ex_concrete', 'concrete_floor_worn_001', 'neutral', contrast=0.8)
    # painted wood: near white, fine grain along v
    gr = k.fbm(S, S, 3, 5, aniso=(1, 14), seed='dt_trim:0')
    c, n = k.colorize(gr, k.rgb('#d9d8d2'), k.rgb('#f2f1ec')), k.height_to_normal(gr, 8.0)
    _put(T, 'ex_trim', c, n)
    # --- rooms
    _wallpapers(T)
    ph('in_plaster', 'yellow_plaster', 'neutral', contrast=0.45)
    c, n = _tex('whitewash')
    _put(T, 'in_whitewash', c, n, 'neutral', contrast=0.3)
    c, n = _tex('paint')
    _put(T, 'in_paint', c, n)
    c, n = _tex('tile_wall')
    _put(T, 'in_tile', c, n, 'neutral')
    ph('in_floor_planks', 'brown_planks_03', 'neutral', contrast=0.45)
    ph('in_floor_parquet', 'old_wooden_floor_01', contrast=0.9)
    c, _ = _tex('kitchen_floor')
    _put(T, 'in_floor_lino', c)
    ph('in_floor_lino_brown', 'linoleum_brown')
    ph('in_floor_tile', 'square_tiles')
    ph('in_concrete', 'concrete_floor_worn_001', 'neutral', contrast=0.3)
    _put(T, 'in_wood', k.colorize(gr, k.rgb('#c9c0b0'), k.rgb('#ebe4d6')), mode='neutral')
    c, _ = _tex('furn_veneer')
    _put(T, 'in_wood_dark', c, mode='neutral')
    ii, jj = np.mgrid[0:S, 0:S]
    f = k.fbm(S, S, 8, 4, seed='dt_fabric:0')
    dia = np.abs(((jj / S * 4) % 1) - 0.5) + np.abs(((ii / S * 4) % 1) - 0.5)
    t = np.clip(0.55 + 0.25 * (f - 0.5) + 0.12 * (((ii // 4 + jj // 4) % 2) - 0.5) + 0.05 * (np.abs(dia - 0.33) < 0.06), 0, 1)
    _put(T, 'in_fabric', np.repeat(t[..., None], 3, 2))
    for name in ('carpet', 'carpet_wall'):       # blender/carpets.py
        c, _ = _tex(f'furn_{name}')
        _put(T, f'in_{name}', c)
    br = k.fbm(S, S, 2, 6, aniso=(40, 1), seed='dt_metal:0')
    _put(T, 'in_metal', np.repeat((0.78 + 0.2 * br)[..., None], 3, 2))
    sp = k.fbm(S, S, 5, 4, seed='dt_enamel:0')
    _put(T, 'in_enamel', np.repeat((0.92 + 0.06 * sp)[..., None], 3, 2))
    _put(T, 'in_misc', np.repeat((0.88 + 0.1 * k.fbm(S, S, 32, 3, seed='dt_misc:0'))[..., None], 3, 2))
    # closed curtains seen through the glass: soft vertical folds
    fold = 0.5 + 0.5 * np.sin(jj / S * 2 * math.pi * 5 + 1.2 * np.sin(jj / S * 2 * math.pi * 2))
    _put(T, 'blind', np.repeat((0.55 + 0.35 * fold + 0.06 * f)[..., None], 3, 2))
    px, pn = _photo('rough_plaster_broken')
    bx, _ = _photo('brick_wall_09')
    m = np.clip((k.fbm(S, S, 5, 5, seed='dt_rubble:0') - 0.42) * 8, 0, 1)
    _put(T, 'rubble', bx * m[..., None] + px * (1 - m[..., None]) * 0.8, pn, contrast=1.2, nr=True)
    # --- roads and the street
    ph('rd_asphalt', 'asphalt_01')
    ph('rd_asphalt_old', 'asphalt_02', 'neutral')
    ph('rd_gravel', 'stony_dirt_path', 'neutral', contrast=0.24, top=1.15)          # sand with small stones, not a heap of them
    ph('rd_dirt', 'gravel_road', 'neutral')
    ph('rd_mud', 'gravel_road', 'neutral', contrast=1.3, top=0.5)
    ph('rd_concrete_slab', 'concrete_floor_worn_001', 'neutral')
    ph('rd_sett', 'cobblestone_square', 'neutral')
    c, n = _tar()
    _put(T, 'rd_tar', c, n)
    c, n = _pavers()
    _put(T, 'rd_paver', c, n, 'neutral')
    c, n = _curb_stone()
    _put(T, 'rd_curb', c, n)
    _put(T, 'st_sign', k.load_pixels(os.path.join(OUT, 'signs.png'))[1][..., :3].copy(), mode='raw')
    _put(T, 'st_lamp', np.repeat((0.80 + 0.06 * k.fbm(S, S, 5, 4, seed='dt_lamp:0'))[..., None], 3, 2), mode='raw')
    _put(T, 'rd_puddle', np.repeat((0.16 + 0.05 * k.fbm(S, S, 3, 4, seed='dt_puddle:0'))[..., None], 3, 2) * np.array([1.0, 0.98, 0.92]), mode='raw')
    ph('st_wood', 'brown_planks_03', 'neutral')
    ph('st_metal', 'green_metal_rust', 'neutral', contrast=0.7)
    ph('st_concrete', 'concrete_floor_worn_001', 'neutral')
    ph('st_brick', 'brick_wall_09')
    try:
        from detail_field_props import field_textures
    except ImportError:
        field_textures = dict
    for name, (rgb, height, tile, rough) in field_textures().items():       # crops, hay, rust (detail_field_props.py)
        n, metal = name.removeprefix('k16_').removeprefix('dt_'), MATS.get(name.removeprefix('k16_').removeprefix('dt_'), (0, 0, 0))[2]
        relief = 0.03 if n.startswith('rd_') else 0.01
        MATS[n] = ((tile, tile), rough, metal, *MATS[n][3:])
        _put(T, n, rgb, k.height_to_normal(height, relief / tile * rgb.shape[1]), mode='raw')
    # chain-link: 8 x 8 rhombi of 62 mm, wire of 4 mm
    x, y = (jj + 0.5) / S * 8, (ii + 0.5) / S * 8
    a, b = (x + y) % 1, (x - y) % 1
    d = np.minimum(np.minimum(a, 1 - a), np.minimum(b, 1 - b)) * 62.5 / math.sqrt(2)
    al = np.clip((3.6 - d) / 1.2, 0, 1)
    _put(T, 'st_mesh', np.repeat((0.62 + 0.2 * br)[..., None], 3, 2), alpha=al)
    _put(T, 'st_wire', np.repeat((0.35 + 0.1 * br)[..., None], 3, 2), mode='raw')
    # foil of a greenhouse: milky, clouded, with folds
    fold = np.clip(1 - np.abs(((x * 3 + 2 * br) % 8) - 4) / 0.5, 0, 1)
    _put(T, 'st_film', np.repeat((0.80 + 0.10 * br)[..., None], 3, 2), alpha=np.clip(0.30 + 0.22 * br + 0.12 * fold, 0, 1), mode='raw')


# ----------------------------------------------------------------------------- the atlases of the Poly Haven models

# atlas: {model: (column, row) of a 2 x 2 grid}
ATLAS = {'in_props': {'Television_01': (0, 0), 'wall_clock': (1, 0)},
         'ex_props': {'utility_box_01': (0, 0), 'wooden_bucket_01': (1, 0), 'painted_wooden_bench': (0, 1)},
         'st_shrub': {'shrub_02': None}}


def atlases(T):
    old, k.TEX_OUT = k.TEX_OUT, OUT
    S = 512
    for name, cells in ATLAS.items():
        if None in cells.values():
            m = next(iter(cells))
            d = os.path.join(k.PH, 'models', m, 'textures')
            px = k.load_pixels(os.path.join(d, f'{m}_diff_1k.jpg'))[1][..., :3].copy()
            al = k.load_pixels(alpha_path(m))[1]
            _put(T, name, px, mode='raw', alpha=al[..., 0] if al[..., 3].min() > 0.99 else al[..., 3])
            continue
        C, N = np.full((2 * S, 2 * S, 3), 0.5, np.float32), np.full((2 * S, 2 * S, 3), 0.5, np.float32)
        for m, (cx, cy) in cells.items():
            d = os.path.join(k.PH, 'models', m, 'textures')
            half = lambda f: k.load_pixels(os.path.join(d, f'{m}_{f}_1k.jpg'))[1][..., :3].reshape(S, 2, S, 2, 3).mean((1, 3))
            C[cy * S:cy * S + S, cx * S:cx * S + S] = half('diff')
            n, r = half('nor_gl'), half('arm')[..., 1]
            n[..., 2] = np.clip(0.5 * r / r.mean(), 0, 1)
            N[cy * S:cy * S + S, cx * S:cx * S + S] = n
        _put(T, name, C, N, mode='raw', nr=True)
    k.TEX_OUT = old


def alpha_path(m):
    """The alpha of a Poly Haven plant: a PNG next to the diffuse map (tools/fetch_assets.py)."""
    d = os.path.join(k.PH, 'models', m, 'textures')
    return next(os.path.join(d, f) for f in sorted(os.listdir(d)) if 'alpha' in f or f.endswith('_diff_1k.png'))


# ----------------------------------------------------------------------------- materials

def load(T):
    """The textures that a former run of --parts wrote."""
    for name, row in MATS.items():
        for key, f in ((name, f'dt_{name}'), (name + '_n', f'dt_{name}_normal')):
            p = next((q for q in (os.path.join(OUT, f + e) for e in ('.jpg', '.png')) if os.path.exists(q)), None)
            if p:
                T[key] = bpy.data.images.load(p, check_existing=True)
                if key.endswith('_n'):
                    T[key].colorspace_settings.name = 'Non-Color'
                    T[name + '_nr'] = name in MEANS.get('_nr', ())
                elif name in MODE:
                    T[key].alpha_mode = 'CHANNEL_PACKED'


def materials(T, names=None, vertex=False):
    """name (dt_...) -> material `k16_dt_...` with its maps from T; without T a bare material (the client takes the
    material of detail_parts.glb). `vertex`: the vertex colour in the shader (renders only)."""
    out = {}
    for name, (tile, rough, metal, _, _) in MATS.items():
        if names is not None and 'dt_' + name not in names:
            continue
        m = bpy.data.materials.new('k16_dt_' + name)
        m.use_nodes = True
        nt = m.node_tree
        bsdf = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED')
        bsdf.inputs['Roughness'].default_value = rough
        bsdf.inputs['Metallic'].default_value = metal
        m.use_backface_culling = False
        mode = MODE.get(name)
        img = T.get(name)
        if name == 'glass':
            bsdf.inputs['Base Color'].default_value = (*k.srgb_to_linear(k.rgb(GLASS[0])), 1.0)
            bsdf.inputs['Alpha'].default_value = GLASS[1]
        elif img is not None:
            tn = nt.nodes.new('ShaderNodeTexImage')
            tn.image = img
            src = tn.outputs['Color']
            if vertex:
                vc = nt.nodes.new('ShaderNodeVertexColor')
                vc.layer_name = 'Col'
                mix = nt.nodes.new('ShaderNodeMix')
                mix.data_type, mix.blend_type = 'RGBA', 'MULTIPLY'
                mix.inputs['Factor'].default_value = 1.0
                a, b = [s for s in mix.inputs if s.type == 'RGBA'][:2]
                nt.links.new(src, a)
                nt.links.new(vc.outputs['Color'], b)
                src = next(s for s in mix.outputs if s.type == 'RGBA')
            nt.links.new(src, bsdf.inputs['Base Color'])
            if mode == 'clip':
                cut = nt.nodes.new('ShaderNodeMath')
                cut.operation = 'ROUND'             # glTF alphaMode MASK (make_materials of build_k16.py)
                nt.links.new(tn.outputs['Alpha'], cut.inputs[0])
                nt.links.new(cut.outputs['Value'], bsdf.inputs['Alpha'])
            elif mode == 'blend':
                nt.links.new(tn.outputs['Alpha'], bsdf.inputs['Alpha'])
            nimg = T.get(name + '_n')
            if nimg is not None:
                tn = nt.nodes.new('ShaderNodeTexImage')
                tn.image = nimg
                nm = nt.nodes.new('ShaderNodeNormalMap')
                nt.links.new(tn.outputs['Color'], nm.inputs['Color'])
                if vertex and T.get(name + '_nr'):          # the blue channel is the roughness: the game rebuilds z
                    sep, com = nt.nodes.new('ShaderNodeSeparateColor'), nt.nodes.new('ShaderNodeCombineColor')
                    nt.links.new(tn.outputs['Color'], sep.inputs['Color'])
                    for c in ('Red', 'Green'):
                        nt.links.new(sep.outputs[c], com.inputs[c])
                    com.inputs['Blue'].default_value = 1.0
                    nt.links.new(com.outputs['Color'], nm.inputs['Color'])
                nt.links.new(nm.outputs['Normal'], bsdf.inputs['Normal'])
                if T.get(name + '_nr'):
                    m['k16_nr'] = 1
        if mode:
            m.surface_render_method = 'DITHERED' if mode == 'clip' else 'BLENDED'
        out['dt_' + name] = m
    return out
