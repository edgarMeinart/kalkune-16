#!/usr/bin/env python3
"""Compares the roads in the game with the photos, corrects data/detail/roads_photo, and says which places are good.

    review_roads.py z1-r01 --cameras     writes <workspace>/.street/renders/cameras_z1-r01.json: the points of view for tools/views.mjs of the port
    review_roads.py z1-r01 --shots DIR   sends the pictures of the game (<name>.webp) with their photos
                    --mock FILE          the answers from {name: answer} instead of the API

A correction names a target of the list (a 25 m segment `s…` or a thing `t…`): the geometry is measured and stays, only what a
thing IS can change. `adds` puts a thing that the photo shows and the map lacks. The game shows 2011: only photos up to 2013 are
compared. A view that shows no road of the block is not asked. The last lines are for the harness, an item is a junction or a road:
    CHANGED [tile, ...]                 where the map must be built again
    UNSEEN {item: why}                  nothing was compared there: neither good nor bad
    COVER {"places", "seen", "unseen"}  the junctions and the 25 m of road of the block, and how many of them a compared photo shows
    JSON {item: {round, score, good, changed, open, defects}}   changed = a correction was made in this round; open = the defects
                                        that are not minor and have no correction; good = no such defect at all
"""
import argparse, collections, json, math, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [HERE, os.path.join(ROOT, 'tools')]
import api, road_place, road_views as V, route, schema, survey_roads as S  # noqa: E402
from geo import Frame  # noqa: E402

RENDERS = os.path.join(V.STREET, 'renders')
STATE = os.path.join(RENDERS, 'road_checks.json')
ROUNDS, MOST = int(os.environ.get('K16_ROUNDS', 2)), 32        # views of one block
WHAT = ['surface', 'wear', 'marking', 'curb', 'sidewalk', 'shoulder', 'junction_shape', 'island', 'lamp', 'pole', 'sign', 'signal', 'railing', 'missing_thing', 'extra_thing', 'paved_area', 'model_error']
ADDS = ['sign', 'signal', 'lamp', 'bus_shelter', 'bench', 'bin', 'hydrant', 'cabinet', 'advert']
FIELDS = ['surface', 'wear', 'potholes', 'shoulder', 'loose_stone', 'marking', 'code', 'second', 'post', 'head', 'arms', 'drop']
ANSWER = schema.obj({
    'score': schema.whole(0, 10, '10 = the same place, 7 = a neighbour would recognise it'),
    'defects': schema.many(schema.obj({
        'what': schema.one(WHAT), 'where': {'type': 'string', 'description': 'the place in the picture, in Russian, short'},
        'photo': {'type': 'string', 'description': 'what the photo shows there, in Russian, short'}, 'render': {'type': 'string', 'description': 'what the game shows there, in Russian, short'},
        'weight': schema.one(['blocker', 'visible', 'minor'], 'blocker = another road or a broken model; visible = a player who knows the street sees it; minor = only side by side'),
        'fixes': schema.many(schema.obj({'target': {'type': 'string', 'description': 's… or t… of the list'}, 'field': schema.one(FIELDS), 'value': {'type': 'string', 'description': 'the new value; "true" for drop'}, 'sure': S.SURE}), 6),
        'adds': schema.many(schema.obj({'kind': schema.one(ADDS), 'code': S.CODE, 'side': schema.one(['left', 'right'], 'of the road, seen from the camera'),
                                        'ahead': schema.num(1, 60, 'm along the road from the camera'), 'sure': S.SURE}), 3)}), 10)})
