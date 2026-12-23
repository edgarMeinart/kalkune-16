"""The pond in the yard of house 16 and the willows round it (owner requirement 46), and the 3 willows behind house
16 in front of the park (owner requirement 52, section 2k: the same willow builder, WILLOWS `house_*`). build_k16.py
loads this file and calls it; build_site.py asks it for the basin (`carve`), the mud (`mud`), the paths (`paths`) and
the place of the billboard trees (`clear_of`). Section 2i of AGENTS.md has the decisions.

Sources:
- The owner: the point 55.846246671667494, 26.485586484319875 (game x 29.6, z -31.9: `lks` of tools/extract_ground.py
  in the frame of data/ground.json), and a photo (blender/ref/pond/photo.png, Google Street View, summer): from the
  drive of house 16, looking east (yaw 0). A small pond with duckweed in a basin with grassy banks; a dry floor of
  fallen leaves beside the water; a stump and a log at the near edge of the water; 2 big white willows (left: behind
  the pond; right: on the bank, 4 trunks); a smaller willow between them that leans to the left; a brush pile and a
  bench (a red-brown board on concrete blocks) on the right; a trodden path in front; a utility pole with a wire.
- The laser scan of section 2d (class 2, the ground; classes 3-5, the vegetation): the floor of the basin at
  111.8-111.9 m (game y -2.5 .. -2.6) from x 23 to 38 and from z -22 to -45, without returns where the water is; the
  high bank on the south side (x > 38, up to game y -1.0); the ditch of the outflow to the east (x 29-31). The crowns:
  19-21 m above the water at (26, -41) and (36, -22), 12-15 m at (33, -28), bushes of 4-8 m at x 35-41, z -47..-36.
- Poly Haven (CC0, tools/fetch_assets.py): bark_willow (the bark), brown_mud_leaves_01 (the floor of the basin),
  dry_branches_medium_01 (the brush pile). The willow leaves and the cut wood are drawn here.

The water is late October: the duckweed of the photo (summer) has sunk in part, fallen willow leaves float.
Game coordinates (x, z, y up); Blender (X, Y, Z) = (x, -z, y).
"""
import math
import os
from collections import defaultdict

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# ----------------------------------------------------------------------------- the basin and the water

WATER = -2.53            # game y of the water: the floor of the basin in the scan is -2.48 .. -2.60
DEPTH = 0.85             # the deepest water: SLOPE metres and more from the shore
SLOPE = 3.0              # metres from the shore to the deepest water
SHORE = 0.04             # the bottom at the shore is this far below the water, the dry floor this far above it
RIM = 2.0                # metres round the water where the floor is raised above the water
# The water (game x, z). The near (west) part of the basin and the strip under the left willow; the floor of fallen
# leaves north-east of it (x 31-38, z -24..-36) is dry (the photo, the scan: no returns only there).
WATER_POLY = [(23.4, -24.7), (26.0, -24.0), (29.0, -23.9), (31.3, -24.6), (32.2, -27.2), (31.2, -30.2), (31.6, -33.4),
              (34.2, -36.2), (36.5, -38.6), (36.4, -42.4), (33.4, -44.1), (29.8, -44.9), (26.4, -43.8), (24.4, -40.6),
              (23.6, -36.0), (23.1, -30.4)]
BOX = (17.0, -50.0, 42.0, -19.0)         # the basin: x0, z0, x1, z1 (mud, carve, the trees of the yard keep out)
MUD_TOP = 0.42           # the floor of fallen leaves: up to this height above the water (and noise)
MUD_CENTRE = (30.5, -34.0)
WATER_CELL = 0.5         # the grid of the water mesh

# The paths (game x, z), dirt of build_site.py `tracks`: in front of the pond from the north (the playground) to the
# south (the parking place), and to the north-east round the basin.
PATHS = [
    [(4.0, -18.6), (12.0, -19.3), (19.0, -21.3), (23.2, -22.6), (27.5, -21.6), (32.0, -19.6), (38.0, -18.9), (46.0, -18.8),
     (56.0, -18.2)],
    [(19.0, -21.3), (16.6, -25.0), (15.4, -31.0), (16.6, -38.0), (19.6, -45.0), (23.4, -50.0)],
]
PATH_W = 1.2

# The willows (Salix alba): the foot of the trunks (game x, z), height, crown radius, the centre of the crown from
# the foot (dx, dz), stems, lean of the stems (degrees), leaf cards per branch point, the leaves that stay (late
# October), radius of a stem at the ground.
WILLOWS = [
    # In view 8 the dark trunk projects at 85% of the width, almost
    # directly in front of 'middle'. Keep the scan crown at 36.1, -22.8.
    dict(name='right', at=(33.2, -21.7), h=18.5, r=7.0, crown=(2.9, -1.1), stems=4, lean=14, cards=2, keep=0.85, trunk=0.30),
    dict(name='left', at=(25.2, -45.4), h=20.0, r=8.5, crown=(0.8, 3.8), stems=3, lean=12, cards=2, keep=0.85, trunk=0.36),
    dict(name='middle', at=(37.8, -28.7), h=14.0, r=5.2, crown=(-4.2, 0.6), stems=2, lean=30, cards=2, keep=0.8, trunk=0.22),
    dict(name='bush_south', at=(39.0, -40.6), h=7.5, r=3.4, crown=(0.0, 0.0), stems=6, lean=22, cards=2, keep=0.75, trunk=0.07),
    dict(name='bush_east', at=(36.6, -46.8), h=6.2, r=3.0, crown=(0.0, 0.0), stems=5, lean=24, cards=2, keep=0.75, trunk=0.06),
    # the willows behind house 16, in front of the park (owner, 2026-12-22: "a willow almost as high as the house");
    # the scan tops (tools/extract_park.py): (44.5, 38.5) 17.2 m, (40.5, 29.5) 13.2 m, (50.5, 29.5) 11.9 m
    dict(name='house_c', at=(44.5, 38.5), h=15.5, r=8.0, crown=(0.0, 0.0), stems=3, lean=12, cards=2, keep=0.85, trunk=0.34),
    dict(name='house_b', at=(40.5, 29.5), h=13.0, r=6.0, crown=(0.0, 0.0), stems=2, lean=16, cards=2, keep=0.85, trunk=0.24),
    dict(name='house_d', at=(50.5, 29.5), h=12.0, r=5.5, crown=(0.0, 0.0), stems=3, lean=18, cards=2, keep=0.85, trunk=0.22),
]
CROWN_BASE = 0.22        # the crown of a big willow starts at this part of its height
SINK = 0.3               # the stems start this far in the ground
BARK_TILE = 1.2          # metres of the bark texture
VARIANTS = 4             # strands in the leaf atlas (columns)

# The stump and the log at the near edge of the water (photo, left of the water), a fallen branch on the dry floor,
# the brush pile and the bench on the right, the utility poles with their wire.
STUMP = dict(at=(24.0, -25.2), r=0.34, h=0.8)
LOGS = [((24.6, -24.15), (26.7, -23.85), 0.17, 0.02), ((33.2, -30.8), (35.9, -33.2), 0.12, 0.11)]   # ends, radius, centre above the water/ground
BRUSH = dict(at=(40.9, -21.5), size=(2.6, 1.5), pieces=34)
BENCH = dict(at=(44.4, -19.9), length=1.9)
POLES = [(48.6, -20.4), (6.0, -19.9)]
POLE_H = 9.0

# name: (texture key or hex colour, uv tile (m), roughness, metallic, normal key, alpha), as MATDEF in build_k16.py
MATDEF = {
    'pond_mud': ('pond_mud', (3.0, 3.0), 1.0, 0, 'pond_mud_n', None),
    'pond_bark': ('pond_bark', (BARK_TILE, BARK_TILE), 0.9, 0, 'pond_bark_n', None),
    'pond_cut': ('pond_cut', 'fit', 0.85, 0, None, None),
    'pond_willow': ('pond_willow', None, 0.75, 0, None, 'clip'),
    'pond_water': ('#1e2619', None, 0.06, 0, None, None),
}

STATE = {}


def B(x, z, y):
    """Game (x, z, y) -> Blender (X, Y, Z)."""
    return (x, -z, y)


