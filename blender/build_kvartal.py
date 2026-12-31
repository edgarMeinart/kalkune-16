"""The quarter at Kalkūnes iela / Jubilejas iela and the boiler house of Kalkūni: models for the owner's approval.

Sources: the laser scan of LĢIA (footprints, eaves, ridges, the chimney, the water tower), the cadastre register
(years, areas, flats, number of rooms), Google Street View 2011, 2023, 2024, 2026 (facades, doors, fences), the
satellite image. The inside of the buildings is a design: the register gives the flats and their areas only.

Run: Blender -b --factory-startup -P blender/build_kvartal.py -- OUT_DIR [view …]      (no view: all views)
"""
import importlib, json, math, os, struct, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path[:0] = [HERE, os.path.join(ROOT, 'tools')]
import build_selhoz, build_yards, kv_lib
from kv_lib import Building, Frame, Side

INF = 99.0
# material: (texture in blender/tex or None, tile m, tint, roughness, metallic)
MAT = {
    'plaster_pink': ('town_wall_plaster.jpg', (2.5, 2.5), '#cf9a7c', .92, 0), 'plaster_pale': ('town_wall_plaster.jpg', (2.5, 2.5), '#dcb9a6', .92, 0),
    'plaster_yellow': ('town_wall_plaster.jpg', (2.5, 2.5), '#e3c878', .92, 0), 'plaster_white': ('town_wall_plaster.jpg', (2.5, 2.5), '#e9e2d3', .92, 0),
    'plaster_peach': ('town_wall_plaster.jpg', (2.5, 2.5), '#eec29c', .92, 0), 'plaster_orange': ('town_wall_plaster.jpg', (2.5, 2.5), '#e0a560', .92, 0),
    'plaster_green': ('town_wall_plaster.jpg', (3, 3), '#c3cda6', .92, 0), 'plaster_hut': ('town_wall_plaster.jpg', (2, 2), '#e2b45c', .92, 0),
    'plinth': ('curb.jpg', (2.5, 2.5), '#8d8578', .95, 0), 'concrete': ('town_wall_panel.jpg', (3, 3), '#a5937f', .95, 0),
    'tower_conc': ('wt_concrete.jpg', (3, 3.6), '#958b7c', .95, 0), 'slab': ('curb.jpg', (2.5, 2.5), '#8f8c86', .95, 0),
    'brick_white': ('town_wall_silicate.jpg', (2, 2), '#d9d5c8', .9, 0), 'brick_red': ('town_wall_brick.jpg', (2, 2), '#925844', .9, 0),
    'brick_rose': ('town_wall_silicate.jpg', (2, 2), '#c4ab9b', .9, 0), 'brick_redpaint': ('town_wall_silicate.jpg', (2, 2), '#86352a', .85, 0),      # the sheds behind house 9
    'brick_chimney': ('town_wall_brick.jpg', (2, 2), '#c98a62', .9, 0), 'boulder': ('@boulder', (2.8, 2.8), None, .95, 0),
    'slate': ('town_roof_slate.jpg', (1.2, 1.2), '#6f6f6c', .9, 0), 'slate_brown': ('town_roof_slate.jpg', (1.2, 1.2), '#6d4f45', .9, 0),
    'felt': ('town_roof_felt.jpg', (2, 2), '#77746f', .95, 0), 'sheet_grey': ('town_roof_metal.jpg', (1.2, 1.2), '#c9ced2', .45, .4),
    'sheet_green': ('town_roof_metal.jpg', (1.2, 1.2), '#2f6a48', .45, .3), 'sheet_white': ('town_roof_metal.jpg', (1.2, 1.2), '#f0f1f0', .5, .2),
    'sheet_yellow': ('town_roof_metal.jpg', (1.2, 1.2), '#c5ad6d', .5, .1), 'sheet_old': ('town_roof_metal.jpg', (1.2, 1.2), '#a3a5a4', .6, .4),
    'sheet_red': ('town_roof_metal.jpg', (1.2, 1.2), '#a33a34', .5, .2),
    'eave': (None, 0, '#c8c1b4', .8, 0), 'gutter': (None, 0, '#8f9494', .5, .6), 'frame': (None, 0, '#efeeea', .5, 0), 'frame_dark': (None, 0, '#3f3631', .6, 0),
    'frame_red': (None, 0, '#9a5a44', .7, 0), 'glass': ('@glass', 0, None, 0, 0), 'glass_dirty': ('@glass_dirty', 0, None, 0, 0), 'sill': (None, 0, '#9b9d9e', .5, .4),
    'casing': (None, 0, '#ece8dc', .6, 0), 'wood': ('door_planks.jpg', (1.3, 1.3), '#8d7a62', .8, 0), 'wood_grey': ('door_planks.jpg', (1.6, 1.6), '#8f877b', .85, 0),
    'door_in': (None, 0, '#e9e4d6', .55, 0), 'door_flat': ('door_leather.png', (.9, 2.1), '#4c2b1f', .6, 0), 'door_brown': (None, 0, '#5e2f25', .5, .1), 'door_steel': (None, 0, '#7d8484', .5, .5),
    'door_rust': ('wt_rust.jpg', (2, 2), '#8a5a48', .8, .3), 'door_shed': ('door_planks.jpg', (1.3, 1.3), '#7c3b30', .7, 0), 'door_green': ('door_planks.jpg', (1.3, 1.3), '#5d7a55', .7, 0), 'door_red': ('door_planks.jpg', (1.3, 1.3), '#8e2b22', .6, 0),
    'metal': (None, 0, '#b9bcbd', .35, .9), 'metal_dark': (None, 0, '#33383a', .5, .7), 'metal_grey': (None, 0, '#9ba1a1', .5, .5), 'steel_rust': ('wt_rust.jpg', (1.5, 1.5), '#9b8779', .8, .4),
    'black': (None, 0, '#191919', .6, 0), 'white': (None, 0, '#f2f1ec', .5, 0), 'opal': (None, 0, '#fff4dc', .4, 0), 'opal_off': (None, 0, '#dcd8cc', .4, 0), 'bulb': ('@bulb', 0, None, 0, 0),
    'lampshade': (None, 0, '#d8a765', .8, 0), 'plaster': ('plaster.png', (2, 2), '#ddd8cc', .95, 0), 'whitewash': ('whitewash.png', (2, 2), None, .95, 0),
    'wp1': ('wallpaper.png', (.53, .53), None, .9, 0), 'wp2': ('wallpaper.png', (.53, .53), '#cfe0d8', .9, 0), 'wphall': ('wallpaper_hall.png', (.53, .53), None, .9, 0),
    'kitpaint': ('kitchen_paint.png', (2, 2), None, .7, 0), 'stairpaint': ('stairpaint.png', (4, 3.0, .75), None, .8, 0), 'tile': ('tile_wall.png', (1, 1), None, .3, 0), 'paint_office': ('paint.png', (2, 2), '#e4dfc8', .8, 0),
    'paint_green': ('paint.png', (2, 2), '#a9bfa6', .7, 0), 'paint_shop': ('paint.png', (2, 2), '#f0ead9', .8, 0),
    'parquet': ('parquet.png', (1.2, 1.2), None, .45, 0), 'linoleum': ('linoleum.png', (1, 1), None, .5, 0), 'tile_floor': ('tile_floor.png', (1, 1), None, .4, 0), 'terrazzo': ('terrazzo.png', (1.5, 1.5), None, .6, 0),
    'conc_floor': ('porch.jpg', (2, 2), '#a5a29b', .9, 0), 'asphalt': ('asphalt.jpg', (2.1, 2.1), '#77746f', .95, 0), 'asphalt_old': ('asphalt.jpg', (3.1, 3.1), '#8f877c', .98, 0), 'grass': ('grass.jpg', (2.5, 2.5), '#5f7038', 1, 0), 'dirt': ('dirt.jpg', (3, 3), '#857662', 1, 0), 'sand': ('dirt.jpg', (3, 3), '#cfb796', 1, 0),
    'mesh': ('wt_mesh.png', (.4, .4), '#7c7f7c', .6, .6), 'mesh_green': ('wt_mesh.png', (.4, .4), '#2f6a50', .6, .2), 'post_green': (None, 0, '#25604a', .5, .3), 'post_conc': ('curb.jpg', (1, 3), '#8b8377', .95, 0),
    'ivy': ('moss.jpg', (.9, .9), '#4c7a35', 1, 0), 'boiler': (None, 0, '#6f8a94', .45, .4), 'insul': (None, 0, '#c3c7c8', .35, .8), 'pipe_red': (None, 0, '#a03527', .5, .2), 'pipe_blue': (None, 0, '#33618c', .5, .2), 'pipe_green': (None, 0, '#3f7a4e', .5, .2),
    'coal': (None, 0, '#1d1b1a', .9, 0), 'chips': ('dirt.jpg', (1, 1), '#c79a62', 1, 0), 'furn': ('furn_veneer.png', (1.2, 1.2), None, .4, 0), 'fabric': ('furn_fabric.png', (.8, .8), None, .95, 0), 'bedding': ('furn_bedding.png', (1.2, 1.2), None, .95, 0), 'carpet': ('furn_carpet.png', (2, 1.4), None, 1, 0), 'carpet_wall': ('furn_carpet_wall.png', (2, 1.4), None, 1, 0), 'col': (None, 0, '#ff00ff', 1, 0),
    'enamel': (None, 0, '#f3f3f0', .15, 0), 'goods1': (None, 0, '#b8392e', .5, 0), 'goods2': (None, 0, '#d9a93a', .5, 0), 'goods3': (None, 0, '#3f7f55', .5, 0), 'goods4': (None, 0, '#456fa3', .5, 0), 'screen': (None, 0, '#101418', .2, 0), 'letters': (None, 0, '#a22a2a', .5, 0), 'paper': (None, 0, '#ece9dd', .7, 0),
    'wall_white': ('wt_concrete.jpg', (3, 3), '#b9bdbb', .6, .1), 'tank': ('wt_tank.jpg', (3, 3), '#a3a29a', .45, .5),
}
MAT.update(build_yards.MAT)
MAT.update(build_selhoz.MAT)
TILE = {k: v[1] for k, v in MAT.items() if v[1]}
OUT = []


def new(name, cx, cz, deg, g, title):
    b = Building(name, Frame(cx, cz, deg, g), TILE, title)
    OUT.append(b)
    return b


# ------------------------------------------------------------------------------------------------ furniture (simple)

def bed(b, x0, x1, y0, y1, z):
    b.box(x0, x1, y0, y1, z + .12, z + .34, 'furn'); b.box(x0 + .03, x1 - .03, y0 + .03, y1 - .03, z + .34, z + .52, 'bedding')


def table(b, x0, x1, y0, y1, z, h=.75, mat='furn'):
    with b.deco():
        b.box(x0, x1, y0, y1, z + h - .035, z + h, mat)
        for x in (x0 + .05, x1 - .05):
            for y in (y0 + .05, y1 - .05):
                b.box(x - .022, x + .022, y - .022, y + .022, z, z + h - .035, mat)
    if h > .5: b.block(x0 + .03, x1 - .03, y0 + .03, y1 - .03, z, z + h)


def chair(b, x, y, z, s=1):
    table(b, x - .2, x + .2, y - .2, y + .2, z, .45)
    with b.deco(): b.box(x - .2, x + .2, y + s * .2 - .015, y + s * .2 + .015, z + .45, z + .9, 'furn')


def sofa(b, x0, x1, y0, y1, z, back):
    """`back`: the side with the back, one of e w n s."""
    b.box(x0, x1, y0, y1, z + .08, z + .42, 'fabric')
    r = dict(e=(x1 - .2, x1, y0, y1), w=(x0, x0 + .2, y0, y1), n=(x0, x1, y1 - .2, y1), s=(x0, x1, y0, y0 + .2))[back]
    b.box(*r, z + .42, z + .85, 'fabric')


def stove(b, x, y, z):
    b.box(x - .25, x + .25, y - .28, y + .28, z, z + .85, 'enamel')
    for i in (-.12, .12):
        for j in (-.12, .12):
            b.rod((x + i, y + j, z + .85), (x + i, y + j, z + .87), .07, 'black', 8)


def basin(b, x0, x1, y0, y1, z, h=.85):
    b.box(x0, x1, y0, y1, z + h - .16, z + h, 'enamel'); b.box(x0 + .1, x1 - .1, y0 + .1, y1 - .1, z, z + h - .16, 'furn')
    b.rod(((x0 + x1) / 2, (y0 + y1) / 2, z + h), ((x0 + x1) / 2, (y0 + y1) / 2, z + h + .22), .012, 'metal', 6)


def toilet(b, x, y, z, dx, dy):
    b.rod((x, y, z), (x, y, z + .4), .13, 'enamel', 10, r1=.2); b.box(x - .18 - max(0, 0), x + .18, y - .18, y + .18, z + .4, z + .43, 'enamel')
    b.box(x - dx * .3 - .1 - abs(dy) * .08, x - dx * .3 + .1 + abs(dy) * .08, y - dy * .3 - .1 - abs(dx) * .08, y - dy * .3 + .1 + abs(dx) * .08, z + .4, z + .8, 'enamel')


def radiator(b, x0, x1, y0, y1, z):
    n = max(2, round(max(x1 - x0, y1 - y0) / .09))
    for i in range(n):
        if x1 - x0 > y1 - y0:
            x = x0 + (x1 - x0) * (i + .5) / n; b.box(x - .03, x + .03, y0, y1, z + .12, z + .62, 'white')
        else:
            y = y0 + (y1 - y0) * (i + .5) / n; b.box(x0, x1, y - .03, y + .03, z + .12, z + .62, 'white')


def flight(b, x0, x1, ya, za, yb, zb, n, mat='terrazzo'):
    """n risers from (ya, za) to (yb, zb); the last riser ends on the upper floor. Solid underside."""
    r, t = (zb - za) / n, (yb - ya) / (n - 1)
    s = 1 if t > 0 else -1
    b.ramp('y', x0, x1, ya - t, za, yb, zb)
    b.soft += 1
    for i in range(n - 1):
        y, z = ya + t * i, za + r * (i + 1)
        b.poly([(x0, y, z), (x1, y, z), (x1, y + t, z), (x0, y + t, z)], mat, (0, 0, 1))
        b.poly([(x0, y, z - r), (x1, y, z - r), (x1, y, z), (x0, y, z)], mat, (0, -s, 0))
        for x, sg in ((x0, -1), (x1, 1)):
            b.poly([(x, y, z - r - .16), (x, y, z), (x, y + t, z), (x, y + t, z - .16)], 'slab', (sg, 0, 0))
    b.poly([(x0, yb, zb - r), (x1, yb, zb - r), (x1, yb, zb), (x0, yb, zb)], mat, (0, -s, 0))
    b.soft -= 1
    b.poly([(x0, ya, za - .16), (x1, ya, za - .16), (x1, yb, zb - r - .16), (x0, yb, zb - r - .16)], 'whitewash', (0, 0, -1))


def carpet(b, x0, x1, y0, y1, z):
    """The red carpet on the floor: the long side of the drawing along the long side of the rectangle."""
    uv = [(0, 0), (1, 0), (1, 1), (0, 1)] if x1 - x0 >= y1 - y0 else [(0, 0), (0, 1), (1, 1), (1, 0)]
    b.poly([(x0, y0, z + .012), (x1, y0, z + .012), (x1, y1, z + .012), (x0, y1, z + .012)], 'carpet', (0, 0, 1), uv)


def wall_carpet(b, x, y0, y1, z0, z1, nx):
    """The burgundy carpet on a wall along y at x; `nx` = the side of the room."""
    b.poly([(x + nx * .012, y0, z0), (x + nx * .012, y1, z0), (x + nx * .012, y1, z1), (x + nx * .012, y0, z1)], 'carpet_wall', (nx, 0, 0), [(0, 0), (1, 0), (1, 1), (0, 1)])


# ------------------------------------------------------------------------------------ the 2-storey houses (1956)

