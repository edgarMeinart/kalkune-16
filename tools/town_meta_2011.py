#!/usr/bin/env python3
"""Brings web/public/town_meta.json to the state of 2011 without a new build of the base tiles (build_town.py).

- `roads` (the maps, the sounds of the traffic) come from data/town/town.json and data/detail/road_axes.json: a road that the photos of
  2010-2011 do not show goes, a road at a wrong place gets its line.
- A house with `gone` in town.json gets `gone: 1`. It keeps its row and its id: the tiles and the detail layer find it by them. The
  maps, the HUD and the grass leave it out. An address that only such houses have loses its place and its street, not its row.

Nothing else of the file changes. Run it after build_town.py, or after a change of `gone` or of road_axes.json."""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
META = os.path.join(ROOT, 'web', 'public', 'town_meta.json')


def load(*path):
    return json.load(open(os.path.join(ROOT, *path), encoding='utf-8'))


meta, town, true = load('web', 'public', 'town_meta.json'), load('data', 'town', 'town.json'), load('data', 'detail', 'road_axes.json')['roads']
dm = lambda v: round(v * 10)
roads = [dict(cls=r['cls'], w=r['width'], pts=[v for x, z in pts for v in (dm(x), dm(z))])
         for r in town['roads'] for pts in true.get(str(r['id']), [r['pts']])]
print(f'town_meta_2011.py: {len(meta["roads"])} -> {len(roads)} roads')
meta['roads'] = roads

gone = {b['id'] for b in town['buildings'] if b.get('gone')}
for h in meta['houses']:
    h.pop('gone', None)
    if h['i'] in gone:
        h['gone'] = 1
# an address row that only a later house had; build_town.py writes the others again
empty = {h['a'] for h in meta['houses'] if h.get('gone')} - {h['a'] for h in meta['houses'] if not h.get('gone')} - {-1}
for k in empty:
    meta['addrPlace'][k] = meta['addrStreet'][k] = None
print(f'{sum(h.get("gone", 0) for h in meta["houses"])} of {len(gone)} houses gone, {len(empty)} addresses without a place')
with open(META, 'w', encoding='utf-8') as f:
    json.dump(meta, f, ensure_ascii=False, separators=(',', ':'))