def _smooth(a, b, x):
    t = np.clip((np.asarray(x, float) - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def _inside(poly, x, z):
    """Game points (numpy arrays) inside the polygon (even-odd)."""
    hit = np.zeros(np.shape(x), bool)
    for (ax, az), (bx, bz) in zip(poly, poly[1:] + poly[:1]):
        if az == bz:
            continue
        hit ^= ((az > z) != (bz > z)) & (x < ax + (z - az) / (bz - az) * (bx - ax))
    return hit


def signed(x, z):
    """Distance of game points to the shore: negative in the water."""
    x, z = np.asarray(x, float), np.asarray(z, float)
    d = np.full(np.shape(x), np.inf)
    P = WATER_POLY
    for (ax, az), (bx, bz) in zip(P, P[1:] + P[:1]):
        ex, ez = bx - ax, bz - az
        t = np.clip(((x - ax) * ex + (z - az) * ez) / (ex * ex + ez * ez), 0, 1)
        d = np.minimum(d, np.hypot(x - ax - t * ex, z - az - t * ez))
    return np.where(_inside(P, x, z), -d, d)


def _in_box(x, z, pad=0.0):
    x0, z0, x1, z1 = BOX
    return (x > x0 - pad) & (x < x1 + pad) & (z > z0 - pad) & (z < z1 + pad)


def _noise(x, z, period, seed):
    """A smooth value noise 0..1 on a lattice of `period` metres (numpy, deterministic)."""
    fx, fz = np.asarray(x, float) / period, np.asarray(z, float) / period
    i, k = np.floor(fx), np.floor(fz)
    tx, tz = fx - i, fz - k
    tx, tz = tx * tx * (3 - 2 * tx), tz * tz * (3 - 2 * tz)

    def h(a, b):
        v = np.sin(a * 127.1 + b * 311.7 + seed * 74.7) * 43758.5453
        return v - np.floor(v)
    return (h(i, k) * (1 - tx) + h(i + 1, k) * tx) * (1 - tz) + (h(i, k + 1) * (1 - tx) + h(i + 1, k + 1) * tx) * tz


def carve(grid, X, Z):
    """The basin in the ground of the game (build_site.py `levels`; game heights on the grid nodes X, Z): the bottom
    of the water goes down to DEPTH below the water, the floor within RIM of the water rises SHORE and more above it
    (the scan has the floor of the basin at the height of the water: the shore follows WATER_POLY)."""
    near = _in_box(X, Z, 2.0)
    s = signed(X[near], Z[near])
    g = grid[near]
    bottom = WATER - SHORE - DEPTH * _smooth(0.0, SLOPE, -s)
    g = np.where(s < 0, np.minimum(g, bottom), g)
    dry = WATER + SHORE + 0.08 * _smooth(0.0, RIM, s)
    g = np.where((s >= 0) & (s < RIM), np.maximum(g, dry), g)
    grid[near] = g
    return grid


def mud_poly(k):
    """The floor of fallen leaves and mud of the basin: a polygon of game (x, z) (build_site.py `ground`: its edges
    are edges of the ground mesh, not the steps of the 1 m grid). From MUD_CENTRE, rays at 120 angles go out until
    the ground is MUD_TOP (and noise) above the water, or the box of the basin ends; the radii are smoothed."""
    cx, cz = MUD_CENTRE
    angs = np.linspace(0, 2 * math.pi, 120, endpoint=False)
    radii = []
    for a in angs:
        r = 0.0
        while True:
            x, z = cx + (r + 0.2) * math.cos(a), cz + (r + 0.2) * math.sin(a)
            top = WATER + MUD_TOP + 0.3 * (float(_noise(x, z, 2.5, 1.0)) - 0.5)
            if not _in_box(x, z) or (k.SITE.height(x, z) > top and signed(x, z) > 0):
                break
            r += 0.2
        radii.append(r)
    radii = np.array(radii)
    radii = (np.roll(radii, 1) + 2 * radii + np.roll(radii, -1)) / 4
    return [(cx + r * math.cos(a), cz + r * math.sin(a)) for a, r in zip(angs, radii)]


def paths(k):
    """The dirt paths round the pond: polygons of game (x, z) (build_site.py `strip`)."""
    out = []
    for line in PATHS:
        out += k.SITE.strip(line, PATH_W)
    return out


def clear_of(x, z, pad):
    """Game points that are `pad` metres and more from the basin and from the crowns of the willows (the billboard
    trees of build_site.py keep out)."""
    x, z = np.asarray(x, float), np.asarray(z, float)
    ok = ~_in_box(x, z, pad)
    for w in WILLOWS:
        cx, cz = w['at'][0] + w['crown'][0], w['at'][1] + w['crown'][1]
        ok &= np.hypot(x - cx, z - cz) > w['r'] + pad
    return ok


# ----------------------------------------------------------------------------- textures

def textures(k, T):
    """The photo textures (with the roughness in the blue channel of the normal map, as PHOTO_TEX of build_k16.py),
    the cut wood of the stump and the logs, and the atlas of the willow leaves."""
    def photo(key, pid, tint):
        """The colour map at 1024 px, the normal map at 512 px (a normal map in KTX2 UASTC is 5 times larger)."""
        _, px = k.load_pixels(os.path.join(k.PH, 'textures', f'{pid}_diff_1k.jpg'))
        T[key] = k.save_image(key, px[..., :3] * np.array(tint)[None, None, :], jpeg=1024)
        _, pn = k.load_pixels(os.path.join(k.PH, 'textures', f'{pid}_nor_gl_1k.jpg'))
        _, pr = k.load_pixels(os.path.join(k.PH, 'textures', f'{pid}_rough_1k.jpg'))
        pn = pn[..., :3].copy()
        pn[..., 2] = np.clip(0.5 * pr[..., 0] / pr[..., 0].mean(), 0, 1)
        T[key + '_n'] = k.save_image(key + '_normal', pn, True, size=512)
        k.NR_KEYS.add(key + '_n')
    photo('pond_bark', 'bark_willow', (0.78, 0.76, 0.72))          # dark grey-brown, as the trunks of the photo
    photo('pond_mud', 'brown_mud_leaves_01', (0.86, 0.80, 0.74))   # the floor of the basin: wet leaves
    T['pond_cut'] = k.save_image('pond_cut', cut_wood(k), size=256)
    T['pond_willow'] = save_rgba(k, 'pond_willow', willow_atlas(k))


def cut_wood(k):
    """The cut face of a willow log: pale wood with rings, radial cracks, dark bark at the edge. 256 px = the face."""
    S = 256
    yy, xx = (np.mgrid[0:S, 0:S] + 0.5) / S * 2 - 1
    r = np.hypot(xx, yy)
    a = np.arctan2(yy, xx)
    n = k.fbm(S, S, 4, 4, seed='pond_cut:0')
    rings = 0.5 + 0.5 * np.sin((r + 0.04 * (n - 0.5)) * 46.0)
    c = k.colorize(rings ** 2, k.rgb('#b49a72'), k.rgb('#8e7250'))
    weather = k.fbm(S, S, 6, 5, seed='pond_cut:1')
    c *= (0.78 + 0.3 * weather)[..., None]                                  # grey, weathered
    c = c * 0.75 + np.array([0.42, 0.40, 0.37])[None, None, :] * 0.25
    crack = np.zeros((S, S))
    rng = k.rng_for('pond_cut:2')
    for _ in range(7):
        a0, r0 = rng.uniform(-math.pi, math.pi), rng.uniform(0.15, 0.5)
        da = np.abs((a - a0 + math.pi) % (2 * math.pi) - math.pi)
        crack = np.maximum(crack, np.clip(1 - da * r * 90, 0, 1) * (r > r0) * (r < 0.93))
    c *= (1 - 0.65 * crack)[..., None]
    c = np.where((r > 0.9)[..., None], k.rgb('#3b322b') * (0.8 + 0.4 * n[..., None]), c)
    return np.clip(c, 0, 1)


def willow_atlas(k):
    """VARIANTS strands of willow twigs in late October, side by side: 256 x 1024 px each (a card of about 0.6 x 1.6 m),
    the twigs hang from the top. Narrow leaves (8-11 cm) on alternate sides, olive above, silver below, some yellow;
    fewer leaves in each next strand. Straight alpha, drawn at 2 x and scaled down, the colour spread into the
    transparent pixels (build_trees.py `bleed`). Row 0 = bottom (Blender)."""
    SS = 2
    CW, CH = 256 * SS, 1024 * SS
    col = np.zeros((CH, CW * VARIANTS, 3))
    cov = np.zeros((CH, CW * VARIANTS))
    rng = k.rng_for('pond_willow:0')
    leaf_cols = [('#5f6e3a', 0.34), ('#748446', 0.22), ('#9ca38a', 0.20), ('#b4a03e', 0.14), ('#c7b357', 0.05), ('#7f6232', 0.05)]
    cols = [k.rgb(c) for c, _ in leaf_cols]
    probs = np.array([p for _, p in leaf_cols])
    probs /= probs.sum()
    twig_col = k.rgb('#7b5a33')

    def paint(x0, y0, x1, y1, f):
        """f(xs, ys) -> (coverage, colour) on the pixel box; over the pixels drawn before."""
        x0, y0 = max(0, int(x0)), max(0, int(y0))
        x1, y1 = min(CW * VARIANTS, int(x1) + 1), min(CH, int(y1) + 1)
        if x1 <= x0 or y1 <= y0:
            return
        ys, xs = np.mgrid[y0:y1, x0:x1] + 0.5
        a, c = f(xs, ys)
        old = cov[y0:y1, x0:x1]
        col[y0:y1, x0:x1] = c * a[..., None] + col[y0:y1, x0:x1] * (1 - a[..., None])
        cov[y0:y1, x0:x1] = a + old * (1 - a)

    for v in range(VARIANTS):
        left = v * CW
        keep = (0.95, 0.88, 0.8, 0.7)[v]
        for _ in range(int(rng.integers(6, 9))):
            x0 = left + rng.uniform(0.22, 0.78) * CW
            top = rng.uniform(0.0, 0.1) * CH
            length = rng.uniform(0.62, 0.97) * (CH - top)
            amp, waves, phase = rng.uniform(4, 22) * SS, rng.uniform(0.4, 1.3), rng.uniform(0, 2 * math.pi)
            drift = rng.uniform(-0.16, 0.16) * CW
            ys = np.linspace(top, top + length, 240)
            t = (ys - top) / length
            xs = np.clip(x0 + drift * t + amp * np.sin(t * math.pi * waves + phase) - amp * math.sin(phase), left + 14 * SS, left + CW - 14 * SS)
            dx = np.gradient(xs) / np.gradient(ys)
            # the twig: thinner to its end
            for i in range(0, len(ys) - 1):
                r = (1.6 - 0.9 * t[i]) * SS
                cx, cy = xs[i], ys[i]
                paint(cx - r - 1, cy - r - 1, cx + r + 1, cy + r + 1,
                      lambda X, Y, cx=cx, cy=cy, r=r: (np.clip(r - np.hypot(X - cx, Y - cy) + 0.5, 0, 1), twig_col))
            # the leaves, on alternate sides, pointing down along the twig
            y, side = top + 5 * SS, 1 if rng.random() < 0.5 else -1
            while y < top + length - 4 * SS:
                tt = (y - top) / length
                if rng.random() < keep * (1.0 - 0.35 * tt):
                    px = float(np.interp(y, ys, xs))
                    d = np.array([float(np.interp(y, ys, dx)), 1.0])
                    d /= np.linalg.norm(d)
                    ang = side * math.radians(rng.uniform(8, 48))
                    ca, sa = math.cos(ang), math.sin(ang)
                    u = np.array([d[0] * ca - d[1] * sa, d[0] * sa + d[1] * ca])        # along the leaf
                    w = np.array([-u[1], u[0]])
                    L = rng.uniform(34, 50) * SS * (1.0 - 0.25 * tt)
                    W = L * rng.uniform(0.12, 0.17)
                    c = cols[rng.choice(len(cols), p=probs)] * rng.uniform(0.85, 1.12)
                    bx, by = px + u[0] * 2 * SS, y + u[1] * 2 * SS

                    def leaf(X, Y, bx=bx, by=by, u=u, w=w, L=L, W=W, c=c):
                        a = (X - bx) * u[0] + (Y - by) * u[1]
                        b = (X - bx) * w[0] + (Y - by) * w[1]
                        s = np.clip(a / L, 0, 1)
                        half = W / 2 * np.sin(math.pi * s ** 0.75) ** 0.8
                        inside = (a >= 0) & (a <= L)
                        a_ = np.clip(half - np.abs(b) + 0.5, 0, 1) * inside
                        shade = 0.82 + 0.3 * np.clip(np.abs(b) / np.maximum(half, 1e-3), 0, 1) ** 0.5
                        rib = 1.0 + 0.18 * np.clip(1.2 - np.abs(b), 0, 1)
                        return a_, c[None, None, :] * (shade * rib)[..., None]
                    paint(bx - L - 2, by - L - 2, bx + L + 2, by + L + 2, leaf)
                    side = -side if rng.random() < 0.8 else side
                y += rng.uniform(9, 20) * SS
    # scale down (mean of the premultiplied colour), straight alpha, row 0 = bottom
    pre = col * cov[..., None]
    a = cov.reshape(CH // SS, SS, -1, SS).mean((1, 3))
    c = pre.reshape(CH // SS, SS, -1, SS, 3).mean((1, 3)) / np.maximum(a, 1e-6)[..., None]
    rgba = np.dstack([np.clip(c, 0, 1), a])[::-1]
    return k.load_part('build_trees').bleed(rgba.astype(np.float32))


def save_rgba(k, name, arr):
    """A PNG with an alpha channel in blender/tex (save_image of build_k16.py writes RGB only)."""
    import bpy
    h, w = arr.shape[:2]
    path = os.path.join(k.TEX_OUT, name + '.png')
    tmp = bpy.data.images.new('_tmp_' + name, w, h, alpha=True)
    tmp.pixels.foreach_set(np.clip(arr, 0, 1).astype(np.float32).ravel())
    tmp.filepath_raw = path
    tmp.file_format = 'PNG'
    tmp.save()
    bpy.data.images.remove(tmp)
    old = bpy.data.images.get(name + '.png')
    if old:
        bpy.data.images.remove(old)
    return bpy.data.images.load(path)


# ----------------------------------------------------------------------------- willows

def _unit(v):
    v = np.asarray(v, float)
    return v / max(np.linalg.norm(v), 1e-9)


def _turn(d, a, phi):
    """The direction at angle a (rad) from d, at azimuth phi round d."""
    ref = np.array([1.0, 0, 0]) if abs(d[0]) < 0.9 else np.array([0, 1.0, 0])
    e1 = _unit(np.cross(d, ref))
    e2 = np.cross(d, e1)
    return _unit(math.cos(a) * d + math.sin(a) * (math.cos(phi) * e1 + math.sin(phi) * e2))


def _dir(a, az):
    """The unit vector at angle a (rad) from the vertical, at azimuth az (rad, Blender X to Y)."""
    return np.array([math.sin(a) * math.cos(az), math.sin(a) * math.sin(az), math.cos(a)])


def _grow(p, d, L, nseg, bend, up, rng):
    """The points of a branch from p along d: random bends and a vertical tendency `up` (negative: it hangs)."""
    pts = [np.asarray(p, float)]
    for _ in range(nseg):
        d = _unit(d + rng.normal(0, bend, 3) + np.array([0, 0, up]))
        pts.append(pts[-1] + d * (L / nseg))
    return np.array(pts)


def _along(pts, t):
    f = t * (len(pts) - 1)
    i = min(int(f), len(pts) - 2)
    return pts[i] + (pts[i + 1] - pts[i]) * (f - i), i


def _to_shell(p, d, C, R, Rz):
    """Distance from p along d to the far side of the ellipsoid (centre C, radii R, R, Rz); 0 if the line misses it
    or the ellipsoid is behind p. p can be below the crown (a short stem)."""
    q = (p - C) / np.array([R, R, Rz])
    e = d / np.array([R, R, Rz])
    a, b, c = e @ e, 2 * q @ e, q @ q - 1
    disc = b * b - 4 * a * c
    if disc <= 0:
        return 0.0
    return max(0.0, (-b + math.sqrt(disc)) / (2 * a))


# The six landmark trees use the bases, stem counts, heights and crown centres in WILLOWS.
# Knots are (screen-right, away, height above ground, radius) in metres from the tree.
# The local view at 'right' looks along the sightline from the drive. At 'house_c' it
# looks from the lawn toward the park. These are models, not measured 3D coordinates.
# Every limb starts at a named fork on one stem. The first trunk ring is sunk into
# the ground. Keep the card counts so the shared pond_cards stream for the other
# two shrubs is identical. Their geometry and all placements stay independent.
WILLOW_PATHS = {
    # Rear belt in views 7 and 17: low drooping crowns and a notch between two
    # taller lobes. This individual trunk is hidden. All forks here are inferred.
    'house_c': dict(right=(-1, 0), budget=2008, stems=[
        [(-.12, .02, -SINK, .35), (-.18, -.03, .48, .30), (-.34, -.13, 1.53, .265), (-.68, -.3, 2.67, .22),
         (-1.18, -.4, 3.8, .18), (-2.06, -.46, 5.26, .15), (-2.21, -.74, 6.72, .12)],
        [(.08, .14, -SINK, .31), (.08, .21, .53, .27), (.06, .55, 1.68, .24), (.19, .78, 3.22, .21),
         (.46, 1.16, 5.1, .17), (.49, 1.73, 6.25, .14), (.85, 2.2, 7.64, .11)],
        [(.14, -.13, -SINK, .30), (.20, -.20, .58, .25), (.43, -.31, 1.48, .22), (.95, -.53, 2.76, .19),
         (1.58, -.94, 3.46, .155), (2.18, -1.02, 4.54, .125), (2.60, -1.35, 5.17, .11)],
    ], limbs=[
        (0, 3, [(-1.6, -1.2, 3.9), (-3.4, -2.4, 4.9), (-4.2, -3.2, 6.1), (-5.1, -3.7, 6.7)]),
        (0, 4, [(-2.2, .5, 5.4), (-3.4, 1.9, 6.1), (-4.2, 2.3, 7.4), (-5.8, 2.7, 8.3)]),
        (0, 5, [(-3.2, -.8, 6.3), (-4.3, -.7, 8.2), (-5.6, -.2, 8.7), (-6.5, .2, 10.1)]),
        (0, 6, [(-2.0, -1.6, 8.4), (-2.4, -2.9, 10.6), (-3.8, -3.6, 11.6), (-4.1, -3.8, 12.8)]),
        (0, 6, [(-2.7, -.1, 8.2), (-2.72, .1, 10.5), (-2.2, .8, 12.6), (-2.42, 1.4, 15.42)]),
        (1, 3, [(-.5, 1.9, 4.7), (-1.1, 3.2, 5.5), (-2.7, 4.6, 6.6), (-3.1, 5.5, 7.7)]),
        (1, 4, [(.8, 3.0, 6.7), (.2, 4.2, 7.8), (.2, 5.7, 8.2), (1.0, 6.8, 9.4)]),
        (1, 5, [(-.3, 2.5, 8.1), (-1.4, 3.5, 9.6), (-1.9, 4.1, 11.3), (-2.2, 4.4, 12.4)]),
        (1, 6, [(1.26, 2.7, 9.6), (1.9, 2.3, 11.6), (2.05, 2.6, 13.4), (2.56, 2.4, 14.5)]),
        (1, 6, [(2.1, 2.9, 8.3), (3.4, 3.6, 9.1), (4.38, 4.1, 10.4), (4.7, 4.6, 11.6)]),
        (2, 3, [(1.7, -1.5, 4.0), (1.9, -3.8, 5.0), (1.55, -4.7, 6.1), (.6, -6.3, 6.7)]),
        (2, 4, [(2.8, -.3, 4.8), (4.3, .7, 5.24), (5.5, 2.1, 6.6), (6.1, 2.2, 7.5)]),
        (2, 5, [(2.7, -2.2, 5.54), (3.7, -3.3, 6.21), (4.5, -4.4, 7.28), (5.45, -4.8, 8.4)]),
        (2, 6, [(3.7, -1.8, 6.5), (5.0, -2.3, 8.2), (5.55, -1.4, 9.7), (6.54, -1, 11.5)]),
        (2, 6, [(2.8, -1.6, 7.3), (2.44, -2.1, 9.6), (2.6, -1.85, 11.27), (2.22, -1.3, 13.8)]),
    ]),
    # The right-hand tree in view 8 has a wide dark union, a long sweeping arm
    # over the water, a narrow gap and a second fork to the right. The foreground
    # tree could be 'middle'. Identity, depth and the two hidden stems are inferred.
    'right': dict(right=(.763, .646), budget=2321, sweep=(2.4, 1.1), stems=[
        [(-.21, -.12, -SINK, .33), (-.24, -.1, .7, .29), (-.33, -.1, 1.7, .25), (-.44, .03, 2.67, .21),
         (-.72, .43, 3.68, .19), (-1.17, .69, 4.46, .16), (-1.49, .84, 5.67, .13)],
        [(.17, -.11, -SINK, .29), (.23, -.09, .78, .255), (.47, -.16, 1.68, .23), (.81, -.12, 2.84, .19),
         (1.35, -.07, 3.65, .17), (1.65, .2, 4.57, .15), (1.81, .58, 5.56, .125)],
        [(-.04, .16, -SINK, .30), (-.04, .27, .61, .26), (-.11, .38, 1.88, .22), (-.05, .73, 3.4, .195),
         (.03, 1.25, 4.8, .17), (.27, 1.73, 6.16, .15), (.48, 1.94, 7.82, .13)],
        [(-.22, .2, -SINK, .27), (-.35, .39, .87, .225), (-.51, .76, 2.1, .20), (-.68, 1.34, 3.26, .17),
         (-1.0, 2.18, 4.22, .15), (-1.38, 2.89, 5.3, .13), (-1.56, 3.25, 6.6, .11)],
    ], limbs=[
        # A low fork back over the bank and a second one beside the main leader.
        (0, 3, [(-1.6, .82, 3.68), (-3.82, 1.44, 4.12), (-5.09, 2.71, 4.13), (-5.6, 3.24, 3.98)]),
        (1, 3, [(1.89, 1.6, 4.24), (2.43, 2.71, 4.66), (3.12, 3.69, 4.28)]),
        (0, 4, [(-1.28, .36, 4.67), (-2.53, .31, 5.31), (-3.9, .63, 5.84), (-5.07, .58, 6.93), (-6.23, .79, 7.56)]),
        (0, 5, [(-2.22, .31, 5.97), (-3.47, -.14, 7.26), (-4.78, -.96, 7.99), (-5.63, -1.65, 9.95)]),
        (0, 6, [(-1.8, -.36, 7.61), (-2.5, -2.4, 9.2), (-3.8, -3.1, 10.42), (-4.0, -3.5, 12.0)]),
        (0, 6, [(-1.61, .57, 8.23), (-2.34, .44, 10.6), (-3.3, .66, 12.4), (-3.57, .26, 15.18)]),
        (1, 3, [(1.56, -.48, 4.24), (2.63, -.8, 5.42), (3.11, -1.11, 6.28), (3.46, -1.22, 7.44)]),
        (1, 4, [(2.17, .4, 4.62), (3.54, .59, 5.34), (4.07, .95, 6.82), (4.8, 1.22, 8.12)]),
        (1, 5, [(2.14, -.64, 5.87), (2.2, -1.98, 7.68), (2.2, -2.53, 9.27), (2.95, -2.83, 11.16)]),
        (1, 6, [(2.8, 1.23, 7.4), (3.21, 1.04, 9.3), (4.4, 2.12, 10.95), (4.89, 2.41, 12.4)]),
        (1, 6, [(1.61, .61, 7.95), (1.89, .22, 10.16), (2.61, -.24, 12.5), (2.31, .06, 15.57)]),
        (2, 4, [(.78, 2.67, 6.82), (1.26, 4.27, 8.48), (2.37, 5.24, 9.43), (2.85, 5.9, 11.04)]),
        (2, 5, [(.45, 2.76, 8.28), (.9, 3.89, 10.42), (1.91, 4.53, 12.92), (2.02, 4.43, 15.36)]),
        (2, 6, [(1.23, 1.65, 10.4), (1.36, 1.22, 12.89), (.71, 1.23, 15.37), (.43, 1.51, 18.42)]),
        (2, 6, [(-.37, 2.98, 10.1), (-1.14, 3.48, 12.75), (-1.64, 3.11, 15.6), (-2.21, 3.6, 17.26)]),
        (3, 4, [(-1.62, 3.39, 5.95), (-2.0, 5.3, 6.7), (-2.62, 6.77, 7.13), (-3.12, 7.57, 8.92)]),
        (3, 5, [(-2.8, 3.94, 6.31), (-4.44, 4.36, 7.17), (-5.1, 5.18, 8.7), (-6.36, 5.52, 10.69)]),
        (3, 6, [(-1.24, 4.62, 8.4), (-.57, 6.02, 10.96), (-.56, 6.88, 12.04), (-1.22, 7.27, 13.65)]),
        (3, 6, [(-2.8, 3.47, 8.41), (-4.2, 3.18, 10.84), (-5.17, 3.11, 13.99), (-5.29, 2.51, 15.22)]),
    ]),
    # Rear B is partially obscured in 17. Keep its two trunks, with the
    # taller eastern leader and a shorter arm over the lawn inferred.
    'house_b': dict(right=(-1, 0), budget=1297, stems=[
        [(-.09, -.12, -SINK, .28), (-.18, -.21, .46, .23), (-.36, -.31, 1.45, .21), (-.78, -.43, 2.67, .18),
         (-.89, -.73, 3.86, .155), (-1.36, -.84, 5.32, .12)],
        [(.09, .12, -SINK, .27), (.15, .16, .6, .22), (.37, .39, 1.63, .20), (.74, .58, 2.97, .175),
         (1.33, .77, 3.95, .15), (1.65, 1.0, 5.26, .12)],
    ], limbs=[
        (0, 3, [(-1.26, -1.88, 3.87), (-1.75, -3.27, 4.65), (-2.72, -3.95, 5.89)]),
        (0, 4, [(-2.01, .22, 4.87), (-2.79, 1.35, 6.26), (-4.2, 1.94, 7.68)]),
        (0, 4, [(-2.31, -.67, 5.22), (-3.82, -1.25, 6.35), (-4.98, -.86, 8.6)]),
        (0, 5, [(-1.68, -.94, 7.23), (-1.45, -1.56, 9.91), (-1.79, -.83, 12.94)]),
        (0, 5, [(-.71, .34, 7.36), (-1.16, 1.96, 9.17), (-1.53, 2.87, 11.03)]),
        (1, 3, [(1.26, -.84, 4.01), (2.1, -2.76, 5.55), (2.02, -4.13, 6.81)]),
        (1, 4, [(1.66, 2.27, 5.6), (1.04, 3.65, 6.72), (.3, 4.73, 7.32)]),
        (1, 4, [(2.41, -.16, 5.11), (3.18, -1.18, 6.7), (4.42, -1.89, 8.1)]),
        (1, 5, [(2.47, 2.28, 6.56), (3.42, 2.86, 7.73), (3.95, 2.5, 9.11)]),
        (1, 5, [(1.75, .83, 7.61), (1.27, -.07, 9.71), (1.36, .34, 11.8)]),
    ]),
    # The upper crown of rear D is divided to preserve the oblique view of
    # the rear facade from the southern parking area in 17. Forks are inferred.
    'house_d': dict(right=(-1, 0), budget=1922, sweep=(-.86, .22), stems=[
        [(-.14, -.04, -SINK, .22), (-.22, -.03, .44, .175), (-.49, .19, 1.44, .16), (-.91, .21, 2.78, .14),
         (-1.65, .12, 3.62, .115), (-1.88, -.11, 4.85, .09)],
        [(.06, .12, -SINK, .21), (.07, .19, .45, .18), (.16, .37, 1.61, .15), (.41, .93, 2.91, .13),
         (.46, 1.26, 4.09, .11), (.63, 1.89, 5.26, .09)],
        [(.08, -.12, -SINK, .215), (.19, -.19, .53, .18), (.47, -.39, 1.62, .16), (.68, -.63, 2.91, .14),
         (1.26, -1.19, 3.93, .12), (1.53, -1.47, 4.73, .09)],
    ], limbs=[
        (0, 3, [(-1.59, -.8, 3.42), (-2.9, -1.62, 4.01), (-3.46, -1.7, 5.13)]),
        (0, 4, [(-2.16, 1.27, 4.8), (-3.47, 1.65, 5.37), (-3.56, 2.24, 6.98)]),
        (0, 4, [(-2.8, .03, 5.26), (-3.25, -.17, 6.77), (-3.75, -.15, 7.95)]),
        (0, 5, [(-1.78, -1.05, 6.78), (-2.18, -2.22, 7.97), (-2.57, -2.7, 9.21)]),
        (0, 5, [(-1.86, .43, 6.93), (-1.95, .65, 8.83), (-2.42, 1.18, 10.77)]),
        (1, 3, [(-.36, 1.83, 4.31), (-1.31, 2.62, 5.26), (-1.7, 3.68, 6.28)]),
        (1, 4, [(.35, 2.75, 5.38), (.04, 3.91, 6.74), (.31, 4.54, 7.82)]),
        (1, 5, [(1.93, 2.78, 6.74), (2.39, 3.3, 7.65), (3.14, 2.71, 8.48)]),
        (1, 5, [(.87, 1.93, 7.43), (1.24, 2.35, 9.46), (1.46, 1.64, 11.91)]),
        (2, 3, [(.16, -1.67, 4.22), (.14, -2.93, 5.42), (-.54, -3.97, 6.48)]),
        (2, 4, [(2.58, -.84, 4.93), (3.34, -.07, 6.27), (3.92, .5, 7.44)]),
        (2, 4, [(2.12, -2.67, 4.98), (2.59, -3.12, 5.76), (3.22, -2.92, 6.88)]),
        (2, 5, [(1.64, -1.95, 6.42), (1.96, -2.36, 7.77), (1.62, -2.87, 9.35)]),
        (2, 5, [(2.33, -1.27, 6.19), (2.82, -.46, 8.08), (3.11, -.11, 10.08)]),
    ]),
    # Far bank in 8: the light, rounded canopy has slender upright divisions
    # and loose strands over the water. Three stems and out-of-plane bends inferred.
    'left': dict(right=(.997, .082), budget=1777, stems=[
        [(-.13, -.09, -SINK, .34), (-.21, -.19, .53, .285), (-.33, -.54, 1.71, .265), (-.43, -1.04, 3.42, .225),
         (-.86, -1.53, 5.3, .18), (-1.09, -2.37, 7.27, .15), (-1.56, -2.91, 9.19, .12)],
        [(.14, -.06, -SINK, .32), (.18, -.14, .61, .28), (.41, -.43, 1.65, .26), (.77, -.91, 3.25, .215),
         (1.09, -1.23, 4.91, .195), (1.59, -1.51, 6.27, .17), (1.97, -2.12, 8.44, .125)],
        [(-.04, .16, -SINK, .31), (-.06, .28, .49, .27), (-.08, .42, 1.76, .24), (.14, .72, 3.08, .21),
         (.47, .98, 4.86, .19), (.71, 1.06, 6.75, .15), (1.06, 1.35, 8.21, .12)],
    ], limbs=[
        # The far bank has one much lower curtain almost touching the water.
        (0, 3, [(-.72, -3.4, 4.18), (-.45, -5.46, 4.82), (.44, -7.18, 4.27), (.5, -8.45, 3.82)]),
        (1, 3, [(2.31, -1.82, 4.45), (4.88, -3.22, 4.92), (6.2, -4.18, 4.67)]),
        (0, 3, [(-1.29, -2.63, 4.77), (-2.77, -4.61, 5.83), (-3.48, -5.76, 7.46), (-4.65, -7.08, 8.31)]),
        (0, 4, [(-2.34, -1.76, 6.46), (-3.53, -2.05, 8.82), (-5.73, -2.98, 10.25)]),
        (0, 5, [(-1.79, -4.15, 9.38), (-2.62, -5.89, 11.27), (-3.55, -7.53, 13.72)]),
        (0, 6, [(-2.1, -3.14, 11.67), (-2.92, -3.41, 13.96), (-2.29, -3.84, 17.71)]),
        (0, 6, [(-1.37, -2.24, 12.08), (-.68, -1.89, 14.33), (-.84, -1.51, 17.99)]),
        (1, 3, [(1.65, -2.44, 5.46), (2.28, -5.07, 7.29), (1.99, -7.74, 8.68), (2.43, -9.72, 10.15)]),
        (1, 4, [(2.91, -2.27, 6.34), (4.77, -3.84, 8.86), (6.12, -6.24, 10.38)]),
        (1, 5, [(2.35, -4.35, 9.21), (3.59, -5.72, 12.18), (3.93, -7.15, 15.58)]),
        (1, 6, [(2.04, -2.94, 11.11), (1.76, -3.65, 14.77), (1.39, -3.15, 19.92)]),
        (1, 6, [(3.46, -2.24, 10.76), (5.21, -2.54, 13.55), (5.77, -3.01, 15.54)]),
        (2, 3, [(-1.36, .86, 4.53), (-2.21, 1.57, 6.43), (-3.7, .58, 8.56)]),
        (2, 4, [(1.95, 1.42, 6.55), (3.94, .94, 8.19), (5.27, .63, 10.57)]),
        (2, 5, [(.91, 1.87, 9.07), (1.28, 2.11, 11.49), (1.79, 1.65, 15.31)]),
        (2, 6, [(1.89, .77, 11.58), (2.72, .46, 14.58), (3.65, -.22, 17.15)]),
    ]),
    # Two leaning stems between the two large pond trees. The plan confidence
    # is higher for the lean and canopy centre than for the hidden fork shapes.
    'middle': dict(right=(1, 0), budget=1230, stems=[
        [(-.11, -.11, -SINK, .235), (-.21, -.15, .46, .21), (-.69, -.24, 1.42, .19), (-1.57, -.52, 2.81, .155),
         (-2.41, -.81, 3.74, .135), (-3.27, -.83, 5.4, .11)],
        [(.09, .13, -SINK, .225), (.05, .2, .44, .205), (-.37, .27, 1.52, .185), (-.84, .66, 2.98, .16),
         (-1.49, .82, 4.26, .14), (-2.13, 1.21, 5.63, .11)],
    ], limbs=[
        (0, 3, [(-2.8, -.32, 3.36), (-4.2, -.21, 3.72), (-5.66, .05, 3.48), (-6.89, -.54, 3.31)]),
        (0, 3, [(-2.93, -1.43, 4.16), (-4.49, -2.58, 5.66), (-5.74, -3.97, 7.13)]),
        (0, 4, [(-3.78, -1.67, 5.12), (-5.72, -1.36, 6.25), (-7.79, -1.29, 7.98)]),
        (0, 4, [(-2.72, -2.63, 5.61), (-3.38, -3.86, 7.36), (-3.71, -4.42, 9.54)]),
        (0, 5, [(-4.75, -1.06, 7.36), (-5.86, -1.67, 9.59), (-6.77, -2.29, 11.22)]),
        (0, 5, [(-3.68, -1.41, 7.69), (-4.11, -1.81, 10.57), (-4.39, -1.34, 13.91)]),
        (1, 3, [(-1.11, .13, 4.44), (-1.19, -1.24, 5.68), (-1.58, -2.5, 7.15)]),
        (1, 4, [(-2.64, 1.58, 5.95), (-4.3, 2.45, 7.06), (-5.69, 3.02, 8.45)]),
        (1, 5, [(-3.97, 1.5, 7.03), (-5.64, 1.24, 9.19), (-6.77, 1.52, 10.88)]),
        (1, 5, [(-2.37, .16, 7.68), (-2.03, .07, 9.37), (-2.59, -.63, 11.77)]),
        (1, 5, [(-2.89, 1.96, 7.38), (-3.64, 1.9, 9.33), (-4.29, 1.49, 12.57)]),
    ]),
}

def _bow(path, radii):
    """Catmull-Rom midpoints. Preserve each fork and control ring exactly."""
    knots = np.column_stack((path, radii))
    result = np.empty((len(path) * 2 - 1, 4))
    result[::2] = knots
    result[1::2] = (knots[1:] + knots[:-1]) / 2 - np.diff(np.gradient(knots, axis=0), axis=0) / 8
    return result[:, :3], result[:, 3]


def shaped_willow(k, w, shape):
    """Fixed primary forks, deterministic secondary fans and pendulous leafy shoots."""
    gx, gz = w['at']
    H, R = w['h'], w['r']
    ground = k.SITE.height(gx, gz)
    base = np.array(B(gx, gz, ground))
    right = _unit(B(*shape['right'], 0))
    away = np.array([-right[1], right[0], 0])
    up = np.array([0., 0., 1.])
    C = base + B(*w['crown'], H * (1 + CROWN_BASE) / 2)
    rng = k.rng_for('willow_paths:' + w['name'])

    # The leaders at the near bank bend back towards the scan peak above
    # the fork. D leans away from the sightline to the rear of 16 in view 17.
    sweep = np.array(B(*shape.get('sweep', (0., 0.)), 0))

    def world(path):
        return np.array([base + right * s + away * d + up * h + sweep * _smooth(.6, 8., h)
                         for s, d, h, *_ in path])

    # Ease the ends back into the crown gradually. A hard clamp to a
    # cylinder made flat-topped shelves and vertical walls of twigs.
    def limit(points):
        for p in points[1:]:
            h = p[2] - ground
            if h > H - .9:
                p[2] = ground + H - .9 + .9 * math.tanh((h - H + .9) / .9)
            if h < 5.5:
                # The drive-side bank rises by >1 m under the branches.
                floor = k.SITE.height(p[0], -p[1]) + 3.35
                if w['name'] == 'right':
                    floor += 1.36 * _smooth(-22.8, -20.1, -p[1])
                if p[2] < floor:
                    p[2] = floor + .78 * math.tanh((p[2] - floor) / .78)
            v = p[:2] - C[:2]
            r = np.linalg.norm(v)
            edge = R - 1.74
            if r > edge:
                p[:2] = C[:2] + v / r * (edge + .78 * math.tanh((r - edge) / .78))
        return points

    tubes = [_bow(world(stem), [p[3] for p in stem]) for stem in shape['stems']]
    # A buttress follows the steep bank instead of projecting horizontally
    # out of it. Vary only the visible shoulder, bury the tip at its own grade.
    for a in np.linspace(.25, 2 * math.pi + .25, 6, endpoint=False):
        a += rng.uniform(-.26, .26)
        d = np.array([math.cos(a), math.sin(a), 0])
        reach = rng.uniform(.65, .9)
        # Embed the inner ring in the nearest living stem. The middle
        # tree leans well off its base even this close to ground level.
        joint = base + .17 * d + .32 * up
        start = min((pts[1] for pts, _ in tubes[:w['stems']]), key=lambda pt: np.linalg.norm(pt - joint))
        root = [start]
        for t, rise in ((.45, .076), (.75, -.012), (1., -.16)):
            pt = base + d * t * reach
            pt[2] = k.SITE.height(pt[0], -pt[1]) + rise
            root.append(pt)
        tubes.append((np.array(root), np.array([.13, .112, .064, .024])))

    shoots = []
    for stem, fork, path in shape['limbs']:
        pts, rs = tubes[stem]
        # The extra rings at the midpoints do not change the fork indices in the survey.
        knots = np.vstack([pts[2 * fork], world(path)])
        limb, radii = _bow(knots, np.linspace(rs[2 * fork] * .7, .009, len(knots)))
        tubes.append((limb, radii))
        # Delicate fans at the crown obscure the ends of the leaders without
        # filling in the large spaces between them.
        if limb[-1, 2] > ground + .72 * H:
            shoots.append(limb[-3:])
        # A young shoot grows out and up before it bends under the
        # weight of its leaves. Spiral around the parent instead of
        # placing all shoots on a cone at the end of the bough.
        azimuth = rng.uniform(0., 2 * math.pi)
        for j in range(8):
            t = .16 + .115 * (j + rng.random()) if j < 7 else 1.
            p, i = _along(limb, t)
            out = _unit((p - C) * [1, 1, 0])
            axis = _unit(limb[i + 1] - limb[i])
            azimuth += 2.4 + rng.uniform(-.28, .28)
            side = _turn(axis, math.pi / 2, azimuth)
            direction = _unit((axis * .42 + side * .74 + out * .57) * [1., 1., 0.])
            length = rng.uniform(.09, .18) * H
            arch = rng.uniform(.32, .94) * min(1., (ground + H - p[2]) / 1.9)
            fall = rng.uniform(.48, 1.26)
            branch = [p]
            for u in (.25, .5, .76, 1.):
                rise = arch * u - fall * u * u * .72
                bend = direction * (u - .36 * u ** 3) + side * (.09 * u * u)
                branch.append(p + length * (bend + up * rise) + rng.normal(0, .025, 3))
            branch = limit(np.array(branch))
            tubes.append((branch, np.linspace(max(.009, radii[i] * .38), .0025, len(branch))))
            shoots.append(branch)
            for sign in (-1, 1):
                q, j2 = _along(branch, rng.uniform(.26, .55) if sign < 0 else rng.uniform(.59, .87))
                tangent = _unit(branch[j2 + 1] - branch[j2])
                lateral = _unit(np.cross(up, tangent))
                d = _unit(.36 * direction + tangent * .55 + sign * .85 * lateral)
                twig = limit(_grow(q, d, length * rng.uniform(.32, .59), 2, .11, -.43, rng))
                tubes.append((twig, np.array([.007, .004, .0015])))
                shoots.append(twig)

    # Clip the veil, not the wood. Retain the gap between the two rear lobes
    # and the patch of light beneath the long arm over the pond. Attach every
    # card directly to a shoot instead of scattering unattached cards.
    tips, sites = [], []
    for shoot in shoots:
        high = shoot[0][2] > ground + .59 * H
        for i in range(9):
            p, _ = _along(shoot, .12 + .88 * (i + rng.random()) / 9)
            span = (p - base) @ right
            height = p[2] - ground
            if w['name'] == 'house_c' and abs(span + .18) < .57 + .27 * (height - 13.0):
                continue
            if w['name'] == 'right' and ((span + 3.05) / .99) ** 2 + ((height - 4.65) / 1.82) ** 2 < 1:
                continue
            if w['name'] == 'house_d' and abs(span + .72) < .33 + .23 * (height - 8.7):
                continue
            if w['name'] == 'house_b' and abs(span - .04) < .26 + .21 * (height - 10.1):
                continue
            if w['name'] == 'left' and ((span + .31) / .77) ** 2 + ((height - 6.27) / 2.45) ** 2 < 1:
                continue
            if w['name'] == 'middle' and ((span + 3.11) / .62) ** 2 + ((height - 5.38) / 1.64) ** 2 < 1:
                continue
            (tips if i == 8 or (high and i == 2) else sites).append(p)
    # Every remaining tip carries a cluster, especially up against the sky.
    # Mix both layers before the distance pass that simplifies leaf cards.
    order = rng.choice(len(sites), shape['budget'] - len(tips), replace=False)
    points = tips + [sites[i] for i in order]
    rng.shuffle(points)
    # Long hanging veils over water and at the woodland edge. Shorter,
    # spreading sprays catch the light above them. Leave headroom over the path.
    skirt_scale = dict(left=.37, middle=.27, right=.41, house_b=.12, house_c=.21, house_d=.16)[w['name']]
    hangs = []
    for p in points:
        h = p[2] - ground
        skirt = 1. - _smooth(.24, .69, h / H)
        scale = .97 + skirt_scale * skirt
        clearance = .25
        if w['name'] == 'right':
            clearance += 2.12 * _smooth(-22.4, -20.7, -p[1])
        drop = p[2] - k.SITE.height(p[0], -p[1]) - clearance
        hangs.append((p, C, scale, max(.3, drop)))
    return tubes, hangs


def willow(k, w):
    """The skeleton of one willow: tubes [(points, radii)] in Blender coordinates and the points where the leaf cards
    hang [(point, crown centre)] with a length scale and maximum drop for the six landmark trees."""
    if w['name'] in WILLOW_PATHS:
        return shaped_willow(k, w, WILLOW_PATHS[w['name']])
    rng = k.rng_for(f'pond_willow:{w["name"]}')
    gx, gz = w['at']
    ground = k.SITE.height(gx, gz)
    base = np.array(B(gx, gz, ground - SINK))
    H, R = w['h'], w['r']
    bush = w['trunk'] < 0.1
    crown0 = (0.08 if bush else CROWN_BASE) * H
    C = np.array(B(gx + w['crown'][0], gz + w['crown'][1], ground + (crown0 + H) / 2))
    Rz = (H - crown0) / 2
    dx, dy = C[0] - base[0], C[1] - base[1]
    lean_az = math.atan2(dy, dx) if math.hypot(dx, dy) > 0.5 else rng.uniform(-math.pi, math.pi)
    tubes, hangs = [], []
    n = w['stems']

    def hang(q, count):
        for _ in range(count):
            if rng.random() < w['keep']:
                hangs.append((q + rng.normal(0, 0.15, 3), C))
    for s in range(n):
        az = lean_az + (s - (n - 1) / 2) * (2 * math.pi / n if bush else 0.8) + rng.normal(0, 0.35)
        lean = math.radians(w['lean'] + rng.uniform(-7, 7))
        foot = base + np.array([math.cos(az), math.sin(az), 0]) * (0.1 if bush else 0.18) * s ** 0.5
        Ls = (H * 0.75 if bush else H * rng.uniform(0.26, 0.36)) + SINK
        stem = _grow(foot, _dir(lean, az), Ls, 7, 0.035, 0.012, rng)
        r0 = w['trunk'] * (1.0 if bush else 1.25 / math.sqrt(n)) * rng.uniform(0.85, 1.1)
        rs = np.linspace(r0, r0 * (0.3 if bush else 0.55), len(stem))
        tubes.append((stem, rs))
        if not bush and s == 0:           # roots at the foot, on the side away from the lean
            for j in range(5):
                ra = az + math.pi + rng.uniform(-1.6, 1.6)
                rp = stem[0] + np.array([0, 0, SINK - 0.05])
                root = _grow(rp, _unit([math.cos(ra), math.sin(ra), -0.35]), rng.uniform(0.9, 1.6), 3, 0.08, -0.04, rng)
                tubes.append((root, np.linspace(r0 * 0.45, 0.03, len(root))))
        # limbs from the upper part of the stem out and up to the shell of the crown: a willow crown is wide and
        # starts low
        nl = int(rng.integers(3, 5)) if bush else int(rng.integers(5, 8))
        for j in range(nl):
            t = rng.uniform(0.4, 1.0) if bush else rng.uniform(0.45, 1.0)
            p, i = _along(stem, t)
            a = math.radians(rng.uniform(12, 40) if bush else rng.uniform(18, 62))
            d = _dir(a, az + rng.uniform(-2.2, 2.2))
            L = max(0.3 * H, _to_shell(p, d, C, R, Rz) * rng.uniform(0.75, 0.95))
            limb = _grow(p, d, L, 6, 0.06, 0.015, rng)
            rl = np.linspace(rs[i] * 0.6, 0.025, len(limb))
            tubes.append((limb, rl))
            # branches along the limb, out and arching down; twigs on the branches; the leaves hang from all of them
            for _ in range(int(rng.integers(4, 7)) if bush else int(rng.integers(8, 13))):
                t2 = rng.uniform(0.15, 1.0)
                p2, i2 = _along(limb, t2)
                out = _unit([p2[0] - C[0], p2[1] - C[1], 0.0]) if math.hypot(p2[0] - C[0], p2[1] - C[1]) > 0.2 else _unit(rng.normal(0, 1, 3) * [1, 1, 0])
                d2 = _unit(_turn(_unit(limb[-1] - limb[0]), math.radians(rng.uniform(35, 80)), rng.uniform(0, 2 * math.pi)) + 0.8 * out)
                L2 = np.clip(_to_shell(p2, d2, C, R, Rz) + 0.8, 1.0, 4.2 * H / 20)
                br = _grow(p2, d2, L2, 4, 0.12, -0.09, rng)
                tubes.append((br, np.linspace(max(0.012, rl[i2] * 0.5), 0.006, len(br))))
                for q in br[1:]:
                    hang(q, w['cards'])
                for _ in range(int(rng.integers(1, 3))):
                    p3, i3 = _along(br, rng.uniform(0.3, 0.8))
                    tw = _grow(p3, _turn(_unit(br[-1] - br[0]), math.radians(rng.uniform(30, 60)), rng.uniform(0, 2 * math.pi)),
                               L2 * rng.uniform(0.35, 0.55), 2, 0.15, -0.12, rng)
                    tubes.append((tw, np.array([0.008, 0.006, 0.004])))
                    hang(tw[-1], w['cards'])
            for q in limb[len(limb) // 2:]:
                hang(q, w['cards'])
        if bush:
            hang(stem[-1], 2)
    return tubes, hangs


def tube(g, pts, rs, mat='pond_bark', cap=False):
    """A bark tube along the points: rings with a parallel-transport frame, uv in metres of BARK_TILE (u round the
    tube in whole repeats, v along it)."""
    sides = 8 if rs[0] > 0.12 else 6 if rs[0] > 0.04 else 4
    d0 = _unit(pts[1] - pts[0])
    ref = np.array([0, 0, 1.0]) if abs(d0[2]) < 0.9 else np.array([1.0, 0, 0])
    e1 = _unit(np.cross(d0, ref))
    rings, normals = [], []
    for i, p in enumerate(pts):
        d = _unit(pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)])
        e1 = _unit(e1 - d * (e1 @ d))
        e2 = np.cross(d, e1)
        ns = [math.cos(2 * math.pi * j / sides) * e1 + math.sin(2 * math.pi * j / sides) * e2 for j in range(sides)]
        normals.append(ns)
        if rs[0] > .2 and not cap:
            # Broad flutes twist slowly up a mature willow. The scanned
            # bark texture carries the finer fissures between the ridges.
            phase = .29 * p[0] + .23 * p[1] + .52 * p[2]
            rings.append([p + rs[i] * n * (1. + .085 * math.sin(6 * math.pi * j / sides + phase))
                          for j, n in enumerate(ns)])
        else:
            rings.append([p + rs[i] * n for n in ns])
    reps = 2 * math.pi * rs[0] / BARK_TILE
    reps = round(reps) if reps >= 1 else reps          # whole repeats round a thick tube: no seam
    v = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))]) / BARK_TILE
    for i in range(len(pts) - 1):
        for j in range(sides):
            j1 = (j + 1) % sides
            u0, u1 = reps * j / sides, reps * (j + 1) / sides
            quad = [tuple(rings[i][j]), tuple(rings[i][j1]), tuple(rings[i + 1][j1]), tuple(rings[i + 1][j])]
            g.poly(quad, mat, tuple(normals[i][j] + normals[i][j1]), uv=[(u0, v[i]), (u1, v[i]), (u1, v[i + 1]), (u0, v[i + 1])],
                   ln=[tuple(normals[i][j]), tuple(normals[i][j1]), tuple(normals[i + 1][j1]), tuple(normals[i + 1][j])])
    if cap:
        for i, sgn in ((0, -1), (len(pts) - 1, 1)):
            d = _unit(pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]) * sgn
            ring = rings[i]
            uv = [(0.5 + 0.5 * math.cos(2 * math.pi * j / sides), 0.5 + 0.5 * math.sin(2 * math.pi * j / sides)) for j in range(sides)]
            g.poly([tuple(p) for p in ring], 'pond_cut', tuple(d), uv=uv)


