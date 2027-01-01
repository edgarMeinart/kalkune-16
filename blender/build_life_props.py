"""Build the yard props, clothes and papers of Kalkūni.

    blender -b --factory-startup -P blender/build_life_props.py -- build_life/life.glb [build_life]

The second path asks for six pictures. The script needs no input files.
Metres, Blender Z up, front -Y. In the GLB the same point is (x, z, -y).
All parts stand at the origin except the moving parts. Their positions put
them on the parent prop, but each is a root node. Turn the seat and drum
about local X. The clothes start at the line and hang down.
"""
import json
import math
import os
import struct
import sys
from math import cos, sin, pi, tau

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

SIZE = 2048
# Rectangles from the lower left. Keep four pixels round each picture for the mip maps.
TILES = {
    'stone': (0, 0, 768, 512), 'wood': (768, 0, 768, 256),
    'tar': (768, 256, 384, 256), 'rope': (1152, 256, 192, 256), 'water': (1344, 256, 192, 256),
    'gas': (1536, 0, 512, 768), 'grille': (0, 768, 512, 256), 'dial': (512, 768, 640, 256),
    'badge': (1152, 768, 256, 128), 'black': (1152, 896, 256, 128),
    'news': (0, 1536, 640, 512), 'photo': (640, 1536, 384, 288),
    'note': (1024, 1536, 512, 256), 'paper': (1024, 1792, 512, 256),
    'book': (1536, 1536, 400, 512), 'char': (1936, 1536, 112, 512),
}
for i, key in enumerate(('blue', 'yellow', 'zinc', 'iron')):
    TILES[key] = (384*i, 512, 384, 256)
for i, key in enumerate(('cream', 'wine', 'brass', 'silver', 'bone')):
    TILES[key] = (1408+128*i, 768, 128, 256)
for i, key in enumerate(('maple', 'birch', 'linden')):
    TILES[key] = (640+128*i, 1824, 128, 224)
CLOTH = ('sheet', 'towel', 'shirt', 'trousers', 'dress', 'vest')
for key, x, w in zip(CLOTH, (0, 448, 704, 1088, 1408, 1728), (448, 256, 384, 320, 320, 320)):
    TILES[key] = (x, 1024, w, 512)


def mix(a, b, t):
    return a + (b-a)*t


def sat(x):
    return np.clip(x, 0, 1)


def noise(rng, shape, nx, ny):
    """Value noise. The first and last columns meet on a round part."""
    h, w = shape
    x, y = np.linspace(0, nx, w, endpoint=False), np.linspace(0, ny, h, endpoint=False)[:, None]
    i, j = x.astype(int), y.astype(int)
    a, b = x-i, y-j
    f = rng.standard_normal((ny+1, nx+1))
    f[:, -1] = f[:, 0]
    return mix(mix(f[j, i], f[j, i+1], a), mix(f[j+1, i], f[j+1, i+1], a), b)


# Strokes on a 5 by 7 grid. A space lifts the pen.
GLYPH = dict(A='002640 1232', E='46060040 0333', F='000646 0333', V='062046',
             П='00064640', Р='00063645423202', О='103041453616050110', А='002640 1232',
             Н='0600 0343 4640', Т='0646 2620', Е='46060040 0333', Ь='06003041433202',
             Д='000111264641 014140', И='06004640', Я='401000 40461605041343 2300',
             З='051636454333 23334241301001', В='000636454433 033342413000',
             С='4536160501103041', К='0600 0346 1340', Л='0011264640', У='061343 46423010',
             М='0006234640', Б='4606003041423303', Г='000646', Ы='06002031322303 4640',
             **{'0':'103041453616050110', '1':'052620 1030', '2':'051636454433014040',
                '3':'0616462342313000', '4':'40460343', '5':'460603334241301001',
                '6':'4536160501103041423303', '7':'064610', '8':'1030414233130405163645443313020110',
                '9':'0110304545361605041343'})


class Paint:
    def __init__(self, x, y, base, rng):
        self.x, self.y, self.rng = x, y, rng
        self.rgb = np.full(x.shape+(3,), base, float)

    def dye(self, mask, col):
        self.rgb[:] = mix(self.rgb, col, sat(mask)[..., None])

    def line(self, a, b, r, col, strength=1):
        """End points and radius in fractions of the picture."""
        x, y = a
        dx, dy = b[0]-x, b[1]-y
        h, w = self.x.shape
        sl = np.s_[max(0, int((min(y, b[1])-r)*h)-2):max(0, int((max(y, b[1])+r)*h)+3),
                   max(0, int((min(x, b[0])-r)*w)-2):max(0, int((max(x, b[0])+r)*w)+3)]
        u, v = self.x[sl]-x, self.y[sl]-y
        t = sat((u*dx+v*dy)/(dx*dx+dy*dy+1e-12))
        ink = sat((r-np.hypot(u-dx*t, v-dy*t))*min(w, h)+.5)
        self.rgb[sl] = mix(self.rgb[sl], col, strength*ink[..., None])

    def text(self, word, x, y, w, h, col, r):
        for i, char in enumerate(word):
            for stroke in GLYPH.get(char, '').split():
                p = [(x+(i+.14+int(a)*.18)*w/len(word), y+int(b)*h/6)
                     for a, b in zip(stroke[::2], stroke[1::2])]
                for a, b in zip(p, p[1:]):
                    self.line(a, b, r, col)

    def writing(self, x, y, w, rows, step, ink, script=False):
        rng = self.rng
        for j in range(rows):
            u, end = x, x+w*rng.uniform(.72, 1)
            while u < end:
                a = u, y
                for _ in range(rng.integers(3, 10)):
                    u += step*rng.uniform(.12, .36)
                    b = (u, y+step*rng.uniform(-.07, .48))
                    if script:
                        self.line(a, b, .0019, ink, .85)
                        a = (u-step*.1, y+step*rng.uniform(-.11, .13))
                    else:
                        a = (u, y)
                    self.line(b, a, .0018, ink, rng.uniform(.45, .96))
                u += step*.42
            y -= step

    def picture(self, x0, y0, w, h):
        """A contact print. The house, birches and two people by a gate."""
        x, y = (self.x-x0)/w, (self.y-y0)/h
        def put(mask, grey):
            self.dye(mask & (x > 0) & (x < 1) & (y > 0) & (y < 1), (grey, grey, grey))
        def pen(a, b, r, grey):
            self.line((x0+a[0]*w, y0+a[1]*h), (x0+b[0]*w, y0+b[1]*h), w*r, (grey,)*3)
        put(y > 0, 190)
        put(y < .36+.019*np.sin(21*x), 117)
        for u, t in self.rng.uniform((0, .35), (1, .57), (115, 2)):
            put(((x-u)*1.3)**2+((y-.37)*.66)**2 < ((t-.36)*.38)**2, self.rng.integers(55, 94))
        put((abs(x-.56) < .24) & (abs(y-.43) < .15), 135)
        put((abs(x-.68) < .018) & (abs(y-.69) < .077), 65)
        put((y > .54) & (y < .72) & (x > .28+(y-.54)*.6) & (x < .84-(y-.54)*.7), 45)
        put((abs(x-.42) < .12) & (y < .72-1.42*abs(x-.42)) & (y > .31), 103)
        for u in (.37, .47, .61, .74):
            put((abs(x-u) < .034) & (abs(y-.435) < .076), 190)
            put((abs(x-u) < .027) & (abs(x-u) > .003) & (abs(y-.435) < .064), 45)
        for u in np.arange(.04, .97, .024):
            pen((u, .21), (u+.005, .36+self.rng.uniform(-.02, .02)), .007, 57)
        for u in (.13, .22, .9):
            pen((u, .18), (u-.042, .97), .014, 38)
            pen((u, .18), (u-.04, .92), .009, 177)
            for _ in range(35):
                v = self.rng.uniform(.53, .9)
                b = (np.clip(u+self.rng.uniform(-.21, .19), .02, .98), v+self.rng.uniform(-.08, .08))
                pen((u-.04*v, v-.11), b, .002, 44)
                pen(b, (b[0]+.01, b[1]-.04), .012, self.rng.integers(50, 141))
        for u, t in ((.46, .51), (.56, .45)):
            for s in (-1, 1):
                pen((u+s*.022, .11), (u+s*.011, .25), .012, 36)
                pen((u+s*.051, .24), (u+s*.03, t-.1), .012, 42)
            pen((u, .24), (u, t-.11), .036, 31)
            pen((u, t-.064), (u, t-.04), .029, 39)
            pen((u, t-.075), (u, t-.052), .019, 155)
            pen((u-.02, t-.092), (u, t-.14), .008, 178)


