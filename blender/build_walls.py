"""The check and the pictures of the clips at a wall of sandbags (zombies/walls.py), for the game Kalkune (#130). build_clips.py makes the file.

  python3 blender/build_walls.py make <dir of the unpacked zombies_<rig>.glb> <game/zombies/wall_clips.json of Kalkune>      the ways of the root
  python3 blender/build_walls.py check <the same dir>
  blender -b --factory-startup -P blender/build_walls.py -- sheets <the same dir> [rig ...]    -> blender/previews/walls_<rig>.png
"""
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_clips as B     # noqa: E402
from zombies import walls as K     # noqa: E402
from zombies import quat as Q     # noqa: E402


def inside(p, at):
    """m that a point (n, 3) is in the sacks: the least way out over the top or the two faces."""
    f = -p[..., 1] - at
    return np.minimum(np.minimum(K.THICK / 2 - np.abs(f), K.TOP - p[..., 2]), p[..., 2] + 9)


def check(folder):
    bad = 0
    for rig in K.CLIPS:
        d = B.Files(folder, rig)
        w = K.Waller(d.r, rig, d.skin, d.clip('Idle1'), d.clip('CrawlIdle'))
        for name, c in w.make().items():
            pts = d.skin.points(c)
            pts[..., 1] -= c.root[:, None]
            H = c.heads()
            H[..., 1] -= c.root[:, None]
            deep = np.clip(inside(pts, K.AT[name]), 0, None)
            low = pts[..., 2].min(1)
            near = d.r.bones
            owner = d.skin.j[np.arange(d.skin.j.shape[0]), d.skin.w.argmax(1)]
            if '-v' in sys.argv:
                for i in range(0, c.n, 3):
                    a, b = deep[i].argmax(), pts[i, :, 2].argmin()
                    if deep[i, a] > .06 or pts[i, b, 2] < -.05:
                        print('   ', round(i / 30, 2), 's in the wall', deep[i, a].round(3), near[owner[a]], (deep[i] > .06).mean().round(3), ' low', pts[i, b, 2].round(3), near[owner[b]])
            slide = max(np.linalg.norm(np.diff(H[-4:, d.r.idx[f'foot_{s}']], axis=0), axis=1).max() for s in 'lr')
            v = np.linalg.norm(np.diff(H, axis=0), axis=2)
            jump = v.max()
            if '-v' in sys.argv:
                i, k = np.unravel_index(v.argmax(), v.shape)
                print('    quickest', near[k], 'at', round(i / 30, 2), 's')
            part = (deep > .06).mean(1).max()
            say = f'{rig:5} {name:10} skin in the wall {deep.max():.3f} m (frame {deep.max(1).argmax()}, {100 * part:.1f} % deeper than 6 cm), under the ground {-low.min():.3f} m, last feet {slide:.3f} m, quickest joint {jump * 30:.1f} m/s'
            wrong = part > .02 or low.min() < -.05 or jump * 30 > (16 if name == 'WallVault' else 11)
            bad += wrong
            print('FAIL ' if wrong else 'ok   ', say)
    return bad


def make(folder, path):
    """{top, clips: {name: {at = m to the middle of the wall, over = m to the last place, s, root = m of each frame at 30 a second}}}"""
    out = {}
    for rig in K.CLIPS:
        for name, c in K.make(B.Files(folder, rig)).items():
            if name in K.OVER:
                now = dict(at=K.AT[name], over=K.OVER[name], s=round((c.n - 1) / 30, 4), root=[round(float(x), 3) for x in c.root])
                assert out.setdefault(name, now) == now, (rig, name)
    with open(path, 'w') as f:
        f.write('{\n "top": %s,\n "clips": {\n%s\n }\n}\n' % (K.TOP, ',\n'.join(f'  {json.dumps(k)}: {json.dumps(v)}' for k, v in out.items())))


def sheets(folder, rigs, times=12):
    import bpy
    import mathutils
    from zombies.climb_sheets import PREV, shot, thing
    os.makedirs(PREV, exist_ok=True)
    for rig in rigs or K.CLIPS:
        d = B.Files(folder, rig)
        name = next(n['name'] for n in d.g.nodes if n.get('name', '').endswith('_1') and 'mesh' in n)
        skin = B.Skin(d.g, d.r, [n['name'] for n in d.g.nodes if 'mesh' in n and n['name'].endswith('_1') and n['name'] != name])
        prim = d.g.j['meshes'][next(n for n in d.g.nodes if n.get('name') == name)['mesh']]['primitives'][0]
        faces = d.g.array(prim['indices']).reshape(-1, 3)
        lines = []
        for clip, c in K.make(d).items():
            for ob in list(bpy.data.objects):
                bpy.data.objects.remove(ob, do_unlink=True)
            thing('ground', [(-9, -9, 0), (9, -9, 0), (9, 9, 0), (-9, 9, 0)], [(0, 1, 2, 3)], (.45, .52, .36, 1))
            a, b = -K.AT[clip] - K.THICK / 2, -K.AT[clip] + K.THICK / 2
            box = [(x, y, z) for z in (0, K.TOP) for x, y in ((-.45, a), (.45, a), (.45, b), (-.45, b))]
            thing('wall', box, [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], (.74, .62, .42, 1))
            body = thing('body', skin.p, faces, (.72, .82, .80, 1))
            body.data.shade_smooth()
            scn = bpy.context.scene
            scn.render.engine = 'BLENDER_WORKBENCH'
            scn.display.shading.light, scn.display.shading.color_type = 'STUDIO', 'OBJECT'
            scn.display.shading.show_cavity = scn.display.shading.show_shadows = True
            scn.view_settings.view_transform = 'Standard'
            scn.render.resolution_x, scn.render.resolution_y, scn.render.resolution_percentage = 260, 250, 100
            scn.render.image_settings.file_format = 'PNG'
            cam = bpy.data.objects.new('cam', bpy.data.cameras.new('cam'))
            scn.collection.objects.link(cam)
            scn.camera, cam.data.lens = cam, 50
            fr = np.linspace(0, c.n - 1, times).round().astype(int)
            pts = skin.points(c, fr)
            pts[..., 1] -= c.root[fr][:, None]
            for at in ((4.0, -.8, 1.3), (-2.2, -3.6, 2.0)):
                line = []
                for i, p in enumerate(pts):
                    mid = -.5 - c.root[fr[i]] * .5
                    cam.location = (at[0], at[1] + mid + .5, at[2])
                    cam.rotation_euler = (mathutils.Vector((0, mid, .95)) - cam.location).to_track_quat('-Z', 'Y').to_euler()
                    body.data.vertices.foreach_set('co', p.astype(np.float32).ravel())
                    body.data.update()
                    line.append(shot())
                lines.append(np.concatenate(line, 1))
        a = np.concatenate(lines[::-1], 0)
        img = bpy.data.images.new(rig, a.shape[1], a.shape[0])
        img.pixels.foreach_set(a.ravel())
        img.filepath_raw = os.path.join(PREV, f'walls_{rig}.png')
        img.file_format = 'PNG'
        img.save()


if __name__ == '__main__':
    args = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else sys.argv[1:]
    if args[0] == 'sheets':
        sheets(args[1], args[2:])
    elif args[0] == 'make':
        make(*args[1:3])
    else:
        sys.exit(int(check(args[1]) > 0))