def cards(g, hangs, rng, scale):
    """Leaf cards that hang from the points: 2 parts (out, then down), each card twice (front and back face, one
    side each) with the normals of a round crown (the light falls on the crown, also on its back side)."""
    down = np.array([0, 0, -1.0])
    for p, C, *profile in hangs:
        out = _unit([p[0] - C[0], p[1] - C[1], 0.0]) if math.hypot(p[0] - C[0], p[1] - C[1]) > 0.1 else _unit([1.0, 0, 0])
        a = rng.uniform(-0.9, 0.9)
        o = np.array([out[0] * math.cos(a) - out[1] * math.sin(a), out[0] * math.sin(a) + out[1] * math.cos(a), 0.0])
        s = np.array([-o[1], o[0], 0.0])
        L = rng.uniform(1.2, 2.6) * scale
        W = rng.uniform(0.6, 1.0) * scale
        bend, tip, spread = .22 * L, .05 * L, 1.05
        if profile:
            stretch, drop = profile
            L = min(L * stretch, drop)
            # Vary the arc and taper without changing the UV rows used by
            # the runtime for wind and the distant two-sided simplification.
            bend = .27 + .16 * (1. - abs(a))
            tip = .06 + .13 * a
            spread = .79 + .2 * abs(a)
            W *= 1.08
        p1 = p + o * bend + down * (.42 * L)
        p2 = p1 + o * tip + down * (.58 * L)
        rows = [(p, 0.8, 1.0), (p1, 1.0, 0.58), (p2, spread, 0.0)]
        var = int(rng.integers(VARIANTS))
        u0, u1 = var / VARIANTS, (var + 1) / VARIANTS
        if rng.random() < 0.5:
            u0, u1 = u1, u0                                       # mirrored strand
        pts = [[q - s * W / 2 * f, q + s * W / 2 * f] for q, f, _ in rows]
        Cc = np.array([C[0], C[1], p[2] * 0.5 + C[2] * 0.5])

        def nrm(q):
            return tuple(_unit(0.6 * _unit(q - Cc) + 0.4 * o))
        for r in range(2):
            (a0, a1), (b0, b1) = pts[r], pts[r + 1]
            va, vb = rows[r][2], rows[r + 1][2]
            quad = [tuple(a0), tuple(a1), tuple(b1), tuple(b0)]
            uv = [(u0, va), (u1, va), (u1, vb), (u0, vb)]
            ln = [nrm(a0), nrm(a1), nrm(b1), nrm(b0)]
            g.poly(quad, 'pond_willow', tuple(o), uv=uv, ln=ln)
            g.poly(quad, 'pond_willow', tuple(-o), uv=uv, ln=ln)