SYSTEM = """You compare a picture of a 3D game with a street photo of the same real road, from the same point (the camera of the game stands about 0.8 m lower).
The game shows late autumn 2011. These differences are right and cost nothing: season, light, weather, people, cars, houses, yards, trees and grass, the sky, the panels of the map program and of the game. The lines of the road come from a laser scan: they are exact.

Go through this checklist, on and beside the road only: surface and its wear; painted lines and crossings; curb and shoulder; sidewalks; the shape of the junction and its islands; lamps (kind, number), poles, signs (which one), traffic lights, railings; things that are missing or too many.
- `defects`: only what you can point at in BOTH pictures. Say what the photo shows and what the game shows at that place. A thing that a tree or a car hides in the photo is no defect.
- `model_error` only for a clear fault: a hole, a part in the air or sunk, parts inside each other, a flickering face.
- `weight`: strict, but honest.
- The browser paints on the photo: the white name of the street and thin white lines or arrows on the road, the search box, the small map. They are not on the road.
- Asphalt with or without cracks and patches, and grass or earth at the edge of the road, is always `minor`. Asphalt in place of gravel or earth is `visible` or worse.
- `sure` of a correction = yes only when the photo shows it clearly at that very target; `drop` only when the place of the thing is free to see and empty.
- `adds`: a thing that the photo shows and the game lacks and that is no target: its kind, for a sign its Latvian number (541 = bus stop; 000 when you cannot read it), the side of the road and how far ahead of the camera it stands. `sure` = yes only when you see it clearly. Else an empty list.
- `paved_area`: a paved place beside the road (a bus stop, a platform) that the game lacks: describe it, nothing can cure it here.
- `fixes`: change a target of the list when its field cures the defect: surface (asphalt, asphalt_patched, concrete_slab, gravel, dirt, dirt_grass, sett), wear, potholes, loose_stone (0..3), shoulder (grass, gravel, dirt, curb), marking (none, centre_dashed, centre_solid, edge_lines, zebra), code and second (number of the Latvian sign), post (concrete, steel, wood), head (led, sodium, none), arms (0..4), drop (the thing is not there). No fix when no target fits. An empty list of defects is a good answer."""


def places(b):
    """{name: point}: the junctions and each 25 m of the roads of the block."""
    out = {}
    spots, segs = V.junctions({t: b.docs[t] for t in b.tiles}), V.segments(b.town)
    for t in b.tiles:
        out.update({jid: tuple(at) for jid, at, _ in spots.get(t, [])})
        out.update({f'r{r["id"]}_{k}': tuple(route.at(r['pts'], (k + 0.5) * route.STEP)[0]) for r, k in segs.get(t, [])})
    return out


def in_view(b, p, here):
    """The places of the block that a photo shows."""
    out = []
    for n, q in here.items():
        u, d = b.photos.where(p, *q)
        if 4 < d < 38 and 40 < u < 960:
            out.append(n)
    return out


def cameras(b):
    """([camera], {item: why nobody can compare it}): for each junction and for each road the photo that shows most of it."""
    here, out, why, used = places(b), [], {}, set()
    items = {n: [n] for n in here if n.startswith('jct:')}
    for n in here:
        if not n.startswith('jct:'):
            items.setdefault(f'{b.block["id"]}:{n.rsplit("_", 1)[0]}', []).append(n)
    rows = []
    for item, own in items.items():
        near = {}
        for n in own:
            for d, _, p in b.photos.looks_at(*here[n], near=4, far=38, edge=40 if len(own) > 1 else 150):
                near.setdefault(p['name'], p)
        old = [p for p in near.values() if p['date'] < S.LATE]
        if not old:
            why[item] = f'only photos of {min(p["date"][:4] for p in near.values())} and later, the game shows 2011' if near else 'no photo looks there'
            continue
        # the road itself must be in the picture; at a junction from 10 to 25 m before its middle
        best = []
        for p in old:
            seen = in_view(b, p, here)
            roads = [n for n in seen if not n.startswith('jct:')]
            if roads:
                far = abs(b.photos.where(p, *here[item])[1] - 16) if len(own) == 1 and item in here else 0
                best.append((-len([n for n in seen if n in own]), round(far / 6), -len(roads), p['name'], p, seen))
        if not best:
            why[item] = 'no photo shows a road of the block'
            continue
        rows.append((not item.startswith('jct:'), -len(own), item, min(best, key=lambda v: v[:4])))
    for _, _, item, (*_, p, seen) in sorted(rows, key=lambda v: v[:3]):
        if p['name'] in used:
            why[item] = 'the picture of another place shows it'
            continue
        if len(out) >= MOST:
            why[item] = f'more than {MOST} views in the block'
            continue
        used.add(p['name'])
        a = math.radians(p['heading'])
        n = b.photos.north
        dx, dz = math.cos(a) * n[0] - math.sin(a) * n[1], math.cos(a) * n[1] + math.sin(a) * n[0]
        out.append(dict(name=p['name'], item=item, x=round(p['x'], 2), z=round(p['z'], 2), yaw=round(math.atan2(-dx, -dz), 4), pitch=round(math.radians(p['pitch']), 4), fov=p['fov'], file=p['file'], saw=seen))
    return out, why


