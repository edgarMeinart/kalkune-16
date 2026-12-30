"""Film the exported tracks at game speed. Run inside Blender after review.py.

  blender -b -P blender/zombies/reel.py -- data/glb/zombies_avg.glb avg_worker /tmp/films [Walk1 Bite ...]
"""
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile

import bpy
import numpy as np
from mathutils import Matrix

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import build_chars as C
from zombies import bake, review
from zombies.motion import FPS
from zombies.sheets import pose


def duplicate(scene, arm, body):
    """Two linked actors sharing one action, seen at three quarters and in profile."""
    assert body.parent == arm
    twin = arm.copy()
    view = body.copy()
    view.parent = twin
    for m in view.modifiers:
        if m.type == 'ARMATURE':
            m.object = twin
    for obj in (twin, view):
        scene.collection.objects.link(obj)
    return [(arm, body, Matrix.Rotation(math.radians(26), 4, 'Z') @ arm.matrix_world),
            (twin, view, Matrix.Rotation(math.radians(-78), 4, 'Z') @ arm.matrix_world)]


def compose(scene, actors, clip, count, rise):
    """Frame the union of the poses, without panning with the hips or cutting off a hand."""
    graph = bpy.context.evaluated_depsgraph_get()
    lo = np.full((2, 3), np.inf)
    hi = -lo.copy()
    for arm, body, bind in actors:
        arm.matrix_world = bind
        pose(arm, clip, 0)
    for i in range(count + 1):
        scene.frame_set(i)
        for j, (_, body, _) in enumerate(actors):
            obj = body.evaluated_get(graph)
            mesh = obj.data
            p = np.empty(len(mesh.vertices) * 3, np.float32)
            mesh.vertices.foreach_get('co', p)
            m = np.array(obj.matrix_world)
            q = p.reshape(-1, 3) @ m[:3, :3].T + m[:3, 3]
            t = i / count
            q[:, 2] += 4 * rise * t * (1 - t)
            lo[j] = np.minimum(lo[j], q.min(0))
            hi[j] = np.maximum(hi[j], q.max(0))
    w = hi[:, 0] - lo[:, 0]
    h = max(hi[:, 2].max(), .85)
    span = max(2.07 * h, w.sum() * 1.16 + .28)
    gap = max(.22, (span - w.sum()) * .34)
    x = -(w.sum() + gap) / 2
    for j, (arm, _, bind) in enumerate(actors):
        arm.matrix_world = Matrix.Translation((x - lo[j, 0], 0, 0)) @ bind
        x += w[j] + gap
    mid = h * .54
    C.look_at(scene.camera, (0, -10, mid + 1.15), (0, -.10, mid))
    scene.camera.data.type = 'ORTHO'
    scene.camera.data.ortho_scale = span


def film(path, look, dest, only):
    scene, arm = review.setup(str(path.resolve()), look, False)
    actors = duplicate(scene, arm, scene.objects['z_' + look])
    turn = None
    if look == 'chainsawhead':
        from zombies.specialists import chain
        turn = chain.preview(actors[0][1].data)
    jaw = None
    if look in ('sharkhead', 'frog'):
        from zombies.specialists import jaws
        jaw = jaws.preview(actors[0][1].data, look == 'frog')
        hit = json.loads(path.with_name(look + '.json').read_text())['clips']['Bite']['hit']
    if bake.device() == 'OPTIX':
        scene.cycles.denoiser = 'OPTIX'
        scene.cycles.denoising_use_gpu = True
    scene.render.resolution_x = 1024
    scene.render.resolution_y = 576
    scene.render.image_settings.file_format = 'PNG'
    scene.render.image_settings.compression = 12
    scene.cycles.samples = 4
    dest.mkdir(exist_ok=True, parents=True)
    for name in only or sorted(a.name for a in bpy.data.actions):
        act = bpy.data.actions[name]
        count = round(np.ptp(act.frame_range))
        assert round(act.frame_range[0]) == 0 and count > 0
        # In the game the controller adds this displacement to the root.
        rise = {'frog': .89, 'jumper': 1.85}.get(look, 0.) if name == 'Leap' else 0.
        compose(scene, actors, name, count, rise)
        rest = [arm.matrix_world.copy() for arm, _, _ in actors]
        with tempfile.TemporaryDirectory() as work:
            for i in range(count):
                if rise:
                    t = i / count
                    delta = Matrix.Translation((0, 0, 4 * rise * t * (1 - t)))
                    for (arm, _, _), bind in zip(actors, rest):
                        arm.matrix_world = delta @ bind
                if jaw:
                    jaw(i / FPS - hit if name == 'Bite' else -1.)
                if turn:
                    turn(i / FPS)
                scene.frame_set(i)
                scene.render.filepath = str(Path(work) / ('%04d.png' % i))
                bpy.ops.render.render(write_still=True)
            label = f'{look}   /   {name}      {count / FPS:.2f} s'
            subprocess.run(['ffmpeg', '-v', 'error', '-y', '-framerate', str(FPS), '-i', work + '/%04d.png',
                            '-vf', "drawtext=font=DejaVuSans:text='" + label + "':x=22:y=18:fontsize=19:fontcolor=white:shadowx=1:shadowy=1",
                            '-c:v', 'libx264', '-crf', '15', '-threads', '4', '-pix_fmt', 'yuv420p', '-movflags', '+faststart',
                            str(dest / (name + '.mp4'))], check=True)


if __name__ == '__main__':
    source, who, output, *clips = sys.argv[sys.argv.index('--') + 1:]
    film(Path(source), who, Path(output), clips)