# ----------------------------------------------------------------------------- the other parts

def water(k):
    """The water: a grid of WATER_CELL over the water and 1.2 m round it, the cells with a corner below the water.
    The vertex colour is the depth of the water (m, at most 1): pond.js fades the water at the shore."""
    g = k.Geo()
    g.C = []
    x0, z0 = min(p[0] for p in WATER_POLY) - 1.5, min(p[1] for p in WATER_POLY) - 1.5
    x1, z1 = max(p[0] for p in WATER_POLY) + 1.5, max(p[1] for p in WATER_POLY) + 1.5
    xs = np.arange(x0, x1 + 1e-6, WATER_CELL)
    zs = np.arange(z0, z1 + 1e-6, WATER_CELL)
    X, Z = np.meshgrid(xs, zs)
    D = WATER - k.SITE.bilinear(k.SITE.H, X, Z)
    S = signed(X, Z)
    index = {}

    def vid(i, j):
        if (i, j) not in index:
            index[(i, j)] = len(g.V)
            g.V.append(B(xs[j], zs[i], WATER))
            g.C.append(float(np.clip(D[i, j], 0, 1)))
            g.UV.append((xs[j] / 4, zs[i] / 4))
        return index[(i, j)]
    for i in range(len(zs) - 1):
        for j in range(len(xs) - 1):
            c = [(i, j), (i, j + 1), (i + 1, j + 1), (i + 1, j)]
            if max(D[a, b] for a, b in c) <= 0.0 or min(S[a, b] for a, b in c) > 1.2:
                continue
            # +x, then +z (Blender -Y): clockwise from above; reversed, the face looks up
            g.F.append(tuple(vid(a, b) for a, b in c[::-1]))
            g.M.append('pond_water')
    # Geo.UV is per face corner in make_object: expand
    uvs = g.UV
    g.UV = [uvs[v] for f in g.F for v in f]
    return g


