"""The shared kit of the vehicles that are built from numbers (blender/vehicles/<name>.py, run by blender/build_fleet.py).

Frame (Blender): metres; forward +Y, up +Z, right +X; origin on the ground midway between the axles. Each part is made in the
frame of the vehicle with one of the worn materials of `MATERIALS` and belongs to a node of the glb. `finish` unwraps all
parts into one atlas, bakes colour, AO/roughness/metal and normals (the Bevel node rounds the edges there, not the mesh) and
exports data/glb/veh_<name>.glb with the nodes that game/vehicles/vehicle_models.gd reads:

    body, door_FL/FR/RL/RR (that exist; origin at the hinge), steering (extra `axis`), wheel_XX > tyre_XX, rim_XX,
    glass_0 windshield, 1 rear, 2..5 the doors, lamp_front, lamp_rear, dash_face (extras speed_max, rpm_max, sweep),
    needle_speed, needle_tach (extra `axis`), ray_shell, empties seat_N, eye_N, lean_N, exit_L, exit_R, light_front, engine,
    fuel, exhaust

All paint is stored in one beige (PAINT): the shader of the game puts the colour of each vehicle there, by (r - b) / r > 0.5.
No other material may reach this ratio, so rust is a dull brown here.
"""
import bpy, bmesh, json, math, os, re, struct, time
import numpy as np
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TEX = os.path.join(ROOT, 'blender', 'tex', 'props')
PREV = os.path.join(ROOT, 'blender', 'previews')
RAW = os.path.join(ROOT, 'data', 'glb')
PAINT = (0.36, 0.25, 0.13)
RUST = (0.120, 0.077, 0.067)
RUST_DARK = (0.046, 0.030, 0.026)
MUD = (0.142, 0.121, 0.101)           # grey enough that a thin film on the paint leaves the mask too
CORNERS = ('FL', 'FR', 'RL', 'RR')
SMOOTH = math.radians(38)
LENSES = {'lamp_front': (0.72, 0.72, 0.68), 'amber': (0.75, 0.20, 0.012), 'lamp_rear': (0.34, 0.016, 0.010), 'lamp_white': (0.60, 0.60, 0.58)}      # the colours of the lenses
LONGEST = 0.45                  # m: the painted skin is cut in steps of this size

# base colour (linear), roughness, metal, and how much of each kind of wear: rust, chips at the edges, dust, mud, grain (bump)
MATERIALS = {
    'paint':    dict(color=PAINT, rough=0.40, rust=0.64, chips=0.8, dust=0.6, mud=1.0, fade=0.45),
    'paint_in': dict(color=PAINT, rough=0.50, rust=0.20, chips=0.5, dust=0.35, mud=0.3, fade=0.2),     # the painted sheet inside a cabin
    'white':    dict(color=(0.62, 0.61, 0.56), rough=0.42, rust=0.5, chips=0.6, dust=0.5, mud=0.8, fade=0.25),
    'grey':     dict(color=(0.12, 0.125, 0.125), rough=0.55, rust=0.4, chips=0.5, dust=0.6, mud=1.0, fade=0.3),     # chassis paint
    'black':    dict(color=(0.022, 0.022, 0.023), rough=0.5, rust=0.3, chips=0.4, dust=0.6, mud=1.0, fade=0.2),
    'red':      dict(color=(0.30, 0.165, 0.160), rough=0.5, rust=0.4, chips=0.6, dust=0.5, mud=1.0, fade=0.3),
    'chrome':   dict(color=(0.55, 0.55, 0.54), rough=0.16, metal=1.0, rust=0.35, chips=0.0, dust=0.4, mud=0.7, fade=0.0),
    'steel':    dict(color=(0.30, 0.295, 0.285), rough=0.42, metal=1.0, rust=0.55, chips=0.0, dust=0.5, mud=0.8, fade=0.0),
    'alu':      dict(color=(0.46, 0.46, 0.45), rough=0.45, metal=1.0, rust=0.0, chips=0.0, dust=0.6, mud=0.8, fade=0.0),
    'iron':     dict(color=(0.085, 0.080, 0.076), rough=0.72, metal=0.3, rust=0.7, chips=0.3, dust=0.7, mud=1.0, fade=0.3, grain=0.5),   # cast parts
    'rusty':    dict(color=RUST, rough=0.88, rust=1.0, chips=0.0, dust=0.3, mud=0.6, fade=0.5, grain=0.8),            # an exhaust
    'rubber':   dict(color=(0.022, 0.0215, 0.021), rough=0.86, rust=0.0, chips=0.0, dust=1.0, mud=1.2, fade=0.2, grain=0.2),
    'seal':     dict(color=(0.016, 0.016, 0.016), rough=0.7, rust=0.0, chips=0.0, dust=0.5, mud=0.4, fade=0.2),
    'plastic':  dict(color=(0.024, 0.024, 0.024), rough=0.5, rust=0.0, chips=0.0, dust=0.45, mud=0.2, fade=0.1, grain=0.25),
    'bakelite': dict(color=(0.018, 0.017, 0.017), rough=0.28, rust=0.0, chips=0.0, dust=0.3, mud=0.0, fade=0.1),
    'vinyl':    dict(color=(0.050, 0.041, 0.035), rough=0.55, rust=0.0, chips=0.0, dust=0.4, mud=0.1, fade=0.35, grain=0.5),      # brown leatherette
    'vinyl_b':  dict(color=(0.026, 0.026, 0.026), rough=0.52, rust=0.0, chips=0.0, dust=0.4, mud=0.1, fade=0.3, grain=0.5),
    'cloth':    dict(color=(0.125, 0.100, 0.082), rough=0.95, rust=0.0, chips=0.0, dust=0.5, mud=0.1, fade=0.3, grain=0.9),
    'lining':   dict(color=(0.34, 0.325, 0.285), rough=0.85, rust=0.0, chips=0.0, dust=0.3, mud=0.0, fade=0.35, grain=0.3),
    'mat':      dict(color=(0.026, 0.025, 0.024), rough=0.9, rust=0.0, chips=0.0, dust=1.0, mud=1.6, fade=0.2, grain=0.6),       # the floor
    'wood':     dict(color=(0.190, 0.150, 0.112), rough=0.85, rust=0.0, chips=0.0, dust=0.6, mud=0.9, fade=0.5, grain=0.6, wood='y'),           # the fibres go along the vehicle
    'wood_x':   dict(color=(0.190, 0.150, 0.112), rough=0.85, rust=0.0, chips=0.0, dust=0.6, mud=0.9, fade=0.5, grain=0.6, wood='x'),         # across it
    'canvas':   dict(color=(0.120, 0.115, 0.080), rough=0.95, rust=0.0, chips=0.0, dust=0.6, mud=0.5, fade=0.4, grain=0.9),
    'plate':    dict(color=(0.66, 0.66, 0.63), rough=0.45, rust=0.15, chips=0.2, dust=0.5, mud=0.6, fade=0.1),
    'mirror':   dict(color=(0.60, 0.62, 0.63), rough=0.06, metal=1.0, rust=0.0, chips=0.0, dust=0.2, mud=0.0, fade=0.0),
    'bulb':     dict(color=(0.70, 0.70, 0.66), rough=0.2, rust=0.0, chips=0.0, dust=0.3, mud=0.2, fade=0.0),
}


def log(*a):
    print(*a, flush=True)


def link(o):
    bpy.context.scene.collection.objects.link(o)
    return o


def select_only(obs, active=None):
    bpy.ops.object.select_all(action='DESELECT')
    for o in obs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = active or obs[0]


def tris(o):
    return sum(len(p.vertices) - 2 for p in o.data.polygons)


def frame(origin, normal, right=(1, 0, 0)):
    """(u, v, n) -> vehicle frame: n = `normal`, u as near as possible to `right`, v = n x u."""
    n = Vector(normal).normalized()
    u = (Vector(right) - n * Vector(right).dot(n)).normalized()
    return Matrix.Translation(Vector(origin)) @ Matrix((u, n.cross(u), n)).transposed().to_4x4()


def three(v):
    return (round(v[0], 4), round(v[2], 4), round(-v[1], 4))


def smooth_path(points, n=6, closed=False):
    """Catmull-Rom through `points`, `n` steps for each part."""
    p = [Vector(q) for q in points]
    out, m = [], len(p)
    for i in range(m if closed else m - 1):
        a, b, c, d = (p[(i + k) % m] if closed else p[min(max(i + k, 0), m - 1)] for k in (-1, 0, 1, 2))
        for s in range(n):
            t = s / n
            out.append(0.5 * ((2 * b) + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t ** 3))
    return out if closed else out + [p[-1]]