def documents(p, n, fine):
    x, y = p.x, p.y
    ink, pen = (57, 48, 41), (48, 62, 95)
    if n == 'photo':
        p.picture(.052, .085, .896, .85)
        p.rgb += 11*fine[..., None]+(6, 2, -6)
    if n == 'news':
        p.text('НОВОСТИ', .038, .835, .65, .115, ink, .009)
        for v in (.79, .801, .047, .965):
            p.line((.03, v), (.97, v), .002, ink)
        p.picture(.04, .45, .35, .29)
        p.writing(.73, .94, .22, 6, .021, ink)
        for i in range(5):
            u = .04+.19*i
            p.writing(u, .37 if i < 2 else .72, .161, 17 if i < 2 else 35, .019, ink)
            p.line((u, .405 if i < 2 else .753), (u+.15, .405 if i < 2 else .753), .009, ink)
        p.dye(np.exp(-abs(x-.5)*140)+np.exp(-abs(y-.5)*140), (155, 132, 103))
    if n == 'note':
        p.dye((y*11 % 1 < .04), (150, 164, 170))
        p.writing(.11, .899, .42, 1, .09, pen, True)
        p.writing(.07, .72, .84, 7, .09, pen, True)
    if n == 'book':
        p.dye(.38*np.exp(-abs(x-.048)*100)+.45*np.exp(-x*58), ink)
        for u in (.175, .184):
            for v in (u, 1-u):
                p.line((v, .41), (v, .83), .002, ink)
        for v in (.41, .419, .82, .83, .67, .605, .54, .475):
            p.line((.175, v), (.825, v), .002, ink)
        p.text('ТЕТРАДЬ', .244, .72, .512, .066, ink, .005)
        p.writing(.26, .612, .47, 2, .064, pen, True)
        for v in (.15, .85):
            p.line((.019, v), (.019, v+.045), .004, (174, 167, 130))


def panel(p, n, fine):
    x, y = p.x, p.y
    if n == 'dial':
        ivory = (250, 223, 150)
        for j, v in enumerate((.17, .46, .75)):
            p.line((.03, v), (.97, v), .005, ivory)
            for i in range(101):
                u = .04+.0092*i
                p.line((u, v), (u, v+(.08 if i % 5 == 0 else .036)), .0016, ivory)
            for i in range(10):
                p.text(str((i+1)*(1, 6, 10)[j]), .059+.092*i, v+.108, .05, .081, ivory, .0036)
        p.dye((x+.48*y) % .71 < .07, (92, 99, 86))
        p.dye(abs(x-.407) < .005, (255, 53, 24))
    if n == 'badge':
        p.text('VEFA', .065, .24, .87, .52, (251, 213, 135), .027)
    if n == 'gas':
        old = p.rgb.copy()
        p.text('ПРОПАН', .319, .537, .362, .083, (237, 225, 195), .0047)
        p.dye((abs(y-.579) < .002) | (fine > 1.65), old)



def fabric(p, n):
    x, y = p.x, p.y
    u, v = abs(x-.5), 1-y
    red, cream = (147, 47, 42), (223, 210, 178)
    if n in ('sheet', 'dress'):
        a, b = (x*8+np.floor(y*10)*.5) % 1-.5, (y*10) % 1-.5
        r = np.hypot(a, b)
        p.dye((a+b)**2*5+(a-.17)**2 < .016, (89, 128, 99))
        p.dye(r < .124+.04*np.cos(5*np.arctan2(b, a)), (190, 104, 93) if n == 'sheet' else cream)
        p.dye(r < .045, (195, 139, 62))
        if n == 'dress':
            p.dye((abs(v-.37) < .034) | (abs(y-.067) < .017), (119, 39, 43))
            p.dye((u < .32) & (v < .15-.6*u*u), cream)
    if n == 'towel':
        p.dye((abs(v-.5) > .419) & (abs(v-.5) < .465), red)
        p.dye(abs(abs(v-.5)-.4) < .005, red)
        return .14*np.sin(32*tau*x)*np.sin(62*tau*y)
    if n == 'shirt':
        for t in (x*8, y*9):
            p.dye(.61*(t % 1 < .48), (25, 45, 50))
            p.dye(.85*(abs(t % 1-.72) < .055), cream)
            p.dye(.7*(abs(t % 1-.21) < .022), (231, 153, 85))
        p.dye((u < .035) | ((v > .82) & (u < .18) & (v > .81+abs(u-.108))), (62, 53, 48))
        p.dye((u*u+((v*6) % 1/6-.083)**2 < .00014) & (v < .88), cream)
    if n == 'vest':
        p.dye(y*20 % 1 < .5, (37, 59, 85))
        p.dye((v < .29-2.8*u*u) | (u > .45), (34, 49, 66))
    if n == 'trousers':
        p.dye((v < .059) | (u > .467) | ((u < .035) & (v < .26)), (35, 54, 68))
        p.dye((abs(v-.5*u+.055) < .01) & (v > .06), (29, 46, 60))
        p.dye(((u-.26)**2+(v-.62)**2 < .017)*.22, (193, 184, 145))
        p.dye((abs(u-.32) < .023) & (v < .08), (76, 106, 123))
    return .024*np.sin(tau*x*101)*np.sin(tau*y*173)


