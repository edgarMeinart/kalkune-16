"""Builds the people of the menu (wire `look` 0 .. 7, 10, 12) with the faces of their portraits and puts them behind the old
people, after build_chars.py, `tools/pack_glb.sh chars_m.glb chars_f.glb` and build_elders.py. The data of the skeleton, the clips and the
other looks does not change (faces/merge.py). Needs the Blender profile of the project (tools/setup_mpfb.sh), Python with numpy, scipy and
Pillow, and the portraits of the page: game/menu/art of the repository Kalkune beside this one, or KALKUNE_ART.

  BLENDER_USER_RESOURCES=$PWD/.blender-user blender -b -P blender/build_faces.py -- base      once: the body without its clothes
  python3 blender/build_faces.py [stage ...] [look ...]                                       the rest, without Blender
  python3 blender/build_faces.py check                                                        unpacks the new files (needs Godot)
  blender -b -P blender/build_faces.py -- views [number ...]                                  still pictures of the looks 0 .. 12
  python3 blender/build_faces.py sheet [number ...]                                           blender/previews/faces.png

Stages (default: mesh merge):
  mesh    the head, the hair, the glasses and the textures of each look, the colours of the clothes  -> data/glb/faces/
  merge   packs the looks and adds them    -> data/glb/faces/out/chars_m.glb, chars_f.glb, chars_meta.json: copy them to models/ of Kalkune
The shape of a head: faces/heads.json, that faces/likeness.py finds from the portrait. The portraits are pictures of the menu; the photos
of people are never a source here. Sources: MPFB / MakeHuman (CC0). The hair, the glasses and the textures are made here.
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from faces import base as B                    # noqa: E402
from faces.looks import LOOKS                  # noqa: E402

STAGES = ('base', 'mesh', 'merge', 'check', 'views', 'sheet')


def mesh(i):
    from faces import hair, paint
    from faces.mesh import Man
    m = Man(i)
    a, h = m.arrays(), hair.cards(m)
    paint.paint(m, a)
    np.savez_compressed(os.path.join(B.CACHE, f'{i}_mesh.npz'), **a, **{'h_' + k: v for k, v in (h or {}).items()}, cam=m.cam, off=m.h.off, k=m.h.k, up=m.h.up)
    print('[faces]', i, 'triangles', len(a['f']), 'hair', len(h['f']) if h else 0, flush=True)


def main(args):
    stages = [a for a in args if a in STAGES] or ['mesh', 'merge']
    names = [a for a in args if a not in STAGES] or list(LOOKS)
    if 'base' in stages:
        os.makedirs(B.CACHE, exist_ok=True)
        for b in 'mf':
            B.dump(os.path.join(B.CACHE, f'base_{b}.npz'), b)
    if 'mesh' in stages:
        from faces import clothes
        for i in clothes.SUITS:
            clothes.paint(i)
        for i in names:
            mesh(i)
    if 'merge' in stages:
        from faces import merge
        merge.main()
    if {'check', 'views', 'sheet'} & set(stages):
        from faces import sheets
        os.makedirs(sheets.CHECK, exist_ok=True)
        numbers = [a for a in args if a.isdigit()] or range(13)
        if 'check' in stages:
            sheets.check()
        if 'views' in stages:
            sheets.views(numbers)
        if 'sheet' in stages:
            sheets.sheet(numbers, os.path.join(B.ROOT, 'blender', 'previews', 'faces.png'))


if __name__ == '__main__':
    main(sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else [] if 'bpy' in sys.modules else sys.argv[1:])
