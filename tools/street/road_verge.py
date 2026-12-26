"""What lies beside the asphalt: grass or bare earth, and the bays of earth that the outline of a road took in.

Measured against 164 sides of paved roads on photos of 2011, judged by eye. The old readings alone (one word for
both sides, nearly always `grass`) were right in 70 %, this rule in 80 %. In a fresh half of them the echo of the scan and the
colours of 2010-2011 added nothing to the green of the near infrared picture (2016-2018).
"""
import collections, warnings

import numpy as np

import road_rasters as R
from road_map import CELL, contours, draw

BARE, BARE_READ = 0.09, 0.30                    # green of the strip: below the first it is earth; below the second when a photo says so
STRIP = (0.3, 0.5, 0.7, 0.9)                    # m from the edge of the carriageway
STEP_UP = 40.0                                  # so much stronger is the echo of sand and gravel than that of the asphalt beside it
EARTH = 150.0                                   # the echo of earth itself: between 115 and this it can be old pale asphalt
LEAST, NARROW = 6.0, 0.6                        # m2 of a bay; half of its least width, m
SEEN = 9.0                                      # m: the asphalt of so far around is the level


def green(m, link, s0, s1):
    """(left, right): how green the strips beside a part of a link are, None where a crown, a wall or another road hides them."""
    import shapely
    sides, out = m.run(link, s0, s1), []
    for here, other in (sides, sides[::-1]):
        n = here - other
        n /= np.maximum(np.hypot(*n.T), 1e-9)[:, None]
        X, Z = here[:, :1] + n[:, :1] * STRIP, here[:, 1:] + n[:, 1:] * STRIP
        look = m.looks.at(X, Z)
        hard = np.zeros(X.shape, bool)
        hard.ravel()[m.htree.query(shapely.points(X.ravel(), Z.ravel()), 'intersects')[0]] = True
        v = np.where(hard | look['wall'], np.nan, look['veg'])
        with warnings.catch_warnings():
            warnings.simplefilter('ignore')
            v = np.where((~np.isnan(v)).sum(0) >= 4, np.nanmedian(v, 0), np.nan)
            v = float(np.nanmean(v))
        out.append(None if np.isnan(v) else v)
    return out


def highway(photos, link):
    """True for a main road with painted edges: outside the line it has a strip of gravel that no scan needs to find."""
    n = collections.Counter(r['edges'] for r in photos.rows.get(link.road['id'], {}).values() if r.get('edges'))
    return link.cls == 'main' and n['both'] > n['none']


def verges(veg, said, kind, main=False):
    """The words for (left, right)."""
    two = [verge(v, said, kind) for v in veg]
    if main and said != 'curb':
        return ['gravel', 'gravel']
    return ['grass', 'grass'] if said == 'grass' and 'grass' not in two and all(two) else two       # one word of the photo for both sides: grass was there


def verge(veg, said, kind):
    """The word for one side. said: what a photo said about the road there, kind: gravel or dirt, what is bare here."""
    if said == 'curb' or veg is None:
        return said
    if said in ('dirt', 'gravel'):
        return said if veg < BARE_READ else 'grass'
    return kind if veg < BARE else 'grass'


def bare_kind(photos, link):
    """gravel or dirt: what the photos call the bare verge of this road, else by its class."""
    n = collections.Counter(r['road'].get('shoulder') for r in photos.rows.get(link.road['id'], {}).values())
    a, b = n['dirt'], n['gravel']
    return 'dirt' if a > b else 'gravel' if b > a else 'gravel' if link.cls == 'main' else 'dirt'


def echo(m, g):
    """The median strength of the echo in a polygon, 0 when nothing is known."""
    import shapely
    x0, z0, x1, z1 = g.bounds
    X, Z = np.meshgrid(np.arange(x0, x1, 0.5), np.arange(z0, z1, 0.5))
    on = shapely.contains_xy(g, X.ravel(), Z.ravel())
    v = m.looks.at(X.ravel()[on], Z.ravel()[on])['it'] if on.any() else np.zeros(0)
    v = v[~np.isnan(v)]
    return float(np.median(v)) if len(v) else 0.0


def level(v, reach):
    """The lowest fifth of what lies around each cell of a coarse grid (nan = nothing)."""
    out = np.full(v.shape, np.nan, np.float32)
    for y, x in zip(*np.nonzero(~np.isnan(v))):
        out[y, x] = np.nanpercentile(v[max(0, y - reach):y + reach + 1, max(0, x - reach):x + reach + 1], 20)
    return out