BASE = dict(stone=(146, 142, 128), wood=(148, 106, 70), tar=(58, 57, 53), rope=(165, 133, 86),
            water=(20, 35, 34), gas=(174, 42, 30), blue=(44, 108, 143), yellow=(221, 155, 44),
            iron=(86, 73, 61), zinc=(161, 168, 164), silver=(206, 204, 194), brass=(212, 158, 77),
            black=(36, 31, 28), cream=(223, 204, 153), wine=(112, 30, 26), bone=(186, 153, 106),
            grille=(203, 184, 142), dial=(37, 50, 48), badge=(99, 31, 26), char=(42, 34, 27),
            sheet=(216, 212, 187), towel=(219, 211, 186), shirt=(167, 69, 49), trousers=(56, 83, 106),
            dress=(171, 67, 63), vest=(218, 210, 189), book=(118, 156, 125), maple=(166, 75, 24),
            birch=(195, 144, 38), linden=(161, 111, 32))


def tile(n, w, h, rng):
    y, x = np.indices((h, w), float)
    x, y = x/(w-1), y/(h-1)
    p = Paint(x, y, BASE.get(n, (219, 207, 176)), rng)
    def field(a, b):
        return noise(rng, (h, w), a, b)
    fine = rng.standard_normal(x.shape)
    cloud, grain, grit = field(6, 6), field(23, 24), field(93, 85)
    dirt = cloud*.5+grain*.28+grit*.14+fine*.08
    edge = np.minimum(x, 1-x)
    end = np.minimum(y, 1-y)
    border = np.exp(-50*np.minimum(edge, end))
    relief, rough, metal = .035*fine, .68, 0
    shade = 14*dirt+3*fine-15*border
    panel(p, n, fine)
    if n in ('blue', 'yellow', 'gas', 'zinc', 'iron', 'brass', 'silver', 'char'):
        scar = field(72, 9)
        wear = dirt+.19*fine+.27*scar+1.05*np.exp(-end*23)
        threshold = dict(iron=.18, zinc=1.55, silver=3, brass=1.87, char=1.1, blue=.66, yellow=.7, gas=.8).get(n, .99)
        if n == 'gas':
            wear += .63*np.exp(-abs(y-.24)*110)+.39*np.exp(-abs(y-.79)*90)
        rust = sat((wear-threshold)*6)
        p.dye(sat((wear-threshold+.35)*2)*.55, (119, 63, 31))
        p.dye(rust, (67, 42, 30))
        p.dye(rust*sat(grain+.7*grit), (167, 78, 35))
        if n in ('silver', 'brass', 'iron', 'zinc'):
            metal = 1-rust
        rough = .33+rust*.48+scar*.072
        relief = relief+.05*scar-.35*rust+.13*rust*fine
        if n == 'zinc':
            shade += np.round(grit*2)*6
        if n == 'char':
            rough = .87
    elif n == 'stone':
        pits = sat((-grit-.42*fine-1.04)*2)
        moss = sat((dirt+.24*fine+.56*np.exp(-end*10)-.55)*3)
        p.dye(moss, (79, 84, 48))
        p.dye(pits*.72, (51, 45, 40))
        shade += 12*field(82, 6)+13*fine
        relief = .22*grit+.18*fine-.33*pits+.25*moss
        rough = .94
    elif n in ('wood', 'bone'):
        knot = np.hypot((x-.3)*2.8, y-.54)
        wavy = y+.012*field(6, 22)+.078*np.exp(-knot*7)
        streak = field(6, 130)
        rings = np.sin(165*wavy+3*cloud)+.63*np.sin(406*wavy)
        crack = sat((-streak-1.24)*3)
        shade += 14*streak+7*rings-36*crack-48*np.exp(-knot*28)
        relief += .09*rings+.13*streak-.22*crack
        # years of rain: grey silver over the brown, black in the cracks
        if n == 'wood':
            p.dye(sat(.62+.3*cloud+.16*streak), (112, 106, 95))
            p.dye(crack*.7, (38, 33, 28))
            p.dye(sat((dirt-.5)*2)*.5, (70, 76, 50))
        else:
            p.dye(sat(cloud-.3)*.65, (133, 125, 108))
    elif n in ('tar', 'water'):
        rough = .13 if n == 'water' else .94
        if n == 'tar':
            shade += 13*fine
            relief += .19*fine
        else:
            relief = .08*field(16, 33)
    elif n == 'rope':
        twist = np.sin(tau*(18*x+20*y))
        relief += .23*twist
        shade += 24*twist
    elif n == 'grille':
        row = np.floor(29*y)
        d = np.hypot((x*66+row*.5) % 1-.5, (y*29) % 1-.5)
        holes = sat((.42-d)*8)
        relief = .14*np.cos(tau*y*29)-.65*holes
        p.dye(holes, (34, 26, 22))
        rough = .44
    elif n in ('cream', 'wine', 'dial', 'black', 'badge'):
        rough = .14 if n == 'dial' else .31
        shade *= .41
        relief *= .14
    elif n in CLOTH:
        relief += fabric(p, n)
        hem = np.exp(-abs(np.minimum(edge, end)-.018)*330)
        shade += 6*fine-37*hem+5*np.sin(tau*99*x)
        relief += .23*hem
        rough = .9
    elif n in ('maple', 'birch', 'linden'):
        u = abs(x-.5)
        vein = np.maximum(np.exp(-u*115), np.exp(-abs(((y-.53*u)*7) % 1-.5)*27))
        relief += .22*vein
        shade += 36*vein+19*dirt-56*sat(grit+.5*fine-1.1)-42*border
    else:
        documents(p, n, fine)
        shade -= 31*sat(dirt-.48)*(.34+np.exp(-end*9)+np.exp(-edge*9))
        relief *= .42
        rough = .39 if n == 'photo' else .81
    dy, dx = np.gradient(relief)
    normal = np.stack((-dx, -dy, np.ones_like(dx)), -1)
    normal /= np.linalg.norm(normal, axis=-1, keepdims=True)
    orm = np.stack((sat(.98+.4*relief-.06*border), np.clip(rough+.096*dirt, .09, 1), metal+0*x), -1)
    return sat((p.rgb+shade[..., None])/255), .5+.5*normal, orm