def stump_and_logs(k, g):
    """The stump: 3 rings (a flare in the ground, the side, an oblique, uneven cut), and the logs (tubes with cut
    ends)."""
    x, z = STUMP['at']
    y = k.SITE.height(x, z)
    rng = k.rng_for('pond_stump')
    R, Hs, n = STUMP['r'], STUMP['h'], 14
    angs = np.linspace(0, 2 * math.pi, n, endpoint=False)
    X, Y = B(x, z, 0)[:2]
    cut = [y + Hs + 0.07 * math.cos(a + 0.7) + 0.025 * rng.random() for a in angs]
    rings = [[(X + r * math.cos(a), Y + r * math.sin(a), h if np.isscalar(h) else h[j]) for j, a in enumerate(angs)]
             for r, h in ((R * 1.3, y - 0.3), (R * 1.05, y + 0.25), (R, cut))]
    vs = [0.0, 0.55 / BARK_TILE, (Hs + 0.3) / BARK_TILE]
    reps = round(2 * math.pi * R / BARK_TILE) or 1
    for i in range(2):
        for j in range(n):
            j1 = (j + 1) % n
            nrm = [(math.cos(angs[q]), math.sin(angs[q]), 0.15) for q in (j, j1, j1, j)]
            g.poly([rings[i][j], rings[i][j1], rings[i + 1][j1], rings[i + 1][j]], 'pond_bark', (math.cos(angs[j]), math.sin(angs[j]), 0),
                   uv=[(reps * j / n, vs[i]), (reps * (j + 1) / n, vs[i]), (reps * (j + 1) / n, vs[i + 1]), (reps * j / n, vs[i + 1])], ln=nrm)
    g.poly(rings[2], 'pond_cut', (0, 0, 1), uv=[(0.5 + 0.48 * math.cos(a), 0.5 + 0.48 * math.sin(a)) for a in angs])
    for (ax, az), (bx, bz), r, above in LOGS:
        ya = WATER + above if signed(ax, az) < 1.0 else k.SITE.height(ax, az) + r * 0.7
        yb = WATER + above if signed(bx, bz) < 1.0 else k.SITE.height(bx, bz) + r * 0.7
        pts = np.array([B(ax, az, ya), B((ax + bx) / 2, (az + bz) / 2, (ya + yb) / 2 + 0.03), B(bx, bz, yb)])
        tube(g, pts, np.array([r, r * 0.95, r * 0.9]), cap=True)