def house(name, cx, cz, g, title, addr, front='plaster_pink', yard='plaster_pink', patch=False, sw_canopy=True):
    """Kalkūnes iela 7, 9, 11: one project. x+ = the end to Jubilejas iela (for 7 and 9), y+ = the street, y- = the
    yard with the entrance. Register: 6 flats (floor: about 43 m2 of 2 rooms, 30 m2 of 1 room, 42 m2 of 2 rooms)."""
    b = new(name, cx, cz, 50, g, title)
    X, Y, T = 8.0, 5.4, .55
    F, H, EAVE, RIDGE = (.75, 3.75), 2.7, 7.2, 12.0
    xi, yi, xm, ym = X - T, Y - T, X - T / 2, Y - T / 2
    TOP = 6.95
    # windows: (x, width) of the yard and the street, by Street View
    yw = [(5.95, 1.0), (3.2, 1.0), (-3.0, 1.3), (-6.0, 1.7)]
    sw = [(-4.3, 2.0), (.6, 1.25), (3.35, 1.25), (6.1, 1.4)]
    z0, z1 = .85, 2.25                                        # sill and head above the floor
    def holes(ws):
        return [(x - w / 2, x + w / 2, f + z0, f + z1) for f in F for x, w in ws]
    st = (-.35, .65, 2.95, 5.1)
    dr = (-.35, .65, .05, 2.1)
    inside = lambda *spans: Side('wp1', *[(a, c, f - .1, f + H + .3, m) for f in F for a, c, m in spans], (-9, 9, -1, .74, 'slab'))
    y_in = inside((-8, -4.35, 'wp2'), (-4.35, -1.24, 'kitpaint'), (-1.24, 1.54, 'stairpaint'), (1.54, 4.35, 'kitpaint'), (4.35, 8, 'wp2'))
    s_in = inside((-8, -2.9, 'wp1'), (-2.9, -.7, 'tile'), (-.7, 1.91, 'kitpaint'), (1.91, 4.32, 'wp2'), (4.32, 8, 'wp1'))
    pl = lambda m, *more: Side(m, (-20, 20, -1, .45, 'plinth'), *more)
    p1 = ((-9, -1.1, .45, 3.55, 'plaster_pale'),) if patch else ()
    b.wall('x', -ym, T, -X, X, -.6, TOP, pl(yard, *p1), y_in, holes(yw) + [st, dr], edge=pl(yard), out=-1)
    b.wall('x', ym, T, -X, X, -.6, TOP, s_in, pl(front), holes(sw), edge=pl(front), out=1)
    # the ends: x- (north-east): a small window at the yard, the balcony; x+ the same with the balcony at the street
    ne, swe = [(-1.75, .7)], [(-.85, .8)]
    balc = {-1: 1.5, 1: 2.9}
    for s, ws in ((-1, ne), (1, swe)):
        h = holes(ws) + [(balc[s] - .45, balc[s] + .45, F[0] + z0, F[0] + z1), (balc[s] - .4, balc[s] + .4, F[1] + .05, F[1] + z1)]
        inn = Side('wp1', (-6, -.05, -1, 9, 'wp2'), (-9, 9, -1, .74, 'slab'))
        p2 = ((-9, .9, .45, 3.55, 'plaster_pale'),) if patch and s < 0 else ()
        out = pl(yard if s > 0 else front, *p2)
        b.wall('y', s * xm, T, -yi, yi, -.6, TOP, out if s < 0 else inn, inn if s < 0 else out, h, edge=front, ends=False, out=s)
        for sgn in (-1, 1):                                     # the corners: the outer strips of the end facade
            a, c = sorted((sgn * yi, sgn * Y))
            for z, zz, m in ((-.6, .45, 'plinth'), (.45, TOP, front if sgn > 0 else yard)):
                if patch and s < 0 and sgn < 0 and m != 'plinth':
                    b.poly([(s * X + s * .002, a, .45), (s * X + s * .002, c, .45), (s * X + s * .002, c, 3.55), (s * X + s * .002, a, 3.55)], 'plaster_pale', (s, 0, 0))
        for f in F:
            for y, w in ws:
                b.window('y', s * xm, T, y - w / 2, y + w / 2, f + z0, f + z1, s, 1)
        y = balc[s]
        b.window('y', s * xm, T, y - .45, y + .45, F[0] + z0, F[0] + z1, s, 1)
        b.door('y', s * (X - .16), y - .4, y + .4, F[1] + .05, F[1] + z1, 'lo', -s, 'frame', 'balcony', glass=True, open=0)
        x = sorted((s * X, s * (X + .95)))
        b.box(*x, y - 1.05, y + 1.05, F[1] - .12, F[1], 'slab')
        e = s * (X + .91)
        pts = [(s * (X + .02), y - 1.01, F[1]), (e, y - 1.01, F[1]), (e, y + 1.01, F[1]), (s * (X + .02), y + 1.01, F[1])]
        b.rail(pts, .95, 'metal_dark', 2, .14, .009)
        if s > 0 and sw_canopy:
            for q in (-1.05, 1.05):
                b.beam((s * X, y + q, F[1] + 2.45), (s * (X + 1.05), y + q, F[1] + 2.2), .05, .05, 'wood')
            b.poly([(s * X, y - 1.15, F[1] + 2.5), (s * X, y + 1.15, F[1] + 2.5), (s * (X + 1.1), y + 1.15, F[1] + 2.23), (s * (X + 1.1), y - 1.15, F[1] + 2.23)], 'slate', (s * .25, 0, 1))
            b.box(*sorted((e, e + s * .02)), y - 1.01, y + 1.01, F[1] + .05, F[1] + .95, 'wood')
    for f in F:
        for x, w in yw:
            b.window('x', -ym, T, x - w / 2, x + w / 2, f + z0, f + z1, -1, 2)
        for x, w in sw:
            b.window('x', ym, T, x - w / 2, x + w / 2, f + z0, f + z1, 1, 3 if w > 1.8 else 2)
        for x, w in yw:
            radiator(b, x - .45, x + .45, -yi + .03, -yi + .12, f)
        for x, w in sw:
            radiator(b, x - .45, x + .45, yi - .12, yi - .03, f)
    b.window('x', -ym, T, st[0], st[1], st[2], st[3], -1, 2, transom=True)
    b.door('x', -(Y - .2), dr[0], dr[1], dr[2], dr[3], 'lo', -1, 'door_brown', 'entrance', open=75)
    # the porch: a canopy on brackets, a step, the electric box, a bench
    b.box(-.95, 1.25, -Y - .85, -Y, 2.38, 2.5, 'slab'); b.box(-.6, .9, -Y - 1.0, -Y, -.3, .05, 'slab')
    b.apron('x', -.6, .9, -Y - 1.0, -1, .05); b.box(-.6, .9, -Y - 1.35, -Y - 1.0, -.6, -.13, 'slab', skip='bn')
    b.lamp(.15, -Y - .3, 2.36, 'Козырёк', 'tablet', 40)
    b.box(-1.55, -.95, -Y - .16, -Y, .9, 1.85, 'metal_grey')
    b.box(1.6, 3.4, -Y - .75, -Y - .35, .38, .43, 'wood'); b.box(1.7, 1.78, -Y - .72, -Y - .38, 0, .38, 'metal_dark'); b.box(3.2, 3.28, -Y - .72, -Y - .38, 0, .38, 'metal_dark')
    # ---- inside
    for i, f in enumerate(F):
        c = f + H
        fl = i * 3
        # bearing walls: along the house, 2 at the stairs
        wy = -.05
        dl, dm, ds = (-4.2, -3.35), (-.25, .6), (5.4, 6.2)
        b.wall('x', wy, .3, -xi, xi, f, c,
               Side('wphall', (-8, -4.35, -9, 99, 'wp2'), (-1.24, 1.54, -9, 99, 'stairpaint'), (4.35, 8, -9, 99, 'wp2')),
               Side('wphall', (-8, -2.9, -9, 99, 'wp1'), (4.32, 8, -9, 99, 'wp1'), (1.91, 4.32, -9, 99, 'wp2')),
               [(*d, f, f + 2.05) for d in (dl, dm, ds)], edge='plaster', ends=False)
        b.door('x', -.05, *dl, f, f + 2.05, 'lo', 1, open=70, casing=.3)
        b.door('x', -.13, *dm, f, f + 2.05, 'hi', 1, 'door_flat', 'apt', open=0 if i else 80, casing=.3)
        b.door('x', -.05, *ds, f, f + 2.05, 'hi', 1, open=60, casing=.3)
        for x, s, near in ((-1.24, -1, 'wphall'), (1.54, 1, 'wphall')):
            d = (-1.2, -.35)
            side = Side('kitpaint', (-1.4, 1, -9, 99, 'wphall'))
            b.wall('y', x, .38, -yi, -.2, f, c, side if s < 0 else 'stairpaint', 'stairpaint' if s < 0 else side, [(*d, f, f + 2.05)], edge='plaster', ends=False)
            b.door('y', x - s * .08, *d, f, f + 2.05, 'hi' if s < 0 else 'lo', s, 'door_flat', 'apt', open=75 if (s < 0 and not i) else 0, casing=.38)
        for s in (-1, 1):                                        # the 2-room flats: mirror images in the yard part
            m = lambda a, c2: tuple(sorted((s * a, s * c2)))
            xs = 1.43 if s < 0 else 1.73
            pw = lambda n, p: (n, p) if s > 0 else (p, n)
            b.wall('y', s * 4.35, .12, -yi, -.2, f, c, *pw(Side('kitpaint', (-1.4, 1, -9, 99, 'wphall'), (-3.05, -1.4, -9, 99, 'tile')), 'wp2'), [(-1.15, -.4, f, f + 2.02)], ends=False)
            b.door('y', s * 4.35, -1.15, -.4, f, f + 2.02, 'lo', s, open=80, casing=.12)
            k, w = m(xs + .15, xs + .9), m(3.25, 3.9)
            b.wall('x', -1.4, .12, *m(xs, 4.29), f, c, Side('kitpaint', (*m(2.9, 4.3), -9, 99, 'tile')), 'wphall', [(*k, f, f + 2.02), (*w, f, f + 2.02)], ends=False)
            b.door('x', -1.4, *k, f, f + 2.02, 'lo' if s > 0 else 'hi', -1, open=85, casing=.12)
            b.door('x', -1.4, *w, f, f + 2.02, 'hi' if s > 0 else 'lo', 1, open=20, casing=.12)
            b.wall('y', s * 2.85, .1, -3.1, -1.46, f, c, *pw('kitpaint', 'tile'), ends=False)
            b.wall('x', -3.05, .1, *m(2.8, 4.29), f, c, 'kitpaint', 'tile', ends=False)
            no = fl + (1 if s < 0 else 3)
            apt = f'{addr} – {no}'
            kx = m(xs, 4.29)
            b.room('Кухня', kx[0], -yi, kx[1], -3.1, f, c, 'linoleum', flat=apt)
            b.room('Кухня', *(m(xs, 2.8)[0], -3.1, m(xs, 2.8)[1], -1.46), f, c, 'linoleum', flat=apt)
            b.room('Санузел', m(2.9, 4.29)[0], -3.0, m(2.9, 4.29)[1], -1.46, f, c, 'tile_floor', flat=apt)
            b.room('Прихожая', kx[0], -1.34, kx[1], -.2, f, c, 'linoleum', flat=apt)
            b.room('Комната 2' if s < 0 else 'Комната 1', m(4.41, xi)[0], -yi, m(4.41, xi)[1], -.2, f, c, 'parquet', flat=apt)
            lv = (-xi, .1, -3.025, yi) if s < 0 else (4.445, .1, xi, yi)
            b.room('Комната 1' if s < 0 else 'Комната 2', *lv, f, c, 'parquet', flat=apt)
            on = 45
            b.lamp(s * 3.2, -4.0, c, apt, 'tablet', on, (s * xs, -1.62, s, 0, f))
            b.lamp(s * 3.6, -2.2, c, apt, 'tablet', 25, (s * 4.05, -1.34, 0, 1, f))
            b.lamp(s * 3.0, -.77, c, apt, 'bulb', 30, (s * xs, -.27, s, 0, f))
            b.lamp(s * 5.9, -2.6, c, apt, 'shade', on, (s * 4.41, -1.3, s, 0, f))
            b.lamp((lv[0] + lv[2]) / 2, 2.5, c, apt, 'shade', 60, ((-3.2, .1, 0, 1, f) if s < 0 else (6.4, .1, 0, 1, f)))
            # kitchen, bathroom, rooms
            stove(b, s * 4.0, -4.5, f); basin(b, *m(3.0, 3.6), -3.7, -3.12, f)
            table(b, *m(xs + .1, xs + .75), -4.75, -3.95, f); chair(b, s * (xs + 1.0), -4.3, f)
            b.box(*m(3.68, 4.27), -3.72, -3.13, f, f + 1.5, 'enamel')
            toilet(b, s * 3.95, -2.72, f, 0, 1); basin(b, *m(2.95, 3.4), -2.98, -2.6, f, .82)
            bed(b, *m(6.45, 7.42), -3.3, -1.35, f); b.box(*m(4.45, 5.0), -3.6, -2.0, f, f + 2.0, 'furn')
            wall_carpet(b, s * xi, -3.45, -1.45, f + .75, f + 2.15, -s)          # over the bed
            table(b, *m(5.2, 6.2), -4.75, -4.2, f); chair(b, s * 5.7, -3.95, f, 1)
            if s < 0:
                sofa(b, -7.4, -6.55, 2.6, 4.5, f, 'w'); b.box(-3.5, -3.05, 1.2, 4.4, f, f + 1.9, 'furn')
                b.box(-3.52, -3.5, 2.2, 3.1, f + .75, f + 1.35, 'screen'); table(b, -5.6, -4.6, 2.9, 3.5, f, .5)
                carpet(b, -6.5, -3.7, 1.6, 3.6, f)
            else:
                sofa(b, 4.5, 5.3, 2.4, 4.3, f, 'w'); carpet(b, 5.35, 6.95, 2.0, 4.25, f); b.box(4.47, 4.95, .6, 2.0, f, f + 1.9, 'furn')
        # the middle flat: 1 room
        apt = f'{addr} – {fl + 2}'
        b.wall('y', -2.9, .25, .1, yi, f, c, 'wp1', Side('wphall', (2.16, 9, -9, 99, 'tile')), ends=False)
        b.wall('y', 4.32, .25, .1, yi, f, c, 'wp2', 'wp1', ends=False)
        kd, wd, rd = (.25, 1.0), (-1.95, -1.25), (.6, 1.4)
        b.wall('x', 2.16, .12, -2.775, 1.85, f, c, 'wphall', Side('kitpaint', (-9, -.7, -9, 99, 'tile')), [(*kd, f, f + 2.02), (*wd, f, f + 2.02)], ends=False)
        b.wall('y', -.7, .1, 2.22, yi, f, c, 'tile', 'kitpaint', ends=False)
        b.wall('y', 1.91, .12, .1, yi, f, c, Side('wphall', (2.16, 9, -9, 99, 'kitpaint')), 'wp2', [(*rd, f, f + 2.02)], ends=False)
        b.door('x', 2.16, *kd, f, f + 2.02, 'lo', 1, open=80, casing=.12); b.door('x', 2.16, *wd, f, f + 2.02, 'hi', 1, open=15, casing=.12)
        b.door('y', 1.91, *rd, f, f + 2.02, 'lo', 1, open=85, casing=.12)
        b.room('Прихожая', -2.775, .1, 1.85, 2.1, f, c, 'linoleum', flat=apt); b.room('Кухня', -.65, 2.22, 1.85, yi, f, c, 'linoleum', flat=apt)
        b.room('Санузел', -2.775, 2.22, -.75, yi, f, c, 'tile_floor', flat=apt); b.room('Комната 1', 1.97, .1, 4.195, yi, f, c, 'parquet', flat=apt)
        b.lamp(0, 1.1, c, apt, 'bulb', 30, (.75, .1, 0, 1, f)); b.lamp(.6, 3.6, c, apt, 'tablet', 45, (1.15, 2.1, 0, -1, f))
        b.lamp(-1.5, 3.5, c, apt, 'tablet', 25, (-1.1, 2.1, 0, -1, f)); b.lamp(3.1, 2.5, c, apt, 'shade', 50, (1.85, 1.55, -1, 0, f))
        stove(b, -.35, 4.5, f); basin(b, -.62, -.05, 3.55, 4.1, f); table(b, 1.15, 1.8, 3.9, 4.6, f); chair(b, .9, 4.2, f)
        b.box(-2.75, -1.1, 4.1, 4.82, f, f + .55, 'enamel'); toilet(b, -1.95, 3.0, f, 1, 0)
        carpet(b, 2.0, 3.3, .75, 2.65, f); wall_carpet(b, 4.195, .55, 2.55, f + .9, f + 2.3, -1)
        sofa(b, 3.35, 4.15, .6, 2.5, f, 'e'); b.box(2.0, 2.5, 2.0, 3.4, f, f + 2.0, 'furn'); table(b, 2.9, 3.9, 3.7, 4.4, f); chair(b, 3.4, 3.4, f, -1)
        # the landing
        b.room('Площадка', -1.05, -1.4, 1.35, -.2, f, c if i else None or c, 'terrazzo', 'whitewash' if i else None, flat='')
        b.box(-1.05, 1.35, -1.4, -.2, f - .2, f - .001, 'slab', skip='t')
        b.lamp(.15, -.8, c if i else f + H, f'{addr} · {i + 1}-й этаж · площадка', 'bulb', 40, (1.35, -1.35, -1, 0, f))
        b.box(.72, 1.28, -.26, -.2, f + 1.1, f + 1.85, 'metal_grey')          # the electric panel
    # ---- stairs: the entrance level .05, 4 risers to F1, 2 flights with the landing over the street door
    L, R = -1.05, 1.35
    b.poly([(L, -yi, .05), (R, -yi, .05), (R, -1.4, .05), (L, -1.4, .05)], 'terrazzo', (0, 0, 1))
    r = .175
    b.ramp('y', L, .13, -3.48, .05, -2.36, .75); b.block(L, .13, -2.36, -1.4, .3, .75)
    with b.deco():
        for j in range(4):
            y = -3.2 + .28 * j
            b.box(L, .13, y, -1.4, .05 + r * j, .05 + r * (j + 1), 'terrazzo')
    b.box(L, R, -yi, -3.75, 2.1, 2.25, 'terrazzo')
    flight(b, .2, R, -1.4, F[0], -3.75, 2.25, 9); flight(b, L, .1, -3.75, 2.25, -1.4, F[1], 9)
    for x in (.13, .19):
        b.poly([(x, -3.75, .05), (x, -1.4, .05), (x, -1.4, .60), (x, -3.75, 2.1)], 'stairpaint', (-1 if x < .15 else 1, 0, 0))
    b.poly([(.13, -3.75, .05), (R, -3.75, .05), (R, -3.75, 2.1), (.13, -3.75, 2.1)], 'stairpaint', (0, -1, 0))
    b.poly([(L, -yi, 6.45), (R, -yi, 6.45), (R, -1.4, 6.45), (L, -1.4, 6.45)], 'whitewash', (0, 0, -1))
    for x in (-1.05, 1.35):                                      # the hall walls between the storeys
        s = 1 if x < 0 else -1
        b.poly([(x, -yi, 3.45), (x, -.2, 3.45), (x, -.2, 3.75), (x, -yi, 3.75)], 'stairpaint', (s, 0, 0))
        b.poly([(x, -yi, .05), (x, -.2, .05), (x, -.2, .75), (x, -yi, .75)], 'stairpaint', (s, 0, 0))
    b.poly([(L, -.2, 3.45), (R, -.2, 3.45), (R, -.2, 3.75), (L, -.2, 3.75)], 'stairpaint', (0, -1, 0))
    b.rail([(.15, -1.4, F[0]), (.15, -3.7, 2.25), (.15, -1.4, F[1])], .92, 'metal_dark', 1, .3, .014)
    b.rail([(.15, -1.4, F[1]), (R, -1.4, F[1])], .92, 'metal_dark', 1, .3, .014)
    b.rooms.append(dict(name='Лестница', flat='', rect=[L, -yi, R, -1.4], z=[.05, 6.45], area=round((R - L) * (yi - 1.4), 1)))
    b.lamp(.15, -4.3, 2.09, f'{addr} · вход', 'tablet', 25)
    b.box(-1.05, -.9, -4.6, -3.7, 1.15, 1.6, 'metal_grey'); [b.box(-.9, -.895, -4.58 + .15 * q, -4.45 + .15 * q, 1.17 + .21 * w, 1.36 + .21 * w, 'pipe_blue') for q in range(6) for w in range(2)]      # letter boxes
    # ---- roof
    b.hip(-X, X, -Y, Y, EAVE, RIDGE, 'slate', .4, inset=4.4)
    for x, y, w, m in ((-3.0, -1.5, .9, 'plaster_pale'), (-4.6, 1.5, .8, 'brick_red'), (3.9, .3, .45, 'plaster_pale')):
        b.chimney_stack(x, y, 9.5, 12.7, .5, w, m)
    b.box(1.6, 2.4, -3.9, -2.4, 8.6, 9.7, 'wood_grey')
    b.poly([(1.4, -4.1, 9.65), (2.0, -4.1, 10.15), (2.0, -1.8, 10.15), (1.4, -1.8, 9.65)], 'slate', (-1, 0, 1)); b.poly([(2.6, -4.1, 9.65), (2.0, -4.1, 10.15), (2.0, -1.8, 10.15), (2.6, -1.8, 9.65)], 'slate', (1, 0, 1))
    b.rects, b.zones, b.floors = [(-X, -Y, X, Y, 6.9)], [(-X, -Y, X, Y, [3.6], .1)], list(F)
    return b