def round_poly(points, r, n=4):
    """A 2D polygon with rounded corners; `r` = one radius or one for each corner."""
    p = [Vector(q) for q in points]
    out = []
    for i, c in enumerate(p):
        k = r[i] if isinstance(r, (list, tuple)) else r
        if k <= 0:
            out.append(c)
            continue
        a, b = (p[i - 1] - c), (p[(i + 1) % len(p)] - c)
        half = a.angle(b) / 2
        cut = min(k / math.tan(half), a.length * 0.49, b.length * 0.49)
        s, e = c + a.normalized() * cut, c + b.normalized() * cut
        for j in range(n + 1):
            t = j / n
            out.append(s * (1 - t) ** 2 + c * 2 * t * (1 - t) + e * t * t)
    return [tuple(q) for q in out]


def plan_ring(z, w, front, rear, rf, rr, bow=0.045, t=0.0):
    """A horizontal section of a cab for `loft`: half width `w`, the front at `front` with the bow `bow`, round corners `rf` in
    front and `rr` behind. `t` = how far inside the skin. Always the same number of points."""
    w, front, rear, rf, rr = w - t, front - t, rear + t, max(rf - t, .02), max(rr - t, .02)
    flat = w - rf
    ring = [(flat * (1 - 2 * i / 8), front - bow * (1 - 2 * i / 8) ** 2) for i in range(9)]
    for cx, cy, r, a0, n, first in ((-flat, front - bow - rf, rf, 90, 7, 1), (-(w - rr), rear + rr, rr, 180, 4, 0), (w - rr, rear + rr, rr, 270, 4, 0), (flat, front - bow - rf, rf, 0, 7, 1)):
        ring += [(cx + r * math.cos(math.radians(a0 + 90 * i / n)), cy + r * math.sin(math.radians(a0 + 90 * i / n))) for i in range(first, n + 1)]
    return [(x, y, z) for x, y in ring[:-1]]


def on(tree, axis, s, u, v):
    """The point of the skin over (u, v) and its normal."""
    o, d = (Vector((s * 3, u, v)), Vector((-s, 0, 0))) if axis == 'x' else (Vector((u, s * 4, v)), Vector((0, -s, 0)))
    hit = tree.ray_cast(o, d)
    return hit[0], hit[1]


