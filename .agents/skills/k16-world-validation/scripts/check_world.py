#!/usr/bin/env python3
"""Check the five apartment inventories and fingerprint protected game metadata."""
import argparse
import hashlib
import json
from pathlib import Path
import re


PUBLIC = Path(__file__).resolve().parents[4] / 'web' / 'public'
FLATS = {'12': 12, '14': 42, '16': 60, '18': 45, '20': 60}
ORDER = ['16', '18', '20', '14', 'WT', '22', 'G', 'KV']
TABLES = ['doors', 'panes', 'lamps', 'switches', 'panels', 'meters', 'curtains']


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def digest(value):
    data = json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)
    return hashlib.sha256(data.encode()).hexdigest()


def apartments(meta, h12):
    ids = {'12': {r['apt'] for level in h12['levels'] for r in level['rooms'] if r.get('apt')}}
    for key, house in [('16', meta), ('14', meta['k14']), ('18', meta['k18'])]:
        ids[key] = set(house['apartments'])
        rooms = {r['apt'] for level in house['levels'].values() for r in level['rooms'] if r.get('apt')}
        if rooms != ids[key]:
            raise ValueError(f'House {key} apartment and room IDs differ: {sorted(rooms ^ ids[key])}')
    # k20 contains only the transform. The same flat labels identify different homes.
    ids['20'] = ids['16']
    counts = {key: len(rows) for key, rows in ids.items()}
    if counts != FLATS:
        raise ValueError(f'Expected {FLATS}, found {counts}')
    return {key: sorted(ids[key]) for key in FLATS}


def item_points(meta):
    # Mirror the ordered room centres in the server's tools/points.py k16_items.
    items = []
    for key, level in meta['levels'].items():
        if not re.fullmatch(r'F[1-5]', key):
            continue
        for room in level['rooms']:
            name = room.get('name') or ''
            if room.get('apt') is not None and (name.startswith('Комната') or name == 'Кухня'):
                centre = [(room['X0'] + room['X1']) / 2, level['z'], (room['Y0'] + room['Y1']) / 2]
                items.append({'apt': room['apt'], 'p': centre})
    if len(items) != 180 or {i['apt'] for i in items} != set(meta['apartments']):
        raise ValueError(f'Expected 180 armor points across all house 16 flats, found {len(items)} points')
    return items


def check_server(points, houses, items, extras):
    if points['items'] != items:
        raise ValueError('Ordered armor points differ from the server')
    if [h['key'] for h in points['houses']] != ORDER:
        raise ValueError('Server house order changed')
    for name in TABLES:
        start = 0
        for client, server in zip(houses, points['houses']):
            end = start + client[name]
            if server['ranges'][name] != [start, end]:
                raise ValueError(f"Server range mismatch for {client['key']} {name}")
            start = end
    # House ranges are immutable. Outer loggia panes follow the quarter.
    next_id = sum(h['panes'] for h in houses)
    expected = [(next_id + i, pane['h']) for i, pane in enumerate(extras)]
    actual = []
    for owner, house in enumerate(points['houses']):
        for first, end in house.get('extra_panes', []):
            if not next_id <= first < end <= next_id + len(extras):
                raise ValueError(f'Invalid extra pane range for {ORDER[owner]}')
            actual.extend((i, owner) for i in range(first, end))
    if sorted(actual) != expected:
        raise ValueError('Additional pane IDs or owners differ from the server')


def snapshot(public, points):
    meta = read(public / 'k16_meta.json')
    kv = read(public / 'kvartal.json')
    houses = [*meta['houses'], kv['houses']]
    if [h['key'] for h in houses] != ORDER:
        raise ValueError('Client house order changed')
    h12, = (p for p in kv['parts'] if p['id'] == 'H12')
    ids = apartments(meta, h12)
    items = item_points(meta)
    if points is not None:
        check_server(read(points), houses, items, meta.get('extraPanes', []))
    protected = {key: meta[key] for key in (
        'ground', 'elevations', 'levels', 'apartments', 'balconies', 'k14', 'k18', 'k20',
        'ladders', 'spawn', 'panes', 'lamps', 'switches', 'panels', 'curtains')}
    protected.update({f'KV.{key}': kv[key] for key in ('panes', 'lamps', 'switches', 'ladders')})
    protected.update(H12=h12, houses=houses, items=items)
    if meta.get('extraPanes'):
        protected['extraPanes'] = meta['extraPanes']
    return {
        'flats': {key: len(rows) for key, rows in ids.items()},
        'apartment_ids': ids,
        'total': sum(map(len, ids.values())),
        'armor_points': len(items),
        'sha256': {key: digest(value) for key, value in protected.items()},
    }


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--public', type=Path, default=PUBLIC)
    parser.add_argument('--points', type=Path, help='compare with server data/points.json')
    parser.add_argument('--baseline', type=Path, help='compare with an earlier JSON report')
    args = parser.parse_args()
    try:
        result = snapshot(args.public, args.points)
        if args.baseline:
            before = read(args.baseline)['sha256']
            after = result['sha256']
            changed = [k for k in before.keys() | after.keys() if before.get(k) != after.get(k)]
            if changed:
                raise ValueError('Protected metadata changed: ' + ', '.join(sorted(changed)))
        print(json.dumps(result, indent=2))
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.error(str(error))
