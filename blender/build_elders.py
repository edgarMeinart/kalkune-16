"""Builds the 4 old people (wire `look` 8 .. 11) and puts them into the published body files. The data of
the skeleton, the clips and the other looks of web/public/chars_{m,f}.glb does not change (elders/merge.py). Run it with the Blender profile of the project
(tools/setup_mpfb.sh), after build_chars.py and `tools/pack_glb.sh chars_m.glb chars_f.glb`:

  BLENDER_USER_RESOURCES=$PWD/.blender-user blender -b -P blender/build_elders.py -- [stage ...] [look ...]

Stages (default: all, in this order):
  mesh    the body, the clothes, the hair of each look, the baked maps    -> data/glb/elders/<look>_mesh.npz, _maps{A,B}.npz, .json
  paint   the 2 atlases of each look (also without Blender: elders/paint.py) -> <look>{A,B}_col/nrm/orm.png, hair.png
  merge   packs the looks and adds them (also: elders/merge.py)           -> web/public/chars_{m,f}.glb, chars_meta.json
  sheets  previews in the poses of the game                               -> blender/previews/elder_*.png
Sources: MPFB / MakeHuman (CC0). The clothes, headwear, hair and the painted textures are made here.
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from elders import merge, paint             # noqa: E402

STAGES = ('mesh', 'paint', 'merge', 'sheets')


def build(i):
    from elders import atlas
    from elders.body import Elder
    from elders.looks import LOOKS, finish
    t = time.time()
    st = Elder(LOOKS[i])
    LOOKS[i]['dress'](st)
    st.refine()
    finish(st)
    sheets = atlas.low(st)
    for ob in sheets.values():
        atlas.pack(ob, st)
    atlas.save(st, {s: (ob, atlas.bake(ob, st, s)) for s, ob in sheets.items()})
    print('[elders]', i, f'{time.time() - t:.1f}s', flush=True)


def main(args):
    if not os.environ.get('BLENDER_USER_RESOURCES'):
        sys.exit('BLENDER_USER_RESOURCES is not set: this would change the Blender profile of the owner')
    stages = [a for a in args if a in STAGES] or STAGES
    names = [a for a in args if a not in STAGES] or list(merge.LOOKS)
    merge.unpack()
    if 'mesh' in stages:
        for i in names:
            build(i)
    if 'paint' in stages:
        paint.hair_strip(os.path.join(paint.CACHE, 'hair.png'))
        for i in names:
            paint.paint(i)
    if 'merge' in stages:
        merge.main()
    if 'sheets' in stages:
        from elders import sheets
        for i in names:
            sheets.sheet(i)


if __name__ == '__main__':
    main(sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else [])