class Kit:
    """One vehicle. `coat` = the colour of the paint in the review pictures (sRGB hex); the glb keeps the beige.
    `mud` = how high the mud reaches (m, about), `rust` = more of it (0.02 is much)."""

    def __init__(self, name, coat='2f62a3', mud=0.55, seed=1, rust=0.0):
        self.name, self.mud, self.seed, self.rust = name, mud, seed, rust
        c = [int(coat[i:i + 2], 16) / 255 for i in (0, 2, 4)]
        self.coat = tuple(v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in c)
        for coll in (bpy.data.objects, bpy.data.meshes, bpy.data.materials, bpy.data.images, bpy.data.curves, bpy.data.cameras, bpy.data.lights, bpy.data.worlds):
            for d in list(coll):
                coll.remove(d)
        sc = bpy.context.scene
        sc.world = bpy.data.worlds.new('World')
        self.parts = {}                 # node -> objects
        self.mats, self.passes = {}, {}
        self.shells, self.panes, self.empties, self.hinges, self.extras, self.origin = [], {}, {}, {}, {}, {}
        self.wheels, self.dials, self.axis = {}, [], {}
        self.painted = []               # the sockets with the colour of the paint: the review pictures change them
        self.glass = self._plain(f'{name}_glass', (0.024, 0.041, 0.039), 0.05, alpha=0.35)
        self.dash = self._plain(f'{name}_dash', (0.03, 0.03, 0.03), 0.55)
        # one picture of colour fields for all lenses: a part has its UV in the field of its colour
        px = np.ones((8, 32, 4), np.float32)
        for i, c in enumerate(LENSES.values()):
            px[:, i * 8:i * 8 + 8, :3] = [v * 12.92 if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055 for v in c]
        img = bpy.data.images.new(f'{name}_lenses', 32, 8)
        img.pixels.foreach_set(px.ravel())
        img.pack()
        self.lamps = {n: self._plain(f'{name}_{n}', LENSES[n], 0.12) for n in ('lamp_front', 'lamp_rear')}
        for m in self.lamps.values():
            t = m.node_tree.nodes.new('ShaderNodeTexImage')
            t.image = img
            m.node_tree.links.new(t.outputs[0], next(n for n in m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED').inputs['Base Color'])

    # ------------------------------------------------------------------------- materials

    def _plain(self, name, color, rough, metal=0.0, alpha=1.0):
        m = bpy.data.materials.new(name)
        m.use_nodes = True
        b = next(n for n in m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
        for k, v in (('Base Color', (*color, 1)), ('Roughness', rough), ('Metallic', metal), ('Alpha', alpha)):
            b.inputs[k].default_value = v
        if alpha < 1:
            m.surface_render_method = 'BLENDED'
        return m

    def material(self, title):
        """The worn material `title` of MATERIALS: fading, dust that lies on top, mud from below, rust in blotches and from the
        lower edges, bare metal at the edges, dirt in the corners; a normal with rounded edges."""
        if title in self.mats:
            return self.mats[title]
        d = dict(metal=0.0, grain=0.0, wood='')
        d.update(MATERIALS[title])
        m = bpy.data.materials.new(title)
        m.use_nodes = True
        nt = m.node_tree
        N, L = nt.nodes, nt.links
        N.clear()

        def node(kind, **kw):
            n = N.new(kind)
            for k, v in kw.items():
                setattr(n, k, v)
            return n

        def put(sock, v):
            if isinstance(v, (int, float)):
                sock.default_value = v
            elif isinstance(v, tuple):
                sock.default_value = (*v, 1) if len(v) == 3 and sock.type == 'RGBA' else v
            else:
                L.new(v, sock)

        def math_(op, a, b=0.0, c=None, clamp=False):
            n = node('ShaderNodeMath', operation=op, use_clamp=clamp)
            put(n.inputs[0], a)
            put(n.inputs[1], b)
            if c is not None:
                put(n.inputs[2], c)
            return n.outputs[0]

        def step(x, lo, hi, out0=0.0, out1=1.0):
            n = node('ShaderNodeMapRange', interpolation_type='SMOOTHSTEP')
            for i, v in enumerate((x, lo, hi, out0, out1)):
                put(n.inputs[i], v)
            return n.outputs[0]

        def noise(scale, detail=5.0, rough=0.6, stretch=None):
            n = node('ShaderNodeTexNoise')
            put(n.inputs['Scale'], scale)
            put(n.inputs['Detail'], detail)
            put(n.inputs['Roughness'], rough)
            mp = node('ShaderNodeMapping')
            mp.inputs['Location'].default_value = (self.seed * 3.7, scale * 0.13, self.seed * 1.3)
            if stretch:
                mp.inputs['Scale'].default_value = stretch
            L.new(geo.outputs['Position'], mp.inputs[0])
            L.new(mp.outputs[0], n.inputs['Vector'])
            return n.outputs[0]

        def mix(f, a, b):
            n = node('ShaderNodeMix', data_type='RGBA')
            put(n.inputs['Factor'], f)
            put(n.inputs['A'], a)
            put(n.inputs['B'], b)
            return n.outputs['Result']

        geo = node('ShaderNodeNewGeometry')
        pos = node('ShaderNodeSeparateXYZ')
        L.new(geo.outputs['Position'], pos.inputs[0])
        nrm = node('ShaderNodeSeparateXYZ')
        L.new(geo.outputs['Normal'], nrm.inputs[0])
        bev = node('ShaderNodeBevel', samples=6)
        bev.inputs['Radius'].default_value = 0.006
        dot = node('ShaderNodeVectorMath', operation='DOT_PRODUCT')
        L.new(bev.outputs[0], dot.inputs[0])
        L.new(geo.outputs['Normal'], dot.inputs[1])
        edge = math_('SUBTRACT', 1.0, dot.outputs['Value'])
        ao = node('ShaderNodeAmbientOcclusion', samples=8)
        ao.inputs['Distance'].default_value = 0.10
        cavity = step(ao.outputs['AO'], 0.85, 0.25)
        big, mid, fine, grit = noise(1.7), noise(6.5), noise(38.0), noise(190.0, 3.0)

        base = node('ShaderNodeRGB')
        base.outputs[0].default_value = (*d['color'], 1)
        if title in ('paint', 'paint_in'):
            self.painted.append(base.outputs[0])
        col, rough, metal = base.outputs[0], d['rough'], d['metal']
        # the sun: a duller, rougher skin in large fields
        fade = math_('MULTIPLY', step(big, 0.35, 0.7), d['fade'])
        bright = node('ShaderNodeHueSaturation')
        put(bright.inputs['Saturation'], math_('SUBTRACT', 1.0, math_('MULTIPLY', fade, 0.35 if not title.startswith('paint') else 0.0)))
        put(bright.inputs['Value'], math_('ADD', math_('MULTIPLY', math_('SUBTRACT', mid, 0.5), d['fade'] * 0.9), 1.0))
        put(bright.inputs['Color'], col)
        col = bright.outputs[0]
        rough = math_('ADD', rough, math_('MULTIPLY', fade, 0.35), clamp=True)
        if d['wood']:
            fibre = noise(26.0, 6.0, 0.7, (1.0, 0.06, 1.0) if d['wood'] == 'y' else (0.06, 1.0, 1.0))
            col = mix(step(fibre, 0.3, 0.75), col, tuple(c * 0.45 for c in d['color']))
        bump = math_('MULTIPLY', grit, d['grain'])
        # chips: the primer at the edges
        if d['chips']:
            chip = math_('MULTIPLY', step(edge, 0.02, 0.10), step(fine, 0.62 - 0.14 * d['chips'], 0.70 - 0.14 * d['chips']))
            col = mix(chip, col, RUST_DARK)
            rough = math_('ADD', rough, math_('MULTIPLY', chip, 0.35), clamp=True)
        # rust: blotches, more of them low on the vehicle and in the corners
        if d['rust']:
            low = step(pos.outputs['Z'], 0.25, 0.6 + 2.2 * self.mud, 0.11 + self.rust, self.rust)
            field = math_('ADD', math_('ADD', math_('MULTIPLY', mid, 0.62), math_('MULTIPLY', fine, 0.38)), math_('ADD', low, math_('MULTIPLY', cavity, 0.06)))
            t = 0.80 - 0.20 * d['rust']
            rust = step(field, t, t + 0.035)
            halo = step(field, t - 0.05, t + 0.01)
            col = mix(math_('MULTIPLY', halo, 0.30), col, RUST)
            col = mix(rust, col, mix(step(fine, 0.42, 0.62), RUST_DARK, RUST))
            rough = math_('ADD', rough, math_('MULTIPLY', rust, 0.5), clamp=True)
            metal = math_('MULTIPLY', math_('SUBTRACT', 1.0, rust), metal)
            bump = math_('ADD', bump, math_('MULTIPLY', rust, math_('ADD', 0.6, math_('MULTIPLY', grit, 1.6))))
        # dirt in the corners, dust that lies on top, mud from below
        col = mix(math_('MULTIPLY', cavity, 0.55), col, tuple(c * 0.28 for c in MUD))
        if d['dust']:
            top = step(nrm.outputs['Z'], 0.25, 0.95)
            dust = math_('MULTIPLY', math_('ADD', math_('MULTIPLY', top, 0.45), 0.10), math_('MULTIPLY', step(mid, 0.25, 0.75), d['dust']))
            col = mix(dust, col, tuple(c * 1.35 for c in MUD))
            rough = math_('ADD', rough, math_('MULTIPLY', dust, 0.5), clamp=True)
            metal = math_('MULTIPLY', math_('SUBTRACT', 1.0, dust), metal)
        if d['mud']:
            height = math_('SUBTRACT', pos.outputs['Z'], math_('MULTIPLY', math_('SUBTRACT', big, 0.5), 0.55))
            film = math_('MULTIPLY', step(height, self.mud * 1.9, self.mud * 0.45), 0.55 * min(1.0, d['mud']))
            splash = math_('MULTIPLY', step(height, self.mud * 1.15, self.mud * 0.25), step(math_('ADD', math_('MULTIPLY', mid, 0.5), math_('MULTIPLY', fine, 0.5)), 0.56, 0.47))
            mud = math_('MAXIMUM', film, math_('MULTIPLY', splash, min(1.0, d['mud']) * 0.92))
            col = mix(mud, col, mix(step(fine, 0.35, 0.65), tuple(c * 0.55 for c in MUD), MUD))
            rough = math_('ADD', math_('MULTIPLY', rough, math_('SUBTRACT', 1.0, mud)), math_('MULTIPLY', mud, 0.93))
            metal = math_('MULTIPLY', math_('SUBTRACT', 1.0, mud), metal)
            bump = math_('ADD', bump, math_('MULTIPLY', splash, math_('ADD', 0.8, math_('MULTIPLY', grit, 1.2))))
        bp = node('ShaderNodeBump')
        bp.inputs['Strength'].default_value = 0.35
        bp.inputs['Distance'].default_value = 0.0016
        put(bp.inputs['Height'], bump)
        L.new(bev.outputs[0], bp.inputs['Normal'])
        bsdf, emit, out = node('ShaderNodeBsdfPrincipled'), node('ShaderNodeEmission'), node('ShaderNodeOutputMaterial')
        value = lambda v: v if not isinstance(v, (int, float)) else math_('ADD', v, 0.0)
        rough, metal = value(rough), value(metal)
        L.new(col, bsdf.inputs['Base Color'])
        L.new(rough, bsdf.inputs['Roughness'])
        L.new(metal, bsdf.inputs['Metallic'])
        L.new(bp.outputs[0], bsdf.inputs['Normal'])
        L.new(bsdf.outputs[0], out.inputs['Surface'])
        self.mats[title] = m
        self.passes[title] = dict(nt=nt, col=col, rough=rough, metal=metal, bsdf=bsdf.outputs[0], emit=emit, out=out.inputs['Surface'], tgt=node('ShaderNodeTexImage'))
        return m

    # ------------------------------------------------------------------------- parts

    def add(self, node, mat, bm, density=1.0, sharp=SMOOTH, recalc=True):
        """The bmesh as an object of `node` (None: a loose solid for booleans) with one material. `density` = texels."""
        bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=1e-5)
        bmesh.ops.dissolve_degenerate(bm, edges=bm.edges[:], dist=1e-5)
        if recalc:
            bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
        me = bpy.data.meshes.new(node or 'solid')
        bm.to_mesh(me)
        bm.free()
        o = link(bpy.data.objects.new(me.name, me))
        o['density'], o['sharp'] = density, sharp
        if node:
            self.give(o, node, mat)
        elif mat:
            me.materials.append(self.material(mat))
        return o

    def give(self, o, node, mat=None):
        """An existing object becomes a part of `node`; `mat`: with one new material (None: it keeps its own). A lens (`LENSES`) goes
        to the node lamp_front or lamp_rear, by its place, whatever `node` says."""
        if mat in LENSES:
            node = 'lamp_front' if sum(v.co.y for v in o.data.vertices) > 0 else 'lamp_rear'
            uv = o.data.uv_layers.new(name='UVMap').uv
            for l in uv:
                l.vector = ((list(LENSES).index(mat) + 0.5) / len(LENSES), 0.5)
            o.data.materials.clear()
            o.data.materials.append(self.lamps[node])
        elif mat:
            o.data.materials.clear()
            o.data.materials.append(self.material(mat))
            o.data.polygons.foreach_set('material_index', [0] * len(o.data.polygons))
        o.name = o.data.name = node
        self.parts.setdefault(node, []).append(o)
        return o

    def drop(self, o):
        for v in self.parts.values():
            if o in v:
                v.remove(o)
        bpy.data.objects.remove(o, do_unlink=True)

    def copy(self, o, node=None, mat=None, move=(0, 0, 0), mirror=False):
        """A copy, moved and/or mirrored at x = 0; without `node` it is a loose solid."""
        c = link(o.copy())
        c.data = o.data.copy()
        M = Matrix.Translation(Vector(move)) @ (Matrix.Scale(-1, 4, (1, 0, 0)) if mirror else Matrix.Identity(4))
        c.data.transform(M)
        if mirror:
            c.data.flip_normals()
        return self.give(c, node, mat) if node else c

    def box(self, node, mat, lo, hi, bevel=0.0, seg=2, M=None, **kw):
        """A box from `lo` to `hi` (of the frame `M`), its edges rounded by `bevel`."""
        bm = bmesh.new()
        lo, hi = [min(a, b) for a, b in zip(lo, hi)], [max(a, b) for a, b in zip(lo, hi)]
        bmesh.ops.create_cube(bm, size=1.0)
        bmesh.ops.transform(bm, matrix=Matrix.Translation([(a + b) / 2 for a, b in zip(lo, hi)]) @ Matrix.Diagonal([*(b - a for a, b in zip(lo, hi)), 1]), verts=bm.verts[:])
        if bevel:
            bmesh.ops.bevel(bm, geom=bm.edges[:], offset=min(bevel, 0.49 * min(b - a for a, b in zip(lo, hi))), segments=seg, profile=0.5, affect='EDGES', clamp_overlap=True)
        if M:
            bmesh.ops.transform(bm, matrix=M, verts=bm.verts[:])
        return self.add(node, mat, bm, **kw)

    def prism(self, node, mat, poly, axis, lo, hi, bevel=0.0, seg=2, M=None, taper=1.0, **kw):
        """A 2D polygon drawn out along `axis` from `lo` to `hi`. Axis 'x': the points are (y, z); 'y': (x, z); 'z': (x, y)."""
        bm = bmesh.new()
        at = {'x': lambda p, t: (t, p[0], p[1]), 'y': lambda p, t: (p[0], t, p[1]), 'z': lambda p, t: (p[0], p[1], t)}[axis]
        c = [sum(p[i] for p in poly) / len(poly) for i in (0, 1)]
        far = [(c[0] + (p[0] - c[0]) * taper, c[1] + (p[1] - c[1]) * taper) for p in poly]
        a, b = [bm.verts.new(at(p, lo)) for p in poly], [bm.verts.new(at(p, hi)) for p in far]
        bm.faces.new(a)
        bm.faces.new(b[::-1])
        for i in range(len(a)):
            j = (i + 1) % len(a)
            bm.faces.new((a[j], a[i], b[i], b[j]))
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
        if bevel:
            bmesh.ops.bevel(bm, geom=[e for e in bm.edges if e.calc_face_angle(0) > math.radians(30)], offset=bevel, segments=seg, profile=0.5, affect='EDGES', clamp_overlap=True)
        if M:
            bmesh.ops.transform(bm, matrix=M, verts=bm.verts[:])
        return self.add(node, mat, bm, **kw)

    def loft(self, node, mat, rings, caps=True, closed=True, **kw):
        """A skin through `rings` (lists of 3D points, the same number in each). `closed`: each ring is a loop."""
        bm = bmesh.new()
        rows = [[bm.verts.new(Vector(p)) for p in r] for r in rings]
        n = len(rows[0])
        for a, b in zip(rows, rows[1:]):
            for i in range(n if closed else n - 1):
                j = (i + 1) % n
                bm.faces.new((a[i], a[j], b[j], b[i]))
        if caps and closed:
            bm.faces.new(rows[0][::-1])
            bm.faces.new(rows[-1])
        return self.add(node, mat, bm, **kw)

    def lathe(self, node, mat, profile, origin=(0, 0, 0), axis=(1, 0, 0), seg=24, closed=False, **kw):
        """`profile` = (radius, place along the axis) round the axis. Radius 0 closes it; `closed`: the profile is a loop."""
        M = frame(origin, axis, (0, 1, 0) if abs(Vector(axis).normalized().y) < 0.9 else (1, 0, 0))
        bm = bmesh.new()
        rows = [[bm.verts.new(M @ Vector((r * math.cos(2 * math.pi * i / seg), r * math.sin(2 * math.pi * i / seg), t))) for i in range(seg)] if r > 1e-6 else [bm.verts.new(M @ Vector((0, 0, t)))] for r, t in profile]
        for a, b in zip(rows, rows[1:] + ([rows[0]] if closed else [])):
            for i in range(seg):
                j = (i + 1) % seg
                f = [a[i % len(a)], a[j % len(a)], b[j % len(b)], b[i % len(b)]]
                f = [v for k, v in enumerate(f) if v not in f[:k]]
                if len(f) > 2:
                    bm.faces.new(f)
        return self.add(node, mat, bm, **kw)

    def cyl(self, node, mat, a, b, r, r1=None, seg=12, bevel=0.0, **kw):
        """A closed cylinder or cone from `a` to `b`."""
        a, b = Vector(a), Vector(b)
        h, r1 = (b - a).length, r if r1 is None else r1
        prof = [(0, 0), (r, 0), (r1, h), (0, h)] if not bevel else [(0, 0), (r - bevel, 0), (r, bevel), (r1, h - bevel), (r1 - bevel, h), (0, h)]
        return self.lathe(node, mat, prof, a, b - a, seg, **kw)

    def pipe(self, node, mat, points, r, seg=8, bend=5, closed=False, flat=None, face=None, **kw):
        """A round bar along `points` (bend = steps of the curve between two points, 1 = straight). `flat` = (half width along
        the up direction, half thickness) makes a strip; `face` = the normal of the surface on which it lies flat."""
        p = smooth_path(points, bend, closed) if bend > 1 else [Vector(q) for q in points]
        rings, up = [], None
        for i, c in enumerate(p):
            a, b = (p[i - 1] if i or closed else c), (p[(i + 1) % len(p)] if i + 1 < len(p) or closed else c)
            t = (b - a).normalized()
            if up is None:
                up = Vector((0, 0, 1)) if abs(t.z) < 0.9 else Vector((0, 1, 0))
            up = Vector(face).cross(t).normalized() if face else (up - t * up.dot(t)).normalized()
            s = t.cross(up)
            rings.append([c + s * (math.cos(w) * (flat[1] if flat else r)) + up * (math.sin(w) * (flat[0] if flat else r)) for w in (2 * math.pi * (k + 0.5 * bool(flat)) / seg for k in range(seg))])
        if closed:
            # the frame turned a little on its way: the last ring meets the first at the nearest corner
            k = min(range(seg), key=lambda k: (rings[-1][k] - rings[0][0]).length)
            rings.append([rings[0][(i - k) % seg] for i in range(seg)])
        return self.loft(node, mat, rings, caps=not closed, **kw)

    def text(self, node, mat, words, M, size, depth=0.002, bold=False, **kw):
        """Raised letters in the plane of `M` (u right, v up, n out), centred."""
        cu = bpy.data.curves.new('words', 'FONT')
        cu.body, cu.size, cu.align_x, cu.align_y, cu.extrude, cu.resolution_u = words, size, 'CENTER', 'CENTER', depth / 2, 2
        cu.offset = size * 0.02 if bold else 0.0
        o = link(bpy.data.objects.new('words', cu))
        me = bpy.data.meshes.new_from_object(o.evaluated_get(bpy.context.evaluated_depsgraph_get()))
        bpy.data.objects.remove(o, do_unlink=True)
        bm = bmesh.new()
        bm.from_mesh(me)
        bmesh.ops.transform(bm, matrix=M @ Matrix.Translation((0, 0, depth / 2)), verts=bm.verts[:])
        bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.normal.dot(M.to_3x3() @ Vector((0, 0, 1))) < -0.9], context='FACES')
        return self.add(node, mat, bm, recalc=False, **kw)

    def plate(self, at, n, words='12-34 ЛАТ'):
        """A number plate of the USSR with its front at `at`, seen from the direction `n` (+Y or -Y)."""
        M = frame(at, n, (-1, 0, 0) if n[1] > 0 else (1, 0, 0))
        self.prism('body', 'plate', round_poly([(-.26, -.056), (.26, -.056), (.26, .056), (-.26, .056)], .012, 2), 'z', -.012, 0, M=M, density=1.6)
        self.text('body', 'black', words, M @ Matrix.Translation((0, 0, -.001)), .098, .0035, bold=True, density=1.6)

    # ------------------------------------------------------------------------- solids

    def cut(self, a, b, op='DIFFERENCE', keep=False, solver='MANIFOLD'):
        """a = a (op) b, in place; the faces of the cut get the material of `b` if it has one. `b` goes, unless `keep`."""
        for o in (a, b):
            o.hide_set(False)
        md = a.modifiers.new('cut', 'BOOLEAN')
        md.operation, md.object, md.solver = op, b, solver
        if b.data.materials:
            md.material_mode = 'TRANSFER'
        select_only([a])
        before = len(a.data.polygons)
        bpy.ops.object.modifier_apply(modifier=md.name)
        if not len(a.data.polygons) and before and solver == 'MANIFOLD':
            raise RuntimeError(f'the cut of {a.name} left nothing: a solid is open')
        if len(a.data.polygons) == before and solver == 'MANIFOLD':
            log(f'  NOTE: the cut of {a.name} ({before} faces) by {b.name} changed nothing: open, folded or beside it')
        if not keep:
            bpy.data.objects.remove(b, do_unlink=True)
        return a

    def split_door(self, body, door, node, gap=0.004, mat=None):
        """Takes the door out of the solid `body`: `door` = a closed solid (a prism) round it. Returns the new part of `node`."""
        d = link(body.copy())
        d.data = body.data.copy()
        small = link(door.copy())
        small.data = door.data.copy()
        bm = bmesh.new()
        bm.from_mesh(small.data)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
        bm.normal_update()
        for v in bm.verts:
            v.co -= v.normal * gap * v.calc_shell_factor()
        bm.to_mesh(small.data)
        bm.free()
        self.cut(d, small, 'INTERSECT')
        self.cut(body, door)
        return self.give(d, node, mat)

    def door_seal(self, tree, line, side, inset=0.018, half=0.011, node='body', skip=None):
        """The rubber of a door: a strip along the outline `line` (y, z) in the thickness of the wall. Without it one looks through the gap.
        `skip(y, z)` = there is no wall here (a wheel arch)."""
        pts = []
        for a, b in zip(line, line[1:] + line[:1]):
            n = max(1, math.ceil((Vector(b) - Vector(a)).length / 0.16))
            for i in range(n):
                hit = on(tree, 'x', side, a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n)[0]
                if hit:
                    pts.append(hit - Vector((side * inset, 0, 0)))
        bm = bmesh.new()
        rows = []
        for i, p in enumerate(pts):         # the strip lies in the plane of the door: its width goes across the gap
            t = (pts[(i + 1) % len(pts)] - pts[i - 1]).normalized()
            out = t.cross(Vector((1, 0, 0))).normalized() * half
            rows.append([bm.verts.new(p + out * u + Vector((v, 0, 0))) for u, v in ((-1, -0.004), (1, -0.004), (1, 0.004), (-1, 0.004))])
        free = [bool(skip and skip(p.y, p.z)) for p in pts]
        m = len(rows)
        for j in range(m):
            a, b = rows[j], rows[(j + 1) % m]
            if free[j] or free[(j + 1) % m]:
                continue
            for i in range(4):
                bm.faces.new((a[i], a[(i + 1) % 4], b[(i + 1) % 4], b[i]))
            for end, last in ((a, free[j - 1]), (b[::-1], free[(j + 2) % m])):
                if last:
                    bm.faces.new(end)
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context='VERTS')
        return self.add(node, 'seal', bm, density=0.6)

    def tree(self, obs):
        vs, ps = [], []
        for o in obs if isinstance(obs, (list, tuple)) else [obs]:
            n = len(vs)
            vs += [tuple(v.co) for v in o.data.vertices]
            ps += [[n + i for i in p.vertices] for p in o.data.polygons]
        return BVHTree.FromPolygons(vs, ps)

    def pane(self, number, poly, axis, side=1, tree=None, inset=0.012, at=None, step=0.12, seal=0.014, seal_node='body', bar=0.007):
        """A pane of glass: the 2D polygon `poly` (as in `prism`) laid on the outer skin `tree`, seen from `side` of the axis, and
        `inset` behind it; or flat, at the place `at` of the axis. A rubber strip of the width `seal` goes round it."""
        bm = bmesh.new()
        k = 'xyz'.index(axis)
        two = [i for i in range(3) if i != k]

        def place(p):
            q = [0, 0, 0]
            q[two[0]], q[two[1]] = p
            if at is not None:
                q[k] = at(*p) if callable(at) else at
                return Vector(q)
            q[k] = 10.0 * side
            way = [0, 0, 0]
            way[k] = -side
            hit = tree.ray_cast(Vector(q), Vector(way))
            if hit[0] is None:
                hit = tree.find_nearest(Vector([q[0] if k else 0, q[1] if k != 1 else 0, q[2]]))
            return hit[0] + Vector(way) * inset
        f = bm.faces.new([bm.verts.new((*p, 0)) for p in poly])
        bmesh.ops.triangulate(bm, faces=[f])
        if at is None or callable(at):
            for _ in range(5):
                long = [e for e in bm.edges if e.calc_length() > step]
                if not long:
                    break
                bmesh.ops.subdivide_edges(bm, edges=long, cuts=1)
                bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 3])
                bmesh.ops.beautify_fill(bm, faces=bm.faces[:], edges=[e for e in bm.edges if not e.is_boundary])
        ring = []
        start = next(e for e in bm.edges if e.is_boundary)
        v, e = start.verts[0], start
        while True:
            ring.append(v)
            v = e.other_vert(v)
            if v is ring[0]:
                break
            e = next(g for g in v.link_edges if g.is_boundary and g is not e)
        flat = [v.co.copy() for v in ring]
        for v in bm.verts:
            v.co = place(v.co[:2])
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
        if sum((f.normal[k] * f.calc_area() for f in bm.faces)) * side < 0:
            bmesh.ops.reverse_faces(bm, faces=bm.faces[:])
        if seal:
            self.pipe(seal_node, 'seal', [place(p[:2]) for p in flat], seal / 2, seg=4, bend=1, closed=True, flat=(seal / 2 * 1.414, bar * 1.414), face=[side * (i == k) for i in range(3)])
        me = bpy.data.meshes.new(f'glass_{number}')
        bm.to_mesh(me)
        bm.free()
        me.materials.append(self.glass)
        me.polygons.foreach_set('use_smooth', [True] * len(me.polygons))
        o = link(bpy.data.objects.new(me.name, me))
        self.panes.setdefault(number, []).append(o)
        return o

    # ------------------------------------------------------------------------- instruments

    def dial(self, M, r, cell, title='', lo=0, hi=100, step=20, minor=2, sweep=(-2.1, 2.1), red=None, unit='', needle=None, still=0.5, bezel='chrome', numbers=True, divide=1):
        """An instrument: the disc of the radius `r` in the plane `M` (u right, v up, n to the driver) with the picture `cell`
        (0..7: column + 4 x row of the sheet). `needle` = 'needle_speed' or 'needle_tach': it turns in the game and the
        extras of dash_face get its scale; else a needle is drawn at the part `still` of the scale."""
        self.dials.append(dict(M=M, r=r, cell=cell, title=title, lo=lo, hi=hi, step=step, minor=minor, sweep=sweep, red=red, unit=unit, needle=needle, still=still, numbers=numbers, divide=divide))
        if bezel:
            n = M.to_3x3() @ Vector((0, 0, 1))
            self.lathe('body', bezel, [(r * 0.985, -0.004), (r * 1.0, 0.006), (r * 1.06, 0.008), (r * 1.12, 0.003), (r * 1.12, -0.004)], M.translation, n, 28, density=2.0)

    def _dash(self):
        """Draws the sheet of the dials (1024 x 512, 8 cells of 256 px; the bottom right corner has the plain colours) and makes dash_face and the needles."""
        W, H, C = 1024, 512, 256
        sc = bpy.context.scene
        made, old = [], [(o, o.hide_render) for o in sc.objects]
        for o, _ in old:
            o.hide_render = True
        flat = {}

        def ink(c):
            if c not in flat:
                m = bpy.data.materials.new('ink')
                m.use_nodes = True
                m.node_tree.nodes.clear()
                e, out = m.node_tree.nodes.new('ShaderNodeEmission'), m.node_tree.nodes.new('ShaderNodeOutputMaterial')
                e.inputs[0].default_value = (*c, 1)
                m.node_tree.links.new(e.outputs[0], out.inputs[0])
                flat[c] = m
            return flat[c]

        def shape(points, c, z):
            me = bpy.data.meshes.new('ink')
            me.from_pydata([(*p, z) for p in points], [], [list(range(len(points)))])
            me.materials.append(ink(c))
            made.append(link(bpy.data.objects.new('ink', me)))

        def words(s, x, y, size, c, z=0.3):
            cu = bpy.data.curves.new('ink', 'FONT')
            cu.body, cu.size, cu.align_x, cu.align_y, cu.offset = s, size, 'CENTER', 'CENTER', size * 0.012
            cu.materials.append(ink(c))
            o = link(bpy.data.objects.new('ink', cu))
            o.location = (x, y, z)
            made.append(o)
        pale, orange, red, dark = (0.72, 0.72, 0.62), (0.80, 0.16, 0.02), (0.55, 0.03, 0.02), (0.006, 0.006, 0.006)
        R = C * 0.47
        for d in self.dials:
            cx, cy = (d['cell'] % 4 + 0.5) * C, H - (d['cell'] // 4 + 0.5) * C
            shape([(cx + R * 1.06 * math.cos(a), cy + R * 1.06 * math.sin(a)) for a in np.linspace(0, 2 * math.pi, 48, endpoint=False)], dark, 0.0)
            turn = lambda v: math.pi / 2 - (d['sweep'][0] + (d['sweep'][1] - d['sweep'][0]) * (v - d['lo']) / (d['hi'] - d['lo']))
            at = lambda v, r: (cx + R * r * math.cos(turn(v)), cy + R * r * math.sin(turn(v)))
            if d['red']:
                vs = np.linspace(d['red'][0], d['red'][1], 12)
                shape([at(v, 0.96) for v in vs] + [at(v, 0.86) for v in vs[::-1]], red, 0.1)
            n = round((d['hi'] - d['lo']) / d['step'])
            for i in range(n * d['minor'] + 1):
                v = d['lo'] + i * d['step'] / d['minor']
                main = i % d['minor'] == 0
                a, b = Vector(at(v, 0.95)), Vector(at(v, 0.80 if main else 0.87))
                s = (b - a).orthogonal().normalized() * (2.6 if main else 1.3)
                shape([a + s, a - s, b - s, b + s], pale, 0.2)
                if main and d['numbers']:
                    words(f"{v / d['divide']:g}", *at(v, 0.62), R * (0.25 if n < 9 else 0.19), pale)
            words(d['title'], cx, cy - R * 0.36, R * 0.17, pale)
            words(d['unit'], cx, cy + R * 0.30, R * 0.15, pale)
            if not d['needle']:
                v = d['lo'] + (d['hi'] - d['lo']) * d['still']
                a, b = Vector((cx, cy)), Vector(at(v, 0.82))
                s = (b - a).orthogonal().normalized() * 3.2
                shape([a + s - (b - a) * 0.15, a - s - (b - a) * 0.15, b - s * 0.3, b + s * 0.3], orange, 0.4)
                shape([(cx + 11 * math.cos(a), cy + 11 * math.sin(a)) for a in np.linspace(0, 2 * math.pi, 16, endpoint=False)], (0.02, 0.02, 0.02), 0.5)
        shape([(W - 32, 0), (W - 16, 0), (W - 16, 16), (W - 32, 16)], orange, 0.6)
        shape([(W - 16, 0), (W, 0), (W, 16), (W - 16, 16)], (0.02, 0.02, 0.02), 0.6)
        cam = link(bpy.data.objects.new('cam', bpy.data.cameras.new('cam')))
        cam.data.type, cam.data.ortho_scale = 'ORTHO', W
        cam.location = (W / 2, H / 2, 10)
        made.append(cam)
        sc.camera = cam
        sc.render.engine, sc.cycles.device = 'CYCLES', 'CPU'
        sc.cycles.samples, sc.cycles.use_denoising = 16, False
        sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = W, H, 100
        sc.view_settings.view_transform = 'Standard'
        sc.world.use_nodes = True
        for n in sc.world.node_tree.nodes:
            if n.type == 'BACKGROUND':
                n.inputs[0].default_value = (0.006, 0.006, 0.006, 1)
                n.inputs[1].default_value = 1
        sc.render.image_settings.file_format = 'PNG'
        path = os.path.join(TEX, f'veh_{self.name}_dash.png')
        sc.render.filepath = path
        bpy.ops.render.render(write_still=True)
        for o in made:
            bpy.data.objects.remove(o, do_unlink=True)
        for o, h in old:
            o.hide_render = h
        nt = self.dash.node_tree
        tex = nt.nodes.new('ShaderNodeTexImage')
        tex.image = bpy.data.images.load(path)
        b = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED')
        nt.links.new(tex.outputs[0], b.inputs['Base Color'])

        def sheet(name, faces):
            bm = bmesh.new()
            uvl = bm.loops.layers.uv.new('UVMap')
            for pts, uvs in faces:
                f = bm.faces.new([bm.verts.new(p) for p in pts])
                for l, uv in zip(f.loops, uvs):
                    l[uvl].uv = uv
            me = bpy.data.meshes.new(name)
            bm.to_mesh(me)
            bm.free()
            me.materials.append(self.dash)
            return link(bpy.data.objects.new(name, me))
        faces, extras, out = [], {}, []
        for d in self.dials:
            cx, cy = (d['cell'] % 4 + 0.5) * C, H - (d['cell'] // 4 + 0.5) * C
            ring = [(math.cos(a), math.sin(a)) for a in np.linspace(0, 2 * math.pi, 24, endpoint=False)]
            faces.append(([d['M'] @ Vector((x * d['r'], y * d['r'], 0.001)) for x, y in ring], [((cx + x * R) / W, (cy + y * R) / H) for x, y in ring]))
            if d['needle']:
                extras['speed_max' if d['needle'] == 'needle_speed' else 'rpm_max'] = d['hi']
                extras['sweep' if d['needle'] == 'needle_speed' else 'sweep_tach'] = [float(a) for a in d['sweep']]
                S, r = d['M'].to_3x3().to_4x4(), d['r']
                hub = [(0.10 * r * math.cos(a), 0.10 * r * math.sin(a)) for a in np.linspace(0, 2 * math.pi, 10, endpoint=False)]
                u = lambda x: [((W - x) / W, 8 / H)]
                nd = sheet(d['needle'], [([S @ Vector((x * r, y * r, 0.0035)) for x, y in ((-0.03, -0.22), (0.03, -0.22), (0.012, 0.84), (-0.012, 0.84))], u(24) * 4), ([S @ Vector((*p, 0.005)) for p in hub], u(8) * 10)])
                nd.location = d['M'].translation
                a = (d['M'].to_3x3() @ Vector((0, 0, 1))).normalized()
                nd['axis'] = [a.x, a.z, -a.y]
                out.append(nd)
        face = sheet('dash_face', faces)
        for k, v in extras.items():
            face[k] = v
        return [face] + out

    # ------------------------------------------------------------------------- wheels

    def wheel(self, corners, centre, parts):
        """`parts` = {'tyre': [objects], 'rim': [objects]} made round the hub at `centre` of the first of `corners`; the other corners get the
        same mesh (one place of the atlas). A right wheel is the left one turned by 180 degrees about the vertical."""
        k0 = corners[0][0]
        for kind, obs in parts.items():
            for o in obs:
                self.give(o, f'{kind}_{k0}')
        self.wheels[k0] = (Vector(centre), k0)
        for k, c in corners[1:]:
            self.wheels[k] = (Vector(c), k0)

    # ------------------------------------------------------------------------- the end

    def _join(self, name, obs):
        """The parts of a node as one mesh: smooth with sharp edges, the density of each part in an attribute."""
        for o in obs:
            a = o.data.attributes.get('density') or o.data.attributes.new('density', 'FLOAT', 'FACE')
            a.data.foreach_set('value', [o.get('density', 1.0)] * len(o.data.polygons))
            o.data.polygons.foreach_set('use_smooth', [True] * len(o.data.polygons))
            bm = bmesh.new()
            bm.from_mesh(o.data)
            bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 4])
            if name == 'body' or name.startswith('door_'):
                self._dentable(bm, o)
            bm.to_mesh(o.data)
            bm.free()
            o.data.set_sharp_from_angle(angle=o.get('sharp', SMOOTH))
        select_only(obs)
        if len(obs) > 1:
            bpy.ops.object.join()
        o = bpy.context.view_layer.objects.active
        o.name = o.data.name = name
        for k in ('density', 'sharp'):
            if k in o:
                del o[k]
        return o

    def _lighten(self, sh):
        """The shell for the bullets with at most 2900 triangles, still closed."""
        for _ in range(4):
            if tris(sh) <= 2900:
                break
            bm = bmesh.new()
            bm.from_mesh(sh.data)
            bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=0.0015)
            bmesh.ops.triangulate(bm, faces=bm.faces[:])
            bm.to_mesh(sh.data)
            bm.free()
            md = sh.modifiers.new('few', 'DECIMATE')
            md.ratio = 2850 / tris(sh)
            select_only([sh])
            bpy.ops.object.modifier_apply(modifier=md.name)
            bm = bmesh.new()
            bm.from_mesh(sh.data)
            bmesh.ops.holes_fill(bm, edges=[e for e in bm.edges if e.is_boundary], sides=12)
            bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 3])
            bm.to_mesh(sh.data)
            bm.free()

    @staticmethod
    def _dentable(bm, o):
        """Cuts the long edges of the painted skin: a dent can bend only vertices."""
        if not any(m.name in ('paint', 'white') for m in o.data.materials):
            return
        for k in range(3):                      # planes, not subdivided edges: those leave slivers that never get short
            lo, hi = (f(v.co[k] for v in bm.verts) for f in (min, max))
            n = math.ceil((hi - lo) / LONGEST)
            for c in range(1, n):
                at, way = Vector(), Vector()
                at[k], way[k] = lo + (hi - lo) * c / n, 1.0
                big = {f for e in bm.edges if e.calc_length() > LONGEST for f in e.link_faces}
                if not big:
                    break
                bmesh.ops.bisect_plane(bm, geom=[*{v for f in big for v in f.verts}, *{e for f in big for e in f.edges}, *big], dist=1e-4, plane_co=at, plane_no=way)
        bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 4])

    def _unwrap(self, obs):
        for o in obs:
            while o.data.uv_layers:
                o.data.uv_layers.remove(o.data.uv_layers[0])
            o.data.uv_layers.new(name='UVMap')
        select_only(obs)
        bpy.ops.object.mode_set(mode='EDIT')
        bpy.ops.mesh.select_all(action='SELECT')
        bpy.ops.uv.smart_project(angle_limit=math.radians(60), island_margin=0.0)
        bpy.ops.object.mode_set(mode='OBJECT')
        for o in obs:
            uv = o.data.uv_layers[0].uv
            for f, a in zip(o.data.polygons, o.data.attributes['density'].data):
                if a.value != 1.0:
                    for l in f.loop_indices:
                        uv[l].vector *= a.value
        bpy.ops.object.mode_set(mode='EDIT')
        bpy.ops.mesh.select_all(action='SELECT')
        bpy.ops.uv.select_all(action='SELECT')
        bpy.ops.uv.pack_islands(margin=0.0025, margin_method='FRACTION', rotate=True)
        bpy.ops.object.mode_set(mode='OBJECT')

    def _gpu(self):
        for kind in ('OPTIX', 'CUDA', 'METAL'):
            try:
                p = bpy.context.preferences.addons['cycles'].preferences
                p.compute_device_type = kind
                p.get_devices()
                for d in p.devices:
                    d.use = d.type == kind
                if any(d.use for d in p.devices):
                    return 'GPU'
            except (KeyError, TypeError, AttributeError):
                pass
        return 'CPU'

    @staticmethod
    def _on_gpu(run, **kw):
        """Other programs can fill the memory of the GPU: then the processor does it."""
        try:
            run(**kw)
        except RuntimeError as e:
            if not any(w in str(e) for w in ('GPU', 'CUDA', 'OptiX', 'memory')):
                raise
            log('  no memory on the GPU: on the processor')
            bpy.context.scene.cycles.device = 'CPU'
            run(**kw)

    def _bake(self, obs, res):
        """One texture set for `obs`: the paths of the colour, AO/roughness/metal and normal maps."""
        sc = bpy.context.scene
        sc.render.engine, sc.cycles.device = 'CYCLES', self._gpu()
        b = sc.render.bake
        b.margin, b.margin_type, b.use_clear, b.target = max(4, res // 256), 'EXTEND', True, 'IMAGE_TEXTURES'
        b.use_selected_to_active = False
        sc.world.light_settings.distance = 0.35
        # all in one object: Blender writes the margin of an object over the islands of those baked before it
        copies = []
        for o in obs:
            copies.append(link(o.copy()))
            copies[-1].data = o.data.copy()
        select_only(copies)
        if len(copies) > 1:
            bpy.ops.object.join()
        target = bpy.context.view_layer.objects.active
        for o in sc.objects:
            o.hide_render = o is not target
        select_only([target])
        px = {}
        for p, spp in (('col', 24), ('rough', 12), ('metal', 12), ('normal', 24), ('ao', 96)):
            t = time.time()
            img = bpy.data.images.new(f'{self.name}_{p}', res, res, alpha=False)
            if p != 'col':
                img.colorspace_settings.name = 'Non-Color'
            for d in self.passes.values():
                nt = d['nt']
                if p in ('col', 'rough', 'metal'):
                    nt.links.new(d[p], d['emit'].inputs['Color'])
                    nt.links.new(d['emit'].outputs[0], d['out'])
                else:
                    nt.links.new(d['bsdf'], d['out'])
                d['tgt'].image = img
                nt.nodes.active = d['tgt']
            sc.cycles.samples = spp
            kind = dict(type='NORMAL', normal_space='TANGENT') if p == 'normal' else dict(type='AO' if p == 'ao' else 'EMIT')
            a = np.empty(res * res * 4, np.float32)
            for device in (sc.cycles.device, 'CPU'):
                sc.cycles.device = device
                self._on_gpu(bpy.ops.object.bake, **kind)
                img.pixels.foreach_get(a)
                if a.reshape(-1, 4)[:, :3].max() > 0.01:
                    break
                log(f'  bake {p}: black, a full GPU gives no error: again on the processor')
            else:
                raise RuntimeError(f'the bake of {p} is black')
            px[p] = a.reshape(res, res, 4)
            px[p + '_img'] = img
            log(f'  bake {p} {res}px {time.time() - t:.1f}s')
        for d in self.passes.values():
            d['nt'].links.new(d['bsdf'], d['out'])
        bpy.data.objects.remove(target, do_unlink=True)
        for o in sc.objects:
            o.hide_render = False
        paths = {k: os.path.join(TEX, f'veh_{self.name}_{f}') for k, f in (('col', 'color.jpg'), ('orm', 'orm.png'), ('nrm', 'normal.png'))}
        px['col_img'].filepath_raw, px['col_img'].file_format = paths['col'], 'JPEG'
        px['col_img'].save(quality=92)
        orm = np.dstack([px['ao'][..., 0], px['rough'][..., 0], px['metal'][..., 0], np.ones((res, res), np.float32)])
        for key, a in (('orm', orm), ('nrm', px['normal'])):
            img = bpy.data.images.new(key, res, res, alpha=False)
            img.colorspace_settings.name = 'Non-Color'
            img.pixels.foreach_set(a.astype(np.float32).ravel())
            img.filepath_raw, img.file_format = paths[key], 'PNG'
            img.save()
            bpy.data.images.remove(img)
        for p in ('col', 'rough', 'metal', 'normal', 'ao'):
            bpy.data.images.remove(px[p + '_img'])
        return paths

    def _baked_material(self, paths):
        m = bpy.data.materials.new(f'{self.name}_body')
        m.use_nodes = True
        nt = m.node_tree
        b = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED')
        t = {}
        for k, path in paths.items():
            t[k] = nt.nodes.new('ShaderNodeTexImage')
            t[k].image = bpy.data.images.load(path)
            if k != 'col':
                t[k].image.colorspace_settings.name = 'Non-Color'
        nt.links.new(t['col'].outputs[0], b.inputs['Base Color'])
        sep = nt.nodes.new('ShaderNodeSeparateColor')
        nt.links.new(t['orm'].outputs[0], sep.inputs[0])
        nt.links.new(sep.outputs['Green'], b.inputs['Roughness'])
        nt.links.new(sep.outputs['Blue'], b.inputs['Metallic'])
        from io_scene_gltf2.blender.com.material_helpers import create_settings_group, get_gltf_node_name
        g = nt.nodes.new('ShaderNodeGroup')
        g.node_tree = bpy.data.node_groups.get(get_gltf_node_name()) or create_settings_group(get_gltf_node_name())
        nt.links.new(sep.outputs['Red'], g.inputs['Occlusion'])
        nm = nt.nodes.new('ShaderNodeNormalMap')
        nt.links.new(t['nrm'].outputs[0], nm.inputs['Color'])
        nt.links.new(nm.outputs[0], b.inputs['Normal'])
        return m, t['col'], b

    def finish(self, bake=True, res=2048):
        """Makes the nodes; with `bake` also the atlas and the glb. Returns the objects of the nodes by their name."""
        out = {}
        used = {o for obs in (*self.parts.values(), *self.panes.values(), self.shells) for o in obs}
        for o in list(bpy.data.objects):        # the solids that only cut others
            if o not in used:
                bpy.data.objects.remove(o, do_unlink=True)
        for n, obs in self.parts.items():
            out[n] = self._join(n, [o for o in obs if len(o.data.polygons)])
        for n, obs in self.panes.items():
            out[f'glass_{n}'] = self._join(f'glass_{n}', obs)
        for o in self._dash() if self.dials else []:
            out[o.name] = o
        if self.shells:
            sh = self._join('ray_shell', self.shells)
            sh.data.materials.clear()
            self._lighten(sh)
            out['ray_shell'] = sh
        atlas = [o for n, o in out.items() if n not in ('ray_shell', 'dash_face', 'needle_speed', 'needle_tach') and not n.startswith(('glass_', 'lamp_'))]
        mat = None
        if bake:
            self._unwrap(atlas)
            out['ray_shell'].hide_render = True
            mat, tex, bsdf = self._baked_material(self._bake(atlas, res))
            for o in atlas:
                o.data.materials.clear()
                o.data.materials.append(mat)
                o.data.polygons.foreach_set('material_index', [0] * len(o.data.polygons))
        for o in atlas:
            if 'density' in o.data.attributes:
                o.data.attributes.remove(o.data.attributes['density'])
        for o in list(out.values()):
            if not o.data.uv_layers and o.name != 'ray_shell':
                o.data.uv_layers.new(name='UVMap')
        root = link(bpy.data.objects.new(f'veh_{self.name}', None))
        for n, o in out.items():
            if n[:-3] not in ('tyre', 'rim'):
                o.parent = root
        # the wheels: the mesh round its hub, the same for all corners of its kind
        for k, (c, of) in self.wheels.items():
            w = link(bpy.data.objects.new(f'wheel_{k}', None))
            w.location, w.parent = c, root
            turned = (c.x > 0) != (self.wheels[of][0].x > 0)
            for kind in ('tyre', 'rim'):
                o = out[f'{kind}_{of}']
                if k != of:
                    o = link(o.copy())
                    o.data = o.data.copy()
                    o.name = o.data.name = f'{kind}_{k}'
                    if turned:
                        o.data.transform(Matrix.Rotation(math.pi, 4, 'Z'))
                    out[o.name] = o
                o.parent = w
        for k in {of for _, of in self.wheels.values()}:       # after all copies: these hold the hub in their vertices
            for kind in ('tyre', 'rim'):
                for j, (_, of) in self.wheels.items():
                    if of == k:
                        o = out[f'{kind}_{j}']
                        c = self.wheels[k][0]
                        turned = (self.wheels[j][0].x > 0) != (c.x > 0)
                        o.data.transform(Matrix.Translation(Matrix.Rotation(math.pi, 4, 'Z') @ -c if turned else -c))
        for n, p in list(self.hinges.items()) + list(self.origin.items()):
            out[n].data.transform(Matrix.Translation(-Vector(p)))
            out[n].location = Vector(p)
        for n in self.hinges:
            out[n]['hinge'] = [0.0, 1.0, 0.0]
        for n, a in self.axis.items():
            out[n]['axis'] = list(three(Vector(a).normalized()))
        for n, p in self.empties.items():
            e = link(bpy.data.objects.new(n, None))
            e.location, e['role'], e.parent = Vector(p), n, root
        out['ray_shell'].hide_render = True
        bpy.context.view_layer.update()
        self.out, self.root = out, root
        self.report()
        if bake:
            self.export()
            # the review pictures show the colour of the vehicle as the shader of the game puts it
            nt = mat.node_tree
            sep, N, L = nt.nodes.new('ShaderNodeSeparateColor'), nt.nodes, nt.links
            L.new(tex.outputs[0], sep.inputs[0])
            def m2(op, a, b):
                n = N.new('ShaderNodeMath')
                n.operation = op
                for i, v in enumerate((a, b)):
                    if isinstance(v, (int, float)):
                        n.inputs[i].default_value = v
                    else:
                        L.new(v, n.inputs[i])
                return n.outputs[0]
            ratio = m2('DIVIDE', m2('SUBTRACT', sep.outputs['Red'], sep.outputs['Blue']), m2('MAXIMUM', sep.outputs['Red'], 1e-3))
            st = N.new('ShaderNodeMapRange')
            st.interpolation_type = 'SMOOTHSTEP'
            L.new(ratio, st.inputs[0])
            st.inputs[1].default_value, st.inputs[2].default_value = 0.4, 0.6
            sc = N.new('ShaderNodeVectorMath')
            sc.operation = 'SCALE'
            sc.inputs[0].default_value = self.coat
            L.new(m2('MINIMUM', m2('DIVIDE', sep.outputs['Red'], 0.36), 1.6), sc.inputs['Scale'])
            mx = N.new('ShaderNodeMix')
            mx.data_type = 'RGBA'
            L.new(st.outputs[0], mx.inputs['Factor'])
            L.new(tex.outputs[0], mx.inputs['A'])
            L.new(sc.outputs[0], mx.inputs['B'])
            L.new(mx.outputs['Result'], bsdf.inputs['Base Color'])
        else:
            for s in self.painted:
                s.default_value = (*self.coat, 1)
        return out

    def report(self):
        lo, hi = Vector((1e9,) * 3), Vector((-1e9,) * 3)
        total = 0
        for n, o in self.out.items():
            if n == 'ray_shell':
                continue
            total += tris(o)
            for v in o.data.vertices:
                c = o.matrix_world @ v.co
                lo, hi = Vector(map(min, lo, c)), Vector(map(max, hi, c))
        log(f'{self.name}: {total} triangles; x {lo.x:.3f}..{hi.x:.3f} y {lo.y:.3f}..{hi.y:.3f} z {lo.z:.3f}..{hi.z:.3f}; size {tuple(round(v, 3) for v in hi - lo)}')
        log('  ' + ', '.join(f'{n} {tris(o)}' for n, o in self.out.items()))
        need = ['body', 'steering', 'lamp_front', 'lamp_rear', 'dash_face', 'ray_shell', 'glass_0'] + [f'{k}_{c}' for c in CORNERS for k in ('tyre', 'rim')]
        fail = [n for n in need if n not in self.out] + [n for n in ('seat_0', 'eye_0', 'exit_L', 'exit_R', 'light_front', 'engine', 'fuel', 'exhaust') if n not in self.empties]
        bm = bmesh.new()
        bm.from_mesh(self.out['ray_shell'].data)
        loose = sum(len(e.link_faces) != 2 for e in bm.edges)
        bm.free()
        if loose or tris(self.out['ray_shell']) > 3000:
            fail.append(f'ray_shell: {loose} open edges, {tris(self.out["ray_shell"])} triangles')
        # a pane behind the shell would stop each bullet
        tree = self.tree(self.out['ray_shell'])
        for n, o in self.out.items():
            if n.startswith('glass_'):
                f = max(o.data.polygons, key=lambda p: p.area)
                for s in (1, -1):
                    if tree.ray_cast(f.center - f.normal * s * 0.05, f.normal * s, 0.10)[0] is not None:
                        fail.append(f'{n}: behind the ray shell')
                        break
        log('  CHECK ' + ('ok' if not fail else 'FAIL: ' + '; '.join(fail)))
        self.fail = fail

    def export(self):
        os.makedirs(RAW, exist_ok=True)
        path = os.path.join(RAW, f'veh_{self.name}.glb')
        select_only([self.root] + list(self.root.children_recursive), self.root)
        bpy.ops.export_scene.gltf(filepath=path, export_format='GLB', use_selection=True, export_extras=True, export_yup=True, export_apply=True, export_tangents=False,
                                  export_animations=False, export_image_format='AUTO', export_cameras=False, export_lights=False, export_morph=False, export_skins=False)
        data = open(path, 'rb').read()
        n = struct.unpack_from('<I', data, 12)[0]
        js = json.loads(data[20:20 + n])
        for x in js['nodes']:
            x['name'] = re.sub(r'\.\d{3}$', '', x.get('name', ''))
        for m in js['materials']:
            if '_lamp_' in m['name']:
                m['emissiveFactor'] = [1.0, 1.0, 1.0]
                m.setdefault('extensions', {})['KHR_materials_emissive_strength'] = {'emissiveStrength': 0.0}
                if 'KHR_materials_emissive_strength' not in js.setdefault('extensionsUsed', []):
                    js['extensionsUsed'].append('KHR_materials_emissive_strength')
        jb = json.dumps(js, separators=(',', ':')).encode()
        jb += b' ' * (-len(jb) % 4)
        rest = data[20 + n:]
        open(path, 'wb').write(struct.pack('<4sII', b'glTF', 2, 20 + len(jb) + len(rest)) + struct.pack('<I4s', len(jb), b'JSON') + jb + rest)
        log(f'{path}: {os.path.getsize(path) / 1e6:.2f} MB')

    # ------------------------------------------------------------------------- pictures

    def review(self, views=None, size=(960, 640), samples=32, doors=0.0):
        """Pictures for the eye: blender/previews/veh_<name>_<view>.png. `doors` = how far the doors stand open (rad)."""
        sc = bpy.context.scene
        sc.render.engine, sc.cycles.device = 'CYCLES', self._gpu()
        sc.cycles.samples, sc.cycles.use_denoising = samples if sc.cycles.device == 'GPU' else 12, True
        sc.view_settings.view_transform = 'AgX'
        sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = *size, 100
        sc.render.image_settings.file_format = 'PNG'
        sky = sc.world.node_tree
        bg = next(n for n in sky.nodes if n.type == 'BACKGROUND')
        bg.inputs[0].default_value, bg.inputs[1].default_value = (0.62, 0.70, 0.80, 1), 0.9
        sun = link(bpy.data.objects.new('sun', bpy.data.lights.new('sun', 'SUN')))
        sun.data.energy, sun.data.angle = 3.2, 0.05
        sun.rotation_euler = (math.radians(48), 0, math.radians(-38))
        me = bpy.data.meshes.new('ground')
        me.from_pydata([(-30, -30, 0), (30, -30, 0), (30, 30, 0), (-30, 30, 0)], [], [(0, 1, 2, 3)])
        me.materials.append(self._plain('ground', (0.20, 0.20, 0.19), 0.95))
        link(bpy.data.objects.new('ground', me))
        for k, side in (('FL', 1), ('FR', -1), ('RL', 1), ('RR', -1)):
            if doors and f'door_{k}' in self.out:
                self.out[f'door_{k}'].rotation_euler = (0, 0, side * doors * self.door_way.get(k, -1))
        pts = [o.matrix_world @ v.co for n, o in self.out.items() if n != 'ray_shell' for v in o.data.vertices]
        lo, hi = Vector(map(min, *pts)), Vector(map(max, *pts))
        c, span = (lo + hi) / 2, (hi - lo).length
        cam = link(bpy.data.objects.new('cam', bpy.data.cameras.new('cam')))
        sc.camera = cam
        cam.data.clip_start = 0.02
        every = {'left': (-1, 0, 0.02), 'right': (1, 0, 0.02), 'front': (0, 1, 0.02), 'back': (0, -1, 0.02), 'top': (0, -0.001, 1), 'fl': (-0.8, 1, 0.35), 'rr': (0.8, -1, 0.35), 'fr_low': (0.9, 1, 0.08)}
        for n in views or list(every) + ['driver', 'driver_down', 'cabin']:
            if n in every:
                d = Vector(every[n]).normalized()
                flat = n in ('left', 'right', 'front', 'back', 'top')
                cam.data.type = 'ORTHO' if flat else 'PERSP'
                cam.data.ortho_scale = (hi.y - lo.y) * 1.08 if n in ('left', 'right', 'top') else max((hi.z - lo.z) * size[0] / size[1], hi.x - lo.x) * 1.08
                cam.data.lens = 50
                cam.location = c + d * (20 if flat else span * 1.28)
                cam.rotation_euler = (0, 0, math.pi / 2) if n == 'top' else (-d).to_track_quat('-Z', 'Y').to_euler()
            else:
                eye = Vector(self.empties['eye_0'])
                cam.data.type, cam.data.angle = 'PERSP', math.radians(86)
                way = {'driver': Vector((0, 1, -0.10)), 'driver_down': Vector((0.18, 1, -0.75)), 'cabin': Vector((-eye.x * 1.6 + 0.35, -1, -0.45))}[n]
                cam.location = eye if n != 'cabin' else eye + Vector((0, 0.35, 0.12))
                cam.rotation_euler = way.to_track_quat('-Z', 'Y').to_euler()
            sc.view_settings.exposure = 0.0 if n in every else 2.0        # the eye gets used to the cabin
            sc.render.filepath = os.path.join(PREV, f'veh_{self.name}_{n}.png')
            self._on_gpu(bpy.ops.render.render, write_still=True)
        log('review done')

    door_way = {}      # +1 for a door with its hinge at the rear edge
