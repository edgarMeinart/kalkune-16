#!/usr/bin/env python3
"""Writes web/public/town_cover.json: what grows and stands on the ground of the world map (web/src/mapWorker.js).

Source: data/town/osm.json and data/town/town.json (OpenStreetMap, ODbL; tools/extract_town.py). The game itself draws the fields and the
woods in the tiles; the map needs their outlines.

    python3 tools/extract_cover.py

`areas` = class -> flat rings, `streams` and `rows` (tree rows) = flat lines, `streets` = [name, class, flat line]; all numbers are game
decimetres (x, z, x, z, ...). A street of a road that town_meta.json does not have (later than 2011) is left out. Run it again after
extract_town.py or town_meta_2011.py.
"""
import json
import math
import os

from geo import Frame, lks

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'web', 'public', 'town_cover.json')
TOLERANCE = 1.2      # m: a point nearer to its chord goes
LANDUSE = {
    'residential': 'home', 'farmland': 'field', 'meadow': 'meadow', 'grass': 'meadow', 'greenfield': 'meadow', 'orchard': 'orchard',
    **dict.fromkeys(('industrial', 'commercial', 'retail', 'garages', 'farmyard', 'military', 'animal_keeping'), 'work'),
}
CLASSES = ('home', 'work', 'meadow', 'field', 'orchard', 'scrub', 'forest')


def load(*path):
    return json.load(open(os.path.join(ROOT, *path), encoding='utf-8'))


def chord(p, a, b):
    """The distance of p to the segment a-b."""
    dx, dz = b[0] - a[0], b[1] - a[1]
    n = dx * dx + dz * dz
    t = max(0, min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dz) / n)) if n else 0
    return math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dz)


def thin(pts):
    """Douglas-Peucker."""
    if len(pts) < 3:
        return pts
    d, i = max((chord(p, pts[0], pts[-1]), i) for i, p in enumerate(pts[1:-1], 1))
    return thin(pts[:i + 1])[:-1] + thin(pts[i:]) if d > TOLERANCE else [pts[0], pts[-1]]


def ring(pts):
    """A closed ring without its last point, thinned in two halves."""
    half = len(pts) // 2
    return thin(pts[:half + 1])[:-1] + thin(pts[half:] + pts[:1])[:-1]


flat = lambda pts: [round(10 * v) for p in pts for v in p]
frame, osm, town, meta = Frame(), load('data', 'town', 'osm.json'), load('data', 'town', 'town.json'), load('web', 'public', 'town_meta.json')
areas = {c: [] for c in CLASSES}
for e in osm['elements']:
    geometry = e.get('geometry')
    cls = LANDUSE.get(e.get('tags', {}).get('landuse'))
    if e['type'] != 'way' or not cls or not geometry or len(geometry) < 4 or geometry[0] != geometry[-1]:
        continue
    areas[cls].append(flat(ring([frame.to_game(*lks(p['lat'], p['lon'])) for p in geometry[:-1]])))
for cls in ('forest', 'scrub'):
    areas[cls] = [flat(ring(r)) for a in town[cls] for r in a['rings']]
for cls in CLASSES:
    areas[cls] = [r for r in areas[cls] if len(r) >= 6]

known = {(p[i], p[i + 1]) for p in (r['pts'] for r in meta['roads']) for i in range(0, len(p), 2)}
streets = []
for r in town['roads']:
    p = flat(r['pts'])
    if r.get('name') and r['cls'] in ('main', 'street', 'service') and sum((p[i], p[i + 1]) in known for i in range(0, len(p), 2)) >= 2:
        streets.append([r['name'], r['cls'], flat(thin(r['pts']))])

out = dict(areas=areas, streams=[flat(thin(s['pts'])) for s in town['streams']], rows=[flat(thin(s['pts'])) for s in town['tree_rows']], streets=streets)
with open(OUT, 'w', encoding='utf-8') as f:
    json.dump(out, f, ensure_ascii=False, separators=(',', ':'))
print(f'{OUT}: {os.path.getsize(OUT)} bytes,', {c: len(a) for c, a in areas.items()}, f'{len(out["streams"])} streams, {len(streets)} streets')