def cover(b, saw):
    here = places(b)
    n = len(set(saw) & set(here))
    return dict(places=len(here), seen=n, unseen=len(here) - n)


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
                out[f's{n}'] = ('segment', f'road {r["name"] or r["id"]}, {"under the camera" if d < 9 else f"{d:.0f} m away at {u:.0f}"}{": " + have if have else ""}', (t, r, k, row.get('surface')))
    return out


def doc_of(docs, t):
    return docs.setdefault(t, V.load(os.path.join(S.OUT, f'{t[0]}_{t[1]}.json')) or dict(tile=list(t), segments=[], junctions=[], things=[], drop=[]))


def add(b, docs, cam, a):
    """Puts a thing beside the road that the camera follows; an error text, or None."""
    p = b.photos.all[cam['name']]
    if p['date'] >= S.LATE:
        return 'the photo is newer than the game'
    if a['sure'] != 'yes':
        return f'only {a["sure"]}'
    if a['kind'] == 'sign' and a['code'] in ('none', '000'):
        return 'a sign without a number'
    best = None
    for r in b.town.near_road.near(p['x'] - 15, p['z'] - 15, p['x'] + 15, p['z'] + 15):
        if r['cls'] in V.CLASSES:
            s, _ = route.along(r['pts'], p['x'], p['z'])
            q, (dx, dz) = route.at(r['pts'], s)
            turn = abs((b.photos.bearing(dx, dz) - p['heading'] + 180) % 360 - 180)
            way = 1 if turn < 90 else -1
            gap = math.dist(q, (p['x'], p['z'])) + min(turn, 180 - turn) / 5
            if min(turn, 180 - turn) < 50 and (best is None or gap < best[0]):
                best = gap, r, s, way
    if best is None:
        return 'the photo does not look along a road'
    _, r, s, way = best
    if not 0 <= s + way * a['ahead'] <= route.length(r['pts']):
        return 'beyond the end of the road'
    q, (dx, dz) = route.at(r['pts'], s + way * a['ahead'])
    side = (1 if a['side'] == 'right' else -1) * way            # x right, z down: right of (dx, dz) is (-dz, dx)
    t = b.town.tile(*q)
    if t not in b.tiles:
        return 'outside the block'
    wide = next((v['width'] for v in b.docs[t]['areas'] if v.get('road') == r['id'] and v['kind'] == 'carriage' and v.get('width')), S.WIDE.get(r['cls'], 4.0))
    out = wide / 2 + 1.2
    x, z = q[0] - dz * side * out, q[1] + dx * side * out
    d = doc_of(docs, t)
    if any(o['kind'] == a['kind'] and math.dist((o['x'], o['z']), (x, z)) < 4 for o in b.docs[t]['things'] + d['things']):
        return 'there is one already'
    # a face or an arm: a sign looks at the traffic that has it at its right hand, all other things look at the road
    yaw = math.degrees(math.atan2(-dx * side, -dz * side) if a['kind'] == 'sign' else math.atan2(dz * side, -dx * side)) % 360
    if not hasattr(b, 'place'):
        near = [v for u in b.docs for v in b.docs[u]['areas'] if v['kind'] in ('carriage', 'driveway')]
        b.place = road_place.Place([h['pts'] for h in b.town.t.get('buildings', [])], road_place.fences(), [v['ring'] for v in near], [q['pts'] for q in b.town.t['roads'] if q['cls'] != 'path'])
    spot = b.place(a['kind'], x, z, yaw, a['code'])
    if spot is None:
        return 'no free place there: a house, a fence or the road, or it would look away from the traffic'
    x, z, yaw = spot
    h = {'sign': 2.8, 'signal': 3.4, 'lamp': 8.0, 'bus_shelter': 2.5, 'bench': 0.8, 'bin': 0.9, 'hydrant': 0.8, 'cabinet': 1.4, 'advert': 3.0}[a['kind']]
    row = S.Block.row(a['kind'], x, z, yaw, h, dict(code=a['code']), [p['file']])
    if bad := schema.errors(row, schema.ROAD_THING):
        return bad[0]
    d['things'].append(row)
    d['drop'] = [o for o in d['drop'] if math.dist(o, (x, z)) > 4]
    return None


