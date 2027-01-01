"""Builds the guns that are modelled by us: web/public/arsenal2.glb (w_akm, w_sks, w_mosin, w_toz34, w_saiga12, w_ppsh, w_dp27, w_gl6).

    blender -b -P blender/build_guns.py            all guns: textures, data/glb/arsenal2.glb, previews
    GUNS_ONLY=w_akm,w_sks                          only these (previews, no GLB)
    GUNS_FAST=1                                    no textures: the previews show the source materials (20 s for a gun)
    GUNS_BAKE=w_ppsh                               all guns and the GLB, but only these get new textures: the others keep those of blender/tex/props
                                                   (only on the computer that made them: another one packs the UV islands in another way, so bake all guns there)
    GUNS_VIEWS=side,eye                            only these previews: left, side, quarter, rear, top, front, eye, parts, or x,y,z,size[,dx,dy,dz]:name (mm, a close-up);
                                                   + before a view: the moving parts stand at the end of their way

blender/weapons/<root>.py has `model()` with the tools of blender/weapons/gun_kit.py. It makes the parts (`take`) and returns, in mm in
the weapon frame, what blender/weapons/README.md asks for: muzzle, sight, eye, mounts, rail, grips (+ lens, sight_iron, eye_iron for a
scope of its own) and checks [(name, measured, real), ...]. Then the same bake, empties and export as blender/build_props.py.
Previews: blender/previews/gun_<root>_<view>.png.
"""
import bpy, math, os, sys, time
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'blender', 'weapons'))
import gun_kit as G

A, P = G.A, G.P
link, bbox, select_only = P['link'], P['bbox'], P['select_only']
GUNS = ['w_akm', 'w_sks', 'w_mosin', 'w_toz34', 'w_saiga12', 'w_ppsh', 'w_dp27', 'w_gl6']
BAKE = [r for r in os.environ.get('GUNS_BAKE', '').split(',') if r]
ONLY = [r for r in os.environ.get('GUNS_ONLY', '').split(',') if r]
FAST = os.environ.get('GUNS_FAST') == '1'
VIEWS = [v for v in os.environ.get('GUNS_VIEWS', 'side,left,quarter,rear,top,eye').split(';' if ';' in os.environ.get('GUNS_VIEWS', '') or ':' in os.environ.get('GUNS_VIEWS', '') else ',') if v]
RES = (2048, 1024, 1024)
CUT = 300.0        # mm: no chart of the atlas is longer
HIDDEN = ('clip', 'round')      # parts that the game shows only for a moment


def build(root):
    t0 = time.time()
    G.PARTS.clear()
    G.OUT.clear()
    path = os.path.join(ROOT, 'blender', 'weapons', f'{root}.py')
    space = {'__file__': path, '__name__': root}
    exec(compile(open(path).read(), path, 'exec'), space)
    info = space['model']()
    assert not G.OUT, f'{root}: solids without take()'
    mm = lambda v: tuple(c / 1000 for c in v)
    for k in ('muzzle', 'sight', 'eye', 'sight_iron', 'eye_iron'):
        if k in info:
            info[k] = mm(info[k])
    info['mounts'] = {k: mm(v) for k, v in info.get('mounts', {}).items()}
    info['grips'] = {k: (mm(v[0]), *v[1:]) for k, v in info.get('grips', {}).items()}
    if 'lens' in info:
        info['lens'] = dict(pos=mm(info['lens']['pos']), r=info['lens']['r'] / 1000)
    parts = []
    for role, (obs, extras) in list(G.PARTS.items()):
        cut_long(obs)
        G.OUT[:] = obs
        ob = A['finish'](f'{root}_{role}', role)
        for k, v in extras.items():
            ob[k] = v
        parts.append(ob)
    rob = link(bpy.data.objects.new(root, None))
    if 'rail' in info:
        rob['rail'] = info['rail']
    for ob in parts:
        ob.parent = rob
    P['add_empties'](rob, info)
    bpy.context.view_layer.update()
    tris = {ob['role']: sum(len(p.vertices) - 2 for p in ob.data.polygons) for ob in parts}
    lo, hi = bbox(parts)
    print(f'\n{root}: {tris} = {sum(tris.values())} triangles, box mm {[round(c * 1000, 1) for c in lo]} {[round(c * 1000, 1) for c in hi]}, {time.time() - t0:.0f}s')
    for name, got, real in info.get('checks', []):
        print(f'  {"ok " if abs(got - real) <= max(1.5, 0.01 * abs(real)) else "BAD"} {name}: {got:.1f} (real {real})')
    sights(parts, info)
    return dict(root=rob, parts=parts, info=info)