# -------------------------------------------------------------------------- the youth centre, Jubilejas iela 2 (1955)

def youth():
    b = new('J2', 93.45, -237.6, -40, 110.1, 'Jubilejas iela 2 — молодёжный центр (1955, 412 м²)')
    X, Y, T = 11.2, 5.95, .55
    F, H, EAVE, RIDGE, TOP = (.6, 3.7), 2.8, 7.2, 12.2, 6.95
    xi, yi, xm, ym = X - T, Y - T, X - T / 2, Y - T / 2
    z0, z1 = .85, 2.45
    P = 'plaster_yellow'
    st = [(-8.5, 1.6), (-4.3, 1.9), (4.3, 1.9), (8.5, 2.3)]
    up = [(6.05, 1.1), (3.8, 1.2), (-4.4, 1.1), (-6.6, 1.1)]
    hole = lambda ws, f: [(x - w / 2, x + w / 2, f + z0, f + z1) for x, w in ws]
    pl = lambda m: Side(m, (-20, 20, -1, .35, 'plinth'))
    inn = lambda *r: Side('paint_office', (-20, 20, -1, .59, 'slab'), *r)
    sd, yd = (-.55, .55, .6, 2.7), (-1.0, .1, .6, 2.65)
    sh = hole(st, F[0]) + hole(st + [(0, 1.4)], F[1]) + [sd]
    side = [(-1.78, .45), (.72, .45)]
    yw2 = (-1.25, .35, F[1] + .3, F[1] + 2.45)
    yh = hole(up, F[0]) + hole(up, F[1]) + [(x - w / 2, x + w / 2, 1.5, 2.65) for x, w in side] + [yd, yw2]
    b.wall('x', ym, T, -X, X, -.6, TOP, inn(), pl(P), sh, edge=pl(P), out=1)
    b.wall('x', -ym, T, -X, X, -.6, TOP, pl(P), inn((-2.1, 1.2, .6, 9, 'stairpaint'), (-5.45, -2.1, .6, 3.5, 'tile')), yh, edge=pl(P), out=-1)
    ends = {1: [(-1.9, 1.1), (-3.6, 1.1)], -1: [(-3.8, .9), (-2.5, .9), (.05, 1.0), (2.3, 1.2)]}
    for s, ws in ends.items():
        o = pl('plaster_white' if s > 0 else P)
        b.wall('y', s * xm, T, -yi, yi, -.6, TOP, o if s < 0 else inn(), inn() if s < 0 else o, hole(ws, F[0]) + hole(ws, F[1]), edge=P, ends=False, out=s)
        if s > 0:
            for a in (-Y, yi):
                b.poly([(X + .003, a, .35), (X + .003, a + T, .35), (X + .003, a + T, TOP), (X + .003, a, TOP)], 'plaster_white', (1, 0, 0))
        for f in F:
            for y, w in ws:
                b.window('y', s * xm, T, y - w / 2, y + w / 2, f + z0, f + z1, s, 2, 'frame_dark', transom=True)
    for i, f in enumerate(F):
        for x, w in st + ([(0, 1.4)] if i else []):
            b.window('x', ym, T, x - w / 2, x + w / 2, f + z0, f + z1, 1, 3 if w > 1.7 else 2, 'frame_dark', transom=True)
        for x, w in up:
            b.window('x', -ym, T, x - w / 2, x + w / 2, f + z0, f + z1, -1, 2, 'frame_dark', transom=True)
            radiator(b, x - .5, x + .5, -yi + .03, -yi + .12, f)
        for x, w in st:
            radiator(b, x - .6, x + .6, yi - .12, yi - .03, f)
    for x, w in side:
        b.window('x', -ym, T, x - w / 2, x + w / 2, 1.5, 2.65, -1, 1, 'frame_dark')
    b.window('x', -ym, T, *yw2, -1, 3, 'frame_dark', transom=True)
    b.door('x', Y - .2, *sd, 'lo', 1, 'door_brown', 'entrance', open=70); b.door('x', -(Y - .2), *yd, 'lo', -1, 'door_brown', 'entrance', open=70)
    # the porches: the canopy on brackets at the street, the portico with 4 steps in the yard
    b.box(-1.2, 1.2, Y, Y + 1.0, 2.85, 2.98, 'plaster_yellow')
    b.ramp('y', -.9, .9, Y + 2.0, -.4, Y + .5, .6); b.ramp('y', -1.7, .8, -Y - 2.4, -.4, -Y - .9, .6)
    b.block(-.9, .9, Y - .2, Y + .5, .2, .6); b.block(-1.7, .8, -Y - .9, -Y + .2, .2, .6)
    b.soft += 1
    for j in range(3):
        b.box(-.9, .9, Y, Y + 1.1 - .3 * j, .2 * j - (.4 if not j else 0), .2 * (j + 1), 'slab')
        b.box(-1.7, .8, -Y - 1.5 + .3 * j, -Y, .2 * j - (.4 if not j else 0), .2 * (j + 1), 'slab')
    b.soft -= 1
    b.box(-2.0, 1.1, -Y - 1.3, -Y, 2.95, 3.1, 'plaster_yellow')
    for x in (-1.85, .95):
        b.rod((x, -Y - 1.15, .0), (x, -Y - 1.15, 2.95), .06, 'metal_dark', 8)
    b.rail([(-1.65, -Y - 1.4, .2), (-1.65, -Y - .1, .6)], .9); b.rail([(.75, -Y - 1.4, .2), (.75, -Y - .1, .6)], .9)
    b.lamp(0, Y + .5, 2.85, 'Крыльцо', 'tablet', 40); b.lamp(-.45, -Y - .6, 2.95, 'Крыльцо', 'tablet', 40)
    b.rod((1.7, Y, 4.0), (2.3, Y + 1.0, 5.5), .02, 'wood'); b.poly([(1.9, Y + .35, 4.5), (2.3, Y + 1.0, 5.5), (2.3, Y + 1.0, 4.7), (1.9, Y + .35, 3.8)], 'letters', (1, 0, 0)); b.poly([(1.899, Y + .35, 4.5), (2.299, Y + 1.0, 5.5), (2.299, Y + 1.0, 4.7), (1.899, Y + .35, 3.8)], 'letters', (-1, 0, 0))
    b.box(3.2, 4.4, Y + 3.0, Y + 3.06, .9, 1.9, 'paper'); b.box(3.25, 3.31, Y + 2.98, Y + 3.04, 0, .9, 'metal_dark'); b.box(4.29, 4.35, Y + 2.98, Y + 3.04, 0, .9, 'metal_dark')
    # ---- inside: a corridor along the house, the stairs behind the yard door
    ya, yb = -.9, 1.0
    street = {0: [(-xi, -6.45, 'Кабинет', -9.0), (-6.3, -2.2, 'Мастерская', -5.0), (-2.05, 2.05, 'Холл', None), (2.2, 6.3, 'Кружковая', 3.0), (6.45, xi, 'Компьютерный класс', 7.2)],
              1: [(-xi, 2.05, 'Зал', -2.6), (2.2, xi, 'Игровая', 3.0)]}
    yard = {0: [(-xi, -5.55, 'Кухня', -7.0), (-5.4, -2.2, 'Санузел', -3.6), (1.3, 4.9, 'Гардероб', 2.0), (5.05, xi, 'Кабинет руководителя', 6.0)],
            1: [(-xi, -5.55, 'Кабинет', -7.0), (-5.4, -2.2, 'Кладовая', -3.6), (1.3, 4.9, 'Музыкальная', 2.0), (5.05, xi, 'Комната отдыха', 6.0)]}
    for i, f in enumerate(F):
        c = f + H
        d1 = [(x, x + .9) for *_, x in street[i] if x is not None] ; d2 = [(x, x + .85) for *_, x in yard[i]]
        big = [(-1.9, 1.9, f, f + 2.4)] if i == 0 else []
        b.wall('x', yb, .3, -xi, xi, f, c, 'paint_green', 'paint_office', [(*d, f, f + 2.05) for d in d1] + big, edge='plaster', ends=False)
        b.wall('x', ya, .3, -xi, xi, f, c, Side('paint_office', (-2.1, 1.2, -9, 99, 'stairpaint'), *(((-5.45, -2.1, -9, 99, 'tile'),) if not i else ())), 'paint_green', [(*d, f, f + 2.05) for d in d2] + [(-1.9, 1.0, f, f + 2.4)], edge='plaster', ends=False)
        for n, d in enumerate(d1): b.door('x', yb, *d, f, f + 2.05, 'lo', 1, open=75 if n % 2 == 0 else 0, casing=.3)
        for n, d in enumerate(d2): b.door('x', ya, *d, f, f + 2.05, 'lo', -1, open=75 if n % 2 == 0 else 0, casing=.3)
        for a, e in zip(street[i], street[i][1:]): b.wall('y', (a[1] + e[0]) / 2, .15, 1.15, yi, f, c, 'paint_office', 'paint_office', ends=False)
        for x in (-5.475, 4.975): b.wall('y', x, .15, -yi, -1.05, f, c, 'paint_office', 'tile' if (x < 0 and not i) else 'paint_office', ends=False)
        b.wall('y', -2.1, .2, -yi, -1.05, f, c, 'tile' if not i else 'paint_office', 'stairpaint', ends=False); b.wall('y', 1.2, .2, -yi, -1.05, f, c, 'stairpaint', 'paint_office', ends=False)
        b.room('Коридор', -xi, -.75, xi, .85, f, c, 'linoleum')
        for x in (-7.5, -2.5, 2.5, 7.5): b.lamp(x, .05, c, 'Коридор', 'tablet', 30, (x + .5, .85, 0, -1, f) if x == -2.5 and i else None)
        for x0, x1, n, d in street[i]:
            b.room(n, x0, 1.15, x1, yi, f, c, 'parquet' if n in ('Зал', 'Игровая') else 'linoleum')
            for q in ((x0 + x1) / 2,) if x1 - x0 < 6 else (x0 + (x1 - x0) * .25, x0 + (x1 - x0) * .75):
                b.lamp(q, 3.3, c, n, 'tube', 60, (d + 1.1, 1.15, 0, 1, f) if d is not None and q <= (x0 + x1) / 2 else None)
        for x0, x1, n, d in yard[i]:
            b.room(n, x0, -yi, x1, -1.05, f, c, 'tile_floor' if n in ('Кухня', 'Санузел') else 'linoleum')
            b.lamp((x0 + x1) / 2, -3.2, c, n, 'tube', 50, (d + 1.05, -1.05, 0, -1, f))
    f = F[0]
    for x in (-8.6, 8.6): table(b, x - .8, x + .8, 3.6, 4.4, f); chair(b, x, 3.2, f, -1)
    for x in (2.9, 4.3, 5.6): table(b, x - .5, x + .5, 2.6, 3.3, f); chair(b, x, 2.2, f, -1)
    for y in (2.0, 3.3): table(b, 9.6, 10.6, y, y + .7, f); b.box(10.0, 10.05, y + .15, y + .65, f + .76, f + 1.15, 'screen')
    table(b, -6.0, -3.0, 2.6, 3.6, f, .85); b.box(-2.0, -1.6, 2.5, 5.0, f, f + .45, 'furn'); sofa(b, 1.2, 2.0, 2.5, 4.5, f, 'e')
    for q in range(8): b.rod((1.6 + q * .4, -5.0, f + 1.7), (1.6 + q * .4, -4.8, f + 1.7), .01, 'metal', 5)
    b.box(1.35, 4.8, -5.38, -5.3, f + 1.55, f + 1.7, 'furn'); toilet(b, -4.9, -4.9, f, 0, 1); basin(b, -3.0, -2.4, -2.6, -2.1, f)
    stove(b, -10.2, -4.9, f); basin(b, -9.8, -9.1, -5.3, -4.7, f); table(b, -8.8, -7.4, -3.6, -2.8, f)
    f = F[1]
    for r in range(3):
        for q in range(6): chair(b, -9.5 + q * .75, 2.0 + r * .95, f, -1)
    b.box(-1.5, 2.0, 1.2, 5.35, f, f + .25, 'parquet'); b.box(1.98, 2.04, 2.2, 4.4, f + 1.0, f + 2.3, 'white')
    table(b, 4.5, 7.2, 2.4, 3.8, f, .8, 'pipe_green'); sofa(b, 9.7, 10.6, 2.0, 4.4, f, 'e')
    # stairs: 13 risers to the landing over the yard door, 5 risers to the 2nd floor
    r = 3.1 / 18
    zl = F[0] + 13 * r
    b.poly([(-2.0, -yi, .6), (1.1, -yi, .6), (1.1, -1.05, .6), (-2.0, -1.05, .6)], 'terrazzo', (0, 0, 1))
    flight(b, -2.0, -.55, -1.15, F[0], -4.3, zl, 13); b.box(-2.0, 1.1, -yi, -4.3, zl - .15, zl, 'terrazzo'); flight(b, -.35, 1.1, -4.3, zl, -3.2, F[1], 5)
    b.box(-.35, 1.1, -3.2, -.75, F[1] - .2, F[1], 'terrazzo'); b.box(-2.0, -.35, -1.15, -.75, F[1] - .2, F[1], 'terrazzo')
    b.poly([(-2.0, -yi, 6.5), (1.1, -yi, 6.5), (1.1, -1.05, 6.5), (-2.0, -1.05, 6.5)], 'whitewash', (0, 0, -1))
    for x, s in ((-2.0, 1), (1.1, -1)): b.poly([(x, -yi, 3.4), (x, -1.05, 3.4), (x, -1.05, 3.7), (x, -yi, 3.7)], 'stairpaint', (s, 0, 0))
    b.rail([(-.5, -1.15, F[0]), (-.5, -4.3, zl)], .92, 'metal_dark', 1, .3, .014); b.rail([(-.4, -4.3, zl), (-.4, -3.2, F[1]), (-.4, -1.15, F[1]), (-2.0, -1.15, F[1])], .92, 'metal_dark', 1, .3, .014)
    b.rooms.append(dict(name='Лестница', flat='', rect=[-2.0, -yi, 1.1, -1.05], z=[.6, 6.5], area=13.5)); b.lamp(-.45, -3.2, 6.5, 'Лестница', 'tablet', 45, (1.1, -1.3, -1, 0, .6)); b.lamp(.4, -4.8, zl - .15, 'Лестница', 'tablet', 25)
    b.hip(-X, X, -Y, Y, EAVE, RIDGE, 'slate_brown', .65, inset=6.0)
    for x, y in ((-5.5, .4), (4.5, -.6), (6.0, 1.4)): b.chimney_stack(x, y, 10.3, 12.7, mat='brick_red' if x > 5 else 'plaster_white')
    b.rects, b.zones, b.floors = [(-X, -Y, X, Y, 6.9)], [(-X, -Y, X, Y, [3.55], .1)], list(F)
    return b


# ---------------------------------------------------------------------------------- the shop, Kalkūnes iela 8 (1965)

