#!/usr/bin/env python3
"""The lamp posts and signs of the published tiles that stand on a carriageway.

    python3 tools/base_things.py            writes web/src/townOff.json
    python3 tools/base_things.py --check    exit 1 when a post on a carriageway is not in that file (all tiles)

`build_town.py` set the posts along each road without a look at the other roads. The tiles stay as they are; the tile
worker (web/src/townWorker.js) leaves the posts of this file out, blender/detail_street.py hangs no wire on them.
{version: of the tiles, tiles: {"i,j": {pole: [number of the row], sign: [...]}}}. The ground files come from
tools/town_ground.mjs (../.street/tiles/).
"""
import json
import os
import re
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TILES = os.path.join(os.path.dirname(ROOT), '.street', 'tiles')
OUT = os.path.join(ROOT, 'web', 'src', 'townOff.json')
GAP = 0.15                      # the radius of a post


def main():
    town = json.load(open(os.path.join(ROOT, 'data', 'town', 'town.json'), encoding='utf-8'))
    meta = json.load(open(os.path.join(ROOT, 'web', 'public', 'town_meta.json'), encoding='utf-8'))
    rows = [(*a, *b, r['width'] / 2) for r in town['roads'] if r['cls'] != 'path' for a, b in zip(r['pts'], r['pts'][1:])]
    S = np.array(rows, float)
    D = S[:, 2:4] - S[:, :2]
    L2 = np.maximum((D * D).sum(1), 1e-9)
    want = {f'{i},{j}' for i, j in town['tiles']['built']}
    tiles, total, seen = {}, {}, set()
    for f in sorted(os.listdir(TILES)):
        m = re.fullmatch(r'g_(\d+)_(\d+)\.json', f)
        if not m or f'{m[1]},{m[2]}' not in want:
            continue
        g = json.load(open(os.path.join(TILES, f)))
        if g['version'] != meta['version']:
            sys.exit(f'{f} is of version {g["version"]}, the tiles are {meta["version"]}: run tools/town_ground.mjs {m[1]},{m[2]}')
        seen.add(f'{m[1]},{m[2]}')
        for kind in ('pole', 'sign'):
            for k, p in enumerate(g['inst'].get(kind) or []):
                total[kind] = total.get(kind, 0) + 1
                q = np.array([p[0], p[2]]) - S[:, :2]
                t = np.clip((q * D).sum(1) / L2, 0, 1)
                if (np.hypot(*(q - t[:, None] * D).T) - S[:, 4]).min() < GAP:
                    tiles.setdefault(f'{m[1]},{m[2]}', {}).setdefault(kind, []).append(k)
    if want - seen:
        sys.exit(f'{len(want - seen)} tiles have no ground file: bun tools/town_ground.mjs {" ".join(sorted(want - seen)[:20])}')
    n = {k: sum(len(t.get(k, ())) for t in tiles.values()) for k in total}
    print(f'{len(seen)} tiles, {total}, on a carriageway {n} in {len(tiles)} tiles')
    new = dict(version=meta['version'], tiles=tiles)
    if '--check' in sys.argv:
        old = json.load(open(OUT, encoding='utf-8')) if os.path.exists(OUT) else {}
        if old != new:
            sys.exit('base_things.py: townOff.json is not up to date: posts stand on a carriageway in the game')
        return
    json.dump(new, open(OUT, 'w', encoding='utf-8'), separators=(',', ':'))
    has = [t for t in tiles if os.path.exists(os.path.join(ROOT, 'web', 'public', 'detail', f'd_{t.replace(",", "_")}.glb'))]
    print('detail tiles with wires on them:', ' '.join(has))


if __name__ == '__main__':
    main()