def bench(k, g):
    x, z = BENCH['at']
    L = BENCH['length']
    y = k.SITE.height(x, z)
    for bx in (x - L / 2 + 0.3, x + L / 2 - 0.3):
        k.box(g, bx - 0.19, bx + 0.19, -z - 0.17, -z + 0.17, y - 0.12, y + 0.4, 'curb')
    k.box(g, x - L / 2, x + L / 2, -z - 0.16, -z + 0.16, y + 0.4, y + 0.45, 'bench_wood')


def poles(k, gs, gd):
    """2 concrete poles (square, tapered) and a sagging wire between their tops."""
    tops = []
    for x, z in POLES:
        y = k.SITE.height(x, z)
        c = [B(x + sx * h, z + sz * h, zz) for zz, h in ((y - 0.6, 0.13), (y + POLE_H, 0.08))
             for sx, sz in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        k.hexa(gs, c, 'curb')
        k.box(gd, x - 0.05, x + 0.05, -z - 0.55, -z + 0.55, y + POLE_H - 0.45, y + POLE_H - 0.35, 'wt_rust')
        tops.append(np.array(B(x, z, y + POLE_H - 0.4)))
    a, b = tops
    n = 32
    pts = np.array([a + (b - a) * t - np.array([0, 0, 1.1 * 4 * t * (1 - t)]) for t in np.linspace(0, 1, n + 1)])
    tube(gd, pts, np.full(len(pts), 0.012), mat='wt_cable')


def brush_pile(k, coll):
    """The brush pile: pieces of the Poly Haven model dry_branches_medium_01, turned, tilted and stacked at random,
    joined into one object (deco__K0_brush: no collision)."""
    import bpy
    from mathutils import Matrix
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=os.path.join(k.PH, 'models', 'dry_branches_medium_01', 'dry_branches_medium_01_1k.gltf'))
    imported = [o for o in bpy.data.objects if o not in before]
    src = [o for o in imported if o.type == 'MESH']
    # the maps of the model at 512 px (the pile is small). A loaded file goes into the GLB at its own size, also after
    # scale(): the exporter gets generated images (as make_c4.py).
    small = {}
    for o in src:
        for slot in o.material_slots:
            for n in slot.material.node_tree.nodes:
                if n.type != 'TEX_IMAGE' or not n.image or n.image.size[0] <= 512:
                    continue
                img = n.image
                if img.name not in small:
                    img.scale(512, 512)
                    buf = np.empty(512 * 512 * 4, np.float32)
                    img.pixels.foreach_get(buf)
                    new = bpy.data.images.new(img.name + '_512', 512, 512)
                    new.colorspace_settings.name = img.colorspace_settings.name
                    new.pixels.foreach_set(buf)
                    new.pack()
                    small[img.name] = new
                n.image = small[img.name]
    rng = k.rng_for('pond_brush')
    x, z = BRUSH['at']
    sx, sz = BRUSH['size']
    y = k.SITE.height(x, z)
    made = []
    for i in range(BRUSH['pieces']):
        o = src[i % len(src)]
        u, v = rng.uniform(-1, 1, 2)
        if u * u + v * v > 1:
            u, v = u * 0.7, v * 0.7
        h = (1 - (u * u + v * v)) * 0.75 * rng.random()
        M = (Matrix.Translation(B(x + u * sx / 2, z + v * sz / 2, y + h - 0.05)) @ Matrix.Rotation(rng.uniform(0, 2 * math.pi), 4, 'Z')
             @ Matrix.Rotation(rng.uniform(-0.6, 0.6), 4, 'X') @ Matrix.Rotation(rng.uniform(-0.6, 0.6), 4, 'Y')
             @ Matrix.Scale(rng.uniform(1.0, 1.6), 4))
        ob = bpy.data.objects.new(f'_brush_{i}', o.data.copy())
        ob.matrix_world = M @ o.matrix_world
        coll.objects.link(ob)
        made.append(ob)
    for o in imported:
        bpy.data.objects.remove(o, do_unlink=True)
    bpy.ops.object.select_all(action='DESELECT')
    for o in made:
        o.select_set(True)
    bpy.context.view_layer.objects.active = made[0]
    bpy.ops.object.join()
    ob = bpy.context.view_layer.objects.active
    ob.name = 'deco__K0_brush'
    mod = ob.modifiers.new('decimate', 'DECIMATE')
    mod.ratio = 0.1
    bpy.ops.object.modifier_apply(modifier=mod.name)
    for a in list(ob.data.color_attributes):      # no COLOR_0: autumn.js reads vertex colours as the edge of the ground
        ob.data.color_attributes.remove(a)
    return ob