def apply(docs, target, field, value):
    """Changes the documents of roads_photo; an error text, or None."""
    kind, _, ref = target
    d = doc_of(docs, ref[0])
    value = value.strip().strip('"')
    if kind == 'thing':
        q = ref[1]
        old = next((o for o in d['things'] if math.dist((o['x'], o['z']), (q['x'], q['z'])) < 1.5), None)
        if field == 'drop':
            if q.get('source') == 'photo':
                return 'a photo of 2011 showed it'              # the reading saw it in more than one view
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
    _, r, k, _ = ref
    if field not in ('surface', 'wear', 'potholes', 'shoulder', 'loose_stone', 'marking'):
        return f'{field}: not a field of a road'
    s0 = round(k * route.STEP, 2)
    old = next((o for o in d['segments'] if o['id'] == r['id'] and o['s0'] == s0), None)
    row = json.loads(json.dumps(old)) if old else dict(id=r['id'], s0=s0, s1=round(min(route.length(r['pts']), s0 + route.STEP), 2), road={f: None for f in schema.ROAD}, curb=None, rail=None, left=None, right=None, photos=[])
    try:
        row['road'][field] = int(round(float(value)))
    except ValueError:
        row['road'][field] = value
    if field == 'marking':                                      # the two fields that roads.py reads first
        row.update({'centre': 'dashed'} if value == 'centre_dashed' else {'centre': 'solid'} if value == 'centre_solid' else {'edges': 'both'} if value == 'edge_lines' else {'centre': 'none', 'edges': 'none'} if value == 'none' else {})
    if bad := schema.errors(row, schema.ROADS_PHOTO['properties']['segments']['items']):
        return bad[0]
    d['segments'] = [o for o in d['segments'] if o is not old] + [row]
    return None


LOOSE = ('gravel', 'dirt', 'dirt_grass')


def doubt(target, f):
    """Why a correction is not sure enough, or None. Another kind of surface is seen well; how even the asphalt is, and what a thing is, is not."""
    have = target[2][3] if target[0] == 'segment' else None
    other = f['field'] == 'surface' and have and (have in LOOSE) != (f['value'].strip('" ') in LOOSE)
    return None if f['sure'] == 'yes' or f['sure'] == 'likely' and other else f'only {f["sure"]}'


def judge(b, cam, names, r, changed):
    """(is something changed, the defects with `cured`, the open ones): a refused correction leaves its defect open."""
    any_, open_ = False, []
    for d in r['defects']:
        if d['weight'] == 'minor':
            continue
        done = 0
        for f in d['fixes']:
            why = 'no such target' if f['target'] not in names else doubt(names[f['target']], f) or apply(changed, names[f['target']], f['field'], f['value'])
            done += why is None
            if why:
                print(f'  {cam["name"]}: refused {f["target"]} {f["field"]} {f["value"]}: {why}')
        for f in d['adds']:
            why = add(b, changed, cam, f)
            done += why is None
            if why:
                print(f'  {cam["name"]}: refused {f["kind"]} {f["code"]} {f["side"]} {f["ahead"]:.0f} m: {why}')
        d['cured'] = bool(done)
        any_ |= bool(done)
        if not done:
            open_.append(d)
    return any_, open_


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
    review(S.Block(town, block, photos, docs, {}), a.shots, a.mock)


