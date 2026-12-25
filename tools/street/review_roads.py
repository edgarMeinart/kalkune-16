#!/usr/bin/env python3
"""Compares the roads in the game with the photos, corrects data/detail/roads_photo, and says which places are good.

    review_roads.py z1-r01 --cameras     writes <workspace>/.street/renders/cameras_z1-r01.json: the points of view for play.mjs `look`
    review_roads.py z1-r01 --shots DIR   sends the pictures of the game (<name>.webp) with their photos
                    --mock FILE          the answers from {name: answer} instead of the API

A correction names a target of the list (a 25 m segment `s…` or a thing `t…`): the geometry is measured and stays, only what a
thing IS can change. The last line is JSON for the harness: {item: {round, score, good, defects}}; an item is a junction or a road.
"""
import argparse, collections, json, math, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [HERE, os.path.join(ROOT, 'tools')]
import api, road_views as V, route, schema, survey_roads as S  # noqa: E402
from geo import Frame  # noqa: E402

RENDERS = os.path.join(V.STREET, 'renders')
STATE = os.path.join(RENDERS, 'road_checks.json')
ROUNDS, MOST = int(os.environ.get('K16_ROUNDS', 2)), 8         # views of one block
WHAT = ['surface', 'wear', 'marking', 'curb', 'sidewalk', 'shoulder', 'junction_shape', 'island', 'lamp', 'pole', 'sign', 'signal', 'railing', 'missing_thing', 'extra_thing', 'model_error']
FIELDS = ['surface', 'wear', 'potholes', 'shoulder', 'loose_stone', 'marking', 'code', 'second', 'post', 'head', 'arms', 'drop']
ANSWER = schema.obj({
    'score': schema.whole(0, 10, '10 = the same place, 7 = a neighbour would recognise it'),
    'defects': schema.many(schema.obj({
        'what': schema.one(WHAT), 'where': {'type': 'string', 'description': 'the place in the picture, in Russian, short'},
        'photo': {'type': 'string', 'description': 'what the photo shows there, in Russian, short'}, 'render': {'type': 'string', 'description': 'what the game shows there, in Russian, short'},
        'weight': schema.one(['blocker', 'visible', 'minor'], 'blocker = another road or a broken model; visible = a player who knows the street sees it; minor = only side by side'),
        'fixes': schema.many(schema.obj({'target': {'type': 'string', 'description': 's… or t… of the list'}, 'field': schema.one(FIELDS), 'value': {'type': 'string', 'description': 'the new value; "true" for drop'}}), 6)}), 10)})
SYSTEM = """You compare a picture of a 3D game with a street photo of the same real road, from the same point (the camera of the game stands about 0.8 m lower).
The game shows late autumn 2011. These differences are right and cost nothing: season, light, weather, people, cars, houses, yards, trees and grass, the sky, the panels of the map program and of the game. The lines of the road come from a laser scan: they are exact.

Go through this checklist, on and beside the road only: surface and its wear; painted lines and crossings; curb and shoulder; sidewalks; the shape of the junction and its islands; lamps (kind, number), poles, signs (which one), traffic lights, railings; things that are missing or too many.
- `defects`: only what you can point at in BOTH pictures. Say what the photo shows and what the game shows at that place. A thing that a tree or a car hides in the photo is no defect.
- `model_error` only for a clear fault: a hole, a part in the air or sunk, parts inside each other, a flickering face.
- `weight`: strict, but honest.
- `fixes`: change a target of the list when its field cures the defect: surface (asphalt, asphalt_patched, concrete_slab, gravel, dirt, dirt_grass, sett), wear, potholes, loose_stone (0..3), shoulder (grass, gravel, dirt, curb), marking (none, centre_dashed, centre_solid, edge_lines, zebra), code and second (number of the Latvian sign), post (concrete, steel, wood), head (led, sodium, none), arms (0..4), drop (the thing is not there). No fix when no target fits. An empty list of defects is a good answer."""


def item_of(block, shot):
    kind, facts = shot
    return facts['id'] if kind == 'junction' else f'{block["id"]}:r{facts["road"]["id"]}'