def build(k, coll, mats):
    """The objects of the pond, after build_site.py `levels` (the heights of the ground): solid__K0_pond (the bark,
    the stump, the logs, the bench, the poles: they collide), deco__K0_pond (the wire), pond_leaves (the leaf cards of
    the willows), pond_water, deco__K0_brush. The willows behind house 16 (`house_*`) are their own objects,
    solid__K0_park (the bark) and pond_leaves_house (the cards, the same material): the frustum culls each group by
    itself (the pond is 60 m from them)."""
    gs, gd, gl, gs2, gl2 = k.Geo(), k.Geo(), k.Geo(), k.Geo(), k.Geo()
    rng = k.rng_for('pond_cards')
    counts = {}
    for w in WILLOWS:
        house = w['name'].startswith('house_')
        bark, leaf = (gs2, gl2) if house else (gs, gl)
        tubes, hangs = willow(k, w)
        for pts, rs in tubes:
            tube(bark, pts, rs)
        n0 = len(leaf.F)
        cards(leaf, hangs, rng, 0.7 if w['trunk'] < 0.1 else 1.0)
        counts[w['name']] = (len(tubes), (len(leaf.F) - n0) // 4)
    stump_and_logs(k, gs)
    bench(k, gs)
    poles(k, gs, gd)
    for name, g in (('solid__K0_pond', gs), ('deco__K0_pond', gd), ('pond_leaves', gl), ('pond_water', water(k)),
                    ('solid__K0_park', gs2), ('pond_leaves_house', gl2)):
        ob = k.make_object(name, g, coll, mats)
        if not name.startswith('pond_leaves'):
            # the rings of a tube share their vertices (the corners keep their uv and normal): about 4 times fewer
            # vertices in the GLB. Not the leaves: the 2 faces of a card have the same corners.
            import bmesh
            bm = bmesh.new()
            bm.from_mesh(ob.data)
            bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
            bm.to_mesh(ob.data)
            bm.free()
    brush = brush_pile(k, coll)
    STATE['counts'] = counts
    print('pond: willows (tubes, cards)', counts, '| bark faces', len(gs.F) + len(gs2.F), '| leaf faces', len(gl.F) + len(gl2.F),
          '| brush', len(brush.data.polygons), 'faces')


def meta():
    """k16_meta.json `pond`: the water (game y), the shore (game x, z), the box of the basin, the deepest water."""
    return dict(water=WATER, poly=[[round(x, 2), round(z, 2)] for x, z in WATER_POLY], box=list(BOX), depth=round(SHORE + DEPTH, 2))


# ----------------------------------------------------------------------------- a check without the houses

def _check(out_dir):
    """Builds the site with the pond (no houses), writes pond.glb and renders: the view of the owner's photo, the
    pond from above, the willows from the bank."""
    import bpy, importlib.util, types
    from mathutils import Vector
    spec = importlib.util.spec_from_file_location('build_k16', os.path.join(ROOT, 'blender', 'build_k16.py'))
    k16 = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(k16)
    k = types.SimpleNamespace(**vars(k16))
    k.clear_scene()
    coll = bpy.data.collections.new('POND')
    bpy.context.scene.collection.children.link(coll)
    T = k.make_textures()
    k.K18.textures(k, T)
    k.K14.textures(k, T)
    k.WT.textures(k, T)
    k.K22.textures(k, T)
    k.POND.textures(k, T)
    k.PARK.textures(k, T)
    mats = k.make_materials(T)
    k.SITE.levels(k, k.K18, k.K14, k.WT, k.K22)
    for name, g in k.SITE.ground(k, k.K18, k.K14, k.WT, k.K22):
        k.make_object(name, g, coll, mats)
    k.POND.build(k, coll, mats)
    os.makedirs(out_dir, exist_ok=True)
    keep = [o for o in coll.objects if 'pond' in o.name or 'park' in o.name or 'brush' in o.name]
    bpy.ops.object.select_all(action='DESELECT')
    for o in keep:
        o.select_set(True)
    bpy.ops.export_scene.gltf(filepath=os.path.join(out_dir, 'pond.glb'), export_format='GLB', use_selection=True, export_extras=True, export_yup=True)
    scene = bpy.context.scene
    scene.render.engine = 'BLENDER_EEVEE'
    scene.render.resolution_x, scene.render.resolution_y = 1568, 1180
    world = bpy.data.worlds.new('sky')
    world.use_nodes = True
    world.node_tree.nodes['Background'].inputs['Color'].default_value = (0.62, 0.66, 0.72, 1)
    world.node_tree.nodes['Background'].inputs['Strength'].default_value = 1.1
    scene.world = world
    sun = bpy.data.objects.new('sun', bpy.data.lights.new('sun', 'SUN'))
    sun.data.energy = 2.5
    sun.rotation_euler = (math.radians(55), 0, math.radians(200))
    scene.collection.objects.link(sun)
    cam = bpy.data.objects.new('cam', bpy.data.cameras.new('cam'))
    scene.collection.objects.link(cam)
    scene.camera = cam
    cam.data.clip_end = 600
    eye = 1.6
    views = {
        'photo': ((30.0, -12.5, k.SITE.height(30.0, -12.5) + eye), (30.5, -40.0, -1.2), 24),
        'above': ((48.0, -10.0, 22.0), (30.0, -33.0, -2.5), 30),
        'bank': ((22.0, -21.5, k.SITE.height(22.0, -21.5) + eye), (32.0, -38.0, 0.5), 22),
        'under': ((33.0, -24.0, k.SITE.height(33.0, -24.0) + eye), (36.0, -21.0, 8.0), 18),
    }
    for name, (at, look, lens) in views.items():
        cam.location = Vector(B(*at))
        cam.data.lens = lens
        cam.rotation_euler = (Vector(B(*look)) - cam.location).to_track_quat('-Z', 'Y').to_euler()
        scene.render.filepath = os.path.join(out_dir, f'pond_{name}.png')
        bpy.ops.render.render(write_still=True)


if __name__ == '__main__':
    import sys
    _check(sys.argv[sys.argv.index('--') + 1] if '--' in sys.argv else '/tmp/pond_check')