def materials():
    rng = np.random.default_rng(1967)
    maps = np.ones((3, SIZE, SIZE, 4), np.float32)
    for n, (x, y, w, h) in TILES.items():
        for dst, src in zip(maps, tile(n, w-8, h-8, rng)):
            dst[y:y+h, x:x+w, :3] = np.pad(src, ((4, 4), (4, 4), (0, 0)), mode='edge')
    images = []
    for pixels, key in zip(maps, ('base', 'normal', 'orm')):
        im = bpy.data.images.new('life_'+key, SIZE, SIZE, alpha=False)
        im.colorspace_settings.name = 'sRGB' if key == 'base' else 'Non-Color'
        im.pixels.foreach_set(pixels.ravel())
        im.pack()
        images.append(im)
    ao = bpy.data.node_groups.new('glTF Material Output', 'ShaderNodeTree')
    ao.interface.new_socket(name='Occlusion', in_out='INPUT', socket_type='NodeSocketFloat')
    result = []
    for key in ('life_props', 'life_cloth'):
        m = bpy.data.materials.new(key)
        m.use_backface_culling = key == 'life_props'
        nt = m.node_tree
        bs = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED')
        col, norm, orm = [nt.nodes.new('ShaderNodeTexImage') for _ in images]
        col.image, norm.image, orm.image = images
        normal = nt.nodes.new('ShaderNodeNormalMap')
        sep = nt.nodes.new('ShaderNodeSeparateColor')
        out = nt.nodes.new('ShaderNodeGroup')
        out.node_tree = ao
        for a, b in ((col.outputs[0], bs.inputs['Base Color']), (norm.outputs[0], normal.inputs['Color']),
                     (normal.outputs[0], bs.inputs['Normal']), (orm.outputs[0], sep.inputs[0]),
                     (sep.outputs['Red'], out.inputs[0]), (sep.outputs['Green'], bs.inputs['Roughness']),
                     (sep.outputs['Blue'], bs.inputs['Metallic'])):
            nt.links.new(a, b)
        result.append(m)
    return result



# ----------------------------------------------------------------------------- meshes

X, Y, Z = Vector((1, 0, 0)), Vector((0, 1, 0)), Vector((0, 0, 1))
UV = [(0, 0), (1, 0), (1, 1), (0, 1)]


class Part:
    def __init__(self, name, limit, pivot=(0, 0, 0), cloth=False):
        self.name, self.limit = name, limit
        self.pivot, self.cloth = Vector(pivot), cloth
        self.bm = bmesh.new()
        self.uv = self.bm.loops.layers.uv.new('UVMap')

    def verts(self, points):
        return [self.bm.verts.new(Vector(p)-self.pivot) for p in points]

    def face(self, vs, key, uv=UV, smooth=False):
        f = self.bm.faces.new(vs)
        f.smooth = smooth
        x, y, w, h = TILES[key]
        for loop, (u, v) in zip(f.loops, uv, strict=True):
            loop[self.uv].uv = ((x+4.5+u*(w-9))/SIZE, (y+4.5+v*(h-9))/SIZE)

    def skin(self, rows, key, close=False, smooth=True, turn=False, span=(0, 1), bands=None):
        """Join successive rows. A closed row has no second copy of point zero."""
        m = len(rows)-1
        n = len(rows[0])-int(not close)
        for j in range(m):
            for i in range(n):
                k = (i+1) % len(rows[j])
                low, high = bands[j] if bands else (mix(*span, j/m), mix(*span, (j+1)/m))
                uv = [((i+u)/n, mix(low, high, v)) for u, v in UV]
                if turn:
                    uv = [(v, u) for u, v in uv]
                self.face([rows[j][i], rows[j][k], rows[j+1][k], rows[j+1][i]], key, uv, smooth)
    def box(self, key, center, size, bevel=0, rot=None, radius=0, steps=3, front=None):
        """A board. Local X follows the grain. Local +Z has the picture."""
        a, b, c = np.array(size)*.5
        R = rot if rot is not None else Matrix.Identity(3)
        rows, caps = [], []
        for z, d in ([(-c, bevel), (-c+bevel, 0), (c-bevel, 0), (c, bevel)] if bevel else [(-c, 0), (c, 0)]):
            xy = []
            for i, (sx, sy) in enumerate(((1, 1), (-1, 1), (-1, -1), (1, -1))):
                if radius:
                    for j in range(steps+1):
                        t = (i+j/steps)*pi/2
                        xy.append((sx*(a-radius)+(radius-d)*cos(t), sy*(b-radius)+(radius-d)*sin(t)))
                else:
                    xy.append((sx*(a-d), sy*(b-d)))
            rows.append(self.verts(Vector(center)+R@Vector((x, y, z)) for x, y in xy))
            caps.append([(.5+x/(2*a), .5+y/(2*b)) for x, y in xy])
        if radius:
            self.skin(rows, key, True, False)
        else:
            for j, (lo, hi) in enumerate(zip(rows, rows[1:])):
                for i in range(4):
                    k = (i+1) % 4
                    uv = [(u, (j+v)/(len(rows)-1)) for u, v in UV]
                    self.face([lo[i], lo[k], hi[k], hi[i]], key, uv)
        self.face(rows[0][::-1], key, caps[0][::-1])
        self.face(rows[-1], front or key, caps[-1])

    def turn(self, key, center, section, n=16, axis=Z, closed=False, caps=True, span=(0, 1), grain=False, bands=None):
        """Turn a list of (distance along the axis, radius) round the axis."""
        axis = Vector(axis).normalized()
        a = (Y if abs(axis.y) < .9 else X)
        a = (a-axis*a.dot(axis)).normalized()
        b = axis.cross(a)
        circle = [(cos(tau*i/n), sin(tau*i/n)) for i in range(n)]
        rows = [self.verts(Vector(center)+axis*t+r*(x*a+y*b) for x, y in circle) for t, r in section]
        self.skin(rows+[rows[0]] if closed else rows, key, True, True, grain, span, bands)
        if caps and not closed:
            uv = [(.5+x*.49, .5+y*.49) for x, y in circle]
            self.face(rows[0][::-1], key, uv[::-1])
            self.face(rows[-1], key, uv)

    def rod(self, key, a, b, r, n=10, bevel=0):
        axis = Vector(b)-Vector(a)
        d = axis.length
        profile = [(0, r), (d, r)]
        if bevel:
            profile = [(0, r-bevel), (bevel, r), (d-bevel, r), (d, r-bevel)]
        self.turn(key, a, profile, n, axis)

    def pipe(self, key, points, r, n=6):
        """Bend a round tube through the points."""
        ps = [Vector(p) for p in points]
        dirs = [(b-a).normalized() for a, b in zip(ps, ps[1:])]
        a = dirs[0].orthogonal().normalized()
        rows = []
        uv = [(.5+.48*cos(tau*i/n), .5+.48*sin(tau*i/n)) for i in range(n)]
        for p, d, e in zip(ps, [dirs[0]]+dirs, dirs+[dirs[-1]]):
            axis = (d+e).normalized()
            b = axis.cross(a).normalized()
            a = b.cross(axis)
            rows.append(self.verts(p+2*r*((u-.5)*a+(v-.5)*b) for u, v in uv))
        self.skin(rows, key, True)
        self.face(rows[0][::-1], key, uv[::-1])
        self.face(rows[-1], key, uv)

    def done(self, mats):
        bm = self.bm
        bm.normal_update()
        for e in bm.edges:
            if e.is_manifold and e.calc_face_angle() > 1.18:
                e.smooth = False
        count = sum(len(f.verts)-2 for f in bm.faces)
        assert count <= self.limit, (self.name, count, self.limit)
        assert min(f.calc_area() for f in bm.faces) > 1e-11, self.name
        mesh = bpy.data.meshes.new(self.name)
        bm.to_mesh(mesh)
        bm.free()
        mesh.materials.append(mats[self.cloth])
        colors = mesh.color_attributes.new(name='COLOR_0', type='BYTE_COLOR', domain='POINT')
        colors.data.foreach_set('color', np.ones(len(mesh.vertices)*4, np.float32))
        mesh.color_attributes.active_color = colors
        mesh.update()
        ob = bpy.data.objects.new(self.name, mesh)
        ob.location = self.pivot
        bpy.context.scene.collection.objects.link(ob)
        pts = np.array([v.co+self.pivot for v in mesh.vertices])
        game = pts[:, [0, 2, 1]]*(1, 1, -1)
        print(f'{self.name:18} {count:5} tris   {game.min(0).round(5)} .. {game.max(0).round(5)}', flush=True)
        return ob