def cameras(b):
    """The best photos of the block: each junction once, then the roads that no junction shows."""
    out, items = [], set()
    asks = b.asks()
    for key, (kind, facts, shots) in sorted(asks.items(), key=lambda v: (v[1][0] != 'junction', -v[1][1].get('arms', 0), v[0])):
        name = item_of(b.block, (kind, facts))
        if name in items or len(out) >= MOST:
            continue
        rows = [(p, way) for p, way in shots]
        if kind == 'junction':
            rows.sort(key=lambda v: abs(math.dist((v[0]['x'], v[0]['z']), facts['at']) - 16))
        p = rows[len(rows) // 2 if kind != 'junction' else 0][0]
        items.add(name)
        a = math.radians(p['heading'])
        n = b.photos.north
        dx, dz = math.cos(a) * n[0] - math.sin(a) * n[1], math.cos(a) * n[1] + math.sin(a) * n[0]
        out.append(dict(name=p['name'], item=name, x=round(p['x'], 2), z=round(p['z'], 2), yaw=round(math.atan2(-dx, -dz), 4), pitch=round(math.radians(p['pitch']), 4), fov=p['fov'], file=p['file']))
    return out


def targets(b, cam):
    """{name: (kind, description, reference)} of what the photo can correct."""
    p, out = b.photos.all[cam['name']], {}
    for t in b.tiles:
        for q in b.docs[t]['things']:
            u, d = b.photos.where(p, q['x'], q['z'])
            if 2 < d < 32 and 0 < u < 1000 and q['kind'] in ('lamp', 'pole', 'sign', 'signal', 'bench', 'bin', 'bus_shelter', 'cabinet', 'advert'):
                out[f't{len(out) + 1}'] = ('thing', f'{q["kind"]} {q.get("code", "")} at {u:.0f} of 1000 from the left, {d:.0f} m away'.replace('  ', ' '), (t, q))
    n = 0
    for t in b.tiles:
        for r, k in V.segments(b.town).get(t, []):
            c, _ = route.at(r['pts'], (k + 0.5) * route.STEP)
            u, d = b.photos.where(p, *c)
            if d < 9 or d < 38 and 0 < u < 1000:
                n += 1
                row = next((q for q in b.docs[t]['quality'] if 's0' in q and q.get('road') == r['id'] and abs(q['s0'] // route.STEP - k) < 1), {})      # a junction has `id`, `at`
                have = ', '.join(f'{f} {row[f]}' for f in ('surface', 'wear', 'potholes', 'shoulder') if f in row)
                out[f's{n}'] = ('segment', f'road {r["name"] or r["id"]}, {"under the camera" if d < 9 else f"{d:.0f} m away at {u:.0f}"}{": " + have if have else ""}', (t, r, k))
    return out


def apply(docs, target, field, value):
    """Changes the documents of roads_photo; an error text, or None."""
    kind, _, ref = target
    t = ref[0]
    d = docs.setdefault(t, V.load(os.path.join(S.OUT, f'{t[0]}_{t[1]}.json')) or dict(tile=list(t), segments=[], junctions=[], things=[], drop=[]))
    value = value.strip().strip('"')
    if kind == 'thing':
        q = ref[1]
        old = next((o for o in d['things'] if math.dist((o['x'], o['z']), (q['x'], q['z'])) < 1.5), None)
        if field == 'drop':
            d['things'] = [o for o in d['things'] if o is not old]
            d['drop'].append([q['x'], q['z']])
            return None
        if field not in ('code', 'second', 'post', 'head', 'arms'):
            return f'{field}: not a field of a thing'
        row = dict(old or {k: v for k, v in q.items() if k != 'wires'}, source='photo')
        row[field] = int(value) if field == 'arms' and value.isdigit() else value
        if field == 'head' and row['kind'] == 'lamp':
            row['lit'] = value != 'none'
        if bad := schema.errors(row, schema.ROAD_THING):
            return bad[0]
        d['things'] = [o for o in d['things'] if o is not old] + [row]
        return None
    _, r, k = ref
    if field not in ('surface', 'wear', 'potholes', 'shoulder', 'loose_stone', 'marking'):
        return f'{field}: not a field of a road'
    s0 = round(k * route.STEP, 2)
    old = next((o for o in d['segments'] if o['id'] == r['id'] and o['s0'] == s0), None)
    row = json.loads(json.dumps(old)) if old else dict(id=r['id'], s0=s0, s1=round(min(route.length(r['pts']), s0 + route.STEP), 2), road={f: None for f in schema.ROAD}, curb=None, rail=None, left=None, right=None, photos=[])
    row['road'][field] = int(value) if value.isdigit() else value
    if bad := schema.errors(row, schema.ROADS_PHOTO['properties']['segments']['items']):
        return bad[0]
    d['segments'] = [o for o in d['segments'] if o is not old] + [row]
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('block')
    ap.add_argument('--cameras', action='store_true')
    ap.add_argument('--shots')
    ap.add_argument('--mock')
    a = ap.parse_args()
    town, docs = route.Town(), V.tile_docs()
    photos = V.Photos(Frame(), V.load(os.path.join(S.PHOTOS, 'index.json'), {'views': {}})['views'])
    block = next(b for b in V.load(V.BLOCKS)['blocks'] if b['id'] == a.block)
    b = S.Block(town, block, photos, docs, {})
    file = os.path.join(RENDERS, f'cameras_{a.block}.json')
    if a.cameras:
        rows = cameras(b)
        os.makedirs(RENDERS, exist_ok=True)
        json.dump(rows, open(file, 'w', encoding='utf-8'), indent=1)
        print(f'CAMERAS {len(rows)}')
        return
    state, ask, tar = V.load(STATE, {}), {}, {}
    for c in V.load(file, []):
        pic = os.path.join(a.shots, f'{c["name"]}.webp')
        was = state.get(c['item'], {})
        if not os.path.exists(pic) or was.get('good') or was.get('round', 0) >= ROUNDS:
            continue
        tar[c['name']] = (c, targets(b, c))
        content = [{'type': 'text', 'text': 'Targets:\n' + '\n'.join(f'{k}: {v[1]}' for k, v in tar[c['name']][1].items())}, {'type': 'text', 'text': f'Photo of {photos.all[c["name"]]["date"]}:'},
                   api.picture(os.path.join(S.PHOTOS, c['file']), 1100), {'type': 'text', 'text': 'The game from the same point:'}, api.picture(pic, 1100)]
        ask[c['name']] = api.request(os.environ.get('K16_REVIEW', api.SURVEY), SYSTEM, content, 4000, ANSWER, 'low')
    answers = V.load(a.mock) if a.mock else api.Api().batch(ask, a.block, 'review') if ask else {}
    changed, rep = {}, {}
    for name, (c, names) in tar.items():
        r = answers.get(name)
        if not isinstance(r, dict):
            print(f'{name}: no answer ({r})')
            continue
        r = schema.clamp(r, ANSWER)
        left = 0
        for d in r['defects']:
            if d['weight'] == 'minor':
                continue
            done = 0
            for f in d['fixes']:
                why = apply(changed, names[f['target']], f['field'], f['value']) if f['target'] in names else 'no such target'
                done += why is None
                if why:
                    print(f'  {name}: refused {f["target"]} {f["field"]} {f["value"]}: {why}')
            left += bool(done) or d['weight'] == 'blocker'
            d['cured'] = bool(done)
        now = dict(round=state.get(c['item'], {}).get('round', 0) + 1, score=r['score'], defects=r['defects'], good=not left)
        state[c['item']] = rep[c['item']] = now
        print(f'{c["item"]} ({name}): {r["score"]}/10, round {now["round"]}, ' + ('good' if now['good'] else f'{left} defects'))
    for t, d in changed.items():
        path = os.path.join(S.OUT, f'{t[0]}_{t[1]}.json')
        d['segments'].sort(key=lambda s: (s['id'], s['s0']))
        d['things'].sort(key=lambda s: s['id'])
        if bad := schema.errors(d, schema.ROADS_PHOTO):
            raise SystemExit(f'{path}: {bad[0]}')
        os.makedirs(S.OUT, exist_ok=True)
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(d, f, ensure_ascii=False, indent=1)
            f.write('\n')
    if rep and not a.mock:
        json.dump(state, open(STATE, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('CHANGED ' + json.dumps(sorted(f'{i},{j}' for i, j in changed)))
    print('JSON ' + json.dumps(rep, ensure_ascii=False))


if __name__ == '__main__':
    main()