def shop():
    """x- = the end at Jubilejas/Komunālā iela, y+ = the street. The roof: the gable of the shop, then a flatter slope
    over the store behind it."""
    b = new('SHOP', 26.11, -196.91, 230, 110.95, 'Kalkūnes iela 8 — магазин «Pārtikas produkti» (1965) и склад')
    X, YF, YM, YR, T = 16.7, 6.85, -1.55, -6.85, .45
    f, c = .12, 3.1
    prof = [(YF, 3.95), (1.85, 7.4), (-3.35, 3.72), (YR, 2.62)]
    zr = lambda y: next(a[1] + (b2[1] - a[1]) * (a[0] - y) / (a[0] - b2[0]) for a, b2 in zip(prof, prof[1:]) if b2[0] <= y <= a[0])
    xi, xm, ym = X - T, X - T / 2, YF - T / 2
    doors = [(-16.05, -15.1, 'door_brown'), (-3.05, -2.1, 'door_brown'), (14.85, 15.95, 'door_shed')]
    wins = [(-14.75, -12.1, 2), (-4.85, -3.65, 1), (-1.3, .5, 2), (2.6, 4.4, 2), (5.1, 6.9, 2), (8.1, 10.7, 3), (11.2, 14.0, 3)]
    blind = (-11.6, -6.9, .7, 2.65)
    hs = [(a, e, .0, 2.25) for a, e, _ in doors] + [(a, e, .75, 2.65) for a, e, _ in wins] + [blind]
    face = Side('plaster_white', (-20, -5.4, -1, 2.95, 'plaster_peach'), (-20, 20, 3.1, 9, 'brick_white'))
    b.wall('x', ym, T, -X, X, -.6, 3.9, 'paint_shop', face, hs, edge='plaster_white', out=1)
    for a, e, n in wins:
        b.window('x', ym, T, a, e, .75, 2.65, 1, n, 'frame_dark')
        k = 9 if e - a > 2 else 7                              # the "sunburst" bars
        for q in range(n if n < 3 else 2):
            w = (e - a) / (n if n < 3 else 2); x0 = a + q * w
            for j in range(k + 1):
                t = math.pi * j / k; R = min(w / 2 / max(abs(math.cos(t)), 1e-3), 1.8 / max(math.sin(t), 1e-3))
                b.rod((x0 + w / 2, YF - .04, .8), (x0 + w / 2 + R * math.cos(t) * .97, YF - .04, .8 + R * math.sin(t) * .97), .008, 'white', 4, caps=False)
    b.box(blind[0], blind[1], YF - .12, YF - .08, blind[2], blind[3], 'plaster_peach'); b.box(-9.32, -9.2, YF - .08, YF - .04, blind[2], blind[3], 'frame_dark')
    for a, e, z, u in ((blind[0], blind[0] + .07, .7, 2.65), (blind[1] - .07, blind[1], .7, 2.65), (blind[0], blind[1], 2.58, 2.65), (blind[0], blind[1], .7, .77)): b.box(a, e, YF - .1, YF + .02, z, u, 'frame_red')
    for n, (a, e, m) in enumerate(doors): b.door('x', YF - .2, a, e, .05, 2.25, 'lo', 1, m, 'entrance', open=(95, 80, 0)[n])
    b.box(-14.3, -7.6, YF, YF + .05, 2.98, 3.62, 'black'); b.texts = [('PĀRTIKAS PRODUKTI', -10.95, YF + .055, 3.3, .47, 'letters')]
    b.box(-15.95, -15.1, YF, YF + .02, 2.62, 2.9, 'paper')
    for x in (-5.6, 1.4, 7.4): b.rod((x, YF + .12, 3.8), (x, YF + .1, .2), .055, 'gutter', 8)
    b.rod((-X - .3, YF + .5, 3.7), (X + .3, YF + .5, 3.7), .07, 'gutter', 8)
    for a, e, _ in doors: b.apron('x', a, e, YF, 1, .05)
    b.apron('y', -4.4, -3.3, -X, -1, .05)
    # ends: south-west (x-) orange with the white gable, north-east (x+) bare red brick
    for s in (-1, 1):
        low, high = ('plaster_orange', 'plaster_white') if s < 0 else ('brick_red', 'brick_red')
        hd = [(-4.4, -3.3, 0, 2.1)] if s < 0 else [(3.2, 4.2, 1.1, 2.3)]
        out = low
        b.wall('y', s * xm, T, YR, YF - T, -.6, 2.5, out if s < 0 else 'paint_shop', 'paint_shop' if s < 0 else out, hd, edge=low, ends=False, top=False)
        b.poly([(s * (X + .002), YF - T, -.6), (s * (X + .002), YF, -.6), (s * (X + .002), YF, 2.5), (s * (X + .002), YF - T, 2.5)], low, (s, 0, 0))
        g = [(YF, 2.5)] + [(y, z - .1) for y, z in prof] + [(YR, 2.5)]
        for x, n in ((s * X, s), (s * (X - T), -s)):
            b.poly([(x, y, z) for y, z in g], high, (n, 0, 0))
        if s < 0:
            for y in (5.4, -1.7):                               # the timber struts and the star of the gable
                k = 1 if y > 1.85 else -1
                b.beam((-X - .05, y - k * .0, zr(y) - 1.1), (-X - .55, y, zr(y) - .25), .09, .09, 'wood'); b.beam((-X - .02, y, zr(y) - 1.3), (-X - .02, y, zr(y) - .1), .09, .09, 'wood')
            st = [(1.85 + (.28 if i % 2 == 0 else .11) * math.sin(math.pi * i / 5), 5.9 + (.28 if i % 2 == 0 else .11) * math.cos(math.pi * i / 5)) for i in range(10)]
            for i in range(10): b.poly([(-X - .02, 1.85, 5.9), (-X - .02, *st[i]), (-X - .02, *st[(i + 1) % 10])], 'black', (-1, 0, 0))
            b.box(-X - .35, -X, 1.0, 1.85, 2.55, 3.15, 'white')     # the air conditioner
        else:
            b.window('y', s * xm, T, 3.2, 4.2, 1.1, 2.3, 1, 1, board='wood')
    b.door('y', -X + .2, -4.4, -3.3, .05, 2.1, 'lo', -1, 'door_brown', 'entrance', open=80)
    # rear wall and roof
    rw = [(-12, -11.2), (-4, -3.2), (5, 5.8), (12, 12.8)]
    b.wall('x', YR + T / 2, T, -X, X, -.6, 2.5, 'brick_white', 'whitewash', [(a, e, 1.1, 1.9) for a, e in rw], edge='brick_white')
    for a, e in rw: b.window('x', YR + T / 2, T, a, e, 1.1, 1.9, -1, 2)
    over = [(YF + .5, 3.95 - .5 * .69)] + prof[1:3] + [(YR - .35, 2.52)]
    E = X + .6
    for (y0, za), (y1, zb) in zip(over, over[1:]):
        for dz, sg, m in ((.02, 1, 'slate'), (-.05, -1, 'wood_grey')):
            b.poly([(-E, y0, za + dz), (E, y0, za + dz), (E, y1, zb + dz), (-E, y1, zb + dz)], m, (0, sg * (za - zb) * (1 if y0 > y1 else -1) * -1 if False else 0, sg))
        for x in (-E, E): b.poly([(x, y0, za - .12), (x, y0, za + .02), (x, y1, zb + .02), (x, y1, zb - .12)], 'wood_grey', (x, 0, 0))
    b.beam((-E, 1.85, 7.45), (E, 1.85, 7.45), .3, .06, 'slate')
    for x, y, h in ((-6.5, .9, 8.2), (2.5, .9, 8.2), (-9.0, -4.6, 5.6)): b.chimney_stack(x, y, zr(y) - .3, h, .5, .5)
    # ---- inside: 3 premises of the register (72.5, 70.9 and 71.4 m2), the store of 128 m2 behind them
    b.wall('x', YM, .35, -xi, xi, 0, c, 'whitewash', 'paint_shop', [(-7.4, -6.4, 0, 2.15), (3.1, 4.0, 0, 2.15), (6.3, 7.2, 0, 2.15)], edge='plaster', ends=False)
    for a, m in ((-7.4, -6.4), (3.1, 4.0), (6.3, 7.2)): b.door('x', YM, a, m, f, 2.15, 'lo', -1, 'door_in', open=70, casing=.35)
    inner = [(-8.05, .15, (4.4, 5.3)), (-5.4, .3, None), (1.9, .15, (3.0, 3.9)), (5.05, .3, None), (8.0, .15, (4.6, 5.5))]
    for x, t, d in inner:
        b.wall('y', x, t, YM + .175, YF - T, 0, c, 'paint_shop', 'paint_shop', [(*d, 0, 2.12)] if d else [], edge='plaster', ends=False)
        if d: b.door('y', x, *d, f, 2.12, 'lo', 1, open=75, casing=t)
    b.wall('x', 2.2, .15, 5.2, 7.925, 0, c, 'paint_shop', 'paint_shop', [(6.4, 7.25, 0, 2.12)], ends=False); b.door('x', 2.2, 6.4, 7.25, f, 2.12, 'lo', -1, open=60, casing=.15)
    y0, y1 = YM + .175, YF - T
    for n, a, e, u, w, fl in (('Торговый зал', -xi, -8.125, y0, y1, 'tile_floor'), ('Подсобная магазина', -7.975, -5.55, y0, y1, 'tile_floor'), ('Торговый зал 2', -5.25, 1.825, y0, y1, 'linoleum'),
                              ('Подсобная 2', 1.975, 4.9, y0, y1, 'linoleum'), ('Подсобная 3', 5.2, 7.925, 2.275, y1, 'linoleum'), ('Кладовая 3', 5.2, 7.925, y0, 2.125, 'linoleum'), ('Помещение 3', 8.075, xi, y0, y1, 'linoleum')):
        b.room(n, a, u, e, w, f, c, fl)
    for x in (-13.8, -10.4, -2.6, 10.2, 13.8): b.lamp(x, 4.3, c, 'Зал', 'tube', 60, {-13.8: (-14.95, y1, 0, -1, f), -2.6: (-1.95, y1, 0, -1, f), 13.8: (14.7, y1, 0, -1, f)}.get(x)); b.lamp(x, 1.0, c, 'Зал', 'tube', 60)
    for x, y in ((-6.7, 2.6), (3.4, 2.6), (6.5, 4.5), (6.5, .3)): b.lamp(x, y, c, 'Подсобная', 'tablet', 40, (x + .3 if y > 2.6 else x, y1, 0, -1, f) if x == 6.5 and y > 2.6 else None)
    # the store behind: the slope of the roof is its ceiling
    b.poly([(-xi, YR + T, f), (xi, YR + T, f), (xi, YM - .175, f), (-xi, YM - .175, f)], 'conc_floor', (0, 0, 1))
    b.rooms.append(dict(name='Склад', flat='', rect=[-xi, YR + T, xi, YM - .175], z=[f, 4.4], area=round(2 * xi * (YM - .175 - YR - T), 1)))
    for x in (-8.0, 1.0, 8.5):
        b.wall('y', x, .15, YR + T, YM - .175, 0, 2.55, 'whitewash', 'whitewash', [(-4.4, -3.5, 0, 2.1)], ends=False, top=True); b.door('y', x, -4.4, -3.5, f, 2.1, 'lo', 1, 'wood', open=70)
    for x in (-12, -3.5, 4.7, 12.4): b.lamp(x, -4.6, 3.0, 'Склад', 'bulb', 40, (-xi, -3.1, 1, 0, f) if x == -12 else None)
    for x in range(-16, 17, 2): b.beam((x, YR + T, 2.45), (x, YM - .1, 4.6), .08, .14, 'wood')
    b.rects, b.zones = [(-X, YR, X, YF, 2.6), (-X, YM, X, YF, 3.7)], [(-X, YR, X, YF, [], .1)]
    # the shop fittings
    b.box(-9.4, -8.7, -.6, 3.4, f, f + 1.0, 'furn'); b.box(-9.45, -8.65, -.65, 3.45, f + 1.0, f + 1.04, 'sill'); b.box(-9.3, -8.9, 2.4, 2.9, f + 1.04, f + 1.35, 'black')
    import random
    rnd = random.Random(8)
    def shelf(x0, x1, y0, y1, h, along):
        n = 4
        b.box(x0, x1, y0, y1, f, f + .08, 'white'); b.block(x0, x1, y0, y1, f, f + h)
        for j in range(n + 1): b.box(x0, x1, y0, y1, f + .08 + (h - .1) * j / n, f + .1 + (h - .1) * j / n, 'white')
        for j in range(n):
            z = f + .1 + (h - .1) * j / n; p = (x0 if along == 'x' else y0) + .04; end = x1 if along == 'x' else y1
            while p < end - .15:
                w = rnd.uniform(.08, .2); hh = rnd.uniform(.15, (h - .1) / n - .08); m = f'goods{rnd.randint(1, 4)}' if rnd.random() < .8 else 'paper'
                r = (p, p + w, y0 + .05, y1 - .05) if along == 'x' else (x0 + .05, x1 - .05, p, p + w)
                b.box(*r, z, z + hh, m); p += w + .03
    shelf(-16.0, -9.6, y0 + .02, y0 + .47, 2.0, 'x'); shelf(-13.4, -12.8, .9, 4.4, 1.5, 'y'); shelf(-11.4, -10.8, .9, 4.4, 1.5, 'y'); shelf(-8.6, -8.15, -1.2, 3.6, 2.0, 'y')
    for y in (2.9, 1.9): b.box(-16.2, -15.6, y, y + .75, f, f + 1.95, 'enamel'); b.box(-15.6, -15.59, y + .06, y + .69, f + .3, f + 1.8, 'glass')
    shelf(-5.0, 1.6, y0 + .02, y0 + .47, 2.0, 'x'); b.box(-.4, 1.2, 1.2, 1.8, f, f + 1.0, 'furn'); shelf(-7.9, -7.45, 2.5, 6.2, 1.9, 'y')
    table(b, 2.6, 4.2, 4.2, 5.0, f); chair(b, 3.4, 3.8, f, -1); b.box(9.0, 15.0, 1.0, 1.6, f, f + .95, 'furn')
    for x, y in ((-14.5, -5.6), (-13.2, -5.7), (-6.5, -5.6), (-1.5, -5.5), (3, -5.6), (11, -5.7), (14.8, -5.5)):
        b.box(x - .5, x + .5, y - .45, y + .45, f, f + .12, 'wood'); b.box(x - .42, x + .42, y - .38, y + .38, f + .12, f + rnd.uniform(.6, 1.2), 'chips')
    return b


# ------------------------------------------------------------------------------------------- the boiler house (1989)

