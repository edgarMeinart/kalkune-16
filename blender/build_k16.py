"""Build Kalkūnes iela 16 in Blender from data/plan.json and export the game assets.

Run inside Blender: through Blender MCP (execute_blender_code with
`exec(open(path).read(), {'__file__': path, '__name__': '__main__'})`) or headless with
`blender -b -P blender/build_k16.py`.

Outputs:
  web/public/k16.glb        building, ground, doors (glTF, Y up)
  web/public/k16_meta.json  rooms, apartments, plan lines for the minimap, ladder zones, spawn

Blender axes: X along the building (0..64 m, sections A B C D left to right from the entrance side),
Y = -plan_y (the entrance facade is at Y = 0, the rear facade at Y = -9.8), Z up.
"""
import bpy, json, math, os, random, re, zlib
from collections import defaultdict
from mathutils import Euler, Matrix, Vector
import numpy as np
import importlib.util, types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLAN = json.load(open(os.path.join(ROOT, 'data', 'plan.json'), encoding='utf-8'))
SRC_TEX = os.path.join(ROOT, 'data', 'tex')
PH = os.path.join(ROOT, 'data', 'polyhaven')     # Poly Haven assets (CC0), from tools/fetch_assets.py
TEX_OUT = os.path.join(ROOT, 'blender', 'tex')
PUB = os.path.join(ROOT, 'web', 'public')
RAW = os.path.join(ROOT, 'data', 'glb')          # raw GLBs (not in git); tools/pack_glb.sh writes the game GLBs
os.makedirs(TEX_OUT, exist_ok=True)
os.makedirs(PUB, exist_ok=True)

EL = PLAN['elevations']
LEVELS = ['B1', 'F1', 'F2', 'F3', 'F4', 'F5', 'AT']
FLOORS = ['F1', 'F2', 'F3', 'F4', 'F5']
FH = 2.8           # floor to floor
SLAB = 0.22        # floor slab thickness
LEN, DEPTH = 64.0, 9.8
SECTIONS = {'A': (0.0, 1, 'A'), 'B': (16.0, 1, 'B'), 'C': (48.0, -1, 'B'), 'D': (64.0, -1, 'A')}
ROOF_EDGE, ROOF_MID, ROOF_T, PARAPET = EL['roof_edge'], EL['roof_mid'], 0.25, EL['parapet']
STAIR_X = (6.4, 9.6)
BAND_L, BAND_R = (6.54, 7.74), (8.26, 9.46)   # flight bands of an A-type stair
Y_MID0, Y_MID1, Y_MAIN = 0.15, 1.32, 3.56       # landings (sheet 09)
WIN_SILL, WIN_HEAD, BDOOR_SILL = 0.87, 2.27, 0.10   # sheet 10, relative to the floor
DOOR_H = 2.05
ROOM_TYPES = {'Кухня', 'Площадка', 'Проход', 'Тех.', 'Сети', 'Спуск'}
APT_RE = re.compile(r'^([A-D])-(F\d)-([LMR])$')

# ----------------------------------------------------------------------------- textures

RNG = np.random.default_rng(1616)      # the turns of the Poly Haven models at the entrances (entrance_yard) only


def rng_for(seed):
    """The random numbers of one texture: the same for each build, whatever other textures are made before it."""
    return np.random.default_rng(zlib.crc32(seed.encode()))


def noise(h, w, gh, gw, rng):
    """Tileable value noise, gh x gw lattice."""
    g = rng.random((gh, gw))
    ys, xs = np.arange(h) * gh / h, np.arange(w) * gw / w
    y0, x0 = ys.astype(int), xs.astype(int)
    fy, fx = ys - y0, xs - x0
    fy, fx = (fy * fy * (3 - 2 * fy))[:, None], (fx * fx * (3 - 2 * fx))[None, :]
    y1, x1 = (y0 + 1) % gh, (x0 + 1) % gw
    a, b, c, d = g[np.ix_(y0, x0)], g[np.ix_(y0, x1)], g[np.ix_(y1, x0)], g[np.ix_(y1, x1)]
    return (a * (1 - fx) + b * fx) * (1 - fy) + (c * (1 - fx) + d * fx) * fy


def fbm(h, w, base=4, octaves=5, aniso=(1, 1), *, seed):
    """Fractal value noise. seed: '<texture name>:<n>', n = the order of the call in the block of that texture."""
    rng = rng_for(seed)
    out, amp, tot = np.zeros((h, w)), 1.0, 0.0
    for o in range(octaves):
        n = base * 2 ** o
        out += amp * noise(h, w, max(1, n * aniso[0]), max(1, n * aniso[1]), rng)
        tot += amp
        amp *= 0.5
    return out / tot


def rgb(c):
    return np.array([int(c[i:i + 2], 16) / 255 for i in (1, 3, 5)])


def colorize(t, c0, c1):
    return c0[None, None, :] * (1 - t[..., None]) + c1[None, None, :] * t[..., None]


def load_pixels(path):
    img = bpy.data.images.load(path, check_existing=True)
    w, h = img.size
    a = np.empty(w * h * 4, np.float32)
    img.pixels.foreach_get(a)
    return img, a.reshape(h, w, 4)


def save_image(name, arr, noncolor=False, jpeg=None, size=None):
    """Write a texture to blender/tex and load it. jpeg: a photo texture, saved as JPEG of jpeg x jpeg pixels;
    size: a PNG scaled to size x size pixels."""
    h, w = arr.shape[:2]
    if arr.shape[2] == 3:
        arr = np.concatenate([arr, np.ones((h, w, 1))], 2)
    ext = '.jpg' if jpeg else '.png'
    path = os.path.join(TEX_OUT, name + ext)
    tmp = bpy.data.images.new('_tmp_' + name, w, h, alpha=False)
    tmp.pixels.foreach_set(np.clip(arr, 0, 1).astype(np.float32).ravel())
    tmp.filepath_raw = path
    if jpeg:
        if jpeg != w:
            tmp.scale(jpeg, jpeg)
        tmp.file_format = 'JPEG'
        tmp.save(quality=86)
    else:
        if size and (size, size) != (w, h):
            tmp.scale(size, size)
        tmp.file_format = 'PNG'
        tmp.save()
    bpy.data.images.remove(tmp)
    old = bpy.data.images.get(name + ext)
    if old:
        bpy.data.images.remove(old)
    img = bpy.data.images.load(path)
    if noncolor:
        img.colorspace_settings.name = 'Non-Color'
    return img


def height_to_normal(hm, strength):
    dx = (np.roll(hm, -1, 1) - np.roll(hm, 1, 1)) * 0.5 * strength
    dy = (np.roll(hm, -1, 0) - np.roll(hm, 1, 0)) * 0.5 * strength
    n = np.dstack([-dx, -dy, np.ones_like(hm)])
    n /= np.linalg.norm(n, axis=2, keepdims=True)
    return n * 0.5 + 0.5


def grid_lines(h, w, nx, ny, width):
    yy, xx = np.mgrid[0:h, 0:w]
    gx = (xx % (w / nx)) < width
    gy = (yy % (h / ny)) < width
    return gx | gy


def stain(c, mask, colour, k=1.0):
    """Blends colour into the image c where mask (0..1) is set."""
    m = np.clip(mask, 0, 1)[..., None] * k
    return c * (1 - m) + rgb(colour)[None, None, :] * m


def discs(h, w, rng, n, r0, r1, y0, y1, ph, pw):
    """n soft discs with radii r0..r1 m (pw x ph px per m), centres at heights y0..y1 m: a 0..1 mask (max) and a hard
    0/1 mask (the inside of the discs). The discs wrap round the tile along x."""
    soft, hard = np.zeros((h, w)), np.zeros((h, w), bool)
    for _ in range(n):
        r, cx, cy = rng.uniform(r0, r1), rng.random() * w, rng.uniform(y0, y1) * ph
        rx, ry = r * pw, r * ph
        ys = np.arange(max(0, int(cy - ry) - 1), min(h, int(cy + ry) + 2))
        xs = np.arange(int(cx - rx) - 1, int(cx + rx) + 2)
        d = np.sqrt(((xs[None, :] - cx) / rx) ** 2 + ((ys[:, None] - cy) / ry) ** 2)
        xi = xs % w
        soft[np.ix_(ys, xi)] = np.maximum(soft[np.ix_(ys, xi)], np.clip(1 - d, 0, 1))
        hard[np.ix_(ys, xi)] |= d < 1
    return soft, hard