def cut_long(obs):
    """Edges at the planes y = n * CUT, so that the atlas can cut long faces there."""
    import bmesh
    for ob in obs:
        y = [v.co.y for v in ob.data.vertices]
        planes = [k * CUT for k in range(math.floor(min(y) / CUT) + 1, math.ceil(max(y) / CUT))]
        if not planes:
            continue
        bm = bmesh.new()
        bm.from_mesh(ob.data)
        for c in planes:
            bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=(0, c, 0), plane_no=(0, 1, 0), dist=1e-4)
        bm.to_mesh(ob.data)
        bm.free()


def sights(parts, info):
    """Is the line of the sights free? A ray from the eye 0.4 mm over the tip of the front sight (or through the middle of the lens)."""
    for eye, aim, who in (('eye', 'sight', 'sights'), ('eye_iron', 'sight_iron', 'irons')):
        if eye not in info:
            continue
        optic = who == 'sights' and 'lens' in info
        a, b = Vector(info[eye]), Vector(info[aim])
        far = (Vector(info['lens']['pos']) - a).length - 2e-4 if optic else 3.0
        up = Vector((0, 0, 0 if optic else 4e-4))
        way = Vector((0, 1, 0)) if optic else (b - a).normalized()
        tip = False
        for ob in parts:
            if ob['role'] in HIDDEN or (who == 'irons' and ob['role'] == 'scope'):
                continue
            t = BVHTree.FromPolygons([v.co[:] for v in ob.data.vertices], [p.vertices[:] for p in ob.data.polygons])
            hit = t.ray_cast(a + up, way, far)
            if hit[0] is not None:
                print(f'  BAD the {who} are blocked by {ob["role"]} at {[round(c * 1000, 1) for c in hit[0]]}')
            tip |= t.ray_cast(b - Vector((0, 0.02, 3e-4)), Vector((0, 1, 0)), 0.04)[0] is not None
        if not optic:
            print(f'  {"ok " if tip else "BAD"} the tip of the front sight is at the point `{aim}`')


def texture(r):
    parts, root = r['parts'], r['root'].name
    A['unwrap'](parts, CUT, 8)
    if BAKE and root not in BAKE:
        paint(parts, root, {k: os.path.join(P['TEX'], f'{root}_{n}') for k, n in (('col', 'color.jpg'), ('orm', 'orm.png'), ('nrm', 'normal.png'))})
        return
    # one joined copy: Blender lays the margin of each baked object over the charts of the others. Parts that move stand apart,
    # so that the shadow of the closed bolt is not on the open one
    copies = []
    for i, ob in enumerate(parts):
        c = link(ob.copy())
        c.data = ob.data.copy()
        c.parent = None
        c.matrix_world = Matrix.Translation((i * 0.5, 0, 0)) if ob['role'] in HIDDEN + ('mag', 'barrels') else Matrix()
        copies.append(c)
    select_only(copies, copies[0])
    if len(copies) > 1:
        bpy.ops.object.join()
    one = bpy.context.view_layer.objects.active
    P['FAST'] = False
    paths = P['bake'](one, root, RES)
    bpy.data.objects.remove(one, do_unlink=True)
    # without free memory on the graphics card Cycles writes an empty picture and only logs an error
    a = bpy.data.images.load(paths['orm'])
    mean = P['pixels'](a)[..., :3].mean((0, 1))
    bpy.data.images.remove(a)
    if min(mean) < 0.02:
        raise SystemExit(f'{root}: an empty map {mean}: is the memory of the graphics card full?')
    paint(parts, root, paths)


def paint(parts, root, paths):
    m = P['export_material'](root, paths)
    for ob in parts:
        ob.data.materials.clear()
        ob.data.materials.append(m)
        ob.data.polygons.foreach_set('material_index', [0] * len(ob.data.polygons))


def stand(r, opened):
    """The moving parts at rest, or at the end of their way with the hidden parts shown."""
    for o in r['parts']:
        o.hide_render = o['role'] in HIDDEN and not opened
        m = Matrix()
        if opened and 'hinge' in o and 'travel' in o:
            at = Matrix.Translation(Vector(o['hinge']))
            m = at @ Matrix.Rotation(math.radians(o['travel']), 4, Vector(o['axis']) if 'axis' in o else 'X') @ at.inverted()
        elif opened and 'travel' in o and o['role'] == 'bolt':
            m = Matrix.Translation((0, -o['travel'], 0)) @ Matrix.Rotation(math.radians(o['lift'] if 'lift' in o else 0), 4, 'Y')
        o.matrix_world = m