def boiler():
    """One frame for the group: y+ = the road (north-west), x- = the brick water tower, x+ = the fuel store."""
    b = new('KM', 234.13, -227.28, 50, 109.95, 'Котельная (Katlu māja, 1989), топливный склад (2002), водонапорная башня (1954)')
    X, Y, T = 18.19, 9.28, .35
    xi, yi, xm, ym = X - T, Y - T, X - T / 2, Y - T / 2
    PAR, ROOF, CEIL, F1, F2 = 9.65, 9.1, 8.75, .15, 4.55
    bays = [(-11.1, -5.95), (-5.75, .05), (.25, 6.05), (6.25, 12.05), (12.25, 17.7)]
    low, high = (1.3, 3.3), (5.25, 7.35)
    adm = [(-17.1, -15.3), (-13.6, -12.3)]
    rib = [(a, c, *z) for a, c in bays for z in (low, high)]
    ah = [(a, c, 1.2, 3.0) for a, c in adm] + [(a, c, 5.4, 7.0) for a, c in adm]
    br = [(-19, -11.2, -1, 8.4, 'brick_white'), (17.75, 19, -1, 99, 'brick_white')]
    inn = Side('paint_green', (-18, -11.0, -1, 99, 'paint_office'), (-20, 20, -1, .14, 'slab'))
    b.wall('x', ym, T, -X, X, -.6, PAR, inn, Side('concrete', *br), rib + ah, edge='concrete')
    gate = (13.6, 16.8, .1, 3.4)
    back = [(a, c, *high) for a, c in bays] + [(-17.0, -15.4, 1.2, 3.0), (-13.8, -12.4, 1.2, 3.0), (-17.0, -15.4, 5.4, 7.0), (-13.8, -12.4, 5.4, 7.0), gate, (-10.4, -9.4, .15, 2.25)]
    b.wall('x', -ym, T, -X, X, -.6, PAR, Side('concrete', *br), inn, back, edge='concrete')
    for q, (a, c) in enumerate(bays):
        for z in (low, high): b.window('x', ym, T, a, c, *z, 1, 6, 'frame_red', 'glass_dirty', set_back=.18, transom=z is low and q < 1)
        b.window('x', -ym, T, a, c, *high, -1, 6, 'frame_red', 'glass_dirty', set_back=.18)
    for a, c in adm:
        for z in ((1.2, 3.0), (5.4, 7.0)): b.window('x', ym, T, a, c, *z, 1, 3 if c - a > 1.5 else 2, 'frame_dark')
    for a, c in ((-17.0, -15.4), (-13.8, -12.4)):
        for z in ((1.2, 3.0), (5.4, 7.0)): b.window('x', -ym, T, a, c, *z, -1, 2, 'frame_dark')
    b.door('x', -Y + .2, gate[0], (gate[0] + gate[1]) / 2, .1, 3.4, 'lo', -1, 'door_rust', 'gate', open=100); b.door('x', -Y + .2, (gate[0] + gate[1]) / 2, gate[1], .1, 3.4, 'hi', -1, 'door_rust', 'gate', open=100)
    b.door('x', -Y + .2, -10.4, -9.4, .15, 2.25, 'lo', -1, 'door_steel', 'entrance', open=0)
    b.wall('y', -xm, T, -yi, yi, -.6, PAR, 'brick_white', 'paint_office', [(3.2, 4.2, F1, 2.25), (3.2, 4.2, F2, 6.6)], edge='brick_white', ends=False)
    b.wall('y', xm, T, -yi, yi, -.6, PAR, 'paint_green', 'brick_white', [(-3.0, .5, .1, 3.8)], edge='concrete', ends=False)
    b.box(-X, X, -Y, Y, CEIL, ROOF, 'felt', skip='ewnsb')
    for x in range(-18, 19, 6): b.box(max(-xi, x - .15), min(xi, x + .15), -yi, yi, CEIL - .55, CEIL, 'concrete', skip='t')
    b.box(-3, 0, -3, 0, ROOF, 9.9, 'metal_grey', skip='b')
    for x in (-10, 2, 9): b.rod((x, 2, ROOF), (x, 2, ROOF + 1.3), .25, 'sheet_old', 10)
    for x in range(-12, 19, 6): b.box(x - .02, x + .02, Y, Y + .012, 0, PAR, 'slab')
    b.apron('x', gate[0], gate[1], -Y, -1, .1); b.apron('x', -10.4, -9.4, -Y, -1, .15); b.apron('x', -26.2, -25.1, -3.9, -1, .15)
    b.apron('y', 5.1, 6.1, -32.37, -1, .02); b.apron('x', 18.21, 32.0, 9.8, 1, .1); b.apron('x', 22.0, 26.5, -46.1, -1, .1); b.apron('x', 7.0, 8.0, -27.95, 1, 0.0); b.apron('x', -4.6, -3.6, -46.45, 1, -1.65)
    # ---- the administration part, 2 floors
    names = {0: ('Бытовая', 'Раздевалка', 'Коридор', 'Щит управления', 'Электрощитовая', 'Склад инструмента'), 1: ('Операторская', 'Лаборатория', 'Коридор', 'Венткамера', 'Серверная щитовая', 'Кабинет начальника')}
    for i, (f, c) in enumerate(((F1, 4.2), (F2, CEIL))):
        dh, dk = (3.2, 4.2), f + 2.1
        b.wall('y', -11.0, .25, -yi, yi, f, c, 'paint_office', 'paint_green', [(*dh, f, dk)] + ([(5.2, 8.4, f + .95, f + 2.4)] if i else []), edge='concrete', ends=False)
        if i: b.window('y', -11.0, .25, 5.2, 8.4, f + .95, f + 2.4, 1, 3, 'frame', set_back=.1)
        b.door('y', -11.0, *dh, f, dk, 'lo', 1, 'door_steel', open=80, casing=.25); b.door('y', -xm, *dh, f, dk, 'lo', -1, 'door_steel', open=0, casing=T)
        b.wall('x', 4.55, .12, -xi, -11.125, f, c, 'paint_green', 'paint_office', [(-16.6, -15.75, f, dk), (-13.2, -12.35, f, dk)], ends=False)
        b.door('x', 4.55, -16.6, -15.75, f, dk, 'lo', 1, open=70, casing=.12); b.door('x', 4.55, -13.2, -12.35, f, dk, 'hi', 1, open=0, casing=.12)
        b.wall('y', -14.5, .12, 4.61, yi, f, c, 'paint_office', 'paint_office', ends=False)
        b.wall('x', 2.85, .15, -xi, -11.125, f, c, 'stairpaint', 'paint_green', [(-13.0, -11.3, f, f + 2.4)], ends=False)
        b.wall('x', -.62, .15, -xi, -11.125, f, c, 'paint_office', 'stairpaint', [(-12.9, -12.0, f, dk)], ends=False); b.door('x', -.62, -12.9, -12.0, f, dk, 'lo', -1, open=70, casing=.15)
        b.wall('x', -4.65, .15, -xi, -11.125, f, c, 'paint_green', 'paint_office', [(-12.9, -12.0, f, dk)], ends=False); b.door('x', -4.65, -12.9, -12.0, f, dk, 'lo', -1, 'door_steel', open=70, casing=.15)
        b.wall('y', -15.55, .12, -4.575, -.695, f, c, 'paint_office', 'paint_office', [(-2.0, -1.15, f, dk)], ends=False); b.door('y', -15.55, -2.0, -1.15, f, dk, 'lo', -1, 'door_steel', open=0, casing=.12)
        n = names[i]
        for nm, x0, y0, x1, y1, fl in ((n[0], -xi, 4.61, -14.56, yi, 'linoleum'), (n[1], -14.44, 4.61, -11.125, yi, 'linoleum'), (n[2], -xi, 2.925, -11.125, 4.49, 'conc_floor'), (n[3], -xi, -yi, -11.125, -4.725, 'conc_floor'), (n[4], -xi, -4.575, -15.61, -.695, 'conc_floor'), (n[5], -15.49, -4.575, -11.125, -.695, 'linoleum')):
            b.room(nm, x0, y0, x1, y1, f, c, fl)
            b.lamp((x0 + x1) / 2, (y0 + y1) / 2, c, nm, 'tube' if x1 - x0 > 2.6 else 'tablet', 45)
        b.switches += [dict(x=-12.1, y=4.61, z=f + 1.5, n=[0, 1], room=n[1])]
        for s in range(6):
            b.box(-17.2 + s * .95, -16.35 + s * .95, -8.85, -8.35, f, f + 2.05, 'metal_grey'); b.box(-17.1 + s * .95, -16.45 + s * .95, -8.35, -8.34, f + 1.1, f + 1.8, 'black')
        table(b, -17.6, -16.2, 7.6, 8.4, f); chair(b, -16.9, 7.2, f, -1); b.box(-14.4, -13.9, 5.2, 8.5, f, f + 1.9, 'metal_grey')
    b.poly([(-xi, -.545, F1), (-11.125, -.545, F1), (-11.125, 2.775, F1), (-xi, 2.775, F1)], 'terrazzo', (0, 0, 1)); b.poly([(-xi, -.545, CEIL), (-11.125, -.545, CEIL), (-11.125, 2.775, CEIL), (-xi, 2.775, CEIL)], 'whitewash', (0, 0, -1))
    zm = (F1 + F2) / 2                                         # 2 flights along x: written as steps
    b.ramp('x', 1.2, 2.77, -13.4 + 3.1 / 11, F1, -16.5, zm); b.ramp('x', -.54, 1.0, -16.5 - 3.1 / 11, zm, -13.4, F2)
    b.rooms.append(dict(name='Лестница', flat='', rect=[-xi, -.545, -11.125, 2.775], z=[F1, CEIL], area=21.9))
    b.soft += 1
    for k in range(12):
        t, r = 3.1 / 11, (F2 - F1) / 24
        b.box(-13.4 - t * (k + 1) if k < 11 else -16.5 - t, -13.4 - t * k, 1.2, 2.77, F1 + r * k - .1 if k else F1, F1 + r * (k + 1), 'terrazzo')
        if k < 11: b.box(-16.5 + t * k, -16.5 + t * (k + 1), -.54, 1.0, zm + r * k - .1, zm + r * (k + 1), 'terrazzo')
    b.soft -= 1
    b.box(-xi, -16.5, -.54, 2.77, zm - .15, zm, 'terrazzo'); b.box(-13.4, -11.125, -.54, 2.925, F2 - .3, F2, 'terrazzo')
    b.rail([(-13.4, 1.1, F1), (-16.5, 1.1, zm), (-13.4, 1.1, F2), (-13.4, 2.77, F2)], .92, 'metal_dark', 1, .3, .014); b.lamp(-14, 1.1, CEIL, 'Лестница', 'tablet', 45, (-11.13, 1.9, -1, 0, F1))
    # ---- the boiler hall: 4 boilers, the gallery along the windows, pumps below it
    hx0 = -10.875
    b.room('Котельный зал', hx0, -yi, xi, yi, F1, CEIL, 'conc_floor', 'concrete')
    b.box(hx0, xi, 3.4, yi, F2 - .3, F2, 'conc_floor', skip='ew'); b.rooms.append(dict(name='Галерея', flat='', rect=[hx0, 3.4, xi, yi], z=[F2, CEIL], area=158.0)); b.rooms.append(dict(name='Насосы', flat='', rect=[hx0, 3.4, xi, yi], z=[F1, F2 - .3], area=157.0))
    b.rail([(hx0, 3.45, F2), (14.9, 3.45, F2)], 1.0, 'pipe_red', 2, 1.4)
    for x in range(-6, 18, 6): b.box(x - .2, x + .2, 3.5, 3.9, F1, F2 - .3, 'concrete'); b.box(x - .2, x + .2, 8.5, yi, F1, CEIL, 'concrete')
    flight(b, 15.1, 16.3, -2.6, F1, 3.4, F2, 24, 'metal_grey')
    b.rail([(15.05, -2.6, F1), (15.05, 3.4, F2)], .95, 'pipe_red', 1, .8); b.rail([(16.35, -2.6, F1), (16.35, 3.4, F2), (xi, 3.4, F2)], .95, 'pipe_red', 1, .8)
    for q, x in enumerate((-7.6, -2.2, 3.2, 8.6)):
        b.box(x - 1.7, x + 1.7, -5.6, -.2, F1, 4.3, 'brick_white'); b.box(x - 1.75, x + 1.75, -5.65, -.15, F1, F1 + .3, 'concrete')
        b.box(x - 1.45, x + 1.45, -5.3, -.5, 4.3, 5.3, 'insul')
        for y in (-4.4, -1.4): b.rod((x - 1.9, y, 5.75), (x + 1.9, y, 5.75), .55, 'boiler', 16)
        for d in (-1.1, 0, 1.1): b.rod((x + d, -4.4, 5.6), (x + d, -1.4, 5.6), .09, 'insul', 8)
        for d in (-.8, .8):
            b.box(x + d - .4, x + d + .4, -.2, -.08, F1 + .9, F1 + 1.75, 'black'); b.box(x + d - .3, x + d + .3, -.2, -.1, F1 + .3, F1 + .7, 'metal_dark')
        b.rod((x, -.12, 3.3), (x, -.02, 3.3), .16, 'white', 14); b.box(x - .35, x + .35, -.14, -.1, 2.35, 2.75, 'pipe_blue')
        b.rod((x - 1.2, -1.4, 6.3), (x - 1.2, -1.4, 7.6), .13, 'insul', 10); b.rod((x + 1.0, -1.4, 6.2), (x + 1.0, 4.4, 6.2), .07, 'pipe_red', 8)
        b.box(x - .7, x + .7, -yi, -5.6, 2.6, 3.9, 'sheet_old')                 # the flue to the wall
        b.ladder(x + 1.7, -2.9, F1, 5.4, 1, 0)
    b.rod((-10.5, -1.4, 7.6), (11.5, -1.4, 7.6), .2, 'insul', 12); b.rod((-10.8, 4.4, 3.75), (17.5, 4.4, 3.75), .16, 'insul', 12); b.rod((-10.8, 4.9, 3.75), (17.5, 4.9, 3.75), .16, 'insul', 12); b.rod((-10.8, 8.3, 3.6), (17.5, 8.3, 3.6), .09, 'pipe_blue', 10); b.rod((-10.8, 8.0, 3.6), (17.5, 8.0, 3.6), .07, 'pipe_green', 10)
    for x in (-8.5, -5, -1.5, 2, 5.5, 9):
        b.box(x - .9, x + .9, 6.2, 7.0, F1, F1 + .35, 'concrete'); b.rod((x - .8, 6.6, F1 + .72), (x + .05, 6.6, F1 + .72), .28, 'pipe_blue', 14); b.rod((x + .1, 6.6, F1 + .72), (x + .55, 6.6, F1 + .72), .36, 'pipe_green', 14)
        b.rod((x + .35, 6.6, F1 + 1.0), (x + .35, 6.6, 3.0), .08, 'insul', 10); b.rod((x + .35, 6.6, 3.0), (x + .35, 4.9, 3.7), .08, 'insul', 10); b.rod((x + .35, 6.6, 2.1), (x + .35, 6.25, 2.1), .13, 'pipe_red', 10)
    for x in (12.2, 14.4): b.rod((x, 6.8, F1), (x, 6.8, 3.4), .75, 'boiler', 18)
    for x in range(-9, 9, 2): b.box(x, x + 1.3, 8.3, 8.8, F2, F2 + 1.9, 'metal_grey'); b.box(x + .15, x + 1.15, 8.28, 8.3, F2 + 1.0, F2 + 1.6, 'black')
    for x in (-8, -2, 4, 10, 15.5):
        for y in (-7.4, 1.4): b.lamp(x, y, CEIL - .55, 'Котельный зал', 'bell', 160, (hx0, 2.9, 1, 0, F1) if (x, y) == (-8, 1.4) else None)
        b.lamp(x, 6.0, F2 - .3, 'Насосы', 'tablet', 45); b.lamp(x, 6.4, CEIL - .55, 'Галерея', 'bell', 90)
    # ---- outside: the red duct and the oil tank at the road
    b.beam((2.0, Y + .25, 5.9), (3.6, Y + 1.2, 2.6), .7, .7, 'door_rust'); b.rod((3.9, Y + 1.5, 2.2), (3.9, Y + 1.5, .3), .9, 'door_rust', 14, r1=.5)
    b.rod((12.6, Y + 2.0, 2.0), (17.4, Y + 2.0, 2.0), 1.0, 'tank', 28)
    for x in (13.4, 16.6): b.box(x - .2, x + .2, Y + 1.3, Y + 2.7, -.5, 1.15, 'brick_white')
    b.rod((15, Y + 2.0, 2.95), (15, Y + 2.0, 3.25), .35, 'tank', 12)
    # ---- the annex of white brick between the hall and the tower
    AX0, AX1, AY0, AY1, AH = -27.1, -X, -3.9, 9.05, 6.95
    aw = [(-25.6, -24.5), (-23.0, -21.9), (-20.4, -19.3)]
    h2 = lambda ws: [(a, c, *z) for a, c in ws for z in ((1.3, 2.6), (4.6, 5.9))]
    b.wall('x', AY1 - .2, .4, AX0, AX1, -.6, AH, 'paint_office', 'brick_white', h2(aw), edge='brick_white'); b.wall('x', AY0 + .2, .4, AX0, AX1, -.6, AH, 'brick_white', 'paint_office', h2(aw[1:]) + [(-26.2, -25.1, .15, 2.25)], edge='brick_white')
    b.wall('y', AX0 + .2, .4, AY0 + .4, AY1 - .4, -.6, AH, 'brick_white', 'paint_office', [(-1.0, .1, 1.3, 2.6), (-1.0, .1, 4.6, 5.9)], edge='brick_white', ends=False)
    for z in ((1.3, 2.6), (4.6, 5.9)):
        for a, c in aw: b.window('x', AY1 - .2, .4, a, c, *z, 1, 2, 'frame_dark')
        for a, c in aw[1:]: b.window('x', AY0 + .2, .4, a, c, *z, -1, 2, 'frame_dark')
        b.window('y', AX0 + .2, .4, -1.0, .1, *z, -1, 2, 'frame_dark')
    b.door('x', AY0 + .15, -26.2, -25.1, .15, 2.25, 'lo', -1, 'door_brown', 'entrance', open=75); b.lamp(-25.65, AY0 - .06, 2.5, 'Вход', 'wall', 40)
    b.box(AX0, AX1, AY0, AY1, AH - .3, AH, 'felt', skip='ewnsb')
    for i, (f, c) in enumerate(((.15, 3.3), (3.55, 6.65))):
        b.wall('x', 2.5, .15, AX0 + .4, AX1, f, c, 'paint_green', 'paint_office', [(-24.0, -23.1, f, f + 2.1)], ends=False); b.door('x', 2.5, -24.0, -23.1, f, f + 2.1, 'lo', 1, open=70, casing=.15)
        if i == 0:
            b.room('Мастерская', AX0 + .4, 2.575, AX1, AY1 - .4, f, c, 'conc_floor'); b.room('Тамбур', AX0 + .4, AY0 + .4, AX1, 2.425, f, None or c, 'conc_floor', None)
        else:
            b.room('Архив', AX0 + .4, 2.575, AX1, AY1 - .4, f, c, 'linoleum'); b.rooms.append(dict(name='Площадка', flat='', rect=[AX0 + .4, AY0 + .4, AX1, 2.425], z=[f, c], area=30.0))
            b.box(AX0 + .4, -19.7, AY0 + .4, 2.425, f - .25, f, 'conc_floor'); b.poly([(AX0 + .4, AY0 + .4, c), (AX1, AY0 + .4, c), (AX1, 2.425, c), (AX0 + .4, 2.425, c)], 'whitewash', (0, 0, -1))
        b.lamp(-22.7, 5.5, c, 'Мастерская' if not i else 'Архив', 'tube', 50, (-22.9, 2.575, 0, 1, f)); b.lamp(-23.5, -.6, c - (.25 if not i else 0), 'Тамбур', 'tablet', 40, (-24.9, AY0 + .4, 0, 1, f) if not i else None)
        table(b, -26.5, -24.6, 7.4, 8.3, f, .85)
    flight(b, -19.6, -18.25, -2.7, .15, 2.2, 3.55, 20)
    # ---- the brick water tower of 1954 (register: 50 m3)
    tx, ty, H1 = -29.75, 5.6, 16.4
    for k, (h, z0, z1, m) in enumerate(((2.62, -.5, 1.75, 'brick_red'), (2.45, 1.75, 13.6, 'brick_red'), (2.55, 13.6, 14.0, 'brick_red'), (2.4, 14.0, H1 - .5, 'brick_red'))):
        t = .6
        ws = {(-1, 'y'): [(ty - .45, ty + .45, z, z + 1.15) for z in (2.9, 6.1, 9.3)] if k == 1 else [(ty - .5, ty + .5, 0, 1.75)] if k == 0 else [(ty - .9, ty + .2, 14.5, 15.1)] if k == 3 else [],
              (1, 'x'): [(tx - .9, tx + .9, 15.0, 15.7)] if k == 3 else []}
        if k == 1: ws[(-1, 'y')].append((ty - .5, ty + .5, 1.75, 2.2))
        for s in (-1, 1):
            b.wall('x', ty + s * (h - t / 2), t, tx - h, tx + h, z0, z1, *((m, 'brick_red') if s < 0 else ('brick_red', m)), ws.get((s, 'x'), []), edge=m)
            b.wall('y', tx + s * (h - t / 2), t, ty - h + t, ty + h - t, z0, z1, *((m, 'brick_red') if s < 0 else ('brick_red', m)), ws.get((s, 'y'), []), edge=m, ends=False)
    for s, w in ((-1, .9), (1, .5)):                            # the broken rim
        b.box(tx - 2.4, tx - 2.4 + 1.6 * w, ty + s * 2.4 - (.6 if s > 0 else 0), ty + s * 2.4 + (0 if s > 0 else .6), H1 - .5, H1 - .1, 'brick_red'); b.box(tx + .6, tx + 2.4, ty + s * 2.4 - (.6 if s > 0 else 0), ty + s * 2.4 + (0 if s > 0 else .6), H1 - .5, H1, 'brick_red')
    b.box(tx - 2.4, tx - 1.8, ty - 2.4, ty + 2.4, H1 - .5, H1 + .15, 'brick_red'); b.box(tx - 1.8, tx + 1.8, ty - 1.8, ty + 1.8, H1 - .9, H1 - .7, 'concrete')
    for z in (2.9, 6.1, 9.3): b.window('y', tx - 2.15, .6, ty - .45, ty + .45, z, z + 1.15, -1, 2, 'frame_dark')
    b.door('y', tx - 2.4, ty - .5, ty + .5, 0.02, 2.2, 'lo', -1, 'door_rust', 'entrance', open=70)
    b.box(tx - 2.62, tx - 2.0, ty - .5, ty + .5, -.3, .02, 'conc_floor', skip='b')
    b.poly([(tx - 2, ty - 2, .02), (tx + 2, ty - 2, .02), (tx + 2, ty + 2, .02), (tx - 2, ty + 2, .02)], 'conc_floor', (0, 0, 1))
    for z in (3.4, 6.8, 10.2):
        for r in ((tx - 1.85, tx + 1.0, ty - 1.85, ty + 1.85), (tx + 1.0, tx + 1.85, ty - 1.85, ty + .6)): b.box(*r, z - .12, z, 'conc_floor')
        b.rail([(tx + 1.0, ty + .6, z), (tx + 1.0, ty + 1.8, z)], .95)
    b.ladder(tx + 1.4, ty + .6, .02, 10.2, 0, 1, title='Башня 1954 г.')      # W at the top steps off to the platform
    b.rod((tx - .2, ty - .2, 11.0), (tx - .2, ty - .2, 14.9), 1.55, 'steel_rust', 22); b.rod((tx - 1.2, ty - 1.3, 0), (tx - 1.2, ty - 1.3, 11.0), .11, 'steel_rust', 10)
    for z in (3.28, 6.68, 10.08): b.lamp(tx - .3, ty - .2, z, 'Башня', 'bulb', 40, (tx - 1.85, ty + .8, 1, 0, .02) if z < 4 else None)
    b.rooms.append(dict(name='Водонапорная башня 1954 г.', flat='', rect=[tx - 1.85, ty - 1.85, tx + 1.85, ty + 1.85], z=[.02, 11.2], area=13.7))
    # ---- the fuel store: a steel frame with sheets
    FX0, FX1, FY0, FY1, rx = X + .02, 32.0, -46.1, 9.0, 24.1
    e0, e1, rz = 7.25, 6.85, 9.0
    zt = lambda x: e0 + (rz - e0) * (x - FX0) / (rx - FX0) if x < rx else rz + (e1 - rz) * (x - rx) / (FX1 - rx)
    b.wall('y', FX1 - .1, .2, FY0, FY1, -.5, e1, Side('sheet_old', (-60, 20, -1, 2.3, 'whitewash')), Side('sheet_white', (-60, 20, -1, 2.3, 'plaster_green'), (-36, 0, 5.2, 6.1, 'sheet_yellow')), edge='sheet_white')
    for y in range(-46, 9, 6): b.box(FX1, FX1 + .05, y - .1, y + .1, 0, 2.3, 'plaster_green')
    b.wall('y', FX0 + .1, .2, FY0, -Y, -.5, e0, 'sheet_white', 'sheet_old', edge='sheet_white')
    gt = (22.0, 26.5, .1, 4.4)
    for y, s, hs in ((FY1, 1, [(18.7, 19.6, .1, 2.15)]), (FY0, -1, [gt])):
        patch = Side('sheet_grey', (18.3, 32, -1, 2.6, 'sheet_green'), (20.6, 26, 2.6, 4.7, 'sheet_yellow'), (21, 26, 4.7, 99, 'sheet_green')) if s > 0 else Side('sheet_grey')
        b.wall('x', y - s * .06, .12, FX0, FX1, -.5, 6.8, *(('sheet_old', patch) if s > 0 else (patch, 'sheet_old')), hs, edge='sheet_grey')
        for d, n in ((0, s), (.12, -s)):
            b.poly([(FX0, y - s * d, 6.8), (21, y - s * d, 6.8), (21, y - s * d, zt(21)), (FX0, y - s * d, e0)], 'sheet_grey' if n == s else 'sheet_old', (0, n, 0)); b.poly([(21, y - s * d, 6.8), (26, y - s * d, 6.8), (26, y - s * d, zt(26)), (rx, y - s * d, rz), (21, y - s * d, zt(21))], ('sheet_green' if s > 0 else 'sheet_grey') if n == s else 'sheet_old', (0, n, 0)); b.poly([(26, y - s * d, 6.8), (FX1, y - s * d, 6.8), (FX1, y - s * d, e1), (26, y - s * d, zt(26))], 'sheet_grey' if n == s else 'sheet_old', (0, n, 0))
    b.box(FX0, FX1, FY1, FY1 + .8, -.4, .1, 'slab')
    b.door('x', FY1 - .06, 18.7, 19.6, .1, 2.15, 'lo', 1, 'door_steel', 'entrance', open=70); b.door('x', FY0 + .06, 22.0, 24.25, .1, 4.4, 'lo', -1, 'sheet_old', 'gate', open=95); b.door('x', FY0 + .06, 24.25, 26.5, .1, 4.4, 'hi', -1, 'sheet_old', 'gate', open=95)
    for (x0, za), (x1, zb) in (((FX0 - .3, e0 - .08), (rx, rz)), ((rx, rz), (FX1 + .4, e1 - .1))):
        for dz, sg, m in ((.06, 1, 'sheet_grey'), (0, -1, 'sheet_old')): b.poly([(x0, FY0 - .3, za + dz), (x1, FY0 - .3, zb + dz), (x1, FY1 + .4, zb + dz), (x0, FY1 + .4, za + dz)], m, (0, 0, sg))
    b.poly([(FX0, FY0, .1), (FX1, FY0, .1), (FX1, FY1, .1), (FX0, FY1, .1)], 'conc_floor', (0, 0, 1)); b.rooms.append(dict(name='Топливный склад', flat='', rect=[FX0, FY0, FX1, FY1], z=[.1, 8.6], area=round((FX1 - FX0) * (FY1 - FY0), 1)))
    y = FY0 + .3
    while y < FY1:
        for x in (FX0 + .35, FX1 - .35): b.box(x - .13, x + .13, y - .13, y + .13, .1, zt(x) - .1, 'pipe_red')
        b.beam((FX0 + .3, y, e0 - .35), (rx, y, rz - .35), .15, .4, 'pipe_red'); b.beam((rx, y, rz - .35), (FX1 - .3, y, e1 - .35), .15, .4, 'pipe_red')
        y += 6.05
    for y in range(-42, 8, 8): b.lamp(25.1, y, 8.1, 'Топливный склад', 'bell', 160, (FX0 + .5, 8.8, 0, -1, .1) if y == -42 else None)
    for cx2, cy2, r, h, m in ((28.0, -34, 3.4, 2.8, 'chips'), (28.2, -27, 3.2, 2.4, 'chips'), (28.0, -18, 3.4, 2.9, 'coal'), (27.6, -10, 3.0, 2.2, 'coal')): b.rod((cx2, cy2, .1), (cx2, cy2, h), r, m, 14, r1=.4)
    b.beam((21.0, -12, 1.0), (21.0, -1.3, 1.0), .9, .2, 'metal_grey'); b.beam((21.0, -1.25, 1.0), (13.0, -1.25, 2.6), .9, .2, 'metal_grey')
    # ---- the yard side: smoke extractors, cyclones, the flue, the chimney of 29.8 m
    b.box(-8.3, 3.0, -14.9, -Y, -.4, 5.95, 'brick_white', skip='n'); b.box(-8.5, 3.2, -15.1, -Y, 5.95, 6.1, 'felt', skip='n')
    for x in (-5.6, -1.2): b.box(x - 1.7, x + 1.7, -13.4, -10.6, 6.1, 8.8, 'sheet_old'); [b.rod((x + d, -14.0, 8.0), (x + d, -14.0, 6.1), .5, 'steel_rust', 12, r1=.2) for d in (-1.0, 0, 1.0)]
    b.box(-7.6, -5.6, -14.93, -14.89, 0, 2.4, 'door_rust'); b.box(3.0, 7.4, -15.6, -14.0, 2.2, 3.8, 'sheet_old'); b.beam((7.0, -14.8, 3.0), (8.5, -18.2, 3.0), 1.5, 1.6, 'sheet_old')
    CX, CY = 8.7, -19.56
    b.rod((CX, CY, -.6), (CX, CY, 3.0), 2.5, 'brick_red', 8, smooth=False); b.rod((CX, CY, 3.0), (CX, CY, 3.3), 2.6, 'brick_red', 8, r1=2.2, smooth=False)
    zc, top = 3.3, 29.8
    rr = lambda z: 2.03 - (2.03 - 1.07) * (z - 3.3) / (top - 3.3)
    b.rod((CX, CY, zc), (CX, CY, top - .9), rr(zc), 'brick_chimney', 32, r1=rr(top - .9), caps=False); b.rod((CX, CY, top - .9), (CX, CY, top), rr(top) + .1, 'brick_chimney', 32, r1=rr(top) + .1, caps=False)
    for i in range(32):
        a, c = 2 * math.pi * i / 32, 2 * math.pi * (i + 1) / 32; p = lambda r, t: (CX + r * math.cos(t), CY + r * math.sin(t), top)
        b.poly([p(.72, a), p(rr(top) + .1, a), p(rr(top) + .1, c), p(.72, c)], 'brick_chimney', (0, 0, 1))
        b.poly([p(.72, a), p(.72, c), (*p(.72, c)[:2], top - 4), (*p(.72, a)[:2], top - 4)], 'coal', (-math.cos(a), -math.sin(a), 0))
    z = 6.0
    while z < top: b.rod((CX, CY, z), (CX, CY, z + .1), rr(z) + .02, 'steel_rust', 32, caps=False); z += 2.4
    z = 3.6
    while z < top - .3: b.beam((CX - .2, CY - rr(z) - .16, z), (CX + .2, CY - rr(z) - .16, z), .025, .025, 'steel_rust'); [b.beam((CX + d, CY - rr(z) + .03, z), (CX + d, CY - rr(z) - .16, z), .02, .02, 'steel_rust') for d in (-.2, .2)]; z += .33
    # ---- the pipe racks
    for (ax, ay), (bx, by), z in (((-27.1, -2.7), (-35, -3.1), 5.4), ((-8.0, -14.9), (-7.9, -35.2), 5.6)):
        for d in (-.35, .35): off = (0, d) if ay == ay and abs(bx - ax) > 1 else (d, 0); b.rod((ax + off[0], ay + off[1], z), (bx + off[0], by + off[1], z), .2, 'insul', 12)
        n = max(2, round(math.hypot(bx - ax, by - ay) / 5))
        for k in range(1, n + 1):
            x, y = ax + (bx - ax) * k / n, ay + (by - ay) * k / n
            q = (0, .6) if abs(bx - ax) > 1 else (.6, 0)
            for s in (-1, 1): b.rod((x + s * q[0], y + s * q[1], -.8), (x + s * q[0], y + s * q[1], z - .25), .11, 'steel_rust', 8)
            b.beam((x - q[0] * 1.3, y - q[1] * 1.3, z - .3), (x + q[0] * 1.3, y + q[1] * 1.3, z - .3), .16, .2, 'steel_rust')
    # ---- the two small houses: the store of tools and the pump house
    def hut(x0, x1, y0, y1, g, h, doors, wins, nm, open=60):
        T2 = .4
        for y, s in ((y0 + .2, -1), (y1 - .2, 1)):
            hs = [(a, c, g + .1, g + 2.2) for sd, a, c in doors if sd == s] + [(a, c, g + 1.2, g + 2.3) for sd, a, c in wins if sd == s]
            b.wall('x', y, T2, x0, x1, g - .5, g + h, *(('brick_white', 'paint_green') if s < 0 else ('paint_green', 'brick_white')), hs, edge='brick_white')
            for sd, a, c in doors:
                if sd == s: b.door('x', y, a, c, g + .1, g + 2.2, 'lo', s, 'door_rust', 'entrance', open=open)
            for sd, a, c in wins:
                if sd == s: b.window('x', y, T2, a, c, g + 1.2, g + 2.3, s, 2, 'frame_dark')
        for x, s in ((x0 + .2, -1), (x1 - .2, 1)): b.wall('y', x, T2, y0 + T2, y1 - T2, g - .5, g + h, *(('brick_white', 'paint_green') if s < 0 else ('paint_green', 'brick_white')), edge='brick_white', ends=False)
        b.box(x0 - .25, x1 + .25, y0 - .25, y1 + .25, g + h, g + h + .22, 'felt'); b.room(nm, x0 + T2, y0 + T2, x1 - T2, y1 - T2, g + .1, g + h, 'conc_floor'); b.lamp((x0 + x1) / 2, (y0 + y1) / 2, g + h, nm, 'bulb', 60)
    hut(5.0, 11.2, -33.5, -27.95, -.1, 3.1, [(1, 7.0, 8.0)], [(-1, 7.4, 8.8)], 'Инвентарный склад')
    hut(-5.55, .95, -59.35, -46.45, -1.75, 4.4, [(1, -4.6, -3.6)], [(1, -2.4, -1.0), (-1, -3.2, -1.6)], 'Насосная (Sūkņu māja, 1987)')
    for y in (-56, -53, -50): b.box(-3.4, -1.4, y - .5, y + .5, -1.65, -1.3, 'concrete'); b.rod((-3.2, y, -.95), (-2.3, y, -.95), .3, 'pipe_blue', 14); b.rod((-2.2, y, -.95), (-1.7, y, -.95), .38, 'pipe_green', 14); b.rod((-1.95, y, -.7), (-1.95, y, 1.6), .1, 'insul', 10)
    b.rod((-1.95, -58, 1.6), (-1.95, -48, 1.6), .14, 'insul', 10)
    b.rects = [(-X, -Y, X, Y, 9.0), (AX0, AY0, AX1, AY1, 6.9), (tx - 2.5, ty - 2.5, tx + 2.5, ty + 2.5, 15.5), (FX0, FY0, FX1, FY1, 6.8), (5.0, -33.5, 11.2, -27.95, 3.0), (-5.55, -59.35, .95, -46.45, 2.65)]
    b.zones = [(-X, -Y, X, Y, [4.4], .1), (AX0, AY0, AX1, AY1, [3.45], .1), (tx - 2.5, ty - 2.5, tx + 2.5, ty + 2.5, [3.35, 6.75], .1), (FX0, FY0, FX1, FY1, [], .2), (5.0, -33.5, 11.2, -27.95, [], .1), (-5.55, -59.35, .95, -46.45, [], .1)]
    b.floors, b.extent = [F1, F2], (-33, -60, 33, 13.5)
    # ---- the fence at the road: chain-link on concrete posts
    fence(b, [(-26.5, 12.9), (17.5, 13.3)], 1.6, 'mesh', 'post_conc', 3.0)
    return b


