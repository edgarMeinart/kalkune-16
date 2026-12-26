#!/usr/bin/env python3
"""The measured public roads on the ground of the site (AGENTS.md section 2s).

    bun tools/town_ground.mjs site
    blender -b --factory-startup --python-exit-code 1 -P blender/build_site_roads.py -- [--check]
    tools/pack_detail.sh

The ground of the site is a part of web/public/k16.glb, which this script does not build again. Like the detail file of a
tile, data/glb/detail/site.glb has the new surfaces and, in `detail_extras`, the triangles of the old ground that they
replace (`gcut`, by "<node>|<material>"; `ccut` for solid__K0_curbs). web/src/siteRoads.js cuts them at the start of the
game and puts the new meshes in their place. The two surfaces have common vertices at the border: no layer over another."""
import json
import os
import sys
import time

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_detail as bd  # noqa: E402
import detail_pave  # noqa: E402
import detail_street as ds  # noqa: E402
import detail_yard  # noqa: E402
from detail_pave import SITE  # noqa: E402


def build(add, rep):
    """(ground, houses, extras) of the site: only what detail_pave.py and detail_things.py make."""
    ground = json.load(open(os.path.join(ds.STREET, 'tiles', 'g_site.json'), encoding='utf-8'))
    town = ds.Town.get()
    t = ground['tile']
    box = (t['x0'], t['z0'], t['x0'] + t['size'], t['z0'] + t['depth'])
    houses = [b['pts'] for b in ds.near(town['buildings'], box, 5)]
    # no yards, streams, rails and private fences: the site has its own
    ds.Town.data = {**town, 'buildings': [], 'streams': [], 'rails': []}
    detail_yard._LAND.update(plots={}, borders={}, yards={}, hand=[], glass=set())
    ex = ds.build_street(SITE, None, ground, houses, add, rep)
    return ground, houses, ex


def main(argv):
    t0, meshes, rep = time.time(), [], {}
    if '--check' in argv:
        ground, houses, ex = build(lambda name, mat, v, f, uv, c, keep=1, normals=None: meshes.append((name, mat, v, f, uv, c, normals)), rep)
        err = ds.check(SITE, ground, houses, meshes, ex, rep)
        print(f'site: {len(err)} faults, {rep["tris"]}, {time.time() - t0:.0f} s', *err, sep='\n  ')
        return len(err)
    bd.k16.clear_scene()
    coll = bpy.data.collections.new('SITE')
    bpy.context.scene.collection.children.link(coll)
    add = bd.StreetAdd(coll, bd.tex.materials({}))
    _, _, ex = build(add, rep)
    e = bpy.data.objects.new('detail_extras', None)
    e['json'] = json.dumps({k: v for k, v in ds.runs(ex).items() if v and k in ('inst', 'clear', 'gcut', 'ccut', 'brk', 'spans')}, ensure_ascii=False, separators=(',', ':'), allow_nan=False)
    coll.objects.link(e)
    path = os.path.join(bd.ROOT, 'data', 'glb', 'detail', 'site.glb')
    os.makedirs(os.path.dirname(path), exist_ok=True)
    bd.export(path, [o for o in add.objects() if o] + [e])
    print(f'site: {rep["tris"]}, {sum(map(len, ex["inst"].values()))} things, {os.path.getsize(path) // 1024} KiB raw')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []))