def rx(t):
    return Matrix.Rotation(t, 3, 'X')


def ry(t):
    return Matrix.Rotation(t, 3, 'Y')


def swing():
    f = Part('swing_frame', 1500)
    s = Part('swing_seat', 820, (0, 0, 2.2))
    f.rod('blue', (-.9, 0, 2.2), (.9, 0, 2.2), .044, 16, .005)
    for side in (-1, 1):
        x = .82*side
        for sign in (-1, 1):
            y = .76*sign
            f.turn('stone', (x, y, 0), [(0, .118), (.084, .108), (.099, .093)], 9)
            f.rod('blue', (x, y, .052), (x, 0, 2.2), .035, 12)
            f.rod('yellow', (x, y, .071), (x, y*.91, .265), .041)
            f.rod('yellow', (x, y*.14, 1.9), (x, 0, 2.2), .04)
            f.rod('blue', (x, y*.17, 1.84), (.57*side, 0, 2.2), .018, 8)
        f.rod('yellow', (x, -.418, 1.03), (x, .418, 1.03), .023)
        f.rod('yellow', (x-.054, 0, 2.2), (x+.054, 0, 2.2), .059, 12, .004)
        u = .315*side
        s.turn('iron', (u, 0, 2.2), [(-.039, .057), (.039, .057), (.039, .046), (-.039, .046)], 12, X, True)
        s.rod('yellow', (u, 0, 2.151), (u, 0, .403), .017, 10)
        s.rod('blue', (u, -.172, .404), (u, .167, .404), .019, 8)
        s.rod('blue', (u, .16, .408), (u, .202, .721), .016, 8)
        for v in (-.123, .123):
            s.rod('yellow', (u, 0, .695), (u, v, .409), .011, 7)
    for y in (-.122, 0, .122):
        s.box('wood', (0, y, .434), (.612, .117, .032), .005)
    for z in (.588, .716):
        y = .16+(z-.408)*.134
        s.rod('blue', (-.315, y, z), (.315, y, z), .016, 10)
    return f, s


def well():
    f = Part('well', 3500)
    d = Part('well_drum', 1100, (0, 0, 1.343))
    b = Part('well_bucket', 950, (-.138, .207, .89))
    # One continuous wall. The return down the shaft meets the water below grade.
    f.turn('stone', (0, 0, 0), [(-.39, .5), (.829, .5), (.85, .482), (.85, .427),
                                (.836, .41), (-.39, .41)], 40, closed=True,
           bands=[(0, .96), (.96, 1), (0, .18), (.18, .24), (1, 0), (.24, .38)])
    # the ground of the game is at 0: water below it would be hidden
    f.rod('water', (0, 0, .03), (0, 0, .06), .421, 40)
    for i, w in enumerate((.92, .88, .75, .52)):
        y = .063+.111*i
        f.box('wood', (0, y, .869), (w, .107, .042), .004)
        for side in (-1, 1):
            x = side*(w/2-.048)
            f.rod('iron', (x, y, .886), (x, y, .893), .009, 7)
    for side in (-1, 1):
        x = side*.535
        f.box('wood', (x, 0, 1.02), (2.04, .117, .114), .01, ry(pi/2))
        for z in (.21, .71):
            f.box('iron', (x, 0, z), (.127, .132, .055), .005)
            f.rod('zinc', (x, -.061, z), (x, -.078, z), .018, 6)
        f.rod('iron', (x-.076, 0, 1.343), (x+.076, 0, 1.343), .065, 12, .006)
        for sign in (-1, 1):
            f.box('wood', (x, sign*.291, 1.854), (.723, .08, .069), .005,
                  rx(-sign*.53)@Matrix.Rotation(pi/2, 3, 'Z'))
            f.box('wood', (x, sign*.18, 1.679), (.49, .059, .053), .004,
                  rx(sign*.69)@Matrix.Rotation(pi/2, 3, 'Z'))
        R = rx(-side*.53)
        f.box('wood', (0, side*.315, 1.894), (1.45, .725, .043), .005, R)
        f.box('tar', (0, side*.327, 1.919), (1.48, .74, .018), .004, R)
        f.box('wood', (0, side*.627, 1.692), (1.47, .046, .078), .004, R)
    f.rod('tar', (-.745, 0, 2.094), (.745, 0, 2.094), .034, 12)
    z = 1.343
    d.rod('iron', (-.637, 0, z), (.69, 0, z), .026, 12)
    d.turn('wood', (0, 0, z), [(-.434, .103), (-.423, .118), (.423, .118), (.434, .103)], 24, X, grain=True)
    for x in (-.39, .39):
        d.rod('iron', (x-.027, 0, z), (x+.027, 0, z), .123, 16)
    d.rod('rope', (-.194, 0, z), (.193, 0, z), .128, 24)
    for x in np.linspace(-.19, .19, 7):
        d.turn('rope', (x, 0, z), [(-.008, .124), (0, .136), (.008, .124)], 16, X, caps=False)
    d.rod('iron', (.668, 0, z), (.668, -.164, z-.164), .019)
    d.rod('iron', (.66, -.164, z-.164), (.859, -.164, z-.164), .012)
    d.rod('wood', (.695, -.164, z-.164), (.854, -.164, z-.164), .024, 10, .005)
    # Bucket with a rolled rim, a bottom and a bent wire bail.
    x, y, z = b.pivot
    b.turn('zinc', b.pivot, [(0, .09), (.012, .094), (.229, .131), (.233, .136),
                             (.242, .136), (.243, .126), (.022, .088)], 28)
    for dz, r in ((.034, .1), (.194, .128)):
        b.turn('zinc', (x, y, z+dz), [(-.006, r-.006), (0, r+.004), (.006, r-.003)], 24, caps=False)
    b.pipe('iron', [(x+.134*cos(t), y, z+.216+.171*sin(t)) for t in np.linspace(0, pi, 15)], .0048)
    for side in (-1, 1):
        b.rod('iron', (x+.121*side, y, z+.216), (x+.14*side, y, z+.216), .012, 8)
    b.pipe('rope', [(x-.04, y, z+.38), (x, y, z+.393), (x+.065, y+.01, z+.433),
                    (x+.131, y-.014, z+.446), (x+.193, y-.082, z+.479)], .011, 8)
    b.rod('rope', (x-.019, y, z+.387), (x+.017, y, z+.387), .019, 8)
    return f, d, b