def fence(b, pts, h, mesh, post, step, thick=.12, ground=None):
    """A chain-link fence over the points (x, y); `ground(x, y)` = the height of the ground in the frame of b."""
    gz = ground or (lambda x, y: 0.0)
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        L = math.hypot(x1 - x0, y1 - y0); n = max(1, round(L / step))
        P = [(x0 + (x1 - x0) * i / n, y0 + (y1 - y0) * i / n) for i in range(n + 1)]
        for x, y in P:
            z = gz(x, y)
            if post == 'post_conc': b.box(x - thick / 2, x + thick / 2, y - thick / 2, y + thick / 2, z - .3, z + h + .1, post)
            else: b.rod((x, y, z - .3), (x, y, z + h + .05), .025, post, 6)
        for (ax, ay), (cx, cy) in zip(P, P[1:]):
            u = math.hypot(cx - ax, cy - ay) / .4; v = h / .4; za, zc = gz(ax, ay), gz(cx, cy)
            b.poly([(ax, ay, za + .04), (cx, cy, zc + .04), (cx, cy, zc + h), (ax, ay, za + h)], mesh, (-(cy - ay), cx - ax, 0), [(0, 0), (u, 0), (u, v), (0, v)])
            for k in (.05, h - .02): b.rod((ax, ay, za + k), (cx, cy, zc + k), .006, post if post != 'post_conc' else 'steel_rust', 4, caps=False)