def strokes(h, w, rng, paths, width):
    """A 0/1 mask of polylines (lists of (x px, y px)) of `width` px."""
    out = np.zeros((h, w), bool)
    for pts in paths:
        for (xa, ya), (xb, yb) in zip(pts, pts[1:]):
            n = int(max(abs(xb - xa), abs(yb - ya))) + 1
            for s in np.linspace(0, 1, n):
                x, y = int(xa + (xb - xa) * s), int(ya + (yb - ya) * s)
                out[max(0, y - width // 2):y + width - width // 2, max(0, x - width // 2):x + width - width // 2] = True
    return out


def aged_screens(source, height):
    """Eight finishes over the sheet 12 pattern. View 9 shows streaks under the rail,
    flaked grey patches and ochre rust concentrated near the fixings. Each half of a
    balcony samples one tile of the same colour and normal atlases."""
    h, w = 128, 256
    y, x = np.mgrid[0:h, 0:w]
    sample = y * source.shape[0] // h, x * source.shape[1] // w
    x, y = x / w, y / h
    colours = np.empty((4 * h, 2 * w, 3))
    normals = np.empty_like(colours)
    for i, wear in enumerate((0.93, 1, 0.35, 0.67, 0.88, 0.54, 0.25, 0.78)):
        name = f'screen_{i}'
        rng = rng_for(name)
        grain = rng.normal(0, 0.045, x.shape)
        patch = fbm(h, w, 5, 5, (1, 2), seed=name + '_peel') + grain
        drip = fbm(h, w, 3, 5, (1, 11), seed=name + '_drip')
        drip = np.clip((drip - 0.34) * 2.7 + 0.38 * (y - 0.5), 0, 1)
        peel = np.clip((patch + 0.13 * drip - 0.66) * 12, 0, 1)
        rust = sum(np.exp(-((x - a) / (0.025 + 0.033 * y)) ** 2) for a in (0.25, 0.7, 0.985))
        rust = np.clip(1.35 * rust * y ** 2 + 4.1 * (patch - 0.67) - 0.19, 0, 1)
        c = source[sample][..., :3] * (1.05 + grain[..., None])
        c = stain(c, drip, '#38372f', 0.56 * wear)
        c = stain(c, peel, '#605e50', 0.79 * wear)
        c = stain(c, np.clip((0.26 - patch) * 11, 0, 1), '#f5f2e7', wear)
        c = stain(c, rust, '#934919', 0.92 * wear)
        tile = np.s_[(i // 2) * h:(i // 2 + 1) * h, (i % 2) * w:(i % 2 + 1) * w]
        colours[tile] = c
        normals[tile] = height_to_normal(height[sample] + wear * (grain - 0.12 * peel), 2.2)
    return save_image('aged_screen', colours), save_image('aged_screen_normal', normals, True)


def make_textures():
    T = {}
    # --- the pairs of sheet 12, used as they are (colour sRGB, height -> normal map). The street doors of sheet 12
    # are replaced by the owner's photo (PHOTO_TEX).
    strength = {'stone': 6.0, 'insert': 10.0, 'screen': 3.0, 'canopy': 4.0}
    for name in ['stone', 'insert', 'screen', 'stair_window', 'canopy']:
        cimg = bpy.data.images.load(os.path.join(SRC_TEX, f'{name}_color.png'), check_existing=True)
        T[name] = cimg
        if name in strength:
            _, hp = load_pixels(os.path.join(SRC_TEX, f'{name}_height.png'))
            T[name + '_n'] = save_image(f'{name}_normal', height_to_normal(hp[..., 0], strength[name]), True)
            if name == 'screen':
                _, pixels = load_pixels(cimg.filepath)
                T['aged_screen'], T['aged_screen_n'] = aged_screens(pixels, hp[..., 0])
    # --- photo textures for the entrance and the site, chosen and tinted after the owner's photo of an entrance. The
    # normal map has the roughness of the photo in its blue channel (mean 0.5; the game rebuilds z, autumn.js K16_NR).
    for key, pid, tint, size in PHOTO_TEX:
        _, px = load_pixels(os.path.join(PH, 'textures', f'{pid}_diff_1k.jpg'))
        T[key] = save_image(key, px[..., :3] * np.array(tint)[None, None, :], jpeg=size)
        _, pn = load_pixels(os.path.join(PH, 'textures', f'{pid}_nor_gl_1k.jpg'))
        _, pr = load_pixels(os.path.join(PH, 'textures', f'{pid}_rough_1k.jpg'))
        pn = pn[..., :3].copy()
        pn[..., 2] = np.clip(0.5 * pr[..., 0] / pr[..., 0].mean(), 0, 1)
        T[key + '_n'] = save_image(key + '_normal', pn, True, size=size)
    S = 512
    yy, xx = np.mgrid[0:S, 0:S]

    def with_normal(name, colour, height, s):
        T[name] = save_image(name, colour)
        T[name + '_n'] = save_image(name + '_normal', height_to_normal(height, s), True)

    # --- interior and site materials, procedural
    # paint: one grey texture for the low-contrast paints, 1024 px over 2 m; the colour of each material is its
    # k16_tint (TINT)
    PS = 1024
    fp = fbm(PS, PS, 2, 6, seed='paint:0')
    with_normal('paint', np.repeat((0.9 + 0.1 * fp)[..., None], 3, 2), fp, 20.0)
    # parquet: 16 rows of 0.1 m over a tile of 1.6 m, 2-4 boards in a row; the board ends wrap round the tile, so that
    # its edge is no seam
    S2, rows = 1024, 16
    rh = S2 // rows
    rng = rng_for('parquet')
    xs = np.arange(S2)
    n = rng.integers(2, 5, rows)
    board = np.empty((S2, S2), int)
    seam = (np.arange(S2)[:, None] % rh < 2) & np.ones((1, S2), bool)
    for r in range(rows):
        c = np.sort(rng.choice(S2, n[r], replace=False))
        b = np.searchsorted(c, xs, side='right') % n[r]
        d = np.abs((xs[:, None] - c[None, :] + S2 // 2) % S2 - S2 // 2).min(1)
        board[r * rh:(r + 1) * rh] = b + r * 4
        seam[r * rh:(r + 1) * rh] |= (d < 2)[None, :]
    tone = rng.random(rows * 4)[board]
    grain = fbm(S2, S2, 3, 5, aniso=(8, 1), seed='parquet:0')
    par = colorize(0.25 + 0.45 * tone + 0.3 * grain, rgb('#6e4523'), rgb('#b47c48'))
    par[seam] *= 0.55
    with_normal('parquet', par, 0.35 * grain - seam, 3.0)
    lf = 0.6 * fbm(S, S, 6, 4, seed='linoleum:0') + 0.4 * fbm(S, S, 32, 2, seed='linoleum:1')
    with_normal('linoleum', colorize(lf, rgb('#8a6a4a'), rgb('#b39270')), lf, 20.0)
    chk = (((xx // (S // 4)) + (yy // (S // 4))) % 2).astype(float)
    kf = fbm(S, S, 8, 4, seed='kitchen_floor:0')
    with_normal('kitchen_floor', colorize(0.75 * chk + 0.25 * kf, rgb('#7d5a3c'), rgb('#d8c7a3')), kf, 6.0)
    tile_tone = rng_for('tile_floor').random((5, 5))[(yy * 5 // S), (xx * 5 // S)]
    tff = fbm(S, S, 16, 3, seed='tile_floor:0')
    tf = colorize(0.6 * tile_tone + 0.4 * tff, rgb('#8b4a33'), rgb('#b0694b'))
    tf[grid_lines(S, S, 5, 5, 3)] = rgb('#5a524a')
    with_normal('tile_floor', tf, 0.15 * tff - grid_lines(S, S, 5, 5, 3), 6.0)
    twf = fbm(S, S, 4, 3, seed='tile_wall:0')
    tw = colorize(0.3 * rng_for('tile_wall').random((4, 4))[(yy * 4 // S), (xx * 4 // S)] + 0.7 * twf, rgb('#c9dbe0'), rgb('#eef3f2'))
    tw[grid_lines(S, S, 4, 4, 3)] = rgb('#9fa7a6')
    with_normal('tile_wall', tw, 0.15 * twf - grid_lines(S, S, 4, 4, 3), 6.0)
    # wallpaper: cream with vertical stripes and a small repeated motif
    fw = fbm(S, S, 2, 6, seed='wallpaper:0')
    stripe = (np.sin(xx / S * 2 * math.pi * 6) > 0.85).astype(float)
    dots = ((((xx + (yy // 64 % 2) * 32) % 64 - 32) ** 2 + ((yy % 64) - 32) ** 2) < 60).astype(float)
    with_normal('wallpaper', colorize(0.15 * fw + 0.45 * stripe + 0.6 * dots, rgb('#e8dcc0'), rgb('#b9a27a')),
                0.45 * stripe + 0.6 * dots + 0.15 * fw, 8.0)
    fh = fbm(S, S, 2, 6, seed='wallpaper_hall:0')
    band = 0.5 + 0.5 * np.sin(xx / S * 2 * math.pi * 4)
    with_normal('wallpaper_hall', colorize(0.35 * fh + 0.25 * band, rgb('#d9ccad'), rgb('#b8a37f')), 0.35 * fh + 0.25 * band, 8.0)
    stair_textures(T)
    WS = 1024
    ww = 0.7 * fbm(WS, WS, 2, 6, seed='whitewash:0') + 0.3 * fbm(WS, WS, 24, 3, seed='whitewash:1')
    with_normal('whitewash', colorize(ww, rgb('#9d9a92'), rgb('#d4d2ca')), ww, 20.0)
    bd = ((xx // (S // 8)) * 31 % 7) / 7.0
    gb = fbm(S, S, 2, 5, aniso=(1, 10), seed='boards:0')
    boards = colorize(0.5 * bd + 0.5 * gb, rgb('#5e5242'), rgb('#9a8a70'))
    joint = (xx % (S // 8)) < 3
    boards[joint] *= 0.5
    with_normal('boards', boards, 0.5 * gb - joint, 4.0)
    rf = fbm(S, S, 8, 5, seed='roof:0')
    with_normal('roof', colorize(rf, rgb('#3b3d40'), rgb('#5a5c5f')), rf, 20.0)
    inf = fbm(S, S, 6, 6, aniso=(1, 6), seed='insulation:0')
    with_normal('insulation', colorize(inf, rgb('#b7a46a'), rgb('#e0cf95')), inf, 20.0)
    # petals of the balcony flowers: a palette of 5 colours (PETALS), one 8 px column each, read with Closest
    pal = np.ones((8, 64, 3))
    for i, c in enumerate(PETAL_RGB):
        pal[:, i * 8:(i + 1) * 8] = rgb(c)
    T['petals'] = save_image('petals', pal)
    # flat entrance doors: dark burgundy-brown leatherette (dermantin) over 0.8 x 2.0 m ('fit'), quilted in diamonds
    # of 0.16 m with a brass nail at each corner
    DH, DW = 512, 256
    y, x = np.mgrid[0:DH, 0:DW]
    ym, xm = y / DH * 2.0, x / DW * 0.8
    a, b = (xm + ym) / 0.16, (xm - ym) / 0.16
    da, db = np.abs(a - np.round(a)), np.abs(b - np.round(b))
    nail = np.sqrt(da ** 2 + db ** 2) * 0.16 / math.sqrt(2)     # metres to the nearest nail
    seam_d = np.minimum(da, db) * 0.16 / math.sqrt(2)           # metres to the nearest quilting line
    lf = fbm(DH, DW, 6, 5, seed='door_leather:0')
    puff = np.clip(seam_d / 0.04, 0, 1) ** 0.5
    dl = colorize(0.6 * puff + 0.25 * lf, rgb('#2e1712'), rgb('#5e3328'))
    dl = stain(dl, (nail < 0.006).astype(float), '#b18a3e')
    T['door_leather'] = save_image('door_leather', dl)
    FURN.textures(types.SimpleNamespace(**globals()), T)
    return T


def stair_textures(T):
    """The stair halls (E-B1): the wall paint with grime, the terrazzo with wear, the ceiling with soot."""
    # wall: 2048 px over 4.0 m (x) and FH (y, row 0 = floor). Oil paint up to 1.5 m, a dark line, whitewash above;
    # scuffs and shoe marks at the floor, a greasy band of hands, paint chips, damp tide marks and soot above, scribbles
    H = W = 2048
    ph, pw = H / FH, W / 4.0                                   # px per metre
    rng = rng_for('stairpaint')
    z = (np.arange(H) / ph)[:, None] * np.ones((1, W))
    nf = fbm(H, W, 4, 4, seed='stairpaint:0')
    low = z < 1.5
    sp = np.where(low[..., None], colorize(nf, rgb('#4f7c78'), rgb('#5f8d88')), colorize(nf, rgb('#dad8cf'), rgb('#ecebe4')))
    # 2. floor scuffs 0-0.12 m and 40 black shoe marks
    sc = fbm(H, W, 6, 4, aniso=(1, 3), seed='stairpaint:1')
    scuff = np.minimum(1.0, 0.55 + 0.2 * sc + np.clip((z - 0.08) / 0.04, 0, 1))      # 0.55-0.75, fades out at 0.12 m
    sp *= np.where(z < 0.12, scuff, 1.0)[..., None]
    paths = []
    for _ in range(40):
        x0, y0, ln = rng.random() * W, rng.uniform(0.02, 0.35) * ph, rng.uniform(0.02, 0.12) * pw
        slope = rng.uniform(-0.25, 0.25)
        paths.append([(x0, y0), (min(W - 1, x0 + ln), y0 + ln * slope * ph / pw)])
    sp = stain(sp, strokes(H, W, rng, paths, 3).astype(float), '#1c1a18', 0.8)
    # 3. greasy band of hands 0.9-1.4 m
    hf = fbm(H, W, 3, 4, aniso=(1, 6), seed='stairpaint:2')
    band = np.clip(1 - np.abs(z - 1.15) / 0.25, 0, 1) ** 0.7
    sp *= (1 - band * (0.08 + 0.1 * hf))[..., None]
    # 4. 60 paint chips 0.1-1.45 m: the old paint under the oil paint
    chips = np.zeros((H, W), bool)
    for colour in ('#cfc8b8', '#8d8a84'):
        _, hard = discs(H, W, rng, 30, 0.005, 0.03, 0.1, 1.45, ph, pw)
        sp[hard] = rgb(colour)
        chips |= hard
    # 5. damp tide marks on the whitewash (15 % cover), with a darker rim; soot at 2.3-2.8 m
    tf = fbm(H, W, 2, 5, seed='stairpaint:3')
    th = np.quantile(tf, 0.85)
    up = z > 1.52
    sp = stain(sp, ((tf > th) & up) * 0.45, '#b8ad8f')
    sp = stain(sp, ((np.abs(tf - th) < 0.006) & up) * 0.6, '#8f845f')
    sp *= np.where(z > 2.3, 1 - 0.15 * np.clip((z - 2.3) / 0.3, 0, 1), 1.0)[..., None]
    # fine dark cracks in the whitewash
    cf = fbm(H, W, 8, 5, seed='stairpaint:4')
    sp *= np.where(up & (np.abs(cf - 0.5) < 0.0035), 0.8, 1.0)[..., None]
    sp[(z > 1.5) & (z < 1.52)] = rgb('#2f3b3a')
    # 6. 4 scribbles at 0.9-1.6 m
    for i in range(4):
        x, y = rng.random() * (W - 300), rng.uniform(0.9, 1.5) * ph
        pts = [(x, y)]
        for _ in range(30):
            x, y = x + rng.uniform(2, 10), np.clip(y + rng.uniform(-12, 12), 0.9 * ph, 1.6 * ph)
            pts.append((x, y))
        sp = stain(sp, strokes(H, W, rng, [pts], 3).astype(float), ('#2f3b3a', '#6a2a22')[i % 2], 0.85)
    T['stairpaint'] = save_image('stairpaint', sp)
    T['stairpaint_n'] = save_image('stairpaint_normal', height_to_normal(nf - 0.3 * chips, 20.0), True)
    # terrazzo: low-frequency dirt, darker where people walk, burn dots
    S = 512
    rng = rng_for('terrazzo')
    spk = (rng.random((S, S)) > 0.985).astype(float)
    f16 = fbm(S, S, 16, 3, seed='terrazzo:0')
    terr = colorize(0.6 * f16, rgb('#8f8a82'), rgb('#b9b4aa'))
    terr[spk > 0] = rgb('#3c3a37')
    terr[(rng.random((S, S)) > 0.99)] = rgb('#d8d2c4')
    terr *= (0.8 + 0.2 * fbm(S, S, 2, 4, seed='terrazzo:1'))[..., None]
    terr *= (1 - 0.12 * np.clip((fbm(S, S, 1, 4, seed='terrazzo:2') - 0.4) * 3, 0, 1))[..., None]
    terr = stain(terr, (rng.random((S, S)) > 0.997).astype(float), '#1e1b18', 0.85)
    T['terrazzo'] = save_image('terrazzo', terr)
    T['terrazzo_n'] = save_image('terrazzo_normal', height_to_normal(0.6 * f16 + 0.4 * spk, 10.0), True)
    # ceiling of the stair halls: whitewash with soot spots of burnt matches and damp stains, 1024 px over 2 m
    C = 1024
    rng = rng_for('stair_ceiling')
    ce = colorize(fbm(C, C, 2, 6, seed='stair_ceiling:0'), rgb('#c9c6bd'), rgb('#e2e0d8'))
    df = fbm(C, C, 2, 5, seed='stair_ceiling:1')
    ce = stain(ce, np.clip((df - 0.62) * 6, 0, 1) * 0.5, '#b8ad8f')
    soft, _ = discs(C, C, rng, 30, 0.01, 0.03, 0.0, 2.0, C / 2, C / 2)
    ce *= (1 - 0.7 * soft ** 0.6)[..., None]
    T['stair_ceiling'] = save_image('stair_ceiling', ce)


# key, Poly Haven texture (tools/fetch_assets.py), colour factor (sRGB), JPEG size of the colour map
PHOTO_TEX = [
    ('brick', 'brick_wall_09', (1.10, 0.90, 0.76), 1024),          # orange brick round the street doors
    ('door_planks', 'white_planks_clean', (0.86, 0.76, 0.58), 1024),  # beige paint of the board doors
    ('porch', 'concrete_floor_worn_001', (1.0, 1.0, 1.0), 1024),
    ('moss', 'concrete_moss', (0.95, 0.97, 0.92), 1024),
    ('asphalt', 'asphalt_01', (0.90, 0.93, 1.0), 1024),
    ('curb', 'brushed_concrete', (1.0, 1.0, 1.0), 1024),
    ('bench_wood', 'rough_pine_door', (0.95, 0.52, 0.45), 1024),    # red-brown paint of the bench boards
    ('grass', 'leafy_grass', (0.9, 1.06, 0.82), 1024),            # greener, as the lawn in the photo
    ('dirt', 'stony_dirt_path', (1.5, 1.55, 1.65), 1024),         # the dirt track to the water tower: grey-brown
]
NR_KEYS = {key + '_n' for key, *_ in PHOTO_TEX}      # normal maps with the roughness in blue (material extra k16_nr)
PETAL_RGB = ('#7a3c9e', '#54389a', '#b52f78', '#de82b2', '#ebe7ee')     # the colours of PETALS, in this order

# ----------------------------------------------------------------------------- materials

# name: (texture key or hex colour, uv tile (m) or 'fit', roughness, metallic, normal key, alpha)
MATDEF = {
    'stone': ('stone', (1.35, 1.35), 0.9, 0, 'stone_n', None),
    'plinth': ('canopy', (2.0, 2.0), 0.9, 0, 'canopy_n', None),
    'concrete': ('canopy', (2.5, 2.5), 0.9, 0, 'canopy_n', None),
    'insert': ('insert', 'fit', 0.85, 0, 'insert_n', None),
    'screen': ('screen', 'fit', 0.8, 0, 'screen_n', None),
    'aged_screen': ('aged_screen', 'panel', 0.86, 0, 'aged_screen_n', None),
    'brick': ('brick', (2.0, 2.0), 0.85, 0, 'brick_n', None),
    'door_planks': ('door_planks', (2.6, 2.6), 0.6, 0, 'door_planks_n', None),
    'porch': ('porch', (3.0, 3.0), 0.85, 0, 'porch_n', None),
    'moss': ('moss', (2.0, 2.0), 0.95, 0, 'moss_n', None),
    'curb': ('curb', (2.5, 2.5), 0.9, 0, 'curb_n', None),
    'bench_wood': ('bench_wood', (1.2, 1.2), 0.7, 0, 'bench_wood_n', None),
    'galvanized': ('#a4a9ab', None, 0.45, 0.65, None, None),
    'grate': ('#25282a', None, 0.55, 0.7, None, None),
    'mat': ('#3a332c', None, 0.95, 0, None, None),
    'sign': ('#20262b', None, 0.4, 0.3, None, None),
    'stair_glass': ('stair_window', 'fit', 0.1, 0, None, 0.55),
    'glass': ('#7c95a0', None, 0.05, 0, None, 0.32),
    'seam': ('#e3ded2', None, 0.8, 0, None, None),
    'frame': ('#eeeeea', None, 0.5, 0, None, None),
    'sash': ('#eeeeea', None, 0.5, 0, None, None),            # the sashes of the windows: hidden far away (main.js SMALL)
    'planter': ('#a9532f', None, 0.8, 0, None, None),         # terracotta flower boxes on the balcony rails
    'soil': ('#2d231b', None, 1.0, 0, None, None),
    'leaf': ('#46622f', None, 0.7, 0, None, None),
    'petal': ('petals', None, 0.6, 0, None, None),            # palette texture; blossom() sets the uv of the colour
    'drip': ('#3c4144', None, 0.5, 0.6, None, None),
    'metal_dark': ('#2e3235', None, 0.5, 0.6, None, None),
    'handrail': ('#5a3a22', None, 0.5, 0, None, None),
    'flashing': ('#5d6266', None, 0.6, 0.4, None, None),
    'vent': ('#9b5a3f', None, 0.7, 0.2, None, None),
    'basement_glass': ('#25292b', None, 0.3, 0, None, None),
    'door_white': ('#e6e2d8', None, 0.5, 0, None, None),
    'door_apartment': ('#5b3a28', None, 0.55, 0, None, None),
    'door_leather': ('door_leather', 'fit', 0.5, 0, None, None),     # padding of the flat doors (landing side)
    'door_brass': ('#b18a3e', None, 0.35, 0.85, None, None),
    'ceiling': ('paint', (2.0, 2.0), 0.95, 0, 'paint_n', None),
    'plaster': ('paint', (2.0, 2.0), 0.95, 0, 'paint_n', None),
    'parquet': ('parquet', (1.6, 1.6), 0.6, 0, 'parquet_n', None),
    'linoleum': ('linoleum', (1.0, 1.0), 0.5, 0, 'linoleum_n', None),
    'kitchen_floor': ('kitchen_floor', (0.6, 0.6), 0.45, 0, 'kitchen_floor_n', None),
    'tile_floor': ('tile_floor', (0.5, 0.5), 0.4, 0, 'tile_floor_n', None),
    'tile_wall': ('tile_wall', (0.6, 0.6), 0.3, 0, 'tile_wall_n', None),
    'wallpaper': ('wallpaper', (0.53, 0.53), 0.9, 0, 'wallpaper_n', None),
    'wallpaper_hall': ('wallpaper_hall', (0.6, 0.6), 0.9, 0, 'wallpaper_hall_n', None),
    'kitchen_paint': ('paint', (1.5, 1.5), 0.6, 0, 'paint_n', None),
    'stairpaint': ('stairpaint', (4.0, FH), 0.7, 0, 'stairpaint_n', None),
    'stair_ceiling': ('stair_ceiling', (2.0, 2.0), 0.95, 0, None, None),
    'whitewash': ('whitewash', (2.0, 2.0), 0.95, 0, 'whitewash_n', None),
    'boards': ('boards', (1.2, 1.2), 0.85, 0, 'boards_n', None),
    'terrazzo': ('terrazzo', (1.0, 1.0), 0.5, 0, 'terrazzo_n', None),
    'roof': ('roof', (2.0, 2.0), 0.9, 0, 'roof_n', None),
    'grass': ('grass', (2.5, 2.5), 1.0, 0, 'grass_n', None),
    'asphalt': ('asphalt', (2.1, 2.1), 0.95, 0, 'asphalt_n', None),
    'dirt': ('dirt', (3.0, 3.0), 1.0, 0, 'dirt_n', None),
    'insulation': ('insulation', (1.0, 1.0), 1.0, 0, 'insulation_n', None),
}

# name: (source texture key, target mean colour: sRGB hex, or 2 hex colours whose mean is the target). The material
# uses the source texture; the game multiplies it by the material extra k16_tint (linear target / linear mean of the
# source, make_materials; main.js). Blender renders show the source colour.
TINT = {
    'plinth': ('canopy', '#aaa291'),
    'ceiling': ('paint', ('#e9e7e1', '#f6f5f1')),
    'plaster': ('paint', ('#dcd8cf', '#ebe8e1')),
    'kitchen_paint': ('paint', ('#d9dcb8', '#e9ebcf')),
}


def load_part(name):
    """A part of the build in its own file (blender/<name>.py). It works with the tools of this file."""
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, 'blender', f'{name}.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


K18 = load_part('build_k18')        # Kalkūnes iela 18, the second house on the site
SITE = load_part('build_site')      # the ground, the roads and house 20 (a copy of house 16)
K14 = load_part('build_k14')        # Kalkūnes iela 14, the fourth house
WT = load_part('build_randene')     # the water tower of Randene, the fifth structure (house index 4)
K22 = load_part('build_k22')        # Kalkūnes iela 22, the unfinished house (house index 5)
POND = load_part('build_pond')      # the pond in the yard of house 16 and its willows (no house: the yard)
PARK = load_part('build_park')      # the park behind house 16 (data/park.json): billboard trees and leaf litter
GAR = load_part('build_garages')    # the garages north of house 14 (house index 6), the car ramp, the pipe fence
MATDEF.update(K18.MATDEF)
MATDEF.update(K14.MATDEF)
MATDEF.update(WT.MATDEF)
MATDEF.update(K22.MATDEF)
MATDEF.update(POND.MATDEF)
MATDEF.update(PARK.MATDEF)
MATDEF.update(GAR.MATDEF)
TINT.update(K18.TINT)
TINT.update(K14.TINT)
TINT.update(GAR.TINT)
CARPETS = load_part('carpets')          # the 2 Soviet carpets as pixel art
FURN = load_part('build_furniture')     # Soviet furniture in the flats of all houses
MATDEF.update(FURN.MATDEF)


def srgb_to_linear(c):
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def make_materials(T):
    M = {}
    means = {}

    def linear_mean(src):
        if src not in means:
            w, h = T[src].size
            a = np.empty(w * h * 4, np.float32)
            T[src].pixels.foreach_get(a)
            means[src] = srgb_to_linear(a.reshape(-1, 4)[:, :3]).mean(0)
        return means[src]

    for name, (tex, tile, rough, metal, nkey, alpha) in MATDEF.items():
        m = bpy.data.materials.new('k16_' + name)
        m.use_nodes = True
        nt = m.node_tree
        bsdf = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED')
        colour = None
        if tex.startswith('#'):
            bsdf.inputs['Base Color'].default_value = (*srgb_to_linear(rgb(tex)), 1.0)
        else:
            tn = colour = nt.nodes.new('ShaderNodeTexImage')
            tn.image = T[tex]
            nt.links.new(tn.outputs['Color'], bsdf.inputs['Base Color'])
            if name == 'petal':
                tn.interpolation = 'Closest'           # glTF NEAREST: one colour of the palette per flower
            if name == 'screen':
                tn.extension = 'MIRROR'                # glTF MIRRORED_REPEAT: hides the edge of the sheet image
            if name in TINT:
                src, target = TINT[name]
                assert src == tex, f'{name}: TINT source {src} is not its texture {tex}'
                t = rgb(target) if isinstance(target, str) else np.mean([rgb(c) for c in target], 0)
                m['k16_tint'] = [round(float(x), 4) for x in srgb_to_linear(t) / linear_mean(src)]
        bsdf.inputs['Roughness'].default_value = rough
        bsdf.inputs['Metallic'].default_value = metal
        if nkey:
            tn = nt.nodes.new('ShaderNodeTexImage')
            tn.image = T[nkey]
            nm = nt.nodes.new('ShaderNodeNormalMap')
            nt.links.new(tn.outputs['Color'], nm.inputs['Color'])
            nt.links.new(nm.outputs['Normal'], bsdf.inputs['Normal'])
            if nkey in NR_KEYS:
                m['k16_nr'] = 1                        # roughness in the blue channel (autumn.js K16_NR)
        if alpha == 'clip':
            # the alpha of the colour map, cut at 0.5: glTF alphaMode MASK (a Math node 'Round' before Alpha)
            cut = nt.nodes.new('ShaderNodeMath')
            cut.operation = 'ROUND'
            nt.links.new(colour.outputs['Alpha'], cut.inputs[0])
            nt.links.new(cut.outputs['Value'], bsdf.inputs['Alpha'])
            try:
                m.surface_render_method = 'DITHERED'
            except (AttributeError, TypeError):
                m.blend_method = 'CLIP'
            m.use_backface_culling = False
        elif alpha is not None:
            bsdf.inputs['Alpha'].default_value = alpha
            try:
                m.surface_render_method = 'BLENDED'
            except (AttributeError, TypeError):
                m.blend_method = 'BLEND'
            m.use_backface_culling = False
        else:
            m.use_backface_culling = not name.startswith('furn_')     # a hole through furniture shows its inside
        M[name] = m
    return M


# ----------------------------------------------------------------------------- geometry

class Geo:
    def __init__(self):
        self.V, self.F, self.UV, self.M = [], [], [], []
        self.N = {}          # vertex index -> smooth normal (only the vertices of faces with `ln`)

    def poly(self, pts, mat, nh=None, uv=None, ln=None):
        """`ln`: one normal per point (a smooth surface, as a cylinder side); else the face is flat."""
        n = newell(pts)
        if nh is not None and n[0] * nh[0] + n[1] * nh[1] + n[2] * nh[2] < 0:
            pts = pts[::-1]
            n = (-n[0], -n[1], -n[2])
            if uv is not None:
                uv = uv[::-1]
            if ln is not None:
                ln = ln[::-1]
        if uv is None:
            uv = auto_uv(pts, n, mat)
        b = len(self.V)
        if ln is not None:
            for i, v in enumerate(ln):
                self.N[b + i] = v
        self.V.extend(pts)
        self.F.append(tuple(range(b, b + len(pts))))
        self.UV.extend(uv)
        self.M.append(mat)


def newell(p):
    nx = ny = nz = 0.0
    for i in range(len(p)):
        a, b = p[i], p[(i + 1) % len(p)]
        nx += (a[1] - b[1]) * (a[2] + b[2])
        ny += (a[2] - b[2]) * (a[0] + b[0])
        nz += (a[0] - b[0]) * (a[1] + b[1])
    l = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
    return (nx / l, ny / l, nz / l)


def plane_axes(n):
    ax = max(range(3), key=lambda i: abs(n[i]))
    return {0: (1, 2), 1: (0, 2), 2: (0, 1)}[ax]


def auto_uv(pts, n, mat):
    tile = MATDEF[mat][1]
    a, b = plane_axes(n)
    if tile == 'fit':
        ua = [p[a] for p in pts]
        vb = [p[b] for p in pts]
        u0, u1, v0, v1 = min(ua), max(ua), min(vb), max(vb)
        return [((p[a] - u0) / ((u1 - u0) or 1), (p[b] - v0) / ((v1 - v0) or 1)) for p in pts]
    if tile == 'panel':
        # The two halves of each split screen age separately. Stay four texels
        # inside each tile to keep adjacent finishes apart in filtered views.
        u0, u1 = min(p[a] for p in pts), max(p[a] for p in pts)
        v0, v1 = min(p[b] for p in pts), max(p[b] for p in pts)
        centre = sum(p[0] for p in pts) / len(pts)
        i = zlib.crc32(f'{centre:.2f}_{v0:.2f}'.encode()) % 8
        if centre > 60 and pts[0][1] > 0 and abs(v0 - 2.84) < 0.001:
            i = int(centre < 62.21)   # the weathered D pair in view 9
        return [((256 * (i % 2) + 4 + 248 * (p[a] - u0) / (u1 - u0)) / 512,
                 (128 * (i // 2) + 4 + 120 * (p[b] - v0) / (v1 - v0)) / 512) for p in pts]
    su, sv, v0 = (*tile, 0.0)[:3] if tile else (1.0, 1.0, 0.0)      # v0: the height of v = 0 (stair paint)
    return [(p[a] / su, (p[b] - v0) / sv) for p in pts]


BOX_FACES = {'-z': ((0, 3, 2, 1), (0, 0, -1)), '+z': ((4, 5, 6, 7), (0, 0, 1)), '-y': ((0, 1, 5, 4), (0, -1, 0)),
             '+y': ((2, 3, 7, 6), (0, 1, 0)), '-x': ((3, 0, 4, 7), (-1, 0, 0)), '+x': ((1, 2, 6, 5), (1, 0, 0))}


def box(g, X0, X1, Y0, Y1, Z0, Z1, mat, skip=()):
    if X1 - X0 < 1e-3 or Y1 - Y0 < 1e-3 or Z1 - Z0 < 1e-3:
        return
    c = [(X0, Y0, Z0), (X1, Y0, Z0), (X1, Y1, Z0), (X0, Y1, Z0), (X0, Y0, Z1), (X1, Y0, Z1), (X1, Y1, Z1), (X0, Y1, Z1)]
    for k, (idx, n) in BOX_FACES.items():
        if k in skip:
            continue
        pts = [c[i] for i in idx]
        m = mat(k, tuple(sum(p[i] for p in pts) / 4 for i in range(3)), n) if callable(mat) else mat
        if m:
            g.poly(pts, m, n)


def hexa(g, c, mat):
    """Convex hexahedron from 8 corners in box order (bottom 0-3, top 4-7)."""
    ctr = tuple(sum(p[i] for p in c) / 8 for i in range(3))
    for k, (idx, _) in BOX_FACES.items():
        pts = [c[i] for i in idx]
        fc = tuple(sum(p[i] for p in pts) / 4 for i in range(3))
        nh = tuple(fc[i] - ctr[i] for i in range(3))
        m = mat(k, fc, nh) if callable(mat) else mat
        if m:
            g.poly(pts, m, nh)


def beam(g, p0, p1, w, h, mat):
    """Box of section w (horizontal) x h around the segment p0-p1."""
    d = np.subtract(p1, p0).astype(float)
    L = np.linalg.norm(d)
    if L < 1e-4:
        return
    d /= L
    up = np.array([0.0, 0.0, 1.0])
    side = np.cross(d, up)
    if np.linalg.norm(side) < 1e-6:
        side = np.array([1.0, 0.0, 0.0])
    side /= np.linalg.norm(side)
    up2 = np.cross(side, d)
    p0, p1 = np.array(p0, float), np.array(p1, float)
    c = []
    for z in (-h / 2, h / 2):
        for (pp, s) in ((p0, -1), (p1, -1), (p1, 1), (p0, 1)):
            c.append(tuple(pp + side * s * w / 2 + up2 * z))
    hexa(g, c, mat)


# A hatch (owner request): a lid that opens upward, on the edge `hinge`, and a vertical steel ladder below it.
# Blender world: Y = -game z. A side of a rectangle is '-x', '+x', '-y' or '+y' (Blender axes).
HATCH_TURN = {'-y': 0.0, '+y': math.pi, '-x': -math.pi / 2, '+x': math.pi / 2}
LADDER_LOOK = {'+y': 0.0, '-y': math.pi, '-x': math.pi / 2, '+x': -math.pi / 2}     # the yaw of a climber who faces that side


def hatch_lid(name, X0, X1, Y0, Y1, z0, z1, hinge, open_deg=85.0, mat='metal_dark'):
    """A hatch lid that the game opens and closes: a door of the kind 'hatch' (main.js turns it about the local x axis
    of its node, three.js `rotation.x`). Closed, it fills the Blender world box X0..X1, Y0..Y1, z0..z1; its hinge is
    on the top edge of the side `hinge`; it opens upward by `open_deg`. The leaf is built along the local x axis at the
    hinge; its object has the turn (DOOR_TURN). A handle on both faces at the free edge."""
    th = HATCH_TURN[hinge]
    W, L = (X1 - X0, Y1 - Y0) if hinge in ('-y', '+y') else (Y1 - Y0, X1 - X0)
    hx, hy = {'-y': (X0, Y0), '+y': (X1, Y1), '-x': (X0, Y1), '+x': (X1, Y0)}[hinge]
    g = Geo()
    box(g, hx, hx + W, hy, hy + L, z0, z1, mat)
    hm = hx + W / 2
    box(g, hm - 0.08, hm + 0.08, hy + L - 0.09, hy + L - 0.07, z1, z1 + 0.025, 'drip')
    box(g, hm - 0.08, hm + 0.08, hy + L - 0.09, hy + L - 0.07, z0 - 0.025, z0, 'drip')
    DOORS.append((name, g, (hx, hy, z1), math.radians(open_deg), 'hatch', True))
    DOOR_TURN[name] = th


def ladder(g, X0, X1, Y0, Y1, side, z0, z1, off, h=0):
    """A vertical steel ladder in the opening X0..X1, Y0..Y1 (Blender world) on its side `side`: 2 rails 0.12 m from
    the ends, 0.06 m from the edge, from the floor z0 to z1 (below the closed lid), rungs each 0.3 m. The climber steps
    off at the feet height `off`. Adds the ladder zone to LADDERS (game frame of house `h`)."""
    along_x = side in ('-y', '+y')
    a0, a1 = (X0, X1) if along_x else (Y0, Y1)
    e = {'-y': Y0 + 0.06, '+y': Y1 - 0.06, '-x': X0 + 0.06, '+x': X1 - 0.06}[side]
    P = (lambda a, z: (a, e, z)) if along_x else (lambda a, z: (e, a, z))
    for a in (a0 + 0.12, a1 - 0.12):
        x, y, _ = P(a, 0)
        box(g, x - 0.02, x + 0.02, y - 0.02, y + 0.02, z0, z1, 'metal_dark')
    for z in np.arange(z0 + 0.3, z1 - 0.05, 0.3):
        beam(g, P(a0 + 0.12, z), P(a1 - 0.12, z), 0.025, 0.025, 'metal_dark')
    LADDERS.append(dict(X0=round(X0, 3), X1=round(X1, 3), Y0=round(-Y1, 3), Y1=round(-Y0, 3), Z0=round(z0, 3),
                        Z1=round(off + 0.45, 3), look=round(LADDER_LOOK[side], 4), h=h))


def cylinder(g, cx, cy, z0, z1, r, mat, n=12):
    pts = [(cx + r * math.cos(2 * math.pi * i / n), cy + r * math.sin(2 * math.pi * i / n)) for i in range(n)]
    rn = lambda p: ((p[0] - cx) / r, (p[1] - cy) / r, 0.0)      # smooth side normals
    for i in range(n):
        a, b = pts[i], pts[(i + 1) % n]
        g.poly([(a[0], a[1], z0), (b[0], b[1], z0), (b[0], b[1], z1), (a[0], a[1], z1)], mat, ((a[0] + b[0]) / 2 - cx, (a[1] + b[1]) / 2 - cy, 0),
               ln=[rn(a), rn(b), rn(b), rn(a)])
    g.poly([(p[0], p[1], z1) for p in pts], mat, (0, 0, 1))
    g.poly([(p[0], p[1], z0) for p in pts], mat, (0, 0, -1))


class Tr:
    """Section-local (x along, y = plan depth from the entrance axis, z) -> Blender world."""

    def __init__(self, off, sign):
        self.off, self.sign = off, sign

    def X(self, x):
        return self.off + self.sign * x

    def P(self, x, y, z):
        return (self.off + self.sign * x, -y, z)

    def V(self, v):
        return (self.sign * v[0], -v[1], v[2])

    def mirror(self):
        return Tr(self.off + self.sign * 16.0, -self.sign)

    def inv(self, X):
        return (X - self.off) * self.sign

    def box(self, g, x0, x1, y0, y1, z0, z1, mat, **kw):
        a, b = sorted((self.X(x0), self.X(x1)))
        box(g, a, b, -max(y0, y1), -min(y0, y1), min(z0, z1), max(z0, z1), mat, **kw)

    def hexa(self, g, corners, mat):
        hexa(g, [self.P(*p) for p in corners], mat)

    def beam(self, g, p0, p1, w, h, mat):
        beam(g, self.P(*p0), self.P(*p1), w, h, mat)

    def poly(self, g, pts, mat, nh=None, uv=None):
        g.poly([self.P(*p) for p in pts], mat, None if nh is None else self.V(nh), uv)


GEO = defaultdict(Geo)
DOORS = []          # (name, Geo, hinge world, open angle, kind, fixed swing)
# Breakable glass: dict(pts=[4 world points: sill-left, sill-right, top-right, top-left], mat, door=None|door name, uv)
PANES = []
EXTRA_PANES = []  # append after the separately loaded quarter to preserve all existing pane IDs
DOOR_HINGE = {}     # door name -> hinge (Blender world), filled in main()
DOOR_TURN = {}      # door name -> turn of its object about Z (a leaf that the build made along X; the water tower)
PROPS = []          # (Poly Haven model id, X, Y, Z, rotation about Z, scale) for place_props
FACADE_OPEN = defaultdict(list)   # 'front' | 'rear' -> [(X0, X1, Z0, Z1)]
# Ladder zones of all houses (main.js `ladders`), game coordinates in the frame of the house: X0..X1, Y0..Y1 the
# opening (x, z), Z0 the floor at the foot, Z1 = the feet height where the climber steps off + 0.45, `look` the game
# yaw of a climber who faces the rungs, `h` the house (0 = house 16; house 20 uses the entries of house 16).
LADDERS = []
# Houses 16, 18, 20, 14, the water tower and house 22 (the index of a house in the game and in the server): the number
# of doors, panes and other numbered parts of each house, for k16_meta.json (`houses`). The numbers of a kind go on
# from house to house in this order: house 16 has the first numbers, then house 18, then house 20, then house 14.
HOUSES = [dict(key='16'), dict(key='18'), dict(key='20'), dict(key='14'), dict(key='WT'), dict(key='22'), dict(key='G')]
# Balconies (game world: x, height y, z = plan y): the client breaks a balcony off when blasts destroy its slab
BALCONIES = []
WALL_KEYS = set()


def local_x(X):
    s = min(3, max(0, int(X // 16)))
    off, sign, _ = SECTIONS['ABCD'[s]]
    return (X - off) * sign


def in_stairhall(X, py):
    lx = local_x(X)
    return STAIR_X[0] < lx < STAIR_X[1] and -0.2 < py < 4.9


# ----------------------------------------------------------------------------- rooms

def plan_segments(d):
    segs = [tuple(w['box']) for w in d['walls']]
    segs += [tuple(o['box']) for o in d['openings']]
    # section boundaries: the shared wall between two sections is drawn on one sheet only
    segs += [(0, 0, 0, DEPTH), (16, 0, 16, DEPTH), (0, 0, 16, 0), (0, DEPTH, 16, DEPTH)]
    return segs


def ray(segs, x, y, dx, dy):
    best = 1e9
    for x0, y0, x1, y1 in segs:
        if dy and abs(y0 - y1) < 0.02 and x0 - 0.01 <= x <= x1 + 0.01:
            t = (y0 - y) * dy
        elif dx and abs(x0 - x1) < 0.02 and y0 - 0.01 <= y <= y1 + 0.01:
            t = (x0 - x) * dx
        else:
            continue
        if 0.01 < t < best:
            best = t
    return best


# ----------------------------------------------------------------------------- flats of the real building
#
# Sheet 01: the room split of the PDF is taken from the standard project, there is no plan of the real floors.
# The owner's description of the real building, for every entrance and every floor: standing on the landing,
# facing the door straight ahead, the flat on the right (west) has 2 rooms, the flat straight ahead 1 room, the
# flat on the left (east) 3 rooms. The three flats follow the owner's plans (LAYOUTS); the facade sheets keep
# their windows, balcony doors and the landing doors. Layout coordinates are x_w, measured from the west edge of
# the section, and y from the entrance facade, the same in all four sections; C and D come from mirrored sheets.

FLAT_COLOR = {1: '#f9e5ad', 2: '#cfe6f3', 3: '#cae7dd'}   # sheet 03 colours: 1 room yellow, 2 blue, 3 green

# The 3-room flat, from the owner's sketch. It fills the east bay of every section, full depth: x_w 9.6..16 measured
# from the west edge of the section (the stair hall is 6.4..9.6), y from the entrance facade. Walking in from the
# landing (east), the left hand is the entrance facade:
#   corridor straight on, y 3.56..4.9 (the band of the landing), up to the door of room 3 at its far end;
#   on the left at once the toilet and the shower, two doors; past them a short leg to the left ends at the kitchen
#   door; the kitchen is on the entrance facade (x 9.6..12.95, y 0..1.9);
#   room 3 on the entrance side right of the kitchen (x 12.95..16, y 0..4.9);
#   room 1 behind the bearing wall (door at the far end of the corridor, on the right), walk-through to room 2.
# The divider kitchen / room 3 is at x 12.95, clear of the facade window 13.07..14.52 of B and D; the rear divider
# room 1 / room 2 stays at x 13.15. The vent shaft of the sheets (x_w 9.7..10.06, y 2.25..2.6) is in the toilet.
EAST_BAY = 9.6
THREE_ROOM = dict(
    walls=[(9.6, 0, 9.6, 4.02, 0.14), (9.6, 4.83, 9.6, 9.8, 0.14),
           (9.6, 4.9, 12.1, 4.9, 0.14), (12.9, 4.9, 16, 4.9, 0.14),
           (12.95, 0, 12.95, 3.7, 0.08), (12.95, 4.55, 12.95, 4.9, 0.08),
           (13.15, 4.9, 13.15, 5.1, 0.08), (13.15, 5.95, 13.15, 9.8, 0.08),
           (9.6, 3.56, 10.0, 3.56, 0.08), (10.75, 3.56, 11.2, 3.56, 0.08), (11.95, 3.56, 12.05, 3.56, 0.08),
           (9.6, 1.9, 12.1, 1.9, 0.08), (12.88, 1.9, 12.95, 1.9, 0.08),
           (10.85, 1.9, 10.85, 3.56, 0.08), (12.05, 1.9, 12.05, 3.56, 0.08)],
    # (kind, box, hinge end 'lo'/'hi' along the door line, swing). An interior door opens into its room, like a real
    # one: an open leaf never lies across the corridor, the kitchen leg or the door to room 2. The landing door has
    # no fixed swing (it opens away from the player); its hinge is on the bearing-wall side, clear of the toilet door.
    # the landing door ends at the face of the landing wall (y 4.83): its frame then neither overlaps that face nor
    # leaves a sliver of the bearing wall in between
    doors=[('apt_door', (9.6, 4.02, 9.6, 4.83), 'hi', None),
           ('door', (10.0, 3.56, 10.75, 3.56), 'hi', (0, -1)),     # toilet (leaf parks by the shower partition)
           ('door', (11.2, 3.56, 11.95, 3.56), 'hi', (0, -1)),     # shower
           ('door', (12.1, 1.9, 12.88, 1.9), 'hi', (0, -1)),       # kitchen
           ('door', (12.95, 3.7, 12.95, 4.55), 'hi', (1, 0)),      # room 3
           ('door', (12.1, 4.9, 12.9, 4.9), 'lo', (0, 1)),         # room 1
           ('door', (13.15, 5.1, 13.15, 5.95), 'lo', (1, 0))],     # room 1 -> room 2
    labels=[('Комната 1', 11.4, 7.3), ('Комната 2', 14.6, 7.3), ('Комната 3', 14.5, 2.45), ('Коридор', 11.0, 4.23),
            ('Кухня', 11.2, 0.95), ('Туалет', 10.22, 2.73), ('Душ', 11.45, 2.73)],
    # the leg of the corridor to the kitchen door is open to the corridor, so its extent is given instead of found by rays
    rooms=[('Коридор', (12.05, 1.9, 12.95, 3.56))],
    fills=[((EAST_BAY, 0, 16, DEPTH), 'R', 3)],
    clear=lambda b: b[0] >= EAST_BAY - 0.02 and b[2] <= 16.02 and not (abs(b[0] - 16) < 0.02 and abs(b[2] - 16) < 0.02),
)

# The 2-room flat (owner's sheet "2А", two isolated rooms) and the 1-room flat (sheet "1"). Both sheets have the
# entrance facade on top and the stairs on the other side; here they are mirrored, as both flats lie west of the
# landing door they open from.
# 2 rooms, the west bay: a rooms column x_w 0..3.2, full depth: room 1 on the entrance facade (y 0..4.0, the
#   entrance-side balcony in A and C), room 2 behind it (y 4.0..9.8, across the line of the bearing wall, as drawn);
#   east of it, on the entrance side (x_w 3.2..6.4, y 0..4.9): the kitchen on the facade (y 0..2.24), the bathroom
#   under it (x_w 4.1..6.4, y 2.24..3.7) and the hall along the bearing wall (y 3.7..4.9) with the landing door in
#   the stair wall; a short leg of the hall runs past the bathroom to the kitchen door. Both room doors open from
#   the hall, on either side of the room 1 / room 2 divider.
# 1 room, behind the stairs (x_w 3.2..9.6, y 4.9..9.8), its door straight ahead on the landing: the room on the west
#   (x_w 3.2..6.78, balcony on the rear facade); the hall at the door (y 4.9..6.0), the bathroom (x_w 7.7..9.6,
#   y 6.0..7.52), a leg past it to the kitchen on the rear facade (y 7.52..9.8); the room door is on that leg.
WEST_FLATS = dict(
    walls=[(3.2, 0, 3.2, 3.18, 0.08), (3.2, 3.93, 3.2, 4.07, 0.08), (3.2, 4.82, 3.2, 4.9, 0.08),
           (0, 4.0, 3.2, 4.0, 0.08),
           (3.2, 2.24, 3.3, 2.24, 0.08), (4.05, 2.24, 6.4, 2.24, 0.08),
           (4.1, 2.24, 4.1, 3.7, 0.08), (4.1, 3.7, 4.18, 3.7, 0.08), (4.93, 3.7, 6.4, 3.7, 0.08),
           (3.2, 4.9, 6.4, 4.9, 0.14), (3.2, 4.9, 3.2, 9.8, 0.14),
           (6.78, 4.9, 6.78, 6.1, 0.08), (6.78, 6.9, 6.78, 9.8, 0.08),
           (7.7, 6.0, 9.6, 6.0, 0.08), (7.7, 6.0, 7.7, 6.06, 0.08), (7.7, 6.81, 7.7, 7.52, 0.08),
           (6.78, 7.52, 6.86, 7.52, 0.08), (7.62, 7.52, 9.6, 7.52, 0.08)],
    doors=[('door', (3.3, 2.24, 4.05, 2.24), 'lo', (0, -1)),      # 2 rooms: kitchen
           ('door', (4.18, 3.7, 4.93, 3.7), 'lo', (0, -1)),       # 2 rooms: bathroom
           ('door', (3.2, 3.18, 3.2, 3.93), 'hi', (-1, 0)),       # 2 rooms: room 1 (leaf parks along the divider)
           ('door', (3.2, 4.07, 3.2, 4.82), 'lo', (-1, 0)),       # 2 rooms: room 2
           ('door', (6.78, 6.1, 6.78, 6.9), 'lo', (-1, 0)),       # 1 room: room
           ('door', (7.7, 6.06, 7.7, 6.81), 'lo', (1, 0)),        # 1 room: bathroom
           ('door', (6.86, 7.52, 7.62, 7.52), 'lo', (0, 1))],     # 1 room: kitchen
    labels=[('Комната 1', 1.6, 2.0), ('Комната 2', 1.6, 6.9), ('Кухня', 4.8, 1.12), ('Санузел', 5.25, 2.97),
            ('Прихожая', 5.2, 4.3), ('Комната', 5.0, 7.35), ('Прихожая', 8.19, 5.45), ('Санузел', 8.65, 6.76),
            ('Кухня', 8.19, 8.66)],
    rooms=[('Прихожая', (3.2, 2.24, 4.1, 3.7)), ('Прихожая', (6.78, 6.0, 7.7, 7.52))],
    fills=[((0, 0, 3.2, DEPTH), 'L', 2), ((3.2, 0, 6.4, 4.9), 'L', 2), ((3.2, 4.9, 9.6, DEPTH), 'M', 1)],
    # the west bay and the bay behind the stairs; not the section edge, the stair hall with its walls or the east bay wall
    clear=lambda b: b[2] <= EAST_BAY + 0.02 and not (b[2] < 0.02 or b[0] > EAST_BAY - 0.02)
                    and not (b[0] >= STAIR_X[0] - 0.02 and b[3] <= 4.92),
)
LAYOUTS = (WEST_FLATS, THREE_ROOM)
ROOM_TYPES |= {'Комната', 'Комната 1', 'Комната 2', 'Комната 3', 'Прихожая', 'Коридор', 'Санузел', 'Туалет', 'Душ'}

# D is A mirrored: the end-wall window of sheet A (x 0, y 4.66..5.89) lands in room 2 of the 3-room flat and would
# cut its wall on the line of the bearing wall, so it moves down the end wall (source sheet coordinates).
MOVE_WINDOW = {'D': [((0, 4.66, 0, 5.89), (0, 5.3, 0, 6.53))]}


def _on_seg(box, seg, tol=0.03):
    """box lies on the axis-aligned segment seg (same line, inside its span)."""
    if abs(seg[1] - seg[3]) < 0.02:
        return abs(box[1] - seg[1]) < tol and abs(box[3] - seg[1]) < tol and box[0] >= seg[0] - tol and box[2] <= seg[2] + tol
    return abs(box[0] - seg[0]) < tol and abs(box[2] - seg[0]) < tol and box[1] >= seg[1] - tol and box[3] <= seg[3] + tol


_LEVEL_CACHE = {}


def level_data(lvl, sec):
    """Plan data of one level for one section, with the real flat layout applied to the living floors."""
    key = (lvl, sec)
    if key in _LEVEL_CACHE:
        return _LEVEL_CACHE[key]
    src = SECTIONS[sec][2]
    d = json.loads(json.dumps(PLAN['levels'][lvl][src]))
    if lvl in FLOORS:
        for old, new in MOVE_WINDOW.get(sec, []):
            for o in d['openings']:
                if o['kind'] == 'window' and _on_seg(o['box'], old) and _on_seg(old, o['box']):
                    o['box'] = list(new)
            vert = abs(old[0] - old[2]) < 0.02
            a0, a1, b0, b1 = (old[1], old[3], new[1], new[3]) if vert else (old[0], old[2], new[0], new[2])
            for w in d['walls']:
                bx = w['box']
                if (vert and abs(bx[0] - old[0]) < 0.02 and abs(bx[2] - old[0]) < 0.02) or (not vert and abs(bx[1] - old[1]) < 0.02 and abs(bx[3] - old[1]) < 0.02):
                    i0, i1 = (1, 3) if vert else (0, 2)
                    if abs(bx[i1] - a0) < 0.02:
                        bx[i1] = b0
                    if abs(bx[i0] - a1) < 0.02:
                        bx[i0] = b1
        d['rooms'] = [f for f in d['rooms'] if f['color'] == '#e4ebec']      # the stair hall
        d['labels'] = [l for l in d['labels'] if not APT_RE.match(l['text'])]
        for spec in LAYOUTS:
            apply_layout(d, sec, spec)
    _LEVEL_CACHE[key] = d
    return d


def apply_layout(d, sec, spec):
    """Replace the partitions, interior doors and room labels of one part of the section by an owner's plan."""
    mirrored = SECTIONS[sec][1] < 0
    xs = (lambda x: 16.0 - x) if mirrored else (lambda x: x)      # x_w <-> sheet x, both ways

    def to_w(b):
        x0, x1 = sorted((xs(b[0]), xs(b[2])))
        return [x0, b[1], x1, b[3]]

    def to_s(b):
        x0, x1 = sorted((xs(b[0]), xs(b[2])))
        return [round(x0, 3), b[1], round(x1, 3), b[3]]

    clear = spec['clear']
    d['walls'] = [w for w in d['walls'] if w['t'] >= 0.29 or not clear(to_w(w['box']))]
    d['openings'] = [o for o in d['openings'] if o['kind'] not in ('door', 'apt_door') or not clear(to_w(o['box']))]
    d['labels'] = [l for l in d['labels'] if not clear((xs(l['x']), l['y'], xs(l['x']), l['y']))]
    d['walls'] += [dict(box=to_s(w[:4]), t=w[4]) for w in spec['walls']]
    for k, b, hinge, swing in spec['doors']:
        flip = mirrored and abs(b[1] - b[3]) < 0.02          # a door along x runs the other way on a mirrored sheet
        o = dict(kind=k, box=to_s(b), hinge_end=(hinge == 'hi') != flip)
        if swing:
            o['swing'] = [-swing[0] if mirrored else swing[0], swing[1]]
        d['openings'].append(o)
    d['labels'] += [dict(text=t, x=round(xs(x), 3), y=y) for t, x, y in spec['labels']]
    d['labels'] += [dict(text=t, x=round(xs((b[0] + b[2]) / 2), 3), y=(b[1] + b[3]) / 2, rect=to_s(b)) for t, b in spec['rooms']]
    # flat sides are named on the sheet: a mirrored sheet has its west flat on the right ("R")
    d['rooms'] += [dict(box=to_s(b), color=FLAT_COLOR[n], side={'L': 'R', 'R': 'L', 'M': 'M'}[side] if mirrored else side)
                   for b, side, n in spec['fills']]


def local_rooms(lvl, d, src):
    """Rooms of one plan sheet: label -> rectangle bounded by the nearest walls or openings."""
    segs = plan_segments(d)
    fills = [dict(box=f['box'], color=f['color'], apt=f'{src}-{lvl}-{f["side"]}' if f.get('side') else None) for f in d['rooms']]
    inside = lambda b, x, y: b[0] - 0.01 <= x <= b[2] + 0.01 and b[1] - 0.01 <= y <= b[3] + 0.01
    for l in d['labels']:
        if APT_RE.match(l['text']):
            for f in fills:
                if inside(f['box'], l['x'], l['y']):
                    f['apt'] = l['text']
    for _ in range(3):   # same colour, shared edge -> same apartment
        for f in fills:
            if f['apt']:
                continue
            for g in fills:
                if g['apt'] and g['color'] == f['color']:
                    a, b = f['box'], g['box']
                    touch = (abs(a[2] - b[0]) < 0.02 or abs(b[2] - a[0]) < 0.02) and a[1] < b[3] and b[1] < a[3] or \
                            (abs(a[3] - b[1]) < 0.02 or abs(b[3] - a[1]) < 0.02) and a[0] < b[2] and b[0] < a[2]
                    if touch:
                        f['apt'] = g['apt']
    rooms = []
    for l in d['labels']:
        t, x, y = l['text'], l['x'], l['y']
        if t not in ROOM_TYPES and not re.fullmatch(r'\d\d', t):
            continue
        if 'rect' in l:
            r = [l['rect'][0], l['rect'][2], l['rect'][1], l['rect'][3]]
        else:
            r = [x - ray(segs, x, y, -1, 0), x + ray(segs, x, y, 1, 0), y - ray(segs, x, y, 0, -1), y + ray(segs, x, y, 0, 1)]
        if max(abs(v) for v in r) > 100:
            continue
        name = t if t in ROOM_TYPES else f'Кладовая {t}'
        cx, cy = (r[0] + r[1]) / 2, (r[2] + r[3]) / 2
        apt = next((f['apt'] for f in fills if f['apt'] and inside(f['box'], cx, cy)), None)
        rooms.append(dict(name=name, rect=r, apt=apt))
    return rooms, fills


def world_apt(apt, sec):
    if not apt:
        return None
    m = APT_RE.match(apt)
    side = m.group(3)
    if sec in ('C', 'D'):
        side = {'L': 'R', 'R': 'L', 'M': 'M'}[side]
    return f'{sec}-{m.group(2)}-{side}'


ROOMS = defaultdict(list)   # level -> [dict(name, apt, X0, X1, Y0, Y1)] (Y = plan depth)
FILLS = defaultdict(list)
LINES = defaultdict(list)


def collect_rooms():
    for lvl in LEVELS:
        for sec, (off, sign, src) in SECTIONS.items():
            t = Tr(off, sign)
            d = level_data(lvl, sec)
            rooms, fills = local_rooms(lvl, d, src)
            for r in rooms:
                X0, X1 = sorted((t.X(r['rect'][0]), t.X(r['rect'][1])))
                ROOMS[lvl].append(dict(name=r['name'], apt=world_apt(r['apt'], sec), sec=sec, X0=X0, X1=X1, Y0=r['rect'][2], Y1=r['rect'][3]))
            for f in fills:
                X0, X1 = sorted((t.X(f['box'][0]), t.X(f['box'][2])))
                FILLS[lvl].append(dict(X0=X0, X1=X1, Y0=f['box'][1], Y1=f['box'][3], color=f['color'], apt=world_apt(f['apt'], sec)))
            for w in d['walls']:
                x0, y0, x1, y1 = w['box']
                LINES[lvl].append([round(t.X(x0), 3), y0, round(t.X(x1), 3), y1, w['t']])


def room_at(lvl, X, py, slack=0.0):
    best, bd = None, 1e9
    for r in ROOMS[lvl]:
        dx = max(r['X0'] - X, 0, X - r['X1'])
        dy = max(r['Y0'] - py, 0, py - r['Y1'])
        dd = math.hypot(dx, dy)
        if dd < bd:
            best, bd = r, dd
    return best if bd <= slack else None


_ROOM, _HALL, _BATH = ('Комната', 'Комната 1', 'Комната 2', 'Комната 3'), ('Прихожая', 'Коридор'), ('Санузел', 'Туалет', 'Душ')
WALL_MAT = {**{n: 'wallpaper' for n in _ROOM}, **{n: 'wallpaper_hall' for n in _HALL}, **{n: 'tile_wall' for n in _BATH}, 'Кухня': 'kitchen_paint'}
FLOOR_MAT = {**{n: 'parquet' for n in _ROOM}, **{n: 'linoleum' for n in _HALL}, **{n: 'tile_floor' for n in _BATH}, 'Кухня': 'kitchen_floor'}
FLOOR_LIFT = {**{n: 0.006 for n in _ROOM}, **{n: 0.005 for n in _HALL}, **{n: 0.008 for n in _BATH}, 'Кухня': 0.007}

# ----------------------------------------------------------------------------- curtains
# Each window of a room or of a kitchen has curtains in the game. The build gives only the places; web/src/curtains.js
# makes the cornices and the fabric from them. House 20 has no places of its own: the game uses the places of house 16
# in the frame of house 20.
CURTAINS = []           # k16_meta.json `curtains`: house 16, then house 18 (see curtain_place)
CURTAIN_KIND = {**{n: 'room' for n in _ROOM}, 'Кухня': 'kitchen'}     # a room of each other name has no curtains
CURTAIN_SIDE = 0.30     # a cornice goes this far past the opening, where the wall is free
CURTAIN_DEPTH = 0.24    # the curtains hang in a strip of this depth in front of the inner wall face
CURTAIN_GAP = 0.03      # between a curtain and a side wall or a door


def curtain_place(h, kind, apt, room, lvl, axis, face, n, u0, u1, lo, hi, levels, door=None):
    """Adds the curtains of one window to CURTAINS. The arguments are game coordinates in the frame of house `h`
    (x, z = plan depth, heights): `axis` 0 = the wall goes along x, 1 = along z; `face` = the inner wall face on the
    other axis; `n` = +1 or -1, the direction into the room on that axis; u0..u1 = the opening along the wall;
    lo..hi = the free wall face for the cornice; `levels` = (floor, sill, head, ceiling); `door` = (a, b), the part
    of the opening that is a loggia door.
    A place in the meta: `h` house, `i` the number of its first curtain in its house (a room window has 2 numbers:
    the tulle, then the drapes; a kitchen window has 1), `k` 'room' or 'kitchen', `apt`, `room`, `lvl`,
    `p` the middle of the opening on the inner wall face at the floor [x, y, z], `n` the unit normal into the room
    [x, z], `d` the direction along the wall [x, z] (to the right hand of a person in the room who looks at the
    window), `w` the width of the opening, `y` [floor, sill, head, ceiling], `c` [left, right] the free wall face
    from the middle to each side, `door` [a, b] along `d` from the middle."""
    mid = (u0 + u1) / 2
    d = n if axis == 0 else -n
    left, right = (mid - lo, hi - mid) if d > 0 else (hi - mid, mid - lo)
    p = (mid, face) if axis == 0 else (face, mid)
    e = dict(h=h, i=HOUSES[h].get('curtains', 0), k=kind, apt=apt, room=room, lvl=lvl,
             p=[round(p[0], 3), round(levels[0], 3), round(p[1], 3)],
             n=[0, n] if axis == 0 else [n, 0], d=[d, 0] if axis == 0 else [0, d],
             w=round(u1 - u0, 3), y=[round(v, 3) for v in levels], c=[round(left, 3), round(right, 3)])
    if door:
        e['door'] = sorted(round((v - mid) * d, 3) for v in door)
    HOUSES[h]['curtains'] = e['i'] + (2 if kind == 'room' else 1)
    CURTAINS.append(e)


def curtain_window(lvl, t, d, along_x, line, sgn, th, u0, u1):
    """The curtain place of one window of house 16; the arguments are those of build_level (sheet coordinates of the
    section). The cornice stops at the next wall across and at a balcony door: the door and its swing stay free."""
    face = line + sgn * th / 2
    mid, deep = (u0 + u1) / 2, face + sgn * 0.4
    r = room_at(lvl, t.X(mid if along_x else deep), deep if along_x else mid)
    kind = CURTAIN_KIND.get(r['name']) if r and r['apt'] else None
    if not kind:
        return
    lo, hi = u0 - CURTAIN_SIDE, u1 + CURTAIN_SIDE
    s0, s1 = sorted((face, face + sgn * CURTAIN_DEPTH))
    # the walls across, and the walls on the edges of the section (the wall between two sections is on one sheet only)
    runs = [(-1.0, 0.15), (15.85, 17.0)] if along_x else [(-1.0, 0.15), (DEPTH - 0.15, DEPTH + 1.0)]
    for w in d['walls']:
        x0, y0, x1, y1 = w['box']
        if (abs(x0 - x1) < 0.02) != along_x:
            continue
        a, c0, c1 = (x0, y0, y1) if along_x else (y0, x0, x1)
        if c0 < s1 - 0.01 and c1 > s0 + 0.01:
            runs.append((a - w['t'] / 2, a + w['t'] / 2))
    for o in d['openings']:
        x0, y0, x1, y1 = o['box']
        same = (abs(y0 - line) < 0.02 and abs(y1 - line) < 0.02) if along_x else (abs(x0 - line) < 0.02 and abs(x1 - line) < 0.02)
        if o['kind'] == 'ext_door' and same:
            runs.append((x0, x1) if along_x else (y0, y1))
    for a, b in runs:
        if b <= u0 + 0.01:
            lo = max(lo, b + CURTAIN_GAP)
        elif a >= u1 - 0.01:
            hi = min(hi, a - CURTAIN_GAP)
    for o in d['openings']:
        # the leaf of a door of the room must not reach the curtains: the plans have no such door
        x0, y0, x1, y1 = o['box']
        hx, hy = (x1, y1) if o.get('hinge_end') else (x0, y0)
        hu, hc = (hx, hy) if along_x else (hy, hx)
        reach = math.hypot(x1 - x0, y1 - y0) + 0.05
        if o['kind'] in ('door', 'apt_door') and lo - reach < hu < hi + reach and s0 - reach < hc < s1 + reach:
            print('curtains: a door swings into the curtains of a window', lvl, o['box'], (u0, u1))
    z0 = EL[lvl]
    levels = (z0, z0 + WIN_SILL, z0 + WIN_HEAD, z0 + CEIL)
    if along_x:
        (a0, a1), (b0, b1) = sorted((t.X(u0), t.X(u1))), sorted((t.X(lo), t.X(hi)))
        curtain_place(0, kind, r['apt'], r['name'], lvl, 0, face, sgn, a0, a1, b0, b1, levels)
    else:
        curtain_place(0, kind, r['apt'], r['name'], lvl, 1, t.X(face), t.sign * sgn, u0, u1, lo, hi, levels)


def interior_mat(lvl, X, Y, Z):
    py = -Y
    if lvl == 'AT':
        return 'concrete'
    if in_stairhall(X, py):
        return 'stairpaint'
    if lvl == 'B1':
        return 'whitewash'
    r = room_at(lvl, X, py, 0.6)
    return WALL_MAT.get(r['name'], 'plaster') if r else 'plaster'


def outer(c, n):
    X, Y, _ = c
    return (n[1] > 0.5 and abs(Y - 0.15) < 2e-3) or (n[1] < -0.5 and abs(Y + 9.95) < 2e-3) or \
           (n[0] < -0.5 and abs(X + 0.15) < 2e-3) or (n[0] > 0.5 and abs(X - 64.15) < 2e-3)


def facade_mat(Z):
    return 'plinth' if Z < -0.05 else 'stone'


def wall_resolver(lvl, ext, along_x):
    def f(k, c, n):
        X, Y, Z = c
        if k in ('+z', '-z'):
            return 'flashing' if Z > PARAPET - 0.01 else 'concrete'
        if outer(c, n):
            return facade_mat(Z)
        jamb = (k in ('+x', '-x')) if along_x else (k in ('+y', '-y'))
        if ext and jamb and Z > -0.05:
            return 'concrete'    # smooth concrete reveals, as the head and the sill (owner's photo)
        if ext and (jamb or Z > ROOF_EDGE + ROOF_T - 0.01):
            return facade_mat(Z)
        return interior_mat(lvl, X + n[0] * 0.1, Y + n[1] * 0.1, Z)
    return f


def wall_z(lvl, t):
    z0 = EL[lvl]
    if lvl == 'B1':
        return [(z0, 0.0)]
    if lvl == 'AT':
        if t >= 0.29:
            return [(z0, ROOF_EDGE + ROOF_T), (ROOF_EDGE + ROOF_T, PARAPET)]
        return [(z0, ROOF_EDGE)]
    return [(z0, z0 + FH)]


def split_z(lvl, za, zb):
    if lvl == 'AT' and za < ROOF_EDGE + ROOF_T < zb:
        return [(za, ROOF_EDGE + ROOF_T), (ROOF_EDGE + ROOF_T, zb)]
    return [(za, zb)]


def add_wall(g, lvl, t, along_x, u0, u1, line, th, za, zb):
    """Wall piece in section-local coordinates, dedupe shared section walls."""
    if along_x:
        x0, x1, y0, y1 = u0, u1, line - th / 2, line + th / 2
    else:
        x0, x1, y0, y1 = line - th / 2, line + th / 2, u0, u1
    a, b = sorted((t.X(x0), t.X(x1)))
    for z0, z1 in split_z(lvl, za, zb):
        key = (round(a, 2), round(b, 2), round(-y1, 2), round(-y0, 2), round(z0, 2), round(z1, 2))
        if key in WALL_KEYS:
            continue
        WALL_KEYS.add(key)
        box(g, a, b, -y1, -y0, z0, z1, wall_resolver(lvl, th >= 0.29, along_x))


def is_stair_front(lvl, along_x, line, u0, u1):
    return lvl != 'AT' and along_x and abs(line) < 0.02 and u0 >= STAIR_X[0] - 0.01 and u1 <= STAIR_X[1] + 0.01


# ----------------------------------------------------------------------------- openings and doors

def lbox(t, g, along_x, u0, u1, d0, d1, z0, z1, mat, skip=()):
    if along_x:
        t.box(g, u0, u1, d0, d1, z0, z1, mat, skip=skip)
    else:
        t.box(g, d0, d1, u0, u1, z0, z1, mat, skip=skip)


def wkey(t, along_x, axis, s):
    """World box face key ('+x', '-y', ...) of the local direction s (+1/-1) along the axis 'u' or 'd'."""
    v = t.V(lpt(along_x, s if axis == 'u' else 0, s if axis == 'd' else 0, 0))
    i = 0 if abs(v[0]) > 0.5 else 1
    return ('+' if v[i] > 0 else '-') + 'xy'[i]


def lpt(along_x, u, d, z):
    return (u, d, z) if along_x else (d, u, z)


def window_unit(t, along_x, line, sgn, u0, u1, zs, zh, glass='glass', style='room'):
    """White window in an opening u0..u1, zs..zh; sgn points into the building (houses 16 and 20 have white windows).
    style 'room': the wooden double window of the owner's photo, an outer and an inner sash in each light;
    3 sashes (narrow, wide, narrow) from 1.4 m, else 2. 'single': one sash. 'loggia': 3 equal sashes, no sills. 'balcony': the window beside a balcony door (owner's photo),
    2 equal sashes. Stair windows (stair_glass) have one centre mullion and no sashes."""
    g = GEO['deco']
    dc, fd, fw = line + sgn * 0.04, 0.035, 0.06
    stair = glass == 'stair_glass'
    fmat = 'frame'

    w = u1 - u0
    if stair:
        ratios, mw = (1, 1), fw
    elif w < 0.9 or style == 'single':
        ratios, mw = (1,), 0.08
    elif style == 'loggia':
        ratios, mw = (1, 1, 1), 0.08
    elif style == 'room' and w >= 1.4:
        ratios, mw = (0.3, 0.4, 0.3), 0.08
    else:
        ratios, mw = (1, 1), 0.08
    # stiles full height, rails between them, mullions between the rails: the faces meet edge to edge.
    # Faces against the reveal or against another frame part are hidden and left out.
    um, up = wkey(t, along_x, 'u', -1), wkey(t, along_x, 'u', 1)
    lbox(t, g, along_x, u0, u0 + fw, dc - fd, dc + fd, zs, zh, fmat, skip=('+z', '-z', um))
    lbox(t, g, along_x, u1 - fw, u1, dc - fd, dc + fd, zs, zh, fmat, skip=('+z', '-z', up))
    lbox(t, g, along_x, u0 + fw, u1 - fw, dc - fd, dc + fd, zs, zs + fw, fmat, skip=('-z', um, up))
    lbox(t, g, along_x, u0 + fw, u1 - fw, dc - fd, dc + fd, zh - fw, zh, fmat, skip=('+z', um, up))
    ga, gb = u0 + fw, u1 - fw
    span = gb - ga - mw * (len(ratios) - 1)
    spans, a = [], ga
    for i, r in enumerate(ratios):
        b = a + span * r / sum(ratios)
        spans.append((a, b))
        if i < len(ratios) - 1:
            lbox(t, g, along_x, b, b + mw, dc - fd, dc + fd, zs + fw, zh - fw, fmat, skip=('+z', '-z'))
            a = b + mw
    if not stair:
        # a sash in each light: the outer one 12 mm proud of the frame, the inner one 12 mm into the room;
        # the glass is between them. The inner sash is wider, so that its edge shows inside the outer sash
        # (owner's photo). A 6 mm gap to the frame keeps the faces apart. The faces toward the glass and into the
        # 6 mm gap are left out.
        gap = 0.006
        za, zb = zs + fw + gap, zh - fw - gap
        layers = ((sorted((dc - sgn * (fd + 0.012), dc - sgn * 0.008)), 'sash', wkey(t, along_x, 'd', sgn), 0.045),
                  (sorted((dc + sgn * 0.008, dc + sgn * (fd + 0.012))), 'sash', wkey(t, along_x, 'd', -sgn), 0.065))
        for a, b in spans:
            a, b = a + gap, b - gap
            for (d0, d1), m, gk, sw in layers:
                lbox(t, g, along_x, a, b, d0, d1, za, za + sw, m, skip=(gk, '-z', um, up))
                lbox(t, g, along_x, a, b, d0, d1, zb - sw, zb, m, skip=(gk, '+z', um, up))
                lbox(t, g, along_x, a, a + sw, d0, d1, za + sw, zb - sw, m, skip=(gk, '+z', '-z', um))
                lbox(t, g, along_x, b - sw, b, d0, d1, za + sw, zb - sw, m, skip=(gk, '+z', '-z', up))
    # one breakable pane per light; the texture spans the whole opening as before (stair windows)
    for a, b in spans:
        pts = [lpt(along_x, a, dc, zs + fw), lpt(along_x, b, dc, zs + fw), lpt(along_x, b, dc, zh - fw), lpt(along_x, a, dc, zh - fw)]
        ua, ub = (a - ga) / (gb - ga), (b - ga) / (gb - ga)
        PANES.append(dict(pts=[t.P(*p) for p in pts], mat=glass, door=None, uv=[(ua, 0), (ub, 0), (ub, 1), (ua, 1)]))
    if style == 'loggia':        # it stands on the cap of the screen
        return
    d_in = line + sgn * 0.15
    # the inner sill board stands 8 mm proud of the wall top in the opening, so that the two faces are not coplanar
    lbox(t, g, along_x, u0 - 0.05, u1 + 0.05, min(line + sgn * 0.08, d_in + sgn * 0.06), max(line + sgn * 0.08, d_in + sgn * 0.06), zs - 0.035, zs + 0.008, 'frame')
    d_out = line - sgn * 0.15
    lbox(t, g, along_x, u0 - 0.02, u1 + 0.02, min(d_out - sgn * 0.06, line - sgn * 0.08), max(d_out - sgn * 0.06, line - sgn * 0.08), zs - 0.035, zs - 0.01, 'drip')


def door_leaf(name, t, along_x, line, u0, u1, z0, z1, depth_c, thick, mat, swing_local, kind, glass_top=None,
              hinge_end=False, fixed=False, outside=None):
    """Hinged leaf at u0 (at u1 with hinge_end). swing_local: unit vector in section-local x/y toward which the leaf
    opens; with fixed the game always opens it that way, otherwise away from the player. outside: unit vector in
    section-local x/y toward the landing; a flat door ('apt_door') then gets its leatherette padding, number plate,
    peephole and escutcheons. All parts stay within thick / 2 + 0.057 of depth_c (the handle): the door box of the
    game does not grow."""
    g = Geo()
    if glass_top:
        fw = 0.07
        lbox(t, g, along_x, u0, u0 + fw, depth_c - thick / 2, depth_c + thick / 2, z0, z1, mat)
        lbox(t, g, along_x, u1 - fw, u1, depth_c - thick / 2, depth_c + thick / 2, z0, z1, mat)
        lbox(t, g, along_x, u0 + fw, u1 - fw, depth_c - thick / 2, depth_c + thick / 2, z0, glass_top, mat)
        lbox(t, g, along_x, u0 + fw, u1 - fw, depth_c - thick / 2, depth_c + thick / 2, z1 - fw, z1, mat)
        pts = [lpt(along_x, u0 + fw, depth_c, glass_top), lpt(along_x, u1 - fw, depth_c, glass_top), lpt(along_x, u1 - fw, depth_c, z1 - fw), lpt(along_x, u0 + fw, depth_c, z1 - fw)]
        PANES.append(dict(pts=[t.P(*p) for p in pts], mat='glass', door=name, uv=[(0, 0), (1, 0), (1, 1), (0, 1)]))
    else:
        lbox(t, g, along_x, u0, u1, depth_c - thick / 2, depth_c + thick / 2, z0, z1, mat)
        # handle
        hz = z0 + 1.0
        hu0, hu1, hm0, hm1 = (u0 + 0.04, u0 + 0.14, u0 + 0.045, u0 + 0.065) if hinge_end else (u1 - 0.14, u1 - 0.04, u1 - 0.065, u1 - 0.045)
        for s in (-1, 1):
            lbox(t, g, along_x, hu0, hu1, depth_c + s * (thick / 2 + 0.045) - 0.012, depth_c + s * (thick / 2 + 0.045) + 0.012, hz - 0.012, hz + 0.012, 'drip')
            lbox(t, g, along_x, hm0, hm1, *sorted((depth_c + s * thick / 2, depth_c + s * (thick / 2 + 0.045))), hz - 0.01, hz + 0.01, 'drip')
        if kind == 'apt_door' and outside:
            flat_door_detail(t, g, along_x, u0, u1, z0, z1, depth_c, thick, hinge_end, outside)
    ha, hb = (u1, u0) if hinge_end else (u0, u1)
    hinge = t.P(*lpt(along_x, ha, depth_c, z0))
    end = t.P(*lpt(along_x, hb, depth_c, z0))
    dx, dy = end[0] - hinge[0], end[1] - hinge[1]
    sw = t.V((swing_local[0], swing_local[1], 0))
    angle = math.pi / 2 if (-dy * sw[0] + dx * sw[1]) > 0 else -math.pi / 2
    DOORS.append((name, g, hinge, angle * 0.94, kind, fixed))


def flat_door_detail(t, g, along_x, u0, u1, z0, z1, depth_c, thick, hinge_end, outside):
    """The landing side of a flat door: leatherette padding (inset 0.05, 0.015 thick), a brass number plate, a peephole
    through the leaf, and an escutcheon above and below the handle on both faces (latch side)."""
    s = (1 if outside[1] > 0 else -1) if along_x else (1 if outside[0] > 0 else -1)
    face = depth_c + s * thick / 2
    pad = face + s * 0.015
    back = lambda sg: (wkey(t, along_x, 'd', -sg),)
    lbox(t, g, along_x, u0 + 0.05, u1 - 0.05, *sorted((face, pad)), z0 + 0.05, z1 - 0.05, 'door_leather', skip=back(s))
    uc = (u0 + u1) / 2
    lbox(t, g, along_x, uc - 0.05, uc + 0.05, *sorted((pad, pad + s * 0.003)), z0 + 1.62, z0 + 1.69, 'door_brass', skip=back(s))
    # peephole: an octagonal brass tube through the leaf, 3 mm proud of the padding outside, 12 mm proud inside
    r, zc, n = 0.012, z0 + 1.50, 8
    da, db = depth_c - s * (thick / 2 + 0.012), pad + s * 0.003
    ring = [(uc + r * math.cos(2 * math.pi * i / n), zc + r * math.sin(2 * math.pi * i / n)) for i in range(n)]
    P = lambda u, d, z: t.P(*lpt(along_x, u, d, z))
    for d, sg in ((da, -s), (db, s)):
        nd = t.V(lpt(along_x, 0, sg, 0))
        g.poly([P(u, d, z) for u, z in ring], 'door_brass', nd)
    for i in range(n):
        (ua, za), (ub, zb) = ring[i], ring[(i + 1) % n]
        mu, mz = (ua + ub) / 2 - uc, (za + zb) / 2 - zc
        g.poly([P(ua, da, za), P(ub, da, zb), P(ub, db, zb), P(ua, db, za)], 'door_brass', t.V(lpt(along_x, mu, 0, mz)))
    # escutcheons: 0.035 x 0.004 x 0.07 at 0.85 and 1.20 m, 0.08 m from the latch edge, on both faces
    ue = u0 + 0.08 if hinge_end else u1 - 0.08
    for sg, base in ((s, pad), (-s, depth_c - s * thick / 2)):
        for ze in (z0 + 0.85, z0 + 1.20):
            lbox(t, g, along_x, ue - 0.0175, ue + 0.0175, *sorted((base, base + sg * 0.004)), ze - 0.035, ze + 0.035,
                 'door_brass', skip=back(sg))


def lining(t, along_x, u0, u1, line, th, z0, zh):
    g = GEO['deco']
    d0, d1 = line - th / 2 - 0.012, line + th / 2 + 0.012
    lbox(t, g, along_x, u0, u0 + 0.03, d0, d1, z0, zh, 'frame')
    lbox(t, g, along_x, u1 - 0.03, u1, d0, d1, z0, zh, 'frame')
    lbox(t, g, along_x, u0, u1, d0, d1, zh - 0.03, zh, 'frame')


def wall_thickness(d, along_x, line, u0, u1, default):
    best = 0
    for w in d['walls']:
        x0, y0, x1, y1 = w['box']
        if along_x and abs(y0 - y1) < 0.02 and abs(y0 - line) < 0.02 and (abs(x1 - u0) < 0.03 or abs(x0 - u1) < 0.03):
            best = max(best, w['t'])
        if not along_x and abs(x0 - x1) < 0.02 and abs(x0 - line) < 0.02 and (abs(y1 - u0) < 0.03 or abs(y0 - u1) < 0.03):
            best = max(best, w['t'])
    return best or default


def facade_side(along_x, line):
    if along_x and abs(line) < 0.02:
        return 'front'
    if along_x and abs(line - DEPTH) < 0.02:
        return 'rear'
    return None


def register_open(t, along_x, line, u0, u1, z0, z1):
    side = facade_side(along_x, line)
    if side:
        a, b = sorted((t.X(u0), t.X(u1)))
        FACADE_OPEN[side].append((a, b, z0, z1))


# ----------------------------------------------------------------------------- level builder

def wall_end(d, along_x, line, u, side, th):
    """How far a wall runs past its end point u (negative: stops short of it), so that walls that meet never overlap
    with coplanar faces. Two coplanar faces with different materials flicker (z-fighting).
    side: +1 at the u1 end, -1 at the u0 end. At a perpendicular wall that runs on through the point, the wall stops at
    its face. At a collinear wall that continues, it stops at the point. At an L corner the wall along x runs to the
    outer face of the other wall and the wall along y stops at the face of the wall along x. A free end runs on by th/2.
    The section edges (party walls) and the facades count as walls through the point where the sheet has none."""
    tol = 0.03
    through, corner, collinear = [], [], False
    for w in d['walls']:
        x0, y0, x1, y1 = w['box']
        q_along_x = abs(y0 - y1) < 0.02
        q_line, q0, q1 = (y0, x0, x1) if q_along_x else (x0, y0, y1)
        if q_along_x == along_x:
            if abs(q_line - line) < tol and ((side > 0 and abs(q0 - u) < tol) or (side < 0 and abs(q1 - u) < tol) or q0 + tol < u < q1 - tol):
                collinear = True
        elif abs(q_line - u) < tol and q0 - tol <= line <= q1 + tol:
            (through if q0 + tol < line < q1 - tol else corner).append(w['t'])
    if not through and not corner:
        if along_x and (abs(u) < tol or abs(u - 16) < tol):
            through.append(0.14)
        if not along_x and (abs(u) < tol or abs(u - DEPTH) < tol):
            through.append(0.3)
    if through:
        return -max(through) / 2
    if collinear:
        return 0.0
    if corner:
        return max(corner) / 2 if along_x else -max(corner) / 2
    return th / 2


def build_level(lvl):
    z0 = EL[lvl]
    gs = GEO['solid']
    for sec, (off, sign, src) in SECTIONS.items():
        t = Tr(off, sign)
        d = level_data(lvl, sec)
        segs = plan_segments(d)
        ends = []
        for o in d['openings']:
            x0, y0, x1, y1 = o['box']
            ends += [(x0, y0), (x1, y1)]
        at_opening = lambda x, y: any(abs(x - a) < 0.03 and abs(y - b) < 0.03 for a, b in ends)
        balcony_doors = [o['box'] for o in d['openings'] if o['kind'] == 'ext_door'] if lvl in FLOORS else []
        # walls
        for w in d['walls']:
            x0, y0, x1, y1 = w['box']
            th = w['t']
            along_x = abs(y0 - y1) < 0.02
            u0, u1, line = (x0, x1, y0) if along_x else (y0, y1, x0)
            if u1 - u0 < 0.02 or is_stair_front(lvl, along_x, line, u0, u1):
                continue
            e0 = 0 if at_opening(x0, y0) else wall_end(d, along_x, line, u0, -1, th)
            e1 = 0 if at_opening(x1, y1) else wall_end(d, along_x, line, u1, 1, th)
            for za, zb in wall_z(lvl, th):
                add_wall(gs, lvl, t, along_x, u0 - e0, u1 + e1, line, th, za, zb)
        # openings
        for i, o in enumerate(d['openings']):
            kind = o['kind']
            x0, y0, x1, y1 = o['box']
            along_x = abs(y0 - y1) < 0.02
            u0, u1, line = (x0, x1, y0) if along_x else (y0, y1, x0)
            if is_stair_front(lvl, along_x, line, u0, u1):
                continue
            ext = kind in ('window', 'ext_door')
            th = wall_thickness(d, along_x, line, u0, u1, 0.3 if ext else 0.08)
            ztop = max(zb for _, zb in wall_z(lvl, th))
            sgn = 1 if line < (DEPTH / 2 if along_x else 8.0) else -1
            if kind == 'window':
                hole = (z0 + WIN_SILL, z0 + WIN_HEAD)
            elif kind == 'ext_door' and lvl == 'B1':
                hole = (-0.76, -0.44)
            elif kind == 'ext_door' and lvl == 'AT':
                hole = (14.47, 14.65)
            elif kind == 'ext_door':
                hole = (z0 + BDOOR_SILL, z0 + WIN_HEAD)
            else:
                hole = (z0, z0 + (2.0 if lvl == 'B1' else DOOR_H))
            add_wall(gs, lvl, t, along_x, u0, u1, line, th, z0, hole[0])
            add_wall(gs, lvl, t, along_x, u0, u1, line, th, hole[1], ztop)
            name = f'door_{lvl}_{sec}_{i}'
            if kind == 'window':
                style = 'balcony' if any(beside(o['box'], bd) for bd in balcony_doors) else 'room'
                window_unit(t, along_x, line, sgn, u0, u1, *hole, style=style)
                register_open(t, along_x, line, u0, u1, *hole)
                if lvl in FLOORS:
                    curtain_window(lvl, t, d, along_x, line, sgn, th, u0, u1)
            elif kind == 'ext_door' and lvl == 'B1':
                lbox(t, GEO['deco'], along_x, u0, u1, line - 0.02, line + 0.02, *hole, 'basement_glass')
            elif kind == 'ext_door' and lvl == 'AT':
                lbox(t, GEO['deco'], along_x, u0, u1, line - 0.01, line + 0.01, *hole, 'vent')
            elif kind == 'ext_door':
                lining(t, along_x, u0, u1, line, 0.12, hole[0], hole[1])
                n = (0, sgn) if along_x else (sgn, 0)
                door_leaf(name, t, along_x, line, u0 + 0.03, u1 - 0.03, hole[0], hole[1] - 0.03, line + sgn * 0.04, 0.06, 'frame', n, 'balcony', glass_top=hole[0] + 0.8)
                register_open(t, along_x, line, u0, u1, *hole)
            else:
                lining(t, along_x, u0, u1, line, th, z0, hole[1])
                cx, cy = ((u0 + u1) / 2, line) if along_x else (line, (u0 + u1) / 2)
                if 'swing' in o:
                    n = tuple(o['swing'])
                    mat = 'door_white'
                elif kind == 'apt_door':
                    vx, vy = cx - 8.0, cy - 2.45
                    n = (0, 1 if vy > 0 else -1) if along_x else (1 if vx > 0 else -1, 0)
                    mat = 'door_apartment'
                    landing = (-n[0], -n[1])              # n points into the flat
                else:
                    if along_x:
                        n = (0, 1) if ray(segs, cx, cy + 0.05, 0, 1) > ray(segs, cx, cy - 0.05, 0, -1) else (0, -1)
                    else:
                        n = (1, 0) if ray(segs, cx + 0.05, cy, 1, 0) > ray(segs, cx - 0.05, cy, -1, 0) else (-1, 0)
                    mat = 'boards' if lvl == 'B1' else 'door_white'
                door_leaf(name, t, along_x, line, u0 + 0.03, u1 - 0.03, z0 + 0.01, hole[1] - 0.04, line, 0.04, mat, n, kind,
                          hinge_end=o.get('hinge_end', False), fixed='swing' in o,
                          outside=landing if kind == 'apt_door' and 'swing' not in o else None)
        # slabs and floors
        if lvl == 'B1':
            t.box(gs, 0, 16, 0, DEPTH, z0 - 0.3, z0, slab_resolver(lvl))
        elif lvl == 'AT':
            hatch = hatch_local(sec)
            hx0, hy0, hx1, hy1 = hatch
            for r in ((0, 16, 0, hy0), (0, 16, hy1, DEPTH), (0, hx0, hy0, hy1), (hx1, 16, hy0, hy1)):
                t.box(gs, r[0], r[1], r[2], r[3], z0 - SLAB, z0, slab_resolver('AT_slab'))
            build_attic(t, d, hatch)
        else:
            for r in ((0, STAIR_X[0], 0, DEPTH), (STAIR_X[1], 16, 0, DEPTH), (STAIR_X[0], STAIR_X[1], Y_MAIN, DEPTH)):
                t.box(gs, r[0], r[1], r[2], r[3], z0 - SLAB, z0, slab_resolver(lvl))
            for sx0, sy0, sx1, sy1 in d['shafts']:
                t.box(gs, sx0, sx1, sy0, sy1, z0, z0 + FH, lambda k, c, n: 'concrete' if k in ('+z', '-z') else interior_mat(lvl, c[0] + n[0] * 0.1, c[1] + n[1] * 0.1, c[2]))
            for i, b in enumerate(d['balconies']):
                build_balcony(t, lvl, b, f'{lvl}-{sec}-{i}')
    if lvl in FLOORS:
        for r in ROOMS[lvl]:
            m = FLOOR_MAT.get(r['name'])
            if m:
                zf = z0 + FLOOR_LIFT[r['name']]
                GEO['deco'].poly([(r['X0'], -r['Y0'], zf), (r['X1'], -r['Y0'], zf), (r['X1'], -r['Y1'], zf), (r['X0'], -r['Y1'], zf)], m, (0, 0, 1))


def slab_resolver(lvl):
    def f(k, c, n):
        X, Y, Z = c
        if k == '+z':
            if lvl == 'AT_slab':
                return 'concrete'
            return 'terrazzo' if in_stairhall(X, -Y) and lvl != 'B1' else 'concrete'
        if k == '-z':
            if lvl in ('B1', 'F1'):
                return None if lvl == 'B1' else 'concrete'
            return 'stair_ceiling' if in_stairhall(X, -Y) and lvl != 'AT_slab' else 'ceiling'
        return 'concrete'
    return f


def beside(box, other, gap=0.1):
    """True if two openings on one wall line are next to each other (a window and its balcony door)."""
    x0, y0, x1, y1 = box
    a0, b0, a1, b1 = other
    if abs(y0 - y1) < 0.02 and abs(b0 - b1) < 0.02 and abs(y0 - b0) < 0.02:
        return abs(x0 - a1) < gap or abs(a0 - x1) < gap
    if abs(x0 - x1) < 0.02 and abs(a0 - a1) < 0.02 and abs(x0 - a0) < 0.02:
        return abs(y0 - b1) < gap or abs(b0 - y1) < gap
    return False


def _unit(v):
    n = math.sqrt(v[0] ** 2 + v[1] ** 2 + v[2] ** 2)
    return (v[0] / n, v[1] / n, v[2] / n)


def blob(g, c, r, mat, rot):
    """Octahedron at c (world) with radii r = (rx, ry, rz), turned by the Euler angles rot: a clump of leaves."""
    R = Euler(rot).to_matrix()
    cv = Vector(c)
    ax = [R @ Vector((r[0], 0, 0)), R @ Vector((0, r[1], 0)), R @ Vector((0, 0, r[2]))]
    px, nx, py, ny, pz, nz = (tuple(cv + s * a) for a in ax for s in (1, -1))
    for a, b in ((px, py), (py, nx), (nx, ny), (ny, px)):
        for z in (pz, nz):
            tri = [a, b, z]
            m = tuple(sum(p[i] for p in tri) / 3 - c[i] for i in range(3))
            g.poly(tri, mat, m)


def blossom(g, c, nrm, r, mat, phase):
    """A petunia: a shallow five-sided funnel at c (world) that opens toward nrm, both sides visible."""
    ref = (0, 0, 1) if abs(nrm[2]) < 0.9 else (1, 0, 0)
    u = _unit((nrm[1] * ref[2] - nrm[2] * ref[1], nrm[2] * ref[0] - nrm[0] * ref[2], nrm[0] * ref[1] - nrm[1] * ref[0]))
    v = (nrm[1] * u[2] - nrm[2] * u[1], nrm[2] * u[0] - nrm[0] * u[2], nrm[0] * u[1] - nrm[1] * u[0])
    rim = []
    for k in range(5):
        a = phase + k * 2 * math.pi / 5
        rim.append(tuple(c[i] + r * (math.cos(a) * u[i] + math.sin(a) * v[i]) for i in range(3)))
    q = tuple(c[i] - 0.5 * r * nrm[i] for i in range(3))
    back = tuple(-x for x in nrm)
    uv = [((PETALS.index(mat) + 0.5) / 8, 0.5)] * 3          # the column of this colour in the palette 'petals'
    for k in range(5):
        tri = [q, rim[k], rim[(k + 1) % 5]]
        g.poly(tri, 'petal', nrm, uv)
        g.poly(tri, 'petal', back, uv)


def flower_box(t, x0, x1, yc, out, zb, rnd):
    """A terracotta box of petunias that hangs on the balcony rail (owner's photo). x0..x1 along the rail, yc the rail
    line (plan y), out the outward sign of plan y, zb the bottom of the box."""
    g = GEO['deco']
    h, dep = 0.14, 0.17
    ya, yb = yc - dep / 2, yc + dep / 2
    t.box(g, x0, x1, ya, yb, zb, zb + h, lambda k, c, n: 'soil' if k == '+z' else 'planter')
    top = zb + h
    tall = rnd.uniform(0.14, 0.24)      # height of the mound of leaves above the box
    clumps = []                          # (x, y, z, size, outward lean) in section-local coordinates
    for _ in range(int((x1 - x0) * 45)):
        s = rnd.uniform(0.035, 0.06)
        if rnd.random() < 0.25:          # stems that trail over the outer side of the box
            x = rnd.uniform(x0 + 0.02, x1 - 0.02)
            y = yc + out * (dep / 2 + rnd.uniform(0.01, 0.05))
            z = top - rnd.uniform(0.0, 0.13)
            lean = 1.0
        else:
            x = rnd.uniform(x0 + 0.03, x1 - 0.03)
            f = rnd.uniform(-0.7, 1.1)  # across the box, a little more on the outer side
            y = yc + out * f * dep / 2
            z = top + max(0.0, tall * (1 - 0.6 * f * f) * rnd.uniform(0.3, 1.0))
            lean = 0.5 + 0.4 * f
        clumps.append((x, y, z, s, lean))
        blob(g, t.P(x, y, z), (s * rnd.uniform(1.0, 1.4), s, s * rnd.uniform(0.6, 0.9)), 'leaf',
             (rnd.uniform(-0.6, 0.6), rnd.uniform(-0.6, 0.6), rnd.uniform(0, math.pi)))
    # the flowers sit on the outside of the clumps and look up and out
    colours = rnd.sample(PETALS, rnd.choice((1, 2, 3)))
    for _ in range(int((x1 - x0) * 70)):
        x, y, z, s, lean = rnd.choice(clumps)
        n = _unit((rnd.uniform(-0.6, 0.6), out * (lean + rnd.uniform(-0.2, 0.4)), rnd.uniform(0.3, 1.0)))
        p = (x + n[0] * s, y + n[1] * s, z + n[2] * s * 0.8)
        blossom(g, t.P(*p), _unit(t.V(n)), rnd.uniform(0.03, 0.045), rnd.choice(colours), rnd.uniform(0, 1.3))


PETALS = ('petal_purple', 'petal_violet', 'petal_magenta', 'petal_pink', 'petal_white')


def build_balcony(t, lvl, b, seed):
    z0 = EL[lvl]
    x0, y0, x1, y1 = b
    front = y1 <= 0.01
    yw = -0.15 if front else DEPTH + 0.15
    yo = y0 if front else y1
    gs, gd, gc = GEO['solid'], GEO['deco'], GEO['col']
    a, c = sorted((t.X(x0), t.X(x1)))
    BALCONIES.append(dict(X0=round(a, 3), X1=round(c, 3), Z0=round(min(yw, yo), 3), Z1=round(max(yw, yo), 3), wall=yw, Y=z0, level=lvl))
    t.box(gs, x0, x1, min(yw, yo), max(yw, yo), z0 - 0.14, z0 - 0.04, 'concrete')
    t.box(gs, x0, x1, *sorted((yw, yw + (yo - yw) * 0.2)), z0 - 0.30, z0 - 0.14, 'concrete')
    out = 1 if yo > yw else -1
    # A thin folded edge under the screens. End short of the steel corner
    # posts, with the back against the existing slab. Shared by 16 and 20.
    t.box(gd, x0 + 0.03, x1 - 0.03, *sorted((yo, yo + out * 0.029)),
          z0 - 0.072, z0 - 0.042, 'flashing', skip=('-y' if front else '+y',))
    zs0, zs1, zr = z0 + 0.04, z0 + 0.90, z0 + 0.99
    xm = (x0 + x1) / 2
    # two screens with a gap at the middle post (owner's photo)
    for a, c in ((x0 + 0.03, xm - 0.1), (xm + 0.1, x1 - 0.03)):
        t.box(gs, a, c, *sorted((yo, yo + out * 0.02)), zs0, zs1,
              lambda side, ctr, n: 'aged_screen' if n[1] == -out else 'screen')
    for xs in (x0, x1):
        t.box(gs, xs - 0.015, xs + 0.015, *sorted((yw, yo)), zs0, zs1, 'metal_dark')
    for xp in (x0, xm, x1):
        t.box(gd, xp - 0.025, xp + 0.025, yo - 0.025, yo + 0.025, z0 - 0.04, zr, 'metal_dark')
    t.beam(gd, (x0, yo, zr), (x1, yo, zr), 0.05, 0.05, 'metal_dark')
    for xs in (x0, x1):
        t.beam(gd, (xs, yw, zr), (xs, yo, zr), 0.05, 0.05, 'metal_dark')
    # flower boxes on about half of the balconies, 1 or 2 on the front rail
    rnd = random.Random(seed)
    if rnd.random() < 0.55:
        half = (x1 - x0) / 2
        n_box = 1 if rnd.random() < 0.6 else 2
        halves = [rnd.choice((0, 1))] if n_box == 1 else [0, 1]
        for hh in halves:
            ln = rnd.uniform(0.5, 0.75)
            a = x0 + hh * half + rnd.uniform(0.12, half - ln - 0.12)
            flower_box(t, a, a + ln, yo, out, zr + 0.03, rnd)
    t.box(gc, x0, x1, *sorted((yo, yo + out * 0.04)), z0 - 0.04, z0 + 1.25, 'concrete')
    for xs in (x0, x1):
        t.box(gc, xs - 0.02, xs + 0.02, *sorted((yw, yo)), z0 - 0.04, z0 + 1.25, 'concrete')


def balcony_hood(g, x0, x1, wall, edge, z, finish):
    """Folded roof on wall brackets. It stays above the opening even if the slab falls."""
    lip = edge + math.copysign(0.13, edge)
    hexa(g, [(x, y, z + dz + h) for h in (0, 0.045)
             for x, y, dz in ((x0, wall, 2.53), (x1, wall, 2.53), (x1, lip, 2.36), (x0, lip, 2.36))], finish)
    box(g, x0, x1, *sorted((lip, lip + math.copysign(0.027, lip))),
        z + 2.315, z + 2.405, 'metal_dark', skip=('-y' if lip > 0 else '+y',))
    for x in (x0 + 0.03, x1 - 0.03):
        beam(g, (x, wall, z + 2.51), (x, lip, z + 2.34), 0.04, 0.05, 'metal_dark')
        beam(g, (x, wall, z + 1.77), (x, edge, z + 2.36), 0.032, 0.032, 'metal_dark')


def rear_dish(g, x, wall, z):
    """View 18. A shallow pressed dish on a wall bracket, tilted toward the sky."""
    centre = Vector((x, wall - 0.57, z))
    forward = Vector((0.39, -0.84, 0.37)).normalized()
    right = Vector((-forward.y, forward.x, 0)).normalized()
    up = forward.cross(right)
    beam(g, (x, wall, z - 0.25), centre, 0.055, 0.045, 'galvanized')
    beam(g, (x, wall, z), centre, 0.04, 0.04, 'metal_dark')

    def point(r, i, back):
        angle = math.tau * i / 16
        radial = right * math.cos(angle) + up * math.sin(angle)
        return tuple(centre + radial * r + forward * (0.53 * r * r - back))

    for i in range(16):
        for thickness, n, material in ((0, forward, 'frame'), (0.016, -forward, 'gar_white')):
            a, b = point(0.2, i, thickness), point(0.2, i + 1, thickness)
            g.poly([point(0, i, thickness), a, b], material, n)
            g.poly([a, point(0.395, i, thickness), point(0.395, i + 1, thickness), b], material, n)
        g.poly([point(0.395, i, 0), point(0.395, i, 0.016),
                point(0.395, i + 1, 0.016), point(0.395, i + 1, 0)], 'galvanized')
    tip = centre + forward * 0.43 - up * 0.095
    beam(g, point(0.39, 12, 0), tip, 0.019, 0.019, 'metal_dark')
    beam(g, tip, tip + up * 0.071, 0.052, 0.05, 'gar_white')


def balcony_fittings(coll, mats):
    """Individual repairs on the shared 16/20 structure, from the June street views.
    Attach in the frame of the existing decoration cell after linking the copy. Its
    house, level and blast field then apply without duplicating any structural mesh.
    Rail trim stays inside the 80 mm cut margin. Dishes and hoods mount on the wall.
    """
    cells, solids = defaultdict(Geo), defaultdict(Geo)
    # Terrace order from the park in views 17 and 18. The mounts and their
    # stand-off are inferred. Keep them on the masonry beside the openings.
    dishes = {('F5', 59): 1, ('F5', 43): 1, ('F5', 27): 1, ('F5', 21): 1,
              ('F4', 43): -1, ('F4', 11): 1, ('F3', 43): 1, ('F3', 37): -1,
              ('F3', 21): -1, ('F2', 37): 1, ('F2', 11): -1}
    for b in BALCONIES:
        x0, x1, z, lvl = b['X0'], b['X1'], b['Y'], b['level']
        mid = (x0 + x1) / 2
        section = 'ABCD'[int(mid // 16)]
        front = b['wall'] < 5
        # Blender Y points out of the street facade. The original split screens
        # cover the first 20 mm. Omit the back of each sheet against the screen.
        y, sign = (-b['Z0'], 1) if front else (-b['Z1'], -1)
        key = section + '_' + lvl
        if not front:
            side = dishes.get((lvl, round(mid)))
            if side:
                rear_dish(cells[key], mid + side * 1.825, -b['wall'], z + 1.78)
            if lvl == 'F5' and round(mid) in (5, 21, 27, 43, 53, 59):
                balcony_hood(solids[key], x0, x1, -b['wall'], y, z, 'gar_pipe' if mid > 56 else 'gar_zinc')
        elif lvl == 'F5' and section == 'B':
            balcony_hood(solids[SITE.K20_BLOCK[section] + '_F5'], x0, x1, -b['wall'], y, z, 'gar_zinc')
        if front and section == 'D' and lvl == 'F2':
            g = cells['D_F2']
            # Four short rusty clips on the top rail below the flower boxes.
            for f in (0.16, 0.36, 0.65, 0.87):
                x = x0 + (x1 - x0) * f
                box(g, x - 0.023, x + 0.023, y + 0.025, y + 0.073,
                    z + 0.966, z + 1.014, 'wt_rust', skip=('-y',))
            # The narrow horizontal ties show through the central gap.
            for h in (0.18, 0.76):
                for a, c in ((mid - 0.10, mid - 0.025), (mid + 0.025, mid + 0.10)):
                    box(g, a, c, y + 0.003, y + 0.017,
                        z + h, z + h + 0.014, 'metal_dark', skip=('-x', '+x'))
        if not front and section == 'D' and mid > 56 and lvl in ('F2', 'F3', 'F4'):
            # The east end of the last stack has three different repairs.
            side = {'F2': 'k14_sheet_white', 'F3': 'gar_zinc', 'F4': 'gar_redsteel'}[lvl]
            box(cells['D_' + lvl], x1 + 0.015, x1 + 0.029, y + 0.028, -b['wall'] - 0.025,
                z + 0.042, z + 0.898, side, skip=('-x',))
        if front and lvl == 'F2' and section in 'ABC':
            # 20: red replacement at the A end, oxide paint on the central pair.
            key = SITE.K20_BLOCK[section] + '_' + lvl
            finish = 'wt_red' if section == 'A' else 'wt_tank_low'
        elif not front and section == 'D' and lvl == 'F3' and mid > 56:
            key, finish = 'D_F3', 'gar_zinc'
        elif not front and section == 'C' and lvl == 'F5' and mid > 40:
            key, finish = 'C_F5', 'gar_redsteel'
        elif not front and section == 'D' and lvl == 'F5':
            # 16: the cream end pair and its green neighbour face the park.
            key = 'D_F5'
            finish = 'k14_sheet_white' if mid > 56 else 'k14_sheet_green'
        else:
            continue
        for a, c in ((x0 + 0.032, mid - 0.102), (mid + 0.102, x1 - 0.032)):
            box(cells[key], a, c, *sorted((y + sign * 0.020, y + sign * 0.046)),
                z + 0.042, z + 0.898, finish, skip=('-y' if front else '+y',))
    for key, geo in solids.items():
        ob = make_object('balcony_hood_' + key, geo, coll, mats)
        ob.parent = coll.objects['solid__' + key]
    for key, geo in cells.items():
        ob = make_object('balcony_trim_' + key, geo, coll, mats)
        ob.parent = coll.objects['deco__' + key]


def porch_returns_20(g, t, x0, x1, bottom):
    """View 15. Two brick cheeks with segmental side arches beneath the canopy.
    Fit their inferred depth to the existing porch and stay outside the pipe posts."""
    for x in (x0, x1 - 0.235):
        a, b = sorted((t.X(x), t.X(x + 0.235)))
        for start, end, side in ((0.15, 0.68, '-y'), (2.12, 2.65, '+y')):
            box(g, a, b, start, end, EL['entry'], bottom, 'k18_brick', skip=('-z', '+z', side))
        # One continuous soffit. No internal faces between adjacent wedges.
        arc = [(1.4 - 0.72 * math.cos(angle), 0.75 + 0.5 * math.sin(angle))
               for angle in np.linspace(0, math.pi, 13)]
        for (u, h), (v, k) in zip(arc, arc[1:]):
            for xside, nx in ((a, -1), (b, 1)):
                g.poly([(xside, u, h), (xside, v, k), (xside, v, bottom), (xside, u, bottom)],
                       'k18_brick', (nx, 0, 0))
            g.poly([(a, u, h), (b, u, h), (b, v, k), (a, v, k)], 'k18_brick', (0, 0, -1))


def patch_joints_20(g, left, right):
    """Pale mortar bands at the upper storeys of 20. Clip to the actual openings."""
    rng = random.Random(left)
    for z in (EL['F4'] + 2.30, EL['F5'] + 0.84, EL['F5'] + 2.30):
        x = left
        cuts = sorted((max(a, left), min(b, right)) for a, b, low, high in FACADE_OPEN['front']
                      if low - 0.06 < z < high + 0.06 and a < right and b > left)
        for a, b in cuts + [(right, right)]:
            if a - x > 0.18 and (z > 13 or rng.random() < 0.75):
                wl, wr = rng.uniform(0.033, 0.063), rng.uniform(0.04, 0.067)
                g.poly([(x, 0.168, z - wl), (a, 0.168, z - wr),
                        (a, 0.168, z + wr), (x, 0.168, z + wl)], 'seam', (0, 1, 0))
            x = max(b, x)
    for x in (left + 3.2, left + 6.4, left + 9.6, left + 12.8):
        if any(a - 0.06 < x < b + 0.06 and high > 13.55 and low < 14.4
               for a, b, low, high in FACADE_OPEN['front']):
            continue
        box(g, x - 0.055, x + 0.055, 0.15, 0.166, 13.53, 14.36, 'seam', skip=('-y',))


def entrance_fittings_20(coll, mats):
    """Dark folded fascia over the porch and pale punched attic grilles.
    House 16 keeps its galvanized fascia and unpainted vent openings.
    """
    for section, (off, sign, src) in SECTIONS.items():
        t = Tr(off, sign)
        key = SITE.K20_BLOCK[section]
        x0, z0, x1, z1 = PLAN['facade'][src]['canopy']
        walls = Geo()
        porch_returns_20(walls, t, x0, x1, z0)
        ob = make_object('porch_arch_' + key, walls, coll, mats)
        ob.parent = coll.objects['solid__' + key + '_F1']

        left, right = sorted((t.X(0), t.X(16)))
        g = Geo()
        patch_joints_20(g, left, right)
        ob = make_object('patches_' + key, g, coll, mats)
        ob.parent = coll.objects['deco__' + key + '_F5']

        rail = Geo()
        for x in np.arange(left, right + (1 if right == LEN else 0), 2):
            box(rail, x - 0.017, x + 0.017, -0.02, 0.02, PARAPET, PARAPET + 0.585,
                'metal_dark', skip=('-z',))
        for h in (0.25, 0.55):
            box(rail, left, right, -0.015, 0.015, PARAPET + h, PARAPET + h + 0.03,
                'metal_dark', skip=('-x', '+x'))
        ob = make_object('roof_rail_' + key, rail, coll, mats)
        ob.parent = coll.objects['solid__' + key + '_AT']
        g = Geo()
        # The existing galvanized rim ends at plan y = -2.662.
        t.box(g, x0 - 0.012, x1 + 0.012, -2.69, -2.662, z0 - 0.035, z1 + 0.025,
              'metal_dark', skip=('-y',))
        ob = make_object('porch_trim_' + key, g, coll, mats)
        ob.parent = coll.objects['deco__' + key + '_F1']

        g = Geo()
        # Stamp four slots within each 540 x 180 mm opening. The outside
        # plane meets the reveal. The existing dark vent remains behind it.
        def strip(a, b, low, high):
            g.poly([(a, 0.15, low), (b, 0.15, low), (b, 0.15, high), (a, 0.15, high)],
                   'k14_sheet_white', (0, 1, 0))

        for opening in PLAN['levels']['AT'][src]['openings']:
            a, ya, b, yb = opening['box']
            if ya != 0 or yb != 0:
                continue
            left, right = sorted((t.X(a), t.X(b)))
            strip(left, right, 14.47, 14.51)
            strip(left, right, 14.61, 14.65)
            for i in range(5):
                u = left + (right - left - 0.036) * i / 4
                strip(u, u + 0.036, 14.51, 14.61)
        ob = make_object('vent_trim_' + key, g, coll, mats)
        ob.parent = coll.objects['deco__' + key + '_AT']


def build_attic(t, d, hatch):
    z0 = EL['AT']
    gs, gd = GEO['solid'], GEO['deco']
    hx0, hy0, hx1, hy1 = hatch
    w0, w1 = sorted(d['walkway'])
    for r in ((0, 16, 0.15, hy0), (0, hx0, hy0, w0), (hx1, 16, hy0, w0), (0, 16, w1, DEPTH - 0.15)):
        if r[1] > r[0] and r[3] > r[2]:
            t.box(gs, r[0], r[1], r[2], r[3], z0, z0 + 0.15, 'insulation')
    t.box(gs, 0, 16, max(w0, hy1), w1, z0, z0 + 0.04, 'boards')
    for sx0, sy0, sx1, sy1 in d['supports']:
        t.box(gs, sx0, sx1, sy0, sy1, z0, ROOF_EDGE, 'concrete')
    for sx0, sy0, sx1, sy1 in d['shafts']:
        t.box(gs, sx0, sx1, sy0, sy1, z0, 15.95, lambda k, c, n: 'flashing' if k == '+z' else ('plaster' if c[2] < ROOF_EDGE else 'stone'))
        t.box(gd, sx0 - 0.06, sx1 + 0.06, sy0 - 0.06, sy1 + 0.06, 15.95, 16.03, 'flashing')


def stair_frame(sec):
    """A-type stair coordinates -> world, the same way round in every entrance.

    The PDF mirrors the stairs in B and D (sheet 09). In the real building every entrance is alike: from the
    street, the door on the right opens on the flight up and the door on the left on the flight down to the
    basement. Seen from the street (facing +y) the right hand is toward -x, so the A-type flight up (band R)
    is mirrored onto the west side of every stair hall.
    """
    off, sign, _ = SECTIONS[sec]
    return Tr(off + sign * 8.0 + 8.0, -1)


def hatch_local(sec):
    """Attic hatch of sheet 08 (A-type coordinates, over the dead end of the 5th floor landing) in the section frame."""
    off, sign, _ = SECTIONS[sec]
    t, ts = Tr(off, sign), stair_frame(sec)
    h = PLAN['levels']['AT']['A']['hatch']
    x0, x1 = sorted((t.inv(ts.X(h[0])), t.inv(ts.X(h[2]))))
    return [x0, h[1], x1, h[3]]


# The roof hatch of each stair hall (an agent choice: the sheets show no exit to the roof): in the attic, in front of
# the attic hatch (-plan y), 0.88 x 0.90 m, clear of the vent shaft at x_w 9.7. A curb of ROOF_CURB_T stands round it
# up to ROOF_CURB; the roof slab is open over the hatch and its curb (build_envelope).
ROOF_CURB, ROOF_CURB_T = 15.62, 0.08


def roof_hatch_local(sec):
    hx0, hy0, hx1, hy1 = hatch_local(sec)
    return [hx0, hy0 - 1.16, hx1, hy0 - 0.26]


def roof_z(y):
    """The underside of the roof slab at plan y (two slopes from the parapet to the middle)."""
    y = min(y, DEPTH - y)
    return ROOF_EDGE + (ROOF_MID - ROOF_EDGE) * (y - 0.15) / (DEPTH / 2 - 0.15)


def build_stairs(sec):
    off, sign, src = SECTIONS[sec]
    t = Tr(off, sign)
    ts = stair_frame(sec)
    gs, gd, gc = GEO['solid'], GEO['deco'], GEO['col']
    fac = PLAN['facade'][src]

    def flight(band, ya, za, yb, zb, n, inner):
        L = abs(yb - ya)
        dirn = 1 if yb > ya else -1
        gd_ = L / (n - 1)
        r = (zb - za) / n
        pitch = lambda y: za + (y - ya) * dirn * (zb - za) / L
        soff = lambda y: pitch(y) - 0.19
        x0, x1 = band
        for i in range(1, n):
            ys, ye = ya + dirn * (i - 1) * gd_, ya + dirn * i * gd_
            top = za + i * r
            c = [(x0, ys, soff(ys)), (x1, ys, soff(ys)), (x1, ye, soff(ye)), (x0, ye, soff(ye)),
                 (x0, ys, top), (x1, ys, top), (x1, ye, top), (x0, ye, top)]
            ts.hexa(gd, c, lambda k, cc, nn: 'terrazzo' if k == '+z' else 'concrete')
        e = 0.06 * dirn
        c = [(x0, ya - e, za - 0.12), (x1, ya - e, za - 0.12), (x1, yb + e, zb - 0.12), (x0, yb + e, zb - 0.12),
             (x0, ya - e, za), (x1, ya - e, za), (x1, yb + e, zb), (x0, yb + e, zb)]
        ts.hexa(gc, c, 'concrete')
        # railing on the stair-well side
        h = 0.94
        ts.beam(gd, (inner, ya, za + h), (inner, yb, zb + h), 0.05, 0.05, 'handrail')
        for i in range(1, n):
            yc = ya + dirn * (i - 0.5) * gd_
            ts.beam(gd, (inner, yc, za + i * r), (inner, yc, pitch(yc) + h), 0.018, 0.018, 'metal_dark')
        c = [(inner - 0.02, ya, za), (inner + 0.02, ya, za), (inner + 0.02, yb, zb), (inner - 0.02, yb, zb),
             (inner - 0.02, ya, za + 1.1), (inner + 0.02, ya, za + 1.1), (inner + 0.02, yb, zb + 1.1), (inner - 0.02, yb, zb + 1.1)]
        ts.hexa(gc, c, 'concrete')

    def rail(x0, x1, y, z):
        ts.beam(gd, (x0, y, z + 0.94), (x1, y, z + 0.94), 0.05, 0.05, 'handrail')
        for x in np.arange(x0 + 0.1, x1, 0.15):
            ts.box(gd, x - 0.009, x + 0.009, y - 0.009, y + 0.009, z, z + 0.94, 'metal_dark')
        ts.box(gc, x0, x1, y - 0.02, y + 0.02, z, z + 1.1, 'concrete')

    sx0, sx1 = STAIR_X
    land = lambda k, c, n: 'terrazzo' if k == '+z' else ('stair_ceiling' if k == '-z' else 'concrete')
    # Entrance of the real building: two street doors under the canopy. One opens on the short flight up to
    # the 1st floor (6 risers, sheet 09), the other on the flight down to the basement. A partition between
    # the two flight bands closes the basement stair off from the staircase, up to the mid landing and the
    # underside line of the first flight.
    zb = EL['B1']
    stair_door, cellar_door = (8.36, 9.36), (6.62, 7.52)
    door_top = 1.15                                   # under the mid landing (+1.20 underside)
    px0, px1 = BAND_L[1] + 0.02, BAND_L[1] + 0.12      # partition
    ts.box(gs, px1, sx1, Y_MID0, 2.06, -1.10, -0.90, land)          # staircase side, in front of the flight up
    ts.box(gs, sx0, px0, Y_MID0, Y_MID1, -1.10, -0.90, land)        # basement side, top of the flight down
    flight(BAND_R, 2.06, -0.90, Y_MAIN, 0.0, 6, BAND_R[0])
    flight(BAND_L, Y_MAIN, zb, Y_MID1, -0.90, 10, BAND_L[1])
    part = wall_resolver('F1', False, False)
    ts.box(gs, px0, px1, Y_MID0, Y_MID1, zb, FH / 2 - 0.2, part)
    ts.hexa(gs, [(px0, Y_MID1, zb), (px1, Y_MID1, zb), (px1, Y_MAIN, zb), (px0, Y_MAIN, zb),
                 (px0, Y_MID1, FH / 2), (px1, Y_MID1, FH / 2), (px1, Y_MAIN, 0.0), (px0, Y_MAIN, 0.0)], part)
    # closes the gap between the partition and the flight up, down to the basement floor
    ts.hexa(gs, [(px1, 2.06, zb), (BAND_R[0], 2.06, zb), (BAND_R[0], Y_MAIN, zb), (px1, Y_MAIN, zb),
                 (px1, 2.06, -0.90), (BAND_R[0], 2.06, -0.90), (BAND_R[0], Y_MAIN, 0.0), (px1, Y_MAIN, 0.0)],
            lambda k, c, n: 'terrazzo' if k == '+z' else 'concrete')
    for lvl in FLOORS[:-1]:
        z = EL[lvl]
        flight(BAND_L, Y_MAIN, z, Y_MID1, z + FH / 2, 9, BAND_L[1])
        ts.box(gs, sx0, sx1, Y_MID0, Y_MID1, z + FH / 2 - 0.2, z + FH / 2, land)
        flight(BAND_R, Y_MID1, z + FH / 2, Y_MAIN, z + FH, 9, BAND_R[0])
        rail(BAND_L[1], BAND_R[0], Y_MAIN, z)
        rail(BAND_L[1], BAND_R[0], Y_MID1, z + FH / 2)
    rail(sx0 + 0.07, BAND_R[0], Y_MAIN, EL['F5'])
    # front wall of the staircase: one wall from the basement to the attic floor, with both doors and the stair windows
    # (built in the stair frame ts; the stair windows of sheet 10 are given in the section frame t)
    loc = lambda x: ts.inv(t.X(x))
    stair_windows = [(*sorted((loc(w[0]), loc(w[2]))), w[1], w[3]) for w in fac['stair_windows']]
    holes = [(*stair_door, -0.90, door_top), (*cellar_door, -0.90, door_top)] + stair_windows
    xs = sorted({sx0, sx1, *[h[0] for h in holes], *[h[1] for h in holes]})
    zs = sorted({EL['B1'], 0.0, EL['AT'], *[h[2] for h in holes], *[h[3] for h in holes]})
    for xa, xb in zip(xs, xs[1:]):
        run = None
        for za, zb in zip(zs, zs[1:]):
            xm, zm = (xa + xb) / 2, (za + zb) / 2
            filled = not any(h[0] < xm < h[1] and h[2] < zm < h[3] for h in holes)
            if filled and run is None:
                run = za
            if not filled and run is not None:
                add_wall(gs, 'F1', ts, True, xa, xb, 0.0, 0.3, run, za)
                run = None
        if run is not None:
            add_wall(gs, 'F1', ts, True, xa, xb, 0.0, 0.3, run, zs[-1])
    for wx0, wx1, wz0, wz1 in stair_windows:
        window_unit(ts, True, 0.0, 1, wx0, wx1, wz0, wz1, 'stair_glass')
        register_open(ts, True, 0.0, wx0, wx1, wz0, wz1)
    # The street doors as in the owner's photo: painted board doors in beige frames, in a panel of orange brick from
    # the porch to just above the doors. The stair door has a wide casing and a dark house-number plate; a mat lies
    # in front of it. Above the brick a band of the facade stays bare up to the canopy.
    face, bt, fw = -0.15, 0.018, 0.045
    bx0, bx1, btop = cellar_door[0] - 0.15, stair_door[1] + 0.14, door_top + 0.12
    for xa, xb, za in ((bx0, cellar_door[0], -0.90), (cellar_door[1], stair_door[0], -0.90), (stair_door[1], bx1, -0.90),
                       (*cellar_door, door_top), (*stair_door, door_top)):
        ts.box(gd, xa, xb, face - bt, face, za, btop, 'brick')
    register_open(ts, True, 0.0, bx0, bx1, -0.90, btop)      # the facade seams stop at the brick
    for (dx0, dx1), name, kind in ((stair_door, f'door_entrance_{sec}', 'entrance'), (cellar_door, f'door_cellar_{sec}', 'basement')):
        ts.box(gs, dx0, dx0 + fw, face - bt, -0.02, -0.90, door_top, 'door_planks')
        ts.box(gs, dx1 - fw, dx1, face - bt, -0.02, -0.90, door_top, 'door_planks')
        ts.box(gs, dx0, dx1, face - bt, -0.02, door_top - fw, door_top, 'door_planks')
        door_leaf(name, ts, True, 0.0, dx0 + fw, dx1 - fw, -0.90, door_top - fw, -0.07, 0.05, 'door_planks', (0, -1), kind)
        register_open(ts, True, 0.0, dx0, dx1, -0.90, door_top)
    ax0, ax1, aw, ay = *stair_door, 0.07, face - bt
    for xa, xb in ((ax0 - aw, ax0), (ax1, ax1 + aw)):
        ts.box(gd, xa, xb, ay - 0.022, ay, -0.90, door_top + aw, 'door_planks')
    ts.box(gd, ax0, ax1, ay - 0.022, ay, door_top, door_top + aw, 'door_planks')
    am = (ax0 + ax1) / 2
    ts.box(gd, am - 0.13, am + 0.13, ay - 0.03, ay - 0.022, door_top + 0.012, door_top + 0.058, 'sign')
    ts.box(gd, ax0 + 0.2, ax1 - 0.2, -0.75, -0.25, -0.90, -0.888, 'mat')
    # canopy: thin slab with moss on top and a galvanized flashing on the free edges; porch; galvanized pipe posts
    cx0, cz0, cx1, cz1 = fac['canopy']
    t.box(gs, cx0, cx1, -2.65, -0.15, cz0, cz1, lambda k, c, n: 'moss' if k == '+z' else ('porch' if k == '-z' else 'galvanized'))
    for a, b, ya, yb in ((cx0 - 0.012, cx1 + 0.012, -2.662, -2.64), (cx0 - 0.012, cx0 + 0.01, -2.65, -0.15), (cx1 - 0.01, cx1 + 0.012, -2.65, -0.15)):
        t.box(gd, a, b, ya, yb, cz0 - 0.03, cz1 + 0.025, 'galvanized')
    t.box(gs, cx0, cx1, -2.65, -0.15, EL['ground'], EL['entry'], 'porch')
    for p in fac['posts']:
        X, Y, _ = t.P((p[0] + p[2]) / 2, -2.45, 0)
        cylinder(gs, X, Y, EL['entry'], cz0, 0.06, 'galvanized', 16)
    # The attic hatch (sheet 09) with its lid, and the ladder at the edge of the hatch over the rail of the 5th floor
    # landing (owner: as in the real house, at the rail, not in the middle of the landing). The climber faces the rail
    # (-plan y) and steps off forward onto the attic floor. The lid is hinged on the far edge (+plan y): open, it
    # stands clear of the way to the roof hatch.
    hx0, hy0, hx1, hy1 = hatch_local(sec)
    a, b = sorted((t.X(hx0), t.X(hx1)))
    hatch_lid(f'door_{sec}_AT_hatch', a + 0.01, b - 0.01, -hy1 + 0.01, -hy0 - 0.01, EL['AT'] - 0.04, EL['AT'], '-y')
    ladder(gd, a, b, -hy1, -hy0, '+y', EL['F5'], EL['AT'] - 0.1, EL['AT'] + 0.1)     # the insulation is 0.15 thick
    # the roof hatch in the attic, in front of the attic hatch (`roof_hatch_local`): a ladder from the attic floor up
    # through the roof slab and its curb; the lid lies on the curb, hinged on its +plan y edge
    rx0, ry0, rx1, ry1 = roof_hatch_local(sec)
    a, b = sorted((t.X(rx0), t.X(rx1)))
    o = ROOF_CURB_T
    hatch_lid(f'door_{sec}_RF_hatch', a - o - 0.02, b + o + 0.02, -ry1 - o - 0.02, -ry0 + o + 0.02, ROOF_CURB, ROOF_CURB + 0.04,
              '-y', 105.0, 'galvanized')
    ladder(gd, a, b, -ry1, -ry0, '+y', EL['AT'] + 0.15, ROOF_CURB - 0.06, ROOF_CURB + 0.05)


def build_envelope():
    gs, gd = GEO['solid'], GEO['deco']
    # roof: two slopes toward the middle, inside the parapet, open over the roof hatch of each stair hall and its curb
    x0, x1 = 0.15, LEN - 0.15
    o = ROOF_CURB_T
    holes = []
    for sec, (off, sign, _) in SECTIONS.items():
        t = Tr(off, sign)
        rx0, ry0, rx1, ry1 = roof_hatch_local(sec)
        a, b = sorted((t.X(rx0), t.X(rx1)))
        holes.append((a - o, b + o, ry0 - o, ry1 + o))
        # the curb: 4 walls on the slab round the opening, from the underside of the slab to ROOF_CURB
        for xa, xb, ya, yb in ((a - o, b + o, ry0 - o, ry0), (a - o, b + o, ry1, ry1 + o), (a - o, a, ry0, ry1), (b, b + o, ry0, ry1)):
            hexa(gs, [(xa, -ya, roof_z(ya)), (xb, -ya, roof_z(ya)), (xb, -yb, roof_z(yb)), (xa, -yb, roof_z(yb)),
                      (xa, -ya, ROOF_CURB), (xb, -ya, ROOF_CURB), (xb, -yb, ROOF_CURB), (xa, -yb, ROOF_CURB)],
                 lambda k, cc, n: 'flashing' if k == '+z' else 'concrete')
    xs = sorted({x0, x1, *[h[0] for h in holes], *[h[1] for h in holes]})
    for ya, yb in ((0.15, DEPTH / 2), (DEPTH / 2, DEPTH - 0.15)):
        for xa, xb in zip(xs, xs[1:]):
            cut = [h for h in holes if h[0] < (xa + xb) / 2 < h[1] and ya < h[2] < yb]
            ys = [ya] + [v for h in cut for v in (h[2], h[3])] + [yb]
            for y0, y1 in zip(ys[::2], ys[1::2]):
                z0, z1 = roof_z(y0), roof_z(y1)
                c = [(xa, -y0, z0), (xb, -y0, z0), (xb, -y1, z1), (xa, -y1, z1),
                     (xa, -y0, z0 + ROOF_T), (xb, -y0, z0 + ROOF_T), (xb, -y1, z1 + ROOF_T), (xa, -y1, z1 + ROOF_T)]
                hexa(gs, c, lambda k, cc, n: 'roof' if k == '+z' else 'concrete')
    # inter-window inserts on the entrance facade. The owner's photo of an entrance shows no inserts next to the
    # 1st-floor windows on either side of the canopy; it shows an insert on each side of the lowest stair window.
    # The seams stop at the inserts like at the openings.
    for sec, (off, sign, src) in SECTIONS.items():
        t = Tr(off, sign)
        fac = PLAN['facade'][src]
        cx0, _, cx1, _ = fac['canopy']
        sw = fac['stair_windows'][0]
        inserts = [i for i in fac['inserts'] if not (i[3] < EL['F1'] + 2.5 and i[2] > cx0 - 0.9 and i[0] < cx1 + 0.9)]
        inserts += [(sw[0] - 0.86, sw[1], sw[0] - 0.06, sw[3]), (sw[2] + 0.06, sw[1], sw[2] + 0.86, sw[3])]
        for ix0, iz0, ix1, iz1 in inserts:
            t.box(gd, ix0, ix1, -0.165, -0.15, iz0, iz1, 'insert')
            register_open(t, True, 0.0, ix0, ix1, iz0, iz1)
    # facade seams at sill and head level (sheet 10), cut at openings
    for side, Y, out in (('front', 0.15, 1), ('rear', -9.95, -1)):
        for lvl in FLOORS:
            for dz in (0.84, 2.30):
                zc = EL[lvl] + dz
                cuts = sorted((a, b) for a, b, z0, z1 in FACADE_OPEN[side] if z0 - 0.02 < zc < z1 + 0.02)
                x = -0.15
                for a, b in cuts + [(LEN + 0.15, LEN + 0.15)]:
                    if a > x:
                        box(gd, x, a, *sorted((Y, Y + out * 0.012)), zc - 0.0125, zc + 0.0125, 'seam')
                    x = max(x, b)
    # a concrete apron round the house. The ground, the drive and its curb are in build_site.py: house 20 is a copy
    # of all that this file builds.
    G = EL['ground']
    for r in ((-0.15, 64.15, 0.15, 1.0), (-0.15, 64.15, -10.8, -9.95), (-1.0, -0.15, -10.8, 1.0), (64.15, 65.0, -10.8, 1.0)):
        box(gd, r[0], r[1], r[2], r[3], G, G + 0.02, 'concrete')
    for sec in SECTIONS:
        entrance_yard(sec)


DRIVE = (5.75, 11.75)   # Blender Y of the drive in front of the house (plan y -5.75 .. -11.75)


def entrance_pad(sec):
    """Blender rectangle (X0, X1, Y0, Y1) of the pad from the porch of one entrance to the curb."""
    off, sign, src = SECTIONS[sec]
    t = Tr(off, sign)
    cX0, cX1 = sorted((t.X(PLAN['facade'][src]['canopy'][0]), t.X(PLAN['facade'][src]['canopy'][2])))
    return cX0 - 0.35, cX1 + 0.35, 2.65, DRIVE[0] - 0.15


def entrance_yard(sec):
    """In front of one entrance, as in the owner's photo: a pad from the porch to the curb, a bench of three red-brown
    boards on concrete blocks on the left, a manhole on the right of the pad, a light well with a grating at the
    nearest basement window on the right, a bush and nettles. Left and right as seen from the street."""
    off, sign, src = SECTIONS[sec]
    t = Tr(off, sign)
    gs, gd = GEO['solid'], GEO['deco']
    G = EL['ground']
    cX0, cX1 = sorted((t.X(PLAN['facade'][src]['canopy'][0]), t.X(PLAN['facade'][src]['canopy'][2])))
    box(gd, *entrance_pad(sec), G, G + 0.012, 'asphalt')
    # bench (east, on the left from the street), along the pad
    bx = cX1 + 0.95
    for y0, y1 in ((2.95, 3.3), (4.25, 4.6)):
        box(gs, bx - 0.2, bx + 0.2, y0, y1, G, G + 0.4, 'curb')
    for dx in (-0.15, 0.0, 0.15):
        box(gs, bx + dx - 0.065, bx + dx + 0.065, 2.85, 4.7, G + 0.4, G + 0.44, 'bench_wood')
    # light well with a bar grating in front of the nearest basement window west of the canopy
    vents = []
    for o in level_data('B1', sec)['openings']:
        x0, y0, x1, y1 = o['box']
        if o['kind'] == 'ext_door' and abs(y0) < 0.02 and abs(y1) < 0.02:
            vents.append(sorted((t.X(x0), t.X(x1))))
    vX0, vX1 = min((v for v in vents if v[1] < cX0), key=lambda v: abs((v[0] + v[1]) / 2 - (cX0 - 1.6)))
    rx0, rx1, ry0, ry1, rw, rz = vX0 - 0.12, vX1 + 0.12, 0.15, 0.72, 0.08, G + 0.08
    box(gs, rx0, rx1, ry1 - rw, ry1, G, rz, 'curb')
    box(gs, rx0, rx0 + rw, ry0, ry1 - rw, G, rz, 'curb')
    box(gs, rx1 - rw, rx1, ry0, ry1 - rw, G, rz, 'curb')
    box(gd, rx0 + rw, rx1 - rw, ry0, ry1 - rw, G + 0.004, G + 0.006, 'grate')
    for X in np.arange(rx0 + rw + 0.03, rx1 - rw - 0.01, 0.045):
        box(gd, X - 0.006, X + 0.006, ry0, ry1 - rw, rz - 0.03, rz - 0.004, 'grate')
    for Y in (ry0 + 0.12, ry1 - rw - 0.12):
        box(gd, rx0 + rw, rx1 - rw, Y - 0.008, Y + 0.008, rz - 0.03, rz - 0.006, 'grate')
    # models. The photo has tall weeds with big leaves: the Poly Haven plants are small, so they are scaled up.
    # nettle_plant is a row of 6 plants along its x; it stands along the facade, from the porch to past the light well.
    rot = RNG.random(2) * 2 * math.pi
    PROPS.append(('water_manhole_cover', cX0 + 0.45, 3.3, G + 0.012, rot[0], 1.0))
    PROPS.append(('shrub_04', cX1 + 2.3, 1.6, G, rot[1], 3.0))
    PROPS.append(('nettle_plant', cX0 - 2.0, 1.25, G, 0.0, 3.0))


# ----------------------------------------------------------------------------- lights
#
# Light fixtures, wall switches and electrical panels: places only (k16_meta.json). The game draws the models of
# lights.glb at these places. Table coordinates are x_w and plan y; world X = 16 * section index + x_w.

CEIL = FH - SLAB          # 2.58, the ceiling above the floor level
SW_H = 1.55               # height of a switch
# (flat side, room name, lamp (x, y), room rectangles (x0, x1, y0, y1), switch (x, y, nx, ny))
# The switches of the bathrooms, the toilet and the shower are outside (in the hall or the corridor); the others are
# in their room.
FLAT_LIGHTS = [
    ('L', 'Комната 1', (1.6, 2.0),     [(0, 3.2, 0, 4.0)],                              (3.159, 3.00, -1, 0)),
    ('L', 'Комната 2', (1.6, 6.9),     [(0, 3.2, 4.0, 9.8)],                            (3.129, 5.00, -1, 0)),
    ('L', 'Кухня',     (4.8, 1.12),    [(3.2, 6.4, 0, 2.24)],                           (4.23, 2.199, 0, -1)),
    ('L', 'Санузел',   (5.25, 2.97),   [(4.1, 6.4, 2.24, 3.7)],                         (5.11, 3.741, 0, 1)),
    ('L', 'Прихожая',  (4.8, 4.3),     [(3.2, 6.4, 3.7, 4.9), (3.2, 4.1, 2.24, 3.7)],   (6.10, 4.829, 0, -1)),
    ('M', 'Комната',   (4.99, 7.35),   [(3.2, 6.78, 4.9, 9.8)],                         (6.739, 7.08, -1, 0)),
    ('M', 'Прихожая',  (8.19, 5.45),   [(6.78, 9.6, 4.9, 6.0), (6.78, 7.7, 6.0, 7.52)], (9.529, 5.20, -1, 0)),
    ('M', 'Санузел',   (8.65, 6.76),   [(7.7, 9.6, 6.0, 7.52)],                         (7.659, 6.99, -1, 0)),
    ('M', 'Кухня',     (8.19, 8.66),   [(6.78, 9.6, 7.52, 9.8)],                        (7.80, 7.561, 0, 1)),
    ('R', 'Комната 1', (11.375, 7.35), [(9.6, 13.15, 4.9, 9.8)],                        (13.02, 4.971, 0, 1)),
    ('R', 'Комната 2', (14.575, 7.35), [(13.15, 16, 4.9, 9.8)],                         (13.191, 6.13, 1, 0)),
    ('R', 'Комната 3', (14.475, 2.45), [(12.95, 16, 0, 4.9)],                           (12.991, 3.52, 1, 0)),
    ('R', 'Коридор',   (11.275, 4.23), [(9.6, 12.95, 3.56, 4.9), (12.05, 12.95, 1.9, 3.56)], (9.76, 3.601, 0, 1)),
    ('R', 'Туалет',    (10.35, 2.9),   [(9.6, 10.85, 1.9, 3.56)],                       (9.90, 3.601, 0, 1)),
    ('R', 'Душ',       (11.45, 2.73),  [(10.85, 12.05, 1.9, 3.56)],                     (11.02, 3.601, 0, 1)),
    ('R', 'Кухня',     (11.275, 0.95), [(9.6, 12.95, 0, 1.9)],                          (11.92, 1.859, 0, -1)),
]
# on the rear wall of the landing, between the door straight ahead and the east flat door: on the left of the door
# straight ahead for a player on the landing (owner's photo); the panel below it
STAIR_BULB = (9.06, 4.829, 0, -1)
BULB_H, PANEL_H = 2.20, 1.40          # the bulb; the centre of the panel
LAMPS, SWITCHES, PANELS = [], [], []  # index order is a network contract with the game server


def lamp_kind(apt, name):
    h = zlib.crc32(f'{apt}:{name}'.encode()) / 2**32
    if name in ('Комната', 'Комната 1'):
        return 'chandelier'
    if name in ('Комната 2', 'Комната 3'):
        return 'chandelier' if h < 0.45 else 'abazhur' if h < 0.75 else 'plafond'
    if name == 'Кухня':
        return 'fluor_wood' if h < 0.40 else 'fluor_flat' if h < 0.75 else 'abazhur'
    if name in ('Прихожая', 'Коридор'):
        return 'plafond' if h < 0.55 else 'bulb_ceiling'
    if name in ('Санузел', 'Душ'):
        return 'plafond' if h < 0.60 else 'bulb_ceiling'
    return 'bulb_ceiling'


def place_lights():
    """Fill LAMPS, SWITCHES and PANELS (three.js coordinates: x = X, y = height, z = plan y) and add the collision of
    the panels and of the street lamp poles. A wall fixture has r = atan2(nx, ny): its normal is the three.js +z of the
    model turned by r about y."""
    gc = GEO['col']
    G = EL['ground']

    def p3(X, h, y):
        return [round(X, 3), round(h, 3), round(y, 3)]

    def lamp(k, X, h, y, r, lvl, apt, name, rooms, sw, **flags):
        LAMPS.append(dict(k=k, p=p3(X, h, y), r=round(r, 3), lvl=lvl, apt=apt, name=name,
                          rooms=[[round(v, 3) for v in q] for q in rooms], sw=sw, **flags))
        return len(LAMPS) - 1

    def switch(X, h, y, nx, ny, lamps):
        SWITCHES.append(dict(p=p3(X, h, y), r=round(math.atan2(nx, ny), 3), lamps=lamps))

    for si, sec in enumerate(SECTIONS):
        X0 = 16.0 * si
        hall = [[X0 + STAIR_X[0], X0 + STAIR_X[1], 0, 4.9]]
        # basement: a bulb on the east wall of the stairs, two bulbs on the corridor face of the wall y = 4.9, one switch
        d = level_data('B1', sec)
        mirrored = SECTIONS[sec][1] < 0
        free = []     # (middle x_w, corridor face) of the door-free runs of the wall y = 4.9 outside the stair hall
        for w in d['walls']:
            x0, y0, x1, y1 = w['box']
            if abs(y0 - 4.9) > 0.02 or abs(y1 - 4.9) > 0.02:
                continue
            x0, x1 = sorted((16.0 - x0, 16.0 - x1)) if mirrored else (x0, x1)
            if (x1 <= STAIR_X[0] + 0.001 or x0 >= STAIR_X[1] - 0.001) and x1 - x0 >= 0.4:
                free.append(((x0 + x1) / 2, 4.9 + w['t'] / 2))
        hb, sw = -0.60, len(SWITCHES)
        ids = [lamp('bulb_wall', X0 + 9.529, hb, 4.25, math.atan2(-1, 0), 'B1', None, 'Спуск', hall, sw, stair=True, column=0)]
        for near in (3.0, 13.0):
            x, face = min(free, key=lambda f: abs(f[0] - near))
            ids.append(lamp('bulb_wall', X0 + x, hb, face, math.atan2(0, 1), 'B1', None, 'Проход', [[X0, X0 + 16.0, 4.9, 6.32]], sw))
        switch(X0 + 9.529, -0.85, 4.55, -1, 0, ids)
        for col, lvl in enumerate(FLOORS, 1):
            z = EL[lvl]
            for side, name, (lx, ly), rects, (sx, sy, nx, ny) in FLAT_LIGHTS:
                apt = f'{sec}-{lvl}-{side}'
                k = lamp_kind(apt, name)
                r = zlib.crc32(f'{apt}:{name}'.encode()) / 2**32 * 2 * math.pi / 5 if k == 'chandelier' else 0.0
                i = lamp(k, X0 + lx, z + CEIL, ly, r, lvl, apt, name, [[X0 + a, X0 + b, c, e] for a, b, c, e in rects], len(SWITCHES))
                switch(X0 + sx, z + SW_H, sy, nx, ny, [i])
            bx, by, nx, ny = STAIR_BULB
            dead = dict(dead=True) if zlib.crc32(f'dead:{sec}:{lvl}'.encode()) % 100 < 12 else {}
            lamp('bulb_wall', X0 + bx, z + BULB_H, by, math.atan2(nx, ny), lvl, None, 'Площадка', hall, -1, stair=True, column=col, **dead)
            PANELS.append(dict(p=p3(X0 + bx, z + PANEL_H, by), r=round(math.atan2(nx, ny), 3)))
            # collision, 5 mm clear of the wall face (plan y 4.83): the body of the panel. Its leaves open and close
            # in the game (lights.js): they have no static collision.
            box(gc, X0 + bx - 0.37, X0 + bx + 0.37, -4.825, -4.715, z + 0.94, z + 1.86, 'metal_dark')
    for si in range(len(SECTIONS)):      # under the canopy of each entrance
        lamp('bulkhead', 16.0 * si + 8.06, 1.45, -1.0, 0.0, 'F1', None, 'Подъезд', [], -1, out=True)
    for X in (16.0, 48.0):               # street lamps on poles behind the drive
        lamp('street', X, G, -12.6, 0.0, 'F1', None, 'Двор', [], -1, out=True)
        cylinder(gc, X, 12.6, G, G + 7.2, 0.12, 'concrete', 8)


def sky_factors():
    """The sky factor of the room of each lamp (lights.js `sky`): rays from points 1.2 m above the floor of each room
    rectangle to the upper hemisphere, against all static solid cells (glass, deco and doors are open).
    sky = min(1, 0.12 + 4 f), f = part of the rays that reach no geometry within 300 m. Houses 16, 18 and 14 (house 20
    uses the entries of house 16 in the game; the water tower has no lamps). Call it after the objects exist."""
    from mathutils.bvhtree import BVHTree
    dg = bpy.context.evaluated_depsgraph_get()
    verts, polys = [], []
    for ob in bpy.data.objects:
        if ob.type != 'MESH' or not ob.name.startswith('solid__'):
            continue
        ev = ob.evaluated_get(dg)
        me = ev.to_mesh()
        base = len(verts)
        verts.extend(ob.matrix_world @ v.co for v in me.vertices)
        polys.extend([base + i for i in p.vertices] for p in me.polygons)
        ev.to_mesh_clear()
    bvh = BVHTree.FromPolygons(verts, polys)
    dirs = []
    for k in range(32):
        z = 1 - (k + 0.5) / 32
        r = math.sqrt(1 - z * z)
        a = k * 2.399963
        dirs.append(Vector((r * math.cos(a), r * math.sin(a), z)))
    for L in LAMPS:
        if L.get('out') or not L['rooms'] or L.get('h') == GAR.H:      # the garages: the game has the factor of the gate
            continue
        x, h, y = L['p']                                     # three.js (x, height, z) -> Blender (x, -z, height)
        hit = bvh.ray_cast(Vector((x, -y, h - 0.05)), Vector((0, 0, -1)), 6.0)
        floor = hit[0].z if hit[0] else h - 2.6
        free = total = 0
        for x0, x1, z0, z1 in L['rooms']:
            nx, nz = max(1, round(x1 - x0)), max(1, round(z1 - z0))
            for i in range(nx):
                for j in range(nz):
                    o = Vector((x0 + (i + .5) * (x1 - x0) / nx, -(z0 + (j + .5) * (z1 - z0) / nz), floor + 1.2))
                    for d in dirs:
                        total += 1
                        free += bvh.ray_cast(o, d, 300.0)[0] is None
        L['sky'] = round(min(1.0, 0.12 + 4.0 * free / total), 2)


def place_props(coll):
    """Poly Haven models (tools/fetch_assets.py) at the places in PROPS: one import per model, linked copies of its
    meshes. They do not collide in the game (only 'solid', 'glass' and 'col' do)."""
    by_model = defaultdict(list)
    for mid, *place in PROPS:
        by_model[mid].append(place)
    for mid, places in by_model.items():
        before = set(bpy.data.objects)
        bpy.ops.import_scene.gltf(filepath=os.path.join(PH, 'models', mid, f'{mid}_1k.gltf'))
        new = [o for o in bpy.data.objects if o not in before]
        for o in new:      # no COLOR_0 on the models: the ground alone has vertex colours (autumn.js USE_COLOR)
            if o.type == 'MESH':
                for a in list(o.data.color_attributes):
                    o.data.color_attributes.remove(a)
        for i, (X, Y, Z, rot, scale) in enumerate(places):
            M = Matrix.Translation((X, Y, Z)) @ Matrix.Rotation(rot, 4, 'Z') @ Matrix.Scale(scale, 4)
            for j, src in enumerate(o for o in new if o.type == 'MESH'):
                ob = bpy.data.objects.new(f'prop_{mid}_{i}_{j}', src.data)
                ob.matrix_world = M @ src.matrix_world
                coll.objects.link(ob)
        for o in new:
            bpy.data.objects.remove(o, do_unlink=True)
    return [o for o in coll.objects if o.name.startswith('prop_')]


# ----------------------------------------------------------------------------- objects and export

def clear_scene():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    for coll in (bpy.data.meshes, bpy.data.materials, bpy.data.images, bpy.data.collections):
        for b in list(coll):
            if b.users == 0 or (coll is bpy.data.collections and b.name == 'K16'):
                coll.remove(b)


CELL_Z = [0.0, FH, 2 * FH, 3 * FH, 4 * FH, 5 * FH]   # level boundaries B1 | F1 | ... | F5 | AT and roof


def split_cells(g):
    """Faces of one static object, grouped into cells of one section and one level (or the site in front of or behind
    a section), so that the game can skip the cells outside the view (frustum culling)."""
    out = defaultdict(Geo)
    G = EL['ground']
    for i, f in enumerate(g.F):
        pts = [g.V[k] for k in f]
        X, Y, Z = (sum(p[a] for p in pts) / len(pts) for a in range(3))
        sec = 'ABCD'[min(3, max(0, int(X // 16)))]
        if Z < G + 0.1 and not (-0.3 < X < 64.3 and -10.1 < Y < 0.3):
            key = f'{sec}_site'
        else:
            key = f'{sec}_{LEVELS[sum(Z >= z for z in CELL_Z)]}'
        o = out[key]
        b = len(o.V)
        for j, k in enumerate(f):
            if k in g.N:
                o.N[b + j] = g.N[k]
        o.V.extend(pts)
        o.UV.extend(g.UV[k] for k in f)
        o.F.append(tuple(range(b, b + len(f))))
        o.M.append(g.M[i])
    return out


def make_object(name, g, coll, mats, loc=(0, 0, 0), props=None):
    if not g.F:
        return None
    names = sorted(set(g.M))
    idx = {m: i for i, m in enumerate(names)}
    me = bpy.data.meshes.new(name)
    V = np.array(g.V, np.float64) - np.array(loc)
    me.from_pydata(V.tolist(), [], g.F)
    uv = me.uv_layers.new(name='UVMap')
    uv.data.foreach_set('uv', np.array(g.UV, np.float32).ravel())
    me.polygons.foreach_set('material_index', np.array([idx[m] for m in g.M], np.int32))
    N = getattr(g, 'N', None)
    if N:
        # smooth faces with given normals (cylinders); the other faces keep their flat normal
        me.polygons.foreach_set('use_smooth', np.ones(len(g.F), bool))
    else:
        me.polygons.foreach_set('use_smooth', np.full(len(g.F), getattr(g, 'smooth', False)))
    C = getattr(g, 'C', None)
    if C:
        # one value per vertex (build_site.py ground: distance to the grass/asphalt border), read by autumn.js
        ca = me.color_attributes.new('Col', 'FLOAT_COLOR', 'POINT')
        C = np.array(C, np.float32)          # or one colour per vertex (build_lake.py)
        rgba = np.repeat(C, 4).reshape(-1, 4) if C.ndim == 1 else np.concatenate([C, np.ones((len(C), 1), np.float32)], 1)
        rgba[:, 3] = 1.0
        ca.data.foreach_set('color', rgba.ravel())
        me.color_attributes.active_color = ca
    for m in names:
        me.materials.append(mats[m])
    me.update()
    if N:
        loops = []
        for f in g.F:
            flat = None
            for k in f:
                if k in N:
                    loops.append(N[k])
                else:
                    flat = flat or newell([g.V[q] for q in f])
                    loops.append(flat)
        me.normals_split_custom_set(loops)
    ob = bpy.data.objects.new(name, me)
    ob.location = loc
    for k, v in (props or {}).items():
        ob[k] = v
    coll.objects.link(ob)
    return ob


def pane_meta(p):
    """A pane in three.js coordinates: corner `o`, edge `u` (along the sill), edge `v` (up), material, the door name
    (door panes are relative to the door hinge), and the texture range along `u` (`uv`: u0, u1)."""
    def conv(x, y, z):
        return [round(x, 4), round(z, 4), round(-y, 4)]
    base = DOOR_HINGE[p['door']] if p['door'] else (0.0, 0.0, 0.0)
    pts = [[c - b for c, b in zip(q, base)] for q in p['pts']]
    o = pts[0]
    u = [a - b for a, b in zip(pts[1], o)]
    v = [a - b for a, b in zip(pts[3], o)]
    return dict(o=conv(*o), u=conv(*u), v=conv(*v), m=p['mat'], door=p['door'],
                uv=[round(p['uv'][0][0], 4), round(p['uv'][1][0], 4)])


def natural(s):
    """The sort key of the natural order of names, case-insensitive: the order of the doors in a house (`n` in `main`)."""
    return [(0, int(t), '') if t.isdigit() else (1, 0, t) for t in re.findall(r'\d+|\D+', s.lower())]


def numbers():
    """The numbers in the game of the parts of the last house (the garages): `door(name)`, `lamp(i)` and `switch(i)` of an
    entry of LAMPS and SWITCHES. A number = the count of the houses before it + the place in the house (main.js, lights.js)."""
    before = lambda kind: sum(h.get(kind, 0) for h in HOUSES[:-1])
    own = lambda kind, total: total - HOUSES[-1][kind]
    order = {n: i for i, n in enumerate(sorted((d[0] for d in DOORS[len(DOORS) - HOUSES[-1]['doors']:]), key=natural))}
    return types.SimpleNamespace(door=lambda name: before('doors') + order[name],
                                 lamp=lambda i: before('lamps') + i - own('lamps', len(LAMPS)),
                                 switch=lambda i: before('switches') + i - own('switches', len(SWITCHES)))


def write_meta():
    apts = defaultdict(lambda: dict(rooms=0, names=[]))
    for lvl in FLOORS:
        for r in ROOMS[lvl]:
            if r['apt']:
                a = apts[r['apt']]
                a['names'].append(r['name'])
                if r['name'] in ('Гостиная', 'Спальня') or r['name'].startswith('Комната'):
                    a['rooms'] += 1
    meta = dict(
        elevations={k: EL[k] for k in LEVELS},
        levels={lvl: dict(z=EL[lvl], rooms=ROOMS[lvl], fills=FILLS[lvl], walls=LINES[lvl]) for lvl in LEVELS},
        apartments={k: dict(rooms=v['rooms']) for k, v in sorted(apts.items())},
        ladders=LADDERS,
        trees=SITE.trees_meta(),
        balconies=BALCONIES,
        spawn=dict(x=24.0, y=EL['ground'], z=-9.0, yaw=0.0),
        panes=[pane_meta(p) for p in PANES],
        extraPanes=[dict(pane_meta(p), h=p['h']) for p in EXTRA_PANES],
        k18=K18.meta(),
        k20=SITE.meta(),
        k14=K14.meta(),
        # the water tower, with the ground round it on a 2 m grid (outside the crater map of `ground`)
        wt={**WT.meta(), 'ground': SITE.ground_grid(WT.GROUND_GRID, 2.0)},
        k22=K22.meta(),
        pond=POND.meta(),
        park=PARK.meta(),
        gar={**GAR.meta(numbers()), 'ground': SITE.ground_grid(GAR.GROUND_GRID, 1.0)},
        houses=HOUSES,
        curtains=CURTAINS,
        ground=SITE.ground_meta(),
        lamps=LAMPS,
        switches=SWITCHES,
        panels=PANELS,
    )
    with open(os.path.join(PUB, 'k16_meta.json'), 'w', encoding='utf-8') as fh:
        json.dump(meta, fh, ensure_ascii=False)
    return apts


def main():
    clear_scene()
    coll = bpy.data.collections.new('K16')
    bpy.context.scene.collection.children.link(coll)
    T = make_textures()
    K18.textures(types.SimpleNamespace(**globals()), T)
    K14.textures(types.SimpleNamespace(**globals()), T)
    WT.textures(types.SimpleNamespace(**globals()), T)
    K22.textures(types.SimpleNamespace(**globals()), T)
    POND.textures(types.SimpleNamespace(**globals()), T)
    PARK.textures(types.SimpleNamespace(**globals()), T)
    GAR.textures(types.SimpleNamespace(**globals()), T)
    mats = make_materials(T)
    collect_rooms()
    for lvl in LEVELS:
        build_level(lvl)
    for sec in SECTIONS:
        build_stairs(sec)
    build_envelope()
    place_lights()
    # house 20 has the lamps, switches and panels of house 16 (the game makes them: they are not in the meta twice)
    own_lights = dict(lamps=len(LAMPS), switches=len(SWITCHES), panels=len(PANELS), meters=4 * len(PANELS))
    k = types.SimpleNamespace(**globals())
    FURN.house16(k)      # furniture of the flats (deco + col); after place_lights: it keeps clear of the switches and lamps
    cells = []
    for name in ('solid', 'deco', 'glass'):
        for key, g in split_cells(GEO[name]).items():
            cells.append(make_object(f'{name}__{key}', g, coll, mats))
    col = make_object('col', GEO['col'], coll, mats)
    col.hide_render = True
    # house 20 is a copy of house 16: the doors and the panes that are in the lists now
    own_doors, own_panes = [d[0] for d in DOORS], len(PANES)
    # the ground of the laser scan: the heights of houses 18, 20 and 14 and of the water tower (K18.DZ, SITE.K20_Y,
    # K14.DZ, WT.DY, K22.DY) before they are built
    SITE.levels(k, K18, K14, WT, K22)
    for name, g in SITE.ground(k, K18, K14, WT, K22):
        make_object(name, g, coll, mats)
    SITE.place_trees(k, K18, K14, WT, K22)      # billboard trees (web/src/trees.js); after levels(): they stand on the ground
    POND.build(k, coll, mats)              # the pond and its willows (solid__K0_pond, pond_leaves, pond_water, ...)
    # house 18: its own cells (solid__K1_F2, ...) and collision helper; its doors and panes are in DOORS and PANES
    K18.build(k)
    for name, g in K18.objects(k):
        make_object(name, g, coll, mats).hide_render = name.startswith('col')
    door_obs = {}

    def door_objects(first_door, first_pane):
        """The objects of the doors and of the panes from these numbers of DOORS and PANES on."""
        for name, g, hinge, angle, kind, fixed in DOORS[first_door:]:
            door_obs[name] = make_object(name, g, coll, mats, hinge, {'open': angle, 'kind': kind, **({'fixed': 1} if fixed else {})})
            door_obs[name].rotation_euler[2] = DOOR_TURN.get(name, 0.0)
            DOOR_HINGE[name] = hinge
        # breakable panes: one object each; a door pane is a child of its leaf (the door object sits at the hinge,
        # unrotated, so the pane keeps its world position)
        for i, pane in enumerate(PANES[first_pane:], first_pane):
            gp = Geo()
            gp.poly(pane['pts'], pane['mat'], None, pane['uv'])
            if pane['door']:
                ob = make_object(f'pane__{i}', gp, coll, mats, DOOR_HINGE[pane['door']])
                ob.parent = door_obs[pane['door']]
                ob.location = (0, 0, 0)
            else:
                make_object(f'pane__{i}', gp, coll, mats)

    door_objects(0, 0)
    for i, pane in enumerate(EXTRA_PANES):
        assert not pane['door']
        gp = Geo()
        gp.poly(pane['pts'], pane['mat'], None, pane['uv'])
        make_object(f'pane__extra{i}', gp, coll, mats)
    props = place_props(coll)
    HOUSES[0].update(doors=len(own_doors), panes=own_panes, **own_lights)
    HOUSES[1].update(doors=len(DOORS) - len(own_doors), panes=len(PANES) - own_panes, lamps=len(LAMPS) - own_lights['lamps'],
                     switches=len(SWITCHES) - own_lights['switches'], panels=len(PANELS) - own_lights['panels'],
                     meters=4 * (len(PANELS) - own_lights['panels']))
    HOUSES[2].update(doors=len(own_doors), panes=own_panes, curtains=HOUSES[0]['curtains'], **own_lights)
    SITE.copy_house(k, coll, [c for c in cells if c] + [col], [door_obs[n] for n in own_doors], own_panes, props)
    balcony_fittings(coll, mats)
    entrance_fittings_20(coll, mats)
    # house 14 after the copy: the panes of a house have the numbers after those of the house before it. Its own
    # cells (solid__J1_F2, ...) and collision helper; its lamps are in the lists after those of house 18.
    first = dict(doors=len(DOORS), panes=len(PANES), lamps=len(LAMPS), switches=len(SWITCHES), panels=len(PANELS))
    K14.build(k)
    for name, g in K14.objects(k):
        make_object(name, g, coll, mats).hide_render = name.startswith('col')
    door_objects(first['doors'], first['panes'])
    HOUSES[3].update(doors=len(DOORS) - first['doors'], panes=len(PANES) - first['panes'], lamps=len(LAMPS) - first['lamps'],
                     switches=len(SWITCHES) - first['switches'], panels=len(PANELS) - first['panels'],
                     meters=4 * (len(PANELS) - first['panels']))
    # the water tower after house 14: its doors (the shaft, the booth, the 2 leaves of the gate) come last. It has no
    # panes, lamps, switches, panels or curtains.
    first = len(DOORS)
    WT.build(k)
    for name, g in WT.objects(k):
        make_object(name, g, coll, mats)
    door_objects(first, len(PANES))
    HOUSES[4].update(doors=len(DOORS) - first, panes=0, lamps=0, switches=0, panels=0, meters=0, curtains=0)
    # house 22 after the water tower: an unfinished shell without panes, lamps, switches, panels or curtains; its only
    # doors are the lids of its roof hatches (door_N<n>_…)
    first = len(DOORS)
    K22.build(k)
    for name, g in K22.objects(k):
        make_object(name, g, coll, mats)
    door_objects(first, len(PANES))
    HOUSES[5].update(doors=len(DOORS) - first, panes=0, lamps=0, switches=0, panels=0, meters=0, curtains=0)
    # the garages after house 22: 2 leaves for each gate, a lamp and a switch in each box; no panes, panels or curtains
    first = dict(doors=len(DOORS), lamps=len(LAMPS), switches=len(SWITCHES))
    for name, g in GAR.build(k, SITE.height).items():
        ob = make_object(name, g, coll, mats)
        if ob and name.startswith('col'):
            ob.hide_render = True
    door_objects(first['doors'], len(PANES))
    HOUSES[6].update(doors=len(DOORS) - first['doors'], panes=0, lamps=len(LAMPS) - first['lamps'],
                     switches=len(SWITCHES) - first['switches'], panels=0, meters=0, curtains=0)
    sky_factors()      # after all solid cells exist: the sky factor of the room of each lamp (lights.js `sky`)
    # n: the number order of the doors in a house (main.js sorts by house, then n). It is the node order of the export
    # of Blender, which gave the numbers before: the names in natural order, case-insensitive. gltfpack can reorder the
    # nodes; with n the door numbers (server) stay the same.
    for i, ob in enumerate(sorted((o for o in bpy.data.objects if o.name.startswith('door_')), key=lambda o: natural(o.name))):
        ob['n'] = i
    apts = write_meta()
    os.makedirs(RAW, exist_ok=True)
    out = os.path.join(RAW, 'k16.glb')
    op = bpy.ops.export_scene.gltf
    valid = set(op.get_rna_type().properties.keys())
    assert 'export_vertex_color' in valid, 'glTF exporter: no export_vertex_color'
    kw = dict(filepath=out, export_format='GLB', use_selection=False, export_extras=True, export_yup=True,
              export_apply=False, export_cameras=False, export_lights=False, export_vertex_color='ACTIVE')
    op(**{k: v for k, v in kw.items() if k in valid})
    per_floor = defaultdict(lambda: defaultdict(int))
    for k, v in apts.items():
        per_floor[k.split('-')[1]][v['rooms']] += 1
    print('apartments', len(apts), {f: dict(c) for f, c in sorted(per_floor.items())})
    print('doors', len(DOORS), 'ladders', len(LADDERS))
    print('panes', len(PANES), 'door panes', sum(1 for p in PANES if p['door']))
    print('lamps', len(LAMPS), 'switches', len(SWITCHES), 'panels', len(PANELS))
    print('curtains', {h['key']: h['curtains'] for h in HOUSES}, 'windows',
          {f'{HOUSES[h]["key"]} {k}': sum(1 for c in CURTAINS if c['h'] == h and c['k'] == k) for h in (0, 1, 3) for k in ('room', 'kitchen')})
    for n in ('solid', 'deco', 'glass', 'col'):
        print(n, len(GEO[n].F), 'faces')
    print('glb', out, os.path.getsize(out) // 1024, 'KiB')


if __name__ == '__main__':
    main()