def block():
    """A chopping block: the radio stands on it where no bench is near."""
    b = Part('block', 500)
    b.turn('wood', (0, 0, 0), [(-.03, .2), (.12, .19), (.3, .18), (.425, .185), (.437, .178)], 24)
    return b


def radio():
    f = Part('radio', 2070)
    a = Part('radio_antenna', 400, (-.111, .024, .17))
    d = Part('radio_dial', 2)
    R = rx(pi/2)
    def panel(key, x, y, z, w, h, depth, r, picture=None):
        f.box(key, (x, y, z), (w, h, depth), min(.0015, depth*.29), R, r, 3, picture)
    panel('wine', -.009, .008, .086, .257, .165, .074, .021)
    panel('brass', -.009, -.029, .086, .256, .164, .004, .02)
    panel('cream', -.009, -.033, .086, .254, .162, .012, .019)
    panel('wine', -.009, -.039, .086, .234, .14, .005, .012)
    panel('brass', -.009, -.042, .104, .224, .094, .003, .007, 'grille')
    panel('black', -.009, -.042, .037, .214, .03, .003, .004, 'dial')
    f.box('wine', (.069, -.044, .073), (.056, .019, .002), .00048, R, .003, 2, 'badge')
    d.face(d.verts([(x, -.044, z) for x, z in ((-.112, .024), (.094, .024), (.094, .05), (-.112, .05))]), 'dial')
    for x in (-.11, .092):
        f.box('black', (x, .003, .003), (.027, .054, .006), .001)
        f.rod('brass', (x, -.006, .164), (x, -.006, .19), .008, 10)
        f.box('wine', (x, -.006, .177), (.012, .023, .034), .002)
    f.box('wine', (-.009, -.006, .19), (.215, .024, .014), .003)
    f.box('cream', (-.009, -.006, .195), (.168, .018, .004), .001)
    for z, r in ((.049, .019), (.118, .026)):
        f.rod('black', (.116, .003, z), (.134, .003, z), r, 24, .002)
        f.rod('cream', (.132, .003, z), (.136, .003, z), r-.004, 20, .001)
        f.rod('brass', (.133, .003, z), (.139, .003, z), r*.42, 12)
    f.rod('black', (-.119, .024, .17), (-.103, .024, .17), .009, 12)
    for i, r in enumerate((.004, .0031, .0022)):
        v = Vector((-.41, .095, .907))
        start = a.pivot+v*(.074*i)
        a.rod('silver', start, start+v*.076, r, 10)
        a.rod('silver' if i < 2 else 'wine', start+v*.071, start+v*.079, r+.001, 10)
    return f, a, d


def tank(burst):
    f = Part('gas_bottle_burst' if burst else 'gas_bottle', 1500)
    # The split starts and stops in the shoulders. The two edges curl away
    # from each other. Keep the original U round the back of the bottle.
    section = [(.052, .073), (.087, .122), (.128, .145), (.172, .15), (.272, .15),
               (.395, .15), (.524, .15), (.66, .15), (.732, .15), (.78, .137),
               (.822, .096), (.842, .048)]
    n = 20 if burst else 32
    rows = []
    for j, (z, r) in enumerate(section):
        row = []
        for i in range(n+int(burst)):
            t = i*tau/n
            dent = .011*math.exp(-((z-.4)/.1)**2-((t-2.54)/.25)**2)
            dent += .007*math.exp(-((z-.66)/.085)**2-((t-3.63)/.32)**2)
            if burst:
                t += pi
            x, y, h = -(r-dent)*sin(t), (r-dent)*cos(t), z
            k, s = min(i, n-i), 1 if i < n/2 else -1
            if burst and k < 4 and 1 < j < 10:
                tear = (.023, .134, .073, .186, .095, .155, .12, .028)[j-2]
                bend = (1, .67, .26, .07)[k]
                x += s*bend*(.036+tear*.46)
                y -= bend*tear*(1.07 if s < 0 else .9)
                h += s*bend*.022*sin(j*9)
            row.append((x, y, h))
        rows.append(row)
    if burst:
        # Weld the unbroken ends. A second skin shows the soot inside.
        for j in (0, 1, 10, 11):
            rows[j][-1] = rows[j][0]
        layers = []
        for scale in (1, .972):
            grid = []
            for j, row in enumerate(rows):
                vs = f.verts((x*scale, y*scale, mix(.45, z, scale)) for x, y, z in row)
                if j in (0, 1, 10, 11):
                    f.bm.verts.remove(vs.pop())
                    vs.append(vs[0])
                grid.append(vs)
            layers.append(grid)
            for j, (lo, hi) in enumerate(zip(grid, grid[1:])):
                for i in range(n):
                    vs = [lo[i], lo[i+1], hi[i+1], hi[i]]
                    k = min(i, n-i-1)
                    key = 'char' if scale < 1 or (k < 2 and 1 <= j < 10) else 'iron' if k == 2 else 'gas'
                    uv = [((i+u)/n, (j+v)/11) for u, v in UV]
                    if scale < 1:
                        vs, uv = vs[::-1], uv[::-1]
                    f.face(vs, key, uv, k > 1)
        outer, inner = layers
        for i in (0, -1):
            for j in range(1, 10):
                vs = [outer[j][i], outer[j+1][i], inner[j+1][i], inner[j][i]]
                f.face(vs if i == 0 else vs[::-1], 'iron')
        for j in (0, -1):
            for i in range(n):
                vs = [outer[j][i], outer[j][i+1], inner[j][i+1], inner[j][i]]
                f.face(vs[::-1] if j == 0 else vs, 'char')
    else:
        grid = [f.verts(row) for row in rows]
        f.skin(grid, 'gas', True)
        uv = [(.5+.45*cos(i*tau/n), .26+.16*sin(i*tau/n)) for i in range(n)]
        f.face(grid[0][::-1], 'gas', uv[::-1])
        f.face(grid[-1], 'gas', uv)
    # A narrow strip of the red paint below the lettering.
    m = 12 if burst else 20
    f.turn('gas', (0, 0, 0), [(0, .13), (.014, .13), (.09, .12), (.09, .111), (0, .119)],
           m, closed=True, span=(0, .23))
    f.rod('iron', (0, 0, .827), (0, 0, .867), .055, m)
    f.turn('gas', (0, 0, 0), [(.851, .066), (.873, .066), (.873, .05), (.851, .05)],
           m, closed=True, span=(.81, 1))
    f.rod('brass', (0, 0, .857), (0, 0, .945), .022, 6)
    f.rod('brass', (0, 0, .91), (0, -.047, .91), .015, 8)
    f.rod('iron', (0, 0, .939), (0, 0, .96), .034, 10)
    if burst:
        R = ry(pi/2)@Matrix.Rotation(-.61, 3, 'Z')
        for v in f.bm.verts:
            v.co = R@(v.co-.48*Z)
        bottom = min(v.co.z for v in f.bm.verts)
        for v in f.bm.verts:
            v.co.z -= bottom
    return f