def hangar():
    """The arched store of the neighbour yard next to the boiler house (a shell; its gate is closed)."""
    b = new('HANGAR', 284.1, -208.5, 50, 110.3, 'Арочный ангар (соседний двор)')
    hw, L, H = 7.15, 15.2, 9.6
    n = 20
    A = [(-hw * math.cos(math.pi * i / n), H * math.sin(math.pi * i / n) ** .8) for i in range(n + 1)]
    for (x0, z0), (x1, z1) in zip(A, A[1:]): b.poly([(x0, -L, z0), (x1, -L, z1), (x1, L, z1), (x0, L, z0)], 'sheet_grey', (z1 - z0 if x0 < 0 else z1 - z0, 0, x1 - x0) if True else None, smooth=True)
    for y, s in ((-L, -1), (L, 1)):
        b.poly([(x, y, z) for x, z in A], 'sheet_old', (0, s, 0)); b.box(-7.2, 7.2, *sorted((y, y + s * .05)), 0, 1.0, 'concrete')
    b.box(-1.9, 1.9, L, L + .08, .1, 4.6, 'door_rust')
    b.box(-6.0, -1.0, -L - 5, -L, 0, 6.6, 'brick_white') ; b.box(-6.2, -.8, -L - 5.2, -L, 6.6, 6.75, 'felt')
    return b


# ------------------------------------------------------------------------- the water tower at Ķieģeļu iela and its hut

def water_tower():
    """x+ = the ladder. Laser scan: 22.6 m, the shaft has a diameter of 3.3 m, the tank 3.0 m."""
    b = new('VT2', 8.73, -403.1, -47, 103.2, 'Водонапорная башня, 22,6 м')
    R, r, zr, top = 1.66, 1.48, 15.7, 22.0
    N = 36
    b.rod((0, 0, -.6), (0, 0, .5), R + .06, 'plinth', N); 
    b.rod((0, 0, .5), (0, 0, zr), R, 'tower_conc', N, caps=False)
    b.rod((0, 0, zr), (0, 0, zr + .35), R + .12, 'slab', N); b.rod((0, 0, zr - .5), (0, 0, zr), R, 'slab', N, r1=R + .12, caps=False)
    b.rod((0, 0, zr + .35), (0, 0, top), r, 'wall_white', N, caps=False); b.rod((0, 0, top), (0, 0, top + .45), r + .03, 'wall_white', N, r1=.25)
    for z in (17.4, 19.0, 20.6): b.rod((0, 0, z), (0, 0, z + .03), r + .012, 'metal_grey', N, caps=False)
    b.rail([(r * math.cos(t) * .97, r * math.sin(t) * .97, top) for t in [2 * math.pi * i / 14 for i in range(1, 14)]], .75, 'steel_rust', 2, .7, .014)
    b.rod((0, 0, top + .4), (0, 0, top + 1.0), .03, 'metal_dark', 6); b.rod((-.5, .3, top + .2), (-.5, .3, top + 1.5), .012, 'metal_dark', 5)
    b.ladder(r + .22, 0, .3, top + .9, 1, 0, cage_from=4.4, title='Наружная лестница на бак'); b.ladders[-1].update(z0=0.0, z1=top + .12)     # the owner asked for it
    for z in (3, 5.4, 7.8, 10.2, 12.6, 15): [b.beam((R - .02, s, z), (r + .42, s, z), .04, .03, 'steel_rust') for s in (-.22, .22)]
    for t in (.6,):                                               # the door of the shaft, to the hut
        a = math.radians(150); u = (math.cos(a), math.sin(a)); 
        p = lambda s, d, z: (u[0] * d - u[1] * s, u[1] * d + u[0] * s, z)
        b.poly([p(-.42, R + .03, .5), p(.42, R + .03, .5), p(.42, R + .03, 2.3), p(-.42, R + .03, 2.3)], 'door_steel', (*u, 0))
        for s0, s1, z0, z1 in ((-.5, -.42, .5, 2.38), (.42, .5, .5, 2.38), (-.5, .5, 2.3, 2.38)): b.poly([p(s0, R + .05, z0), p(s1, R + .05, z0), p(s1, R + .05, z1), p(s0, R + .05, z1)], 'frame', (*u, 0))
    h = new('VT2H', 1.2, -399.3, 15, 103.25, 'Насосная будка у башни')
    w, l = 1.45, 2.0
    for y, s in ((-l + .1, -1), (l - .1, 1)): h.wall('x', y, .2, -w, w, -.4, 2.35, *(('plaster_hut', 'whitewash') if s < 0 else ('whitewash', 'plaster_hut')), [(-.45, .45, .1, 2.05)] if s < 0 else [], edge='plaster_hut')
    for x, s in ((-w + .1, -1), (w - .1, 1)): h.wall('y', x, .2, -l + .2, l - .2, -.4, 2.35, *(('plaster_hut', 'whitewash') if s < 0 else ('whitewash', 'plaster_hut')), edge='plaster_hut', ends=False)
    for y, s in ((-l, -1), (l, 1)): h.poly([(-w, y, 2.35), (w, y, 2.35), (0, y, 3.2)], 'plaster_hut', (0, s, 0))
    for s in (-1, 1):
        for dz, sg in ((.05, 1), (0, -1)): h.poly([(0, -l - .3, 3.25 + dz), (0, l + .3, 3.25 + dz), (s * (w + .3), l + .3, 2.2 + dz), (s * (w + .3), -l - .3, 2.2 + dz)], 'sheet_red', (s * .3, 0, sg))
    h.door('x', -l + .1, -.45, .45, .1, 2.05, 'lo', -1, 'plaster_hut', 'entrance', open=70); h.room('Насосная', -w + .2, -l + .2, w - .2, l - .2, .1, 2.35, 'conc_floor'); h.lamp(0, 0, 2.35, 'Насосная', 'bulb', 40)
    h.apron('x', -.45, .45, -l, -1, .1)
    h.rects, h.zones, h.floors = [(-w, -l, w, l, 2.35)], [(-w, -l, w, l, [], .1)], [.1]
    h.rod((-.6, .8, .1), (-.6, .8, 1.5), .3, 'boiler', 14); h.rod((-.6, .8, 1.3), (1.2, .8, 1.3), .05, 'pipe_blue', 8)
    return b


# ----------------------------------------------------------------------------------------------- the shelter and the court

def bunker():
    """The stair head and the mound by the laser scan and Street View; the rooms under the mound are a design. x+ = game x,
    y+ = to the asphalt court. The mound: game x 38..70, z -356..-347, its top 1.3 m above the ground."""
    b = new('BUNKER', 53.5, -351.0, 0, 107.8, 'Бункер — вход и убежище под насыпью')
    sx0, sx1, yo, ys = -15.4, -13.6, 9.0, 3.2                     # the stair: inner width, its mouth and its foot
    fz, c = -2.4, -.1
    n = 14
    r = (0.05 - fz) / n; t = (yo - .9 - ys) / (n - 1)
    b.box(sx0 - .1, sx1 + .1, yo - .9, yo + .5, -.3, .05, 'conc_floor')
    b.ramp('y', sx0, sx1, ys - t, fz, yo - .9, .05); b.apron('x', sx0 - .1, sx1 + .1, yo + .5, 1, .05); b.soft += 1
    for i in range(n):
        y = yo - .9 - t * i; b.box(sx0, sx1, y - t if i < n - 1 else y - .02, y, .05 - r * (i + 1) - .3, .05 - r * (i + 1), 'conc_floor')
    b.soft -= 1
    rf = lambda y: 2.2 - (yo - y) * .285                             # the sloping roof of the stair head
    for x, s in ((sx0 - .12, -1), (sx1 + .12, 1)):
        for d, q in ((s * .12, s), (-s * .12, -s)):
            b.poly([(x + d, yo, -.4), (x + d, yo, rf(yo)), (x + d, ys - .3, rf(ys - .3)), (x + d, ys - .3, fz), (x + d, ys, fz), (x + d, yo - 1.0, -.4)], 'brick_red' if q == s else 'concrete', (q, 0, 0))
            b.poly([(x + d, ys - .3, -.1), (x + d, ys - .3, rf(ys - .3)), (x + d, 1.4, rf(1.4)), (x + d, 1.4, -.1)], 'brick_red' if q == s else 'concrete', (q, 0, 0))      # over the lock
        a = sorted((x - .12, x + .12)); b.poly([(a[0], yo, -.4), (a[1], yo, -.4), (a[1], yo, rf(yo)), (a[0], yo, rf(yo))], 'brick_red', (0, 1, 0))
    for dz, sg, m in ((.12, 1, 'slab'), (0, -1, 'concrete')): b.poly([(sx0 - .45, yo + .35, rf(yo + .35) + dz), (sx1 + .45, yo + .35, rf(yo + .35) + dz), (sx1 + .45, 1.2, rf(1.2) + dz), (sx0 - .45, 1.2, rf(1.2) + dz)], m, (0, 0, sg))
    for x, s in ((sx0 - .45, -1), (sx1 + .45, 1)): b.poly([(x, yo + .35, rf(yo + .35)), (x, yo + .35, rf(yo + .35) + .12), (x, 1.2, rf(1.2) + .12), (x, 1.2, rf(1.2))], 'slab', (s, 0, 0))
    b.poly([(sx0 - .45, yo + .35, rf(yo + .35)), (sx1 + .45, yo + .35, rf(yo + .35)), (sx1 + .45, yo + .35, rf(yo + .35) + .12), (sx0 - .45, yo + .35, rf(yo + .35) + .12)], 'slab', (0, 1, 0))
    b.door('x', yo - .15, sx0, sx1 - .85, .06, 1.95, 'lo', 1, 'door_rust', 'entrance', open=95); b.door('x', yo - .15, sx0 + .95, sx1, .06, 1.95, 'hi', 1, 'door_rust', 'entrance', open=95)
    # the shelter: a lock with 2 blast doors, a corridor along the mound, 4 rooms
    W = 'whitewash'
    X0, X1, Y0, Y1 = -15.5, 15.5, -3.6, 3.2
    b.wall('x', ys - .15, .3, X0 + .3, X1 - .3, fz, c, W, 'concrete', [(sx0 + .4, sx1 - .4, fz, fz + 1.9)], ends=False)
    b.wall('x', Y0 - .15, .3, X0, X1, fz, c, 'concrete', W, ends=False); b.wall('y', X0 + .15, .3, Y0, Y1, fz, c, 'concrete', W, ends=False); b.wall('y', X1 - .15, .3, Y0, Y1, fz, c, W, 'concrete', ends=False)
    b.door('x', ys - .15, sx0 + .4, sx1 - .4, fz, fz + 1.9, 'lo', 1, 'door_steel', 'blast', open=85, t=.12)
    b.wall('y', -12.9, .3, .2, ys - .3, fz, c, W, W, [(.9, 1.8, fz, fz + 1.9)], ends=False); b.door('y', -12.9, .9, 1.8, fz, fz + 1.9, 'lo', 1, 'door_steel', 'blast', open=85, t=.12)
    b.wall('x', .1, .2, X0 + .3, X1 - .3, fz, c, W, 'paint_green', [(-9.6, -8.7, fz, fz + 1.95), (-1.6, -.7, fz, fz + 1.95), (6.0, 6.9, fz, fz + 1.95), (11.6, 12.4, fz, fz + 1.95)], ends=False)
    for n2, (a, e) in enumerate(((-9.6, -8.7), (-1.6, -.7), (6.0, 6.9), (11.6, 12.4))): b.door('x', .1, a, e, fz, fz + 1.95, 'lo', -1, 'door_steel' if n2 % 3 else 'door_green', open=75, casing=.2)
    for x in (-5.0, 3.2, 10.6): b.wall('y', x, .2, Y0, 0, fz, c, W, W, ends=False)
    y1 = ys - .3
    for nm, x0, x1, ya, yb in (('Тамбур-шлюз', X0 + .3, -13.05, .2, y1), ('Коридор', -12.75, X1 - .3, .2, y1), ('Отсек с нарами', X0 + .3, -5.1, Y0, 0), ('Командный пункт', -4.9, 3.1, Y0, 0), ('Фильтровентиляционная', 3.3, 10.5, Y0, 0), ('Санузел и запас воды', 10.7, X1 - .3, Y0, 0)):
        b.room(nm, x0, ya, x1, yb, fz, c, 'conc_floor', W)
        for q in ([(x0 + x1) / 2] if x1 - x0 < 9 else [x0 + (x1 - x0) * k / 4 for k in (.5, 1.5, 2.5, 3.5)] if nm == 'Коридор' else [x0 + (x1 - x0) * k for k in (.28, .75)]): b.lamp(q, (ya + yb) / 2, c, nm, 'tablet', 35)
    b.switches += [dict(x=-12.75, y=2.2, z=fz + 1.4, n=[1, 0], room='*')]             # one switch for the shelter
    b.lamp((sx0 + sx1) / 2, 5.6, rf(5.6), 'Лестница', 'bulb', 35)
    b.rooms.append(dict(name='Лестница', flat='', rect=[sx0, ys - .3, sx1, yo - .15], z=[fz, 2.0], area=10.0))
    b.rects, b.zones, b.floors = [(X0, Y0 - .3, X1, ys, c), (sx0 - .4, 1.2, sx1 + .4, yo + .3, .3)], [(X0, Y0 - .3, X1, yo + .3, [], .1)], [fz]
    for x in (-14.6, -12.4, -8.0): 
        for z in (.45, 1.25): b.box(x - .9 + .9, x + 1.8, Y0 + .02, Y0 + .75, fz + z - .04, fz + z, 'wood')
        for q in (x + .03, x + 1.77): b.box(q - .03, q + .03, Y0 + .69, Y0 + .75, fz, fz + 1.7, 'wood')
    table(b, -3.4, -1.2, -2.6, -1.6, fz); chair(b, -2.3, -3.0, fz, -1); b.box(-4.85, -4.8, -2.8, -.9, fz + .9, fz + 1.9, 'paper'); b.box(2.5, 3.05, -3.4, -1.6, fz, fz + 1.8, 'metal_grey')
    for x in (4.6, 6.2, 7.8): b.rod((x, -2.9, fz), (x, -2.9, fz + 1.2), .3, 'boiler', 16)
    b.rod((4.2, -2.9, fz + 1.6), (9.6, -2.9, fz + 1.6), .14, 'pipe_green', 12); b.rod((9.4, -2.2, fz + .4), (9.9, -2.2, fz + .4), .35, 'pipe_red', 14); b.rod((-12.6, 2.7, c - .2), (X1 - .4, 2.7, c - .2), .11, 'pipe_green', 12)
    for x in (12.0, 13.6): b.rod((x, -3.0, fz), (x, -3.0, fz + 1.6), .5, 'boiler', 16)
    toilet(b, 14.7, -1.6, fz, -1, 0); b.box(X1 - 1.3, X1 - .3, .25, 1.0, fz, fz + .5, 'wood')
    b.rod((9.5, -1.0, c), (9.5, -1.0, 2.3), .12, 'steel_rust', 10); b.rod((9.5, -1.0, 2.2), (9.5, -1.0, 2.5), .22, 'steel_rust', 10); b.rod((-2, -1.0, c), (-2, -1.0, 2.1), .1, 'steel_rust', 10); b.rod((-2, -1.0, 2.05), (-2, -1.0, 2.3), .19, 'steel_rust', 10)
    b.box(X0, X1, Y0, Y1, c, c + .1, 'concrete', skip='b')
    # the climbing frame at the road (Street View 2011): an oval frame of pipes on struts
    e = [(-12.0 + 1.7 * math.cos(t), 19 + 1.0 * math.cos(t) * .6, 1.55 + 1.15 * math.sin(t)) for t in [2 * math.pi * i / 20 for i in range(21)]]
    for p, q in zip(e, e[1:]): b.rod(p, q, .025, 'steel_rust', 6)
    for i in range(0, 10, 2): b.rod(e[i], e[20 - i], .016, 'steel_rust', 5)
    b.rod((-12, 19, 1.5), (-10.4, 20.4, 0), .025, 'steel_rust', 6); b.rod((-12, 19, 1.5), (-13.6, 20.4, 0), .025, 'steel_rust', 6)
    return b


# ------------------------------------------------------------------------------------------------------------- Augustplatz