def bays(m, paved, keep, tiles):
    """[polygon]: the places in the paved outlines where the scan saw sand or gravel. paved: polygons; keep: the lanes of the paved
    roads, where the asphalt can be old and pale but is no earth."""
    import shapely
    from scipy import ndimage as nd
    ptree, ktree, out, pad = shapely.STRtree(paved), shapely.STRtree(keep), [], 8
    disc = lambda r: np.hypot(*np.mgrid[-r:r + 1, -r:r + 1]) <= r
    for t in tiles:
        x0, z0 = R.X0 + t[0] * R.SIDE - pad, R.Z0 + t[1] * R.SIDE - pad
        n = int((R.SIDE + 2 * pad) / CELL)
        box = shapely.box(x0, z0, x0 + n * CELL, z0 + n * CELL)
        near = ptree.query(box, 'intersects')
        if not len(near):
            continue
        on = draw(shapely.unary_union([paved[k] for k in near]), x0, z0, n, n)
        lane = draw(shapely.unary_union([keep[k] for k in ktree.query(box, 'intersects')]), x0, z0, n, n)
        g = (np.arange(n) + 0.5) * CELL
        X, Z = np.meshgrid(x0 + g, z0 + g)
        it = m.looks.at(X, Z)['it']
        ok = on & ~np.isnan(it)
        w = nd.gaussian_filter(ok.astype(np.float32), 1.5)
        v = np.where(on & (w > 0.15), nd.gaussian_filter(np.where(ok, it, 0).astype(np.float32), 1.5) / np.maximum(w, 1e-3), np.nan)
        with warnings.catch_warnings():
            warnings.simplefilter('ignore')
            low = level(np.nanmedian(v.reshape(n // 4, 4, n // 4, 4).transpose(0, 2, 1, 3).reshape(n // 4, n // 4, 16), -1), int(SEEN))
        low = np.repeat(np.repeat(low, 4, 0), 4, 1)
        r = int(NARROW / CELL + 0.5)
        loose = on & ~lane & (v > low + STEP_UP)
        loose = nd.binary_opening(nd.binary_closing(loose, disc(r)) & on & ~lane, disc(r + 1))
        lab, count = nd.label(loose)
        rim = nd.binary_dilation(~on, disc(r + 1))
        for k in range(1, count + 1):
            part = lab == k
            if part.sum() * CELL * CELL < LEAST or not (part & rim).any() or np.nanmedian(v[part]) < EARTH:
                continue
            y, x = np.nonzero(part)
            at = x0 + (x.mean() + 0.5) * CELL, z0 + (y.mean() + 0.5) * CELL
            if (int((at[0] - R.X0) // R.SIDE), int((at[1] - R.Z0) // R.SIDE)) != tuple(t):
                continue                                    # the tile of its middle makes it
            part = nd.binary_dilation(part, disc(2)) & ~lane        # up to the outline of the road
            shape = contours(part.astype(np.float32), x0, z0, least=LEAST * 0.6)
            shape = shapely.make_valid(shape) if not isinstance(shape, (list, tuple)) else shapely.unary_union(shape)
            out += [p for p in shapely.get_parts(shape) if p.geom_type == 'Polygon' and p.area >= LEAST * 0.6]
    return out


ROUND, TIP = 1.0, 0.45                          # m: the radius of the line between asphalt and earth, and of the ends of a bay
SMALLEST, SPLINTER, TOUCH = 12.0, 6.0, 0.25     # m2 of a bay, m2 of asphalt cut off, share of the outline that lies against the ground beside


def soft(seed, asphalt, earth):
    """The bay with a round outline, or None when it is too small or lies in the middle of the asphalt. asphalt: all of it around, earth:
    the unpaved roads there. The smooth line is that between the asphalt and all that is none, so a bay runs out into the ground beside."""
    import shapely
    biggest = lambda g: max((p for p in shapely.get_parts(g).tolist() if p.geom_type == 'Polygon'), key=lambda p: p.area, default=None)
    turn = lambda g, r: g.buffer(r, quad_segs=6)
    beside = seed.buffer(8).difference(asphalt)
    for _ in range(2):
        g = shapely.unary_union([seed, beside]).buffer(0.01)
        g = turn(turn(turn(g, ROUND), -2 * ROUND), ROUND)
        g = biggest(g.intersection(asphalt).intersection(seed.buffer(1.2)))
        if g is None:
            return None
        near = earth.intersection(g.buffer(6))
        g = biggest(turn(turn(shapely.unary_union([g, near]).buffer(0.01), -TIP), TIP).intersection(asphalt).intersection(g.buffer(0.02)))
        if g is None or g.area < SMALLEST:
            return None
        cut = [p for p in shapely.get_parts(asphalt.difference(g)).tolist() if 0.05 < p.area < SPLINTER and p.distance(g) < 0.1]
        if not cut:
            break
        seed = shapely.unary_union([g, *(p.buffer(0.05) for p in cut)])
    g = biggest(g.simplify(0.04))
    rim = g.exterior.intersection(beside.buffer(0.15)).length
    return g if len(cut) == 0 and rim >= max(4.0, TOUCH * g.exterior.length) else None


def corner(g, earth, step=0.6):
    """The sharpest corner of a bay, degrees, where it is seen: not on the line to an earth road."""
    n = max(12, int(g.exterior.length / 0.2))
    p = np.array([g.exterior.interpolate(k / n, normalized=True).coords[0] for k in range(n)])
    k = max(1, int(round(step / (g.exterior.length / n))))
    a, b = np.roll(p, k, 0) - p, np.roll(p, -k, 0) - p
    c = np.degrees(np.arccos(np.clip((a * b).sum(1) / np.maximum(np.hypot(*a.T) * np.hypot(*b.T), 1e-9), -1, 1)))
    import shapely
    hid = shapely.dwithin(shapely.points(p), earth, 0.5) if not earth.is_empty else np.zeros(n, bool)
    return float(c[~hid].min()) if (~hid).any() else 180.0