def laundry():
    post = Part('line_post', 400)
    post.rod('iron', (0, 0, 0), (0, 0, 2.077), .039, 12)
    post.rod('blue', (-.6, 0, 2.066), (.6, 0, 2.066), .034, 12, .004)
    for sign in (-1, 1):
        post.rod('iron', (0, 0, 1.777), (sign*.288, 0, 2.066), .018, 8)
    for x in (-.52, -.175, .175, .52):
        post.pipe('iron', [(x, -.019, 2.065), (x, -.071, 2.034), (x, -.098, 2.048),
                           (x, -.104, 2.077), (x, -.089, 2.088)], .007, 5)
    peg = Part('peg', 490)
    # Two tapered jaws round the spring.
    for s in (-1, 1):
        peg.box('bone', (0, s*.0047, .0375), (.074, .007, .01), .0011, rx(s*.054)@ry(-pi/2))
        peg.box('bone', (0, s*.002, .006), (.01, .003, .01), .0007)
        peg.pipe('iron', [(-s*.0056, 0, .032), (-s*.0056, s*.007, .049),
                          (-s*.0056, s*.0088, .052), (s*.003, s*.0088, .052)], .00085)
    peg.turn('zinc', (0, 0, .032), [(-.006, .004), (.006, .004), (.006, .002), (-.006, .002)], 12, X, True)
    return post, peg



def garment(n, w, h):
    """Keep 13 by 15 points, also at the fork of the trousers and the cuffs."""
    f = Part('cloth_'+n, 336, cloth=True)
    rows = []
    for j in range(15):
        v = j/14
        row = []
        for i in range(-6, 7):
            u = i/6
            a = abs(i)
            x, drop = u, v
            if n == 'trousers':
                # Pull the point between the legs up. Spread its neighbours
                # at the foot. Each leg retains five full columns.
                if i == 0:
                    drop = v*.325
                else:
                    x = math.copysign(abs(u)*(1-.11*v)+.095*v, i)
            elif n == 'shirt':
                t = max(0, (v-.54)/.46)
                # The outer two columns on each side turn into a sleeve.
                widths = (0, .13, .26, .4, .58, .815, 1)
                x = math.copysign(mix(abs(u)*.55, widths[a], t), i)
                drop = v*.588+t*(.412 if a >= 5 else (.04 if a == 4 else .099 if a else .054))
            elif n == 'dress':
                width = np.interp(v, [0, .15, .26, .32, .42, 1], [.57, .96, .91, .55, .52, 1])
                x *= width
                drop += max(0, 1-5*v)*max(0, .069-.18*abs(u))
            elif n == 'vest':
                x *= np.interp(v, [0, .19, .29, .45, 1], [.87, .83, 1, .95, 1])
                drop += max(0, 1-v*3)*max(0, .255-.439*abs(u))
            relief = (.014*sin(13*u+2*v)+.011*sin(9*u-3*v)+.009*sin(18*u+v))*v**.67
            row.append((x*w/2, relief*w, -drop*h))
        rows.append(f.verts(row))
    # Order from the bottom up, so the outside faces -Y.
    if n == 'trousers':
        for lo, hi in zip(rows[1:], rows):
            for i in range(12):
                vs = [lo[i], lo[i+1], hi[i+1], hi[i]]
                f.face(vs, n, [(.5+v.co.x/w, 1+v.co.z/h) for v in vs], True)
    else:
        f.skin(rows[::-1], n)
    return f


def stationery():
    letter = Part('letter', 170)
    letter.box('paper', (0, -.033, .0011), (.22, .094, .0022), .00045)
    letter.face(letter.verts([(-.11, .012, .001), (.11, .012, .001), (.026, .078, .001),
                              (-.026, .078, .001)]), 'paper')
    letter.box('paper', (.002, .028, .0031), (.192, .104, .002), .0004, front='note')
    # The folded sides and lower flap lie over the writing paper.
    for sign in (-1, 1):
        ps = [(-.109, -.079, .002), (-.008, -.047, .0057), (-.109, .014, .0045)]
        vs = letter.verts((x*sign, y, z) for x, y, z in ps)
        letter.face(vs if sign > 0 else vs[::-1], 'paper', UV[:3])
    letter.face(letter.verts([(-.11, -.08, .0036), (.11, -.08, .0036), (.027, -.025, .007),
                              (-.027, -.025, .007)]), 'paper')
    photo = Part('photo', 560, cloth=True)
    rows = []
    for j in range(15):
        row = []
        for i in range(21):
            x, y = (i-10)/20, (j-7)/14
            if i in (0, 20):
                x *= 1-.014*(j % 2)
            if j in (0, 14):
                y *= 1-.021*(i % 2)
            row.append((x*.13, y*.09, .013*x*x+.002*(x+y)**2))
        rows.append(photo.verts(row))
    photo.skin(rows, 'photo')
    book = Part('notebook', 160)
    book.box('book', (0, 0, .0008), (.17, .205, .0016), .00035)
    book.box('paper', (0, 0, .0028), (.168, .203, .003), .00042)
    book.box('book', (0, 0, .0049), (.17, .205, .0017), .00036)
    news = Part('newspaper', 380, cloth=True)
    rows = []
    for y in np.linspace(-1, 1, 11):
        row = []
        for x in np.linspace(-1, 1, 17):
            z = .008*(1-cos(x*5))+.041*(x*y)**4+.01*y*y*(1+x)
            row.append((.2*x, .145*y, z))
        rows.append(news.verts(row))
    news.skin(rows, 'news')
    return letter, photo, book, news


def leaf(n, length, outline):
    """A rib of five points with a fan of triangles on either side."""
    f = Part('leaf_'+n, 24, cloth=True)
    def point(u, v):
        return (length*u, length*(v-.5), length*(.15*abs(u)+.24*(v-.5)**2+.04*u*sin(17*v)))
    mid = f.verts(point(0, v) for v in (0, .17, .5, .76, 1))
    for sign in (-1, 1):
        vs = f.verts(point(sign*u, v) for u, v, k in outline)
        a, j = None, 0
        def tri(a, b, c):
            face = [a, b, c] if sign > 0 else [c, b, a]
            f.face(face, n, [(.5+v.co.x/length, .5+v.co.y/length) for v in face], True)
        for b, (_, _, k) in zip(vs, outline):
            if a is None:
                a = b
                continue
            while j < k:
                tri(mid[j], a, mid[j+1])
                j += 1
            tri(mid[j], a, b)
            a = b
        while j < 4:
            tri(mid[j], a, mid[j+1])
            j += 1
    return f