def august():
    """The ruin of the manor stable (boulders and red brick) with its sand court, and the building behind it. y- = the
    court and Jubilejas iela, x+ = to the boiler house."""
    b = new('AUG', 166.43, -230.75, -15.25, 109.85, 'Augustplatz — руины конюшни имения и павильон')
    X, Y = 9.57, 3.84
    zr = lambda y: 4.85 - (y + Y) * (4.85 - 3.35) / (2 * Y)
    dc = [(-7.0, -6.0), (3.2, 4.2)]; ww = [(-4.6, -3.6), (-3.2, -2.2), (-.6, .4), (6.2, 7.2)]
    b.wall('x', -Y + .2, .4, -X, X, -.5, 4.7, 'plaster_pale', 'paint_office', [(a, c, .1, 2.2) for a, c in dc] + [(a, c, 1.1, 2.5) for a, c in ww], edge='plaster_pale')
    for a, c in ww: b.window('x', -Y + .2, .4, a, c, 1.1, 2.5, -1, 2, 'frame_dark')
    for k, (a, c) in enumerate(dc): b.door('x', -Y + .15, a, c, .1, 2.2, 'lo', -1, 'door_brown', 'entrance', open=80 if k == 0 else 0)
    for x in (-8.2, -1.4, 1.6, 8.4): b.box(x - .35, x + .35, -Y - .15, -Y, -.3, 3.9, 'boulder')
    b.wall('x', Y - .2, .4, -X, X, -.5, 3.3, 'paint_office', 'plaster_pale', edge='plaster_pale')
    for s in (-1, 1):
        x = s * (X - .2); hs = [(-.45, .45, .1, 2.15)] if s < 0 else []
        b.wall('y', x, .4, -Y + .4, Y - .4, -.5, 3.3, *(('plaster_pale', 'paint_office') if s < 0 else ('paint_office', 'plaster_pale')), hs, edge='plaster_pale', ends=False)
        for d, n in ((s * X, s), (s * (X - .4), -s)): b.poly([(d, -Y, 3.3), (d, Y, 3.3), (d, Y, zr(Y)), (d, -Y, zr(-Y))], 'plaster_pale', (n, 0, 0))
    b.door('y', -X + .2, -.45, .45, .1, 2.15, 'lo', 1, open=80, casing=.4)
    for dz, sg, m in ((.12, 1, 'slate'), (0, -1, 'wood_grey')): b.poly([(-X - .3, -Y - .45, zr(-Y - .45) + dz), (X + .3, -Y - .45, zr(-Y - .45) + dz), (X + .3, Y + .4, zr(Y + .4) + dz), (-X - .3, Y + .4, zr(Y + .4) + dz)], m, (0, 0, sg))
    b.box(-X - .3, X + .3, -Y - .47, -Y - .45, zr(-Y) - .05, zr(-Y) + .22, 'white')
    b.wall('y', 1.9, .15, -Y + .4, Y - .4, .1, 3.2, 'paint_office', 'paint_office', [(-.5, .4, .1, 2.15)], ends=False); b.door('y', 1.9, -.5, .4, .1, 2.15, 'lo', 1, open=70, casing=.15)
    b.room('Кафе «Skursteņkūkas»', -X + .4, -Y + .4, 1.825, Y - .4, .1, 3.2, 'tile_floor'); b.room('Экспозиция имения', 1.975, -Y + .4, X - .4, Y - .4, .1, 3.2, 'parquet')
    for x in (-6.5, -2, 5.5): b.lamp(x, 0, 3.2, 'Павильон', 'shade', 60, (-5.8, -Y + .4, 0, 1, .1) if x == -6.5 else (2.0, .7, 1, 0, .1) if x == 5.5 else None)
    for x in (-5.4, -2.6): table(b, x - .5, x + .5, -.5, .5, .1); chair(b, x, .9, .1); chair(b, x, -.9, .1, -1)
    b.box(-.6, .1, .2, 3.2, .1, 1.15, 'furn'); b.box(.9, 1.7, 1.2, 3.2, .1, 1.0, 'enamel'); table(b, 4.2, 7.0, 1.6, 2.4, .1); [b.box(x, x + .9, 3.4, 3.43, 1.3, 2.1, 'paper') for x in (2.6, 4.2, 5.8, 7.4)]
    # the wing with the brown roof
    wx0, wx1, wy0, wy1 = -16.6, -X - .02, -3.1, 4.5
    for y, s in ((wy0 + .15, -1), (wy1 - .15, 1)): b.wall('x', y, .3, wx0, wx1, -.5, 3.0, *(('plaster_pale', 'paint_office') if s < 0 else ('paint_office', 'plaster_pale')), [(-15.4, -14.2, 1.1, 2.4), (-12.6, -11.4, 1.1, 2.4)] if s < 0 else [], edge='plaster_pale')
    for a in (-15.4, -12.6): b.window('x', wy0 + .15, .3, a, a + 1.2, 1.1, 2.4, -1, 2, 'frame_dark')
    b.wall('y', wx0 + .15, .3, wy0 + .3, wy1 - .3, -.5, 3.0, 'plaster_pale', 'paint_office', edge='plaster_pale', ends=False); b.room('Кухня', wx0 + .3, wy0 + .3, wx1, wy1 - .3, .1, 2.9, 'tile_floor'); b.lamp(-13, .7, 2.9, 'Кухня', 'tube', 50)
    stove(b, -16.0, 3.7, .1); basin(b, -15.4, -14.6, 3.5, 4.1, .1); table(b, -13.8, -11.8, .4, 1.2, .1, .85)
    b.hip(wx0, wx1, wy0, wy1, 3.05, 4.7, 'slate_brown', .35)
    b.rects, b.zones, b.floors = [(-X, -Y, X, Y, 3.3), (wx0, wy0, wx1, wy1, 3.0)], [(wx0, -Y, X, wy1, [], .1)], [.1]
    # the ruin: a rectangle of 27.8 x 10.6 m; segments (from, to, height at both ends)
    x0, x1, yn, ys, t = -9.0, 18.8, -14.7, -4.1, .75
    def rough(along, c, a, e, ha, he, holes=(), quoin=True):
        n = max(1, round((e - a) / .55))
        import random
        rnd = random.Random(f'{along}{c}{a}')
        for i in range(n):
            u, w = a + (e - a) * i / n, a + (e - a) * (i + 1) / n; h = ha + (he - ha) * (i + .5) / n + rnd.uniform(-.16, .16)
            m = 'boulder'
            z = -.4
            for lo, hi in [(z, h)] if not any(q[0] < (u + w) / 2 < q[1] for q in holes) else [(z, holes[0][2]), (holes[0][3], h)]:
                r = (u, w, c - t / 2, c + t / 2) if along == 'x' else (c - t / 2, c + t / 2, u, w)
                b.box(*r, lo, hi, m)
            if quoin and i in (0, n - 1):                              # the brick corners, toothed
                for q in range(int((h - .15) / .3)):
                    k = .24 if q % 2 else .36; v0, v1 = (u - .02, u + k) if i == 0 else (w - k, w + .02)
                    r = (v0, v1, c - t / 2 - .02, c + t / 2 + .02) if along == 'x' else (c - t / 2 - .02, c + t / 2 + .02, v0, v1)
                    b.box(*r, -.1 + .3 * q, .2 + .3 * q, 'brick_red')
    rough('y', x1 - t / 2, yn, -11.2, 4.6, 4.2); rough('y', x1 - t / 2, -6.6, ys, 3.6, 3.7)          # south-east end with the lintel beams
    for z in (2.9, 3.35): b.beam((x1 - .4, -11.3, z), (x1 - .4, -6.5, z), .5, .3, 'concrete')
    rough('x', yn + t / 2, 15.0, x1, 4.2, 4.7); rough('x', yn + t / 2, 12.3, 15.0, 1.1, 1.2, quoin=False); rough('x', yn + t / 2, 10.6, 12.3, 3.3, 3.5); rough('x', yn + t / 2, 6.8, 10.6, .8, .9, quoin=False)
    rough('x', yn + t / 2, 5.3, 6.8, 3.0, 2.8); rough('x', yn + t / 2, 1.2, 2.4, 1.7, 1.2, quoin=False); rough('x', yn + t / 2, -5.6, .2, 1.5, 1.8, quoin=False); rough('x', yn + t / 2, x0, -7.0, 1.6, 1.3, quoin=False)
    rough('y', x0 + t / 2, yn, -10.0, 1.4, 1.1, quoin=False); rough('y', x0 + t / 2, -6.5, ys, 1.8, 2.6); rough('x', ys - t / 2 + .3, 9.7, x1, 2.4, 3.6)
    b.poly([(x0, yn, .03), (x1, yn, .03), (x1, -Y, .03), (x0, -Y, .03)], 'sand', (0, 0, 1)); b.box(-6.8, -2.6, -8.4, -5.2, .03, .06, 'ivy')
    for x in (4, 8, 12): table(b, x - .9, x + .9, -9.0, -8.2, .03, .75, 'wood'); [b.box(x - .9, x + .9, y, y + .28, .42, .47, 'wood') for y in (-9.6, -7.9)]
    b.box(8.0, 18.0, yn - .7, yn - .02, 0, 1.0, 'ivy')                             # ivy on the low wall
    return b


def august_fence(ground):
    BASE = kv_lib.BASE
    b = new('AUGF', 0, 0, 0, BASE, 'Забор Augustplatz: зелёная сетка с калиткой')
    pts = [(181.2, -250.6), (172, -252.5), (160.5, -259.8), (157.4, -261.2)]
    gz = lambda x, y: ground(x, y) - BASE
    fence(b, pts, 1.45, 'mesh_green', 'post_green', 2.5, ground=gz); fence(b, [(155.4, -262.2), (153, -262), (143, -255.5), (133, -243.5)], 1.45, 'mesh_green', 'post_green', 2.5, ground=gz)
    x, y = 156.4, -261.7; z = gz(x, y)
    for d in (-.85, .85): b.rod((x + d, y + d * .5, z - .3), (x + d, y + d * .5, z + 1.7), .04, 'post_green', 8)
    b.poly([(x - .8, y - .4, z + .1), (x + .8, y + .4, z + .1), (x + .8, y + .4, z + 1.5), (x - .8, y - .4, z + 1.5)], 'mesh_green', (.4, -.8, 0), [(0, 0), (4.5, 0), (4.5, 3.5), (0, 3.5)])
    for k in (.1, .8, 1.5): b.rod((x - .8, y - .4, z + k), (x + .8, y + .4, z + k), .02, 'post_green', 6)
    b.doors.append(dict(mesh=None, kind='gate', c=0, a=0, z=0, dir=1, swing=1, open=0, w=1.6, along='x'))
    return b


# ------------------------------------------------------------------------------------------------------------- the sheds

# the doors of the rows from x0 to x1, after the photos of 2011: S7 from its right end (three of the eight are behind the edge of the
# photo), S11 from its left end (the first three are behind trees). S7 is of white brick, S9 and S11 are of rose silicate brick
SHED_DOORS = dict(S7=('wood_grey', 'door_red', 'door_steel', 'door_green', 'door_brown', 'door_brown', 'wood_grey', 'door_red'),
                  S9=('door_red', 'door_steel', 'door_brown', 'door_red', 'door_green', 'door_red', 'door_steel', 'door_red'),
                  S11=('wood_grey', 'door_steel', 'door_brown', 'door_steel', 'door_green', 'door_green', 'door_brown'))


def sheds():
    def row(name, cx, cz, g, x0, x1, y0, y1, prof, side, n, title):
        """`prof`: (y, z) points of the roof; `side`: the y side with the doors. S9 is after the photos of 2011: rose silicate
        brick, the end to the street white, red gates among others, the roof on the walls with boards round its edge."""
        s9 = name == 'S9'; brick = 'brick_white' if name == 'S7' else 'brick_rose'; kinds = SHED_DOORS[name]
        b = new(name, cx, cz, 50 if name == 'S9' else 140, g, title)
        zt = lambda y: next(a[1] + (c[1] - a[1]) * (y - a[0]) / (c[0] - a[0]) for a, c in zip(prof, prof[1:]) if a[0] <= y <= c[0] + 1e-6)
        w = (x1 - x0) / n; ds = [(x0 + w * (i + .5) - .45, x0 + w * (i + .5) + .45, 0, 2.0) for i in range(n)]
        for y, s in ((y0 + .13, -1), (y1 - .13, 1)):
            h = min(zt(y0 if s < 0 else y1), zt(y0 + .26 if s < 0 else y1 - .26)) + .03; hs = ds if s == side else []
            b.wall('x', y, .26, x0, x1, -.4, h, *((brick, 'whitewash') if s < 0 else ('whitewash', brick)), hs, edge=brick)
            for d in hs: b.apron('x', d[0], d[1], y0 if s < 0 else y1, s, .03)
            for i, d in enumerate(hs): b.door('x', y, d[0], d[1], .03, 2.0, 'lo', s, kinds[i], 'shed', open=60 if i == 1 else 0)
        for x, s in ((x0, -1), (x1, 1)):
            for d, q in ((0, s), (s * -.26, -s)): b.poly([(x + d, y0, -.4), (x + d, y1, -.4)] + [(x + d, y, z + .03) for y, z in reversed(prof)], ('brick_white' if s9 and -b.f.P(x, 0, 0)[1] > cz else brick) if q == s else 'whitewash', (q, 0, 0))
        for i in range(1, n):
            x = x0 + w * i; b.poly([(x, y0 + .26, 0), (x, y1 - .26, 0)] + [(x, min(max(y, y0 + .26), y1 - .26), z - .1) for y, z in reversed(prof)], 'whitewash', (1, 0, 0)); b.poly([(x - .1, y0 + .26, 0), (x - .1, y1 - .26, 0)] + [(x - .1, min(max(y, y0 + .26), y1 - .26), z - .1) for y, z in reversed(prof)], 'whitewash', (-1, 0, 0))
        b.poly([(x0, y0, .03), (x1, y0, .03), (x1, y1, .03), (x0, y1, .03)], 'conc_floor', (0, 0, 1))
        P = [(y0 - .3, prof[0][1] - .3 * (prof[1][1] - prof[0][1]) / (prof[1][0] - prof[0][0]))] + prof[1:-1] + [(y1 + .3, prof[-1][1] + .3 * (prof[-1][1] - prof[-2][1]) / (prof[-1][0] - prof[-2][0]))]
        for a, c in zip(P, P[1:]):
            # the walls end inside the sheet; its edges are closed
            for x, s in ((x0 - .25, -1), (x1 + .25, 1)): b.poly([(x, a[0], a[1]), (x, c[0], c[1]), (x, c[0], c[1] + .06), (x, a[0], a[1] + .06)], 'slate', (s, 0, 0))
            for dz, sg, m in ((.06, 1, 'slate'), (0, -1, 'wood_grey')): b.poly([(x0 - .25, a[0], a[1] + dz), (x1 + .25, a[0], a[1] + dz), (x1 + .25, c[0], c[1] + dz), (x0 - .25, c[0], c[1] + dz)], m, (0, 0, sg))
        for q, s in ((P[0], -1), (P[-1], 1)): b.poly([(x0 - .25, q[0], q[1]), (x1 + .25, q[0], q[1]), (x1 + .25, q[0], q[1] + .06), (x0 - .25, q[0], q[1] + .06)], 'slate', (0, s, 0))
        if s9:
            with b.deco():
                for y, z, s in ((P[0][0], P[0][1], -1), (P[-1][0], P[-1][1], 1)): b.box(x0 - .27, x1 + .27, min(y, y + s * .03), max(y, y + s * .03), z - .13, z + .07, 'metal_grey')
                for x, s in ((x0 - .25, -1), (x1 + .25, 1)):
                    for a, c in zip(P, P[1:]):
                        for e, q, z1 in ((x + s * .03, s, .07), (x, -s, 0)): b.poly([(e, a[0], a[1] - .13), (e, c[0], c[1] - .13), (e, c[0], c[1] + z1), (e, a[0], a[1] + z1)], 'wood_grey', (q, 0, 0))
                        for z, q in ((.07, 1), (-.13, -1)): b.poly([(x, a[0], a[1] + z), (x + s * .03, a[0], a[1] + z), (x + s * .03, c[0], c[1] + z), (x, c[0], c[1] + z)], 'wood_grey', (0, 0, q))
                for i, d in enumerate(ds):                             # the bricks round the red gates have their paint
                    if kinds[i] == 'door_red':
                        for k in range(14):
                            t = .15 if k % 2 else .27
                            for lo, hi in ((d[0] - t, d[0]), (d[1], d[1] + t)): b.box(lo, hi, y1, y1 + .012, k * .1475, (k + 1) * .1475, 'brick_redpaint')
        b.lamp((x0 + x1) / 2 - w * .45, (y0 + y1) / 2, 2.4, 'Сарай', 'bulb', 40)
        b.rects, b.zones = [(x0, y0, x1, y1, 2.4)], [(x0, y0, x1, y1, [], .1)]
        for i in range(n): b.rooms.append(dict(name=f'Сарай {i + 1}', flat='', rect=[x0 + w * i, y0, x0 + w * (i + 1), y1], z=[0, 2.1 if s9 else 2.4], area=round(w * (y1 - y0), 1)))      # S9: the light of the rooms ends under the low eave, else its roof is dark there
        return b
    row('S9', 77.88, -223.39, 109.9, -9.75, 9.75, -4.0, 4.0, [(-4.0, 2.75), (-2.6, 3.5), (4.0, 2.55)], 1, 8, 'Сараи за домом 9 (1991)')
    row('S11', 111.37, -185.31, 110.7, -9.7, 9.7, -3.0, 3.0, [(-3.0, 3.7), (3.0, 2.5)], 1, 7, 'Сарай дома 11 (1991)')
    row('S7', 45.81, -264.39, 109.12, -10.75, 10.75, -3.05, 3.05, [(-3.05, 2.85), (3.05, 3.75)], -1, 8, 'Сарай дома 7 (1991)')


def build_all(ground, game_ground=None):
    """`ground` = the laser scan, `game_ground` = the ground of the game (its roads and platforms): the yards stand on it."""
    house('H11', 87.15, -178.70, 110.62, 'Kalkūnes iela 11 (1956)', 'Kalkūnes iela 11', yard='plaster_white')
    house('H9', 61.37, -209.22, 109.82, 'Kalkūnes iela 9 (1956)', 'Kalkūnes iela 9')
    house('H7', 34.24, -241.15, 109.72, 'Kalkūnes iela 7 (1956)', 'Kalkūnes iela 7', patch=True)
    youth(); shop(); boiler(); hangar(); water_tower(); bunker(); august(); august_fence(ground); sheds()
    build_yards.build(sys.modules[__name__], game_ground or ground)      # last: the numbers of the parts above stay
    build_selhoz.build(sys.modules[__name__], game_ground or ground)     # after the yards, for the same reason
    return OUT


if __name__ == '__main__':
    import kv_render
    kv_render.main(sys.modules[__name__])