def preview(results):
    sc = bpy.context.scene
    sc.render.engine = 'CYCLES'
    sc.cycles.device = P['cycles_device']()
    sc.cycles.samples = 24 if FAST else 64
    sc.cycles.use_denoising = True
    sc.render.resolution_percentage = 100
    sc.render.image_settings.file_format = 'PNG'
    sc.view_settings.view_transform = 'AgX'
    P['setup_preview_world']()
    next(n for n in sc.world.node_tree.nodes if n.type == 'BACKGROUND').inputs['Strength'].default_value = 0.8
    cam = link(bpy.data.objects.new('cam', bpy.data.cameras.new('cam')))
    cam.data.clip_start, cam.data.clip_end = 0.004, 20
    sc.camera = cam
    lights = []
    for loc, pw, sz in (((1.2, -1.2, 1.8), 210, 1.0), ((-1.6, -0.6, 0.8), 110, 1.6), ((0.3, 1.8, 1.0), 170, 0.8), ((0.4, 0.2, -1.6), 25, 2.0)):
        ld = bpy.data.lights.new('l', 'AREA')
        lights.append((link(bpy.data.objects.new('l', ld)), Vector(loc), pw, sz))
    for r in results:
        name = r['root'].name
        for o in sc.objects:
            if o.type == 'MESH':
                o.hide_render = o not in r['parts'] or o['role'] in HIDDEN
        lo, hi = bbox([p for p in r['parts'] if p['role'] not in HIDDEN])
        c, size = (lo + hi) / 2, hi - lo
        for lo_, loc, pw, sz in lights:
            lo_.location = c + loc * 0.9
            lo_.rotation_euler = (c - lo_.location).to_track_quat('-Z', 'Y').to_euler()
            lo_.data.energy, lo_.data.size = pw * 0.30, sz * 0.9
        for v in VIEWS:
            opened = v.startswith('+')
            v = v.lstrip('+')
            if v == 'irons' and 'eye_iron' not in r['info']:
                continue
            at, tag = c, v
            stand(r, opened)
            sc.render.resolution_x, sc.render.resolution_y = 1800, 620
            cam.data.type = 'ORTHO'
            cam.data.ortho_scale = max(size.y * 1.04, size.z * 1.06 * 1800 / 620)
            way = {'side': (1, 0, 0), 'left': (-1, 0, 0), 'top': (0, 0, 1), 'quarter': (0.8, 0.55, 0.45), 'rear': (-0.35, -0.9, 0.5), 'front': (0.45, 1, 0.3)}.get(v, (1, 0, 0))
            if v in ('eye', 'irons'):
                e = r['info']['eye_iron' if v == 'irons' else 'eye']
                cam.data.type = 'PERSP'
                cam.data.lens_unit, cam.data.angle = 'FOV', math.radians(40)
                sc.render.resolution_x, sc.render.resolution_y = 1000, 760
                cam.location = Vector(e)
                cam.rotation_euler = Vector((0, 1, 0)).to_track_quat('-Z', 'Y').to_euler()
                for o in r['parts']:
                    if o['role'] == 'scope':
                        o.hide_render = v == 'irons'
            else:
                if ':' in v:             # a close-up: x,y,z,size[,dx,dy,dz]:name
                    nums, tag = v.split(':')
                    n = [float(q) for q in nums.split(',')]
                    at = Vector(n[:3]) / 1000
                    way = n[4:7] or (1, -0.4, 0.35)
                    sc.render.resolution_x, sc.render.resolution_y = 1200, 850
                    cam.data.ortho_scale = n[3] / 1000
                elif v == 'quarter':
                    sc.render.resolution_x, sc.render.resolution_y = 1700, 1100
                elif v in ('rear', 'front'):
                    sc.render.resolution_x, sc.render.resolution_y = 1100, 900
                    cam.data.ortho_scale = max(size.y * 0.62, size.z * 1.3)
                d = Vector(way).normalized()
                cam.location = at + d * 3
                cam.rotation_euler = ((Matrix(((0, -1, 0), (1, 0, 0), (0, 0, 1))).to_euler() if v == 'top' else (-d).to_track_quat('-Z', 'Y').to_euler()))
            p = os.path.join(P['PREV'], f'gun_{name}_{tag}.png')
            sc.render.filepath = p
            bpy.ops.render.render(write_still=True)
            print('  preview', p, flush=True)
        stand(r, False)
    for o in sc.objects:
        o.hide_render = False
    for lo_, *_ in lights:
        bpy.data.objects.remove(lo_, do_unlink=True)
    bpy.data.objects.remove(cam, do_unlink=True)


def main():
    t0 = time.time()
    P['clear_scene']()
    sc = bpy.context.scene
    if sc.world is None:
        sc.world = bpy.data.worlds.new('World')
    have = [r for r in GUNS if (r in ONLY if ONLY else os.path.exists(os.path.join(ROOT, 'blender', 'weapons', f'{r}.py')))]
    results = [build(r) for r in have]
    if not FAST:
        for r in results:
            texture(r)
    preview(results)
    if not FAST and not ONLY:
        p = P['export_glb'](results, 'arsenal2.glb')
        print(f'{p}: {os.path.getsize(p) / 1e6:.2f} MB')
    print(f'done in {time.time() - t0:.0f}s', flush=True)


if __name__ == '__main__':
    main()
