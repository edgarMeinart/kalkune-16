"""Builds the zombies of the siege (local contract: rig files, 3 levels, one atlas each) in stages with a cache in
data/glb/zombies (not in git). Run it headless with the Blender profile of the project (tools/setup_mpfb.sh):

  BLENDER_USER_RESOURCES=$PWD/.blender-user blender -b -P blender/build_zombies.py -- [stage ...] [look or rig ...]

Stages (default: all, in this order):
  look    the mesh of each look with its wounds, the levels, the baked maps      -> cache <look>.blend, .npz, .json
  paint   the atlas of each look (also without Blender: blender/zombies/paint.py)  -> cache <look>_col/nrm/orm.png
  slice   raw rig with just the selected looks and walker clips, without writing public files
  rig     the rig files with the clips of zombies/clips.py                       -> data/glb/zombies_<rig>.glb, zombies_meta.json
  gore    the torn pieces                                                        -> data/glb/zombies_gore.glb
  sheets  the previews of the looks and of the clips                              -> blender/previews/zombie_*.png
Then `tools/pack_glb.sh zombies_<rig>.glb ...` and `blender/zombies/check.py`.
Sources: MPFB / MakeHuman (CC0), Quaternius Universal Animation Library 1 and 2 (CC0).
"""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from zombies import bake, looks, paint     # noqa: E402
from zombies.human import log             # noqa: E402

STAGES = ('look', 'paint', 'rig', 'gore', 'sheets')


def build_look(i):
    from zombies.stage import Stage
    t = time.time()
    lk = looks.LOOKS[i]
    st = Stage(lk, looks.RIGS[lk['rig']])
    lk['wound'](st)
    if 'posture' in lk:
        from zombies.sculpt import posture
        posture(st, *lk['posture'])
    log(i, 'shape', f'{time.time() - t:.1f}s')
    ob = st.low(lk['budget'])
    res = lk.get('res', 1024)
    bake.pack(ob, st, res)
    tris = lk.get('tris', (3500, 1100))
    maps = bake.bake(ob, st, res)
    if lk.get('hem'):
        from zombies.sculpt import hems
        hems(ob, st, lk['hem'])
    obs = bake.levels(ob, tris, st)
    if lk.get('soles'):
        from zombies.sculpt import soles
        for o in obs:
            soles(o, st)
    if 'secondary' in lk:
        lk['secondary'](st, obs)
    bake.save(st, obs, maps)
    log(i, 'levels', [sum(len(p.vertices) - 2 for p in o.data.polygons) for o in obs], f'{time.time() - t:.1f}s')


def main():
    args = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
    if not os.environ.get('BLENDER_USER_RESOURCES'):
        sys.exit('BLENDER_USER_RESOURCES is not set: this would change the Blender profile of the owner')
    stages = [a for a in args if a in STAGES or a == 'slice'] or STAGES
    names = [a for a in args if a not in stages]
    bad = [n for n in names if n not in looks.LOOKS and n not in looks.RIGS]
    assert not bad, f'unknown {bad}'
    todo = [i for i, lk in looks.LOOKS.items() if not names or i in names or lk['rig'] in names]
    if 'look' in stages:
        for i in todo:
            build_look(i)
    if 'paint' in stages:
        for i in todo:
            paint.paint(i)
            log('painted', i)
    if 'gore' in stages and not names:
        from zombies import gore
        gore.build()
    rigs = [r for r in looks.RIGS if any(looks.LOOKS[i]['rig'] == r for i in todo)]
    if 'slice' in stages:
        from zombies import rigfile
        for r in rigs:
            rigfile.meshes(r, [i for i in todo if looks.LOOKS[i]['rig'] == r])
            clips, top = rigfile.animate(r, rigfile.K.WALKER)
            rows = []
            for i in todo:
                if looks.LOOKS[i]['rig'] == r:
                    rows.append(dict(id=i, rig=r, h=round(float(top[f'z_{i}'][0]), 2), r=looks.RIGS[r]['r'],
                                     kinds=looks.LOOKS[i]['kinds']))
            with open(os.path.join(rigfile.CACHE, f'slice_{r}.json'), 'w') as f:
                json.dump(dict(looks=rows, clips=clips), f, indent=2)
    if 'rig' in stages:
        from zombies import rigfile
        done = {}
        for r in rigs:
            rigfile.meshes(r, [i for i, lk in looks.LOOKS.items() if lk['rig'] == r])
            done[r] = rigfile.animate(r)
            log('rig', r, 'clips', len(done[r][0]))
        rigfile.write_meta(looks.LOOKS, looks.RIGS, done)
    if 'sheets' in stages:
        from zombies import sheets
        for r in rigs:
            sheets.looks(r, [n for n in names if n in looks.LOOKS])
            if not any(n in looks.LOOKS for n in names):
                sheets.clips(r)


if __name__ == '__main__':
    main()