def pieces():
    yield from swing()
    yield from well()
    yield from radio()
    yield block()
    yield tank(False)
    yield tank(True)
    yield from laundry()
    for n, size in zip(CLOTH, ((1.5, 1.7), (.5, 1), (1.1, 1.23), (.56, 1.07), (.56, .73), (.51, .72))):
        yield garment(n, *size)
    yield from stationery()
    # Distance from the rib, height, index of the closest point on the rib.
    yield leaf('maple', .09, [(.014, .155, 0), (.34, .207, 1), (.245, .32, 1), (.478, .55, 2),
                              (.31, .534, 2), (.352, .729, 2), (.15, .601, 2), (.161, .826, 3), (.07, .784, 3)])
    yield leaf('birch', .05, [(.014, .16, 0), (.245, .286, 1), (.31, .42, 2), (.263, .476, 2),
                              (.296, .534, 2), (.17, .711, 3), (.18, .742, 3), (.072, .844, 3)])
    yield leaf('linden', .07, [(.015, .253, 0), (.151, .174, 1), (.28, .235, 1), (.365, .387, 2),
                               (.34, .571, 2), (.287, .632, 2), (.256, .708, 3), (.118, .796, 3)])


def export(path, props):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    ok = bpy.ops.export_scene.gltf(filepath=path, export_format='GLB', export_yup=True,
                                   export_animations=False, export_image_format='AUTO',
                                   export_vertex_color='ACTIVE', export_all_vertex_colors=True)
    assert 'FINISHED' in ok
    with open(path, 'rb') as src:
        head = src.read(20)
        doc = json.loads(src.read(struct.unpack_from('<I', head, 12)[0]))
    assert len(doc['nodes']) == len(doc['scenes'][0]['nodes']) == len(props)
    assert {node['name'] for node in doc['nodes']} == set(props)
    assert len(doc['images']) == 3 and all(i['mimeType'] == 'image/png' for i in doc['images'])
    assert len(doc['materials']) == 2
    for m in doc['materials']:
        assert m.get('doubleSided', False) == (m['name'] == 'life_cloth')
        assert m['occlusionTexture']['index'] == m['pbrMetallicRoughness']['metallicRoughnessTexture']['index']
    total = 0
    for mesh in doc['meshes']:
        p, = mesh['primitives']
        assert {'COLOR_0', 'NORMAL', 'TEXCOORD_0'} <= p['attributes'].keys()
        total += doc['accessors'][p['indices']]['count']//3
    print(f'{path}  {os.path.getsize(path):,} bytes, {len(props)} nodes, {total} triangles', flush=True)


# ----------------------------------------------------------------------------- pictures

def pictures(folder, props):
    os.makedirs(folder, exist_ok=True)
    sc = bpy.context.scene
    sc.render.engine = 'CYCLES'
    sc.cycles.device = 'CPU'
    sc.cycles.samples = 32
    sc.cycles.use_denoising = True
    sc.cycles.max_bounces = 4
    sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = 1400, 1000, 100
    sc.render.image_settings.file_format = 'PNG'
    sc.view_settings.look = 'AgX - Medium High Contrast'
    sky = next(node for node in sc.world.node_tree.nodes if node.type == 'BACKGROUND')
    sky.inputs[0].default_value = (.61, .71, .84, 1)
    sky.inputs[1].default_value = .83

    def link(data):
        ob = bpy.data.objects.new(data.name, data)
        sc.collection.objects.link(ob)
        return ob
    cam = link(bpy.data.cameras.new('camera'))
    sc.camera = cam
    cam.data.type = 'ORTHO'
    cam.data.clip_start = .001
    light = link(bpy.data.lights.new('cloud', 'AREA'))
    light.data.shape = 'DISK'
    light.data.color = (1, .9, .8)
    ground = bpy.data.meshes.new('floor')
    ground.from_pydata([(-60, -60, 0), (60, -60, 0), (60, 60, 0), (-60, 60, 0)], [], [(0, 1, 2, 3)])
    floor = link(ground)
    mat = bpy.data.materials.new('floor')
    bs = next(n for n in mat.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
    bs.inputs['Base Color'].default_value = (.112, .123, .108, 1)
    bs.inputs['Roughness'].default_value = .93
    ground.materials.append(mat)

    def shoot(name, names, view, ground_z=0):
        for key, ob in props.items():
            ob.hide_render = key not in names
        floor.location.z = ground_z-.0001
        bpy.context.view_layer.update()
        q = Vector(view).to_track_quat('Z', 'Y')
        pts = [q.inverted()@(props[key].matrix_world@v.co) for key in names for v in props[key].data.vertices]
        lo, hi = np.min(pts, axis=0), np.max(pts, axis=0)
        center = q@Vector((hi+lo)/2)
        width = 1.096*max(hi[0]-lo[0], (hi[1]-lo[1])*1.4)
        cam.data.ortho_scale = width
        cam.location = center+Vector(view).normalized()*width*2
        cam.rotation_euler = q.to_euler()
        light.location = center+Vector((-.71, -.88, 1.17))*width
        light.rotation_euler = (light.location-center).to_track_quat('Z', 'Y').to_euler()
        light.data.size = 1.72*width
        light.data.energy = 108*width**2
        sc.render.filepath = os.path.join(folder, name+'.png')
        bpy.ops.render.render(write_still=True)

    shoot('swing', ['swing_frame', 'swing_seat'], (.66, -1, .38))
    shoot('well', ['well', 'well_drum', 'well_bucket'], (.68, -1, .54), -.391)
    # Fold the aerial at its hinge to show the tuning scale at a larger size.
    props['radio_antenna'].rotation_euler.y = 1.73
    shoot('radio', ['radio', 'radio_antenna', 'radio_dial'], (.42, -1, .28))
    props['gas_bottle_burst'].location = (.71, -.21, 0)
    props['gas_bottle_burst'].rotation_euler.z = -.37
    shoot('gas', ['gas_bottle', 'gas_bottle_burst'], (.16, -1, .39))
    props['line_post'].location = (-1.88, 0, 0)
    for n, (x, z) in zip(CLOTH, ((-.97, 2.07), (.12, 2.07), (1.04, 2.07), (2, 2.07),
                                 (.27, .808), (1.12, .808))):
        props['cloth_'+n].location = (x, -.12, z)
    props['peg'].location = (-1.55, -.12, 2.048)
    shoot('laundry', ['line_post', 'peg']+['cloth_'+n for n in CLOTH], (.12, -1, .15))
    for key, x, y, angle in [('newspaper', -.144, .031, -.064), ('notebook', .172, -.112, -.09),
                             ('letter', .193, .103, .052), ('photo', -.036, -.181, .113),
                             ('leaf_maple', -.264, -.188, -.64), ('leaf_birch', -.164, -.174, .38),
                             ('leaf_linden', .315, -.142, .36)]:
        props[key].location = (x, y, 0)
        props[key].rotation_euler.z = angle
    shoot('papers', ['letter', 'photo', 'newspaper', 'notebook', 'leaf_maple', 'leaf_birch', 'leaf_linden'],
          (0, -.49, 1))


def main(path, folder=None):
    for ob in list(bpy.context.scene.objects):
        bpy.data.objects.remove(ob, do_unlink=True)
    mats = materials()
    props = {p.name: p.done(mats) for p in pieces()}
    export(os.path.abspath(path), props)
    if folder:
        pictures(os.path.abspath(folder), props)


if __name__ == '__main__':
    main(*sys.argv[sys.argv.index('--')+1:])