def review(b, shots=None, mock=None):
    bid = b.block['id']
    file = os.path.join(RENDERS, f'cameras_{bid}.json')
    cams, why = cameras(b)
    os.makedirs(RENDERS, exist_ok=True)
    if not shots:
        json.dump(cams, open(file, 'w', encoding='utf-8'), indent=1)
        print('UNSEEN ' + json.dumps(why, ensure_ascii=False))
        print('COVER ' + json.dumps(cover(b, [n for c in cams for n in c['saw']])))
        print(f'CAMERAS {len(cams)}')
        return
    # a verdict of the older form called an item good although its defects stayed open
    state = {k: v for k, v in V.load(STATE, {}).items() if 'open' in v or not any(d['weight'] != 'minor' for d in v['defects'])}
    ask, tar, rep = {}, {}, {}
    for c in cams:
        was = state.get(c['item'])
        if was and (was.get('good') or was['round'] >= ROUNDS or not was.get('changed')):
            continue                                            # nothing was built anew there: the same question has the same answer
        names = targets(b, c)
        pic = os.path.join(shots, f'{c["name"]}.webp')
        if not any(v[0] == 'segment' for v in names.values()):
            why[c['item']] = 'the photo shows no road of the block'
        elif not os.path.exists(pic):
            why[c['item']] = 'no picture of the game'
        else:
            tar[c['name']] = (c, names)
            content = [{'type': 'text', 'text': 'Targets:\n' + '\n'.join(f'{k}: {v[1]}' for k, v in names.items())}, {'type': 'text', 'text': f'Photo of {b.photos.all[c["name"]]["date"]}:'},
                       api.picture(os.path.join(S.PHOTOS, c['file']), 1100), {'type': 'text', 'text': 'The game from the same point:'}, api.picture(pic, 1100)] if not mock else ''
            ask[c['name']] = api.request(os.environ.get('K16_REVIEW', api.SCOUT), SYSTEM, content, 4000, ANSWER, 'low')
    answers = V.load(mock) if mock else api.Api().batch(ask, bid, 'review') if ask else {}
    changed = {}
    for name, (c, names) in tar.items():
        r = answers.get(name)
        if not isinstance(r, dict):
            print(f'{name}: no answer ({r})')
            why[c['item']] = 'no answer'
            continue
        r = schema.clamp(r, ANSWER)
        did, left = judge(b, c, names, r, changed)
        now = dict(round=state.get(c['item'], {}).get('round', 0) + 1, score=r['score'], good=all(d['weight'] == 'minor' for d in r['defects']), changed=did, open=left, defects=r['defects'], saw=c['saw'])
        state[c['item']] = rep[c['item']] = now
        print(f'{c["item"]} ({name}): {r["score"]}/10, round {now["round"]}, ' + ('good' if now['good'] else f'{len(left)} open' + (', corrected' if did else '')))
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
    if rep:
        json.dump(state, open(STATE, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    # the places of this block that an earlier round judged and that were not asked again keep their verdict
    for c in cams:
        if c['item'] in state and c['item'] not in rep:
            rep[c['item']] = dict(state[c['item']], changed=False)
    print('CHANGED ' + json.dumps(sorted(f'{i},{j}' for i, j in changed if any(changed[i, j][k] for k in ('segments', 'things', 'drop')))))
    print('UNSEEN ' + json.dumps({k: v for k, v in why.items() if k not in rep}, ensure_ascii=False))
    print('COVER ' + json.dumps(cover(b, [n for v in rep.values() for n in v.get('saw', [])])))
    print('JSON ' + json.dumps(rep, ensure_ascii=False))


if __name__ == '__main__':
    main()
