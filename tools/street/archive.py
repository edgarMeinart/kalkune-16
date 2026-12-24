#!/usr/bin/env python3
"""The archivist: real floor plans for the types of houses, found on the web, one search for each type and not for each house.

    archive.py BLOCK [--only ID,...]     makes the library ready for the types of the open houses of the block
    archive.py --types                   the types of all described houses and what the library has

The library is data/detail/plans/<type>.json: the programme of rooms with its source (facts: which rooms, their areas, what
opens into what; no drawing is copied) and at most VARIANTS layouts that were drawn from it. `build_detail.py` stretches a
layout to each house of the type and takes the first that `detail_plans.validate` accepts with the windows and doors of that
house; else the house keeps the template.
"""
import argparse, collections, glob, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [HERE, os.path.join(ROOT, 'tools'), os.path.join(ROOT, 'blender')]
import api, hero, route, schema  # noqa: E402
from schema import many, maybe, num, obj, one, whole  # noqa: E402

SPECS, LIBRARY = os.path.join(ROOT, 'data/detail/spec'), os.path.join(ROOT, 'data/detail/plans')
VARIANTS = 3
MODEL = os.environ.get('K16_ARCHIVE', api.SURVEY)
TEXT = {'type': 'string'}
PROGRAMME = obj({
    'title': {**TEXT, 'description': 'name of the series, the type project or the kind of house'}, 'found': {'type': 'boolean', 'description': 'false: nothing usable on the web, the programme comes from general knowledge'},
    'sources': many(TEXT, 4, 'web addresses of the pages that the facts come from'), 'years': maybe(TEXT),
    'rooms': many(obj({'name': {**TEXT, 'description': 'Russian'}, 'kind': one(schema.ROOMS), 'area': num(1, 80, 'm2'), 'level': whole(0, 9), 'flat': whole(-1, 20, '-1 = common part or a private house')}), 40),
    'links': many(TEXT, 20, 'which room opens into which, short, in English'), 'notes': {**TEXT, 'description': 'what is typical: the stove, the place of the kitchen, the porch; short, in English'}})
SEARCH = """You are the archivist of a game that rebuilds a real suburb of Daugavpils, Latvia, as it was in 2011. You look for REAL floor plans of the types of houses there: Soviet series of blocks of flats, type projects of private farm houses (such as 184-115-82), wooden houses of the 1930s, railway workers' barracks, post-war brick houses.
Search the web in Russian and Latvian, at most 3 times. Useful: lists of rooms with areas, descriptions of the layout, catalogues of type projects, books on rural houses. Take facts only: which rooms, their areas, what opens into what. A modern catalogue (after 1991) is no source: then say that nothing was found. Never use an advertisement of a flat or house of a private person, no names, no addresses.
End with a report in English of at most 250 words: title, addresses of the pages, rooms with areas for each storey, links between rooms, what is typical. Say honestly when you found no plan that fits and what the report rests on then."""


def key_of(s):
    a, b = sorted((s['length'], s['width']))
    return f'{s["kind"]}-{s["storeys"]}{"a" if s["attic"] else ""}-{round(a / 2) * 2:.0f}x{round(b / 3) * 3:.0f}'


def label(s):
    kind = {'house': 'private house', 'flats': 'block of flats', 'public': 'public building'}[s['kind']]
    wall = {'silicate': 'white silicate brick', 'brick_red': 'red brick', 'boards_h': 'wood', 'boards_v': 'wood', 'log': 'logs', 'plaster': 'plastered', 'panel': 'concrete panels'}.get(s['wall']['mat'], 'brick')
    a, b = sorted((s['length'], s['width']))
    return f'{kind}, {s["storeys"]} storeys{" and an attic" if s["attic"] else ""}, about {a:.0f} x {b:.0f} m outside, walls: {wall}'


def research(client, block, s):
    talk = [{'role': 'user', 'content': f'Type: {label(s)}. Find a real plan or programme for it.'}]
    p = api.request(MODEL, SEARCH, talk, 6000, effort='low')
    p['tools'] = [{'type': 'web_search_20250305', 'name': 'web_search', 'max_uses': 3}]
    for _ in range(3):
        m, _usd = client.turn(p, block, 'plan')
        if m.stop_reason != 'pause_turn':
            break
        p['messages'] = p['messages'] + [{'role': 'assistant', 'content': [c.model_dump(exclude_none=True) for c in m.content]}]
    report = ''.join(c.text for c in m.content if c.type == 'text')
    got = client.ask(api.request(api.SCOUT, 'Turn the report into the JSON form. Add nothing that it does not say, except typical areas where they are missing.', report[-9000:], 5000, PROGRAMME, 'low'), block, 'plan')
    return schema.clamp(got, PROGRAMME)


def draw(client, block, s, programme):
    note = 'A real plan of this type of house (keep its rooms, their order and what opens into what; the areas scale with this building):\n' + json.dumps({k: programme[k] for k in ('title', 'rooms', 'links', 'notes')}, ensure_ascii=False)
    talk, errors = [{'role': 'user', 'content': note + '\n\n' + hero.question(s, hero.house_in(s))}], []
    for _ in range(3):
        answer = schema.clamp(client.ask(api.request(MODEL, hero.SYSTEM, talk, 16000, schema.HERO_ANSWER, 'medium'), block, 'plan'), schema.HERO_ANSWER)
        layout = hero.unroll(answer, s['storeys'])
        errors = hero.check(s, layout)
        if not errors:
            return layout, []
        talk += [{'role': 'assistant', 'content': json.dumps(answer, ensure_ascii=False)}, {'role': 'user', 'content': 'The validator refuses this plan. Correct it and give the whole plan again:\n' + '\n'.join(errors[:20])}]
    return None, errors


def types():
    out = collections.defaultdict(list)
    for f in glob.glob(os.path.join(SPECS, '*.json')):
        s = json.load(open(f, encoding='utf-8'))
        if s['visible'] and s['kind'] in ('house', 'flats', 'public'):
            out[key_of(s)].append(s)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('block', nargs='?')
    ap.add_argument('--only')
    ap.add_argument('--types', action='store_true')
    a = ap.parse_args()
    if a.types:
        for k, rows in sorted(types().items(), key=lambda q: -len(q[1])):
            p = os.path.join(LIBRARY, f'{k}.json')
            lib = json.load(open(p, encoding='utf-8')) if os.path.exists(p) else None
            print('TYPE ' + json.dumps({'type': k, 'houses': len(rows), 'label': label(rows[0]), 'title': lib and lib['programme']['title'], 'found': lib and lib['programme']['found'], 'sources': lib and lib['programme']['sources'], 'variants': lib and len(lib['layouts'])}, ensure_ascii=False))
        return
    os.makedirs(LIBRARY, exist_ok=True)
    block = next(b for b in json.load(open(route.BLOCKS, encoding='utf-8'))['blocks'] if b['id'] == a.block)
    client, count = api.Api(), collections.Counter()
    for bid in [int(v) for v in a.only.split(',')] if a.only else block['houses']:
        s = json.load(open(os.path.join(SPECS, f'{bid}.json'), encoding='utf-8'))
        if not s['visible'] or s['kind'] not in ('house', 'flats', 'public') or min(s['length'], s['width']) < 4.5:
            count['closed or small'] += 1
            continue
        k = key_of(s)
        file = os.path.join(LIBRARY, f'{k}.json')
        try:
            if os.path.exists(file):
                lib = json.load(open(file, encoding='utf-8'))
            else:
                lib = {'type': k, 'label': label(s), 'programme': research(client, a.block, s), 'layouts': [], 'tries': 0}
                print(f'type {k}: {lib["programme"]["title"]} ({"found" if lib["programme"]["found"] else "general knowledge"}) {", ".join(lib["programme"]["sources"][:2])}', flush=True)
            if len(lib['layouts']) < VARIANTS and lib['tries'] < VARIANTS + 1:          # another house of the type gives another variant
                lib['tries'] += 1
                layout, errors = draw(client, a.block, s, lib['programme'])
                if layout:
                    lib['layouts'].append({'house': bid, 'length': s['length'], 'width': s['width'], 'layout': layout})
                    print(f'{bid}: {k}, variant {len(lib["layouts"])}, {sum(len(q["rooms"]) for q in layout["floors"])} rooms')
                    count['drawn'] += 1
                else:
                    print(f'{bid}: no valid drawing: {"; ".join(errors[:2])[:200]}')
                    count['no valid drawing'] += 1
            else:
                count['type is ready'] += 1
        except (api.Refused, ValueError, KeyError) as e:
            print(f'{bid}: {type(e).__name__} {str(e)[:200]}')
            count['error'] += 1
            continue
        json.dump(lib, open(file, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('PLANS ' + json.dumps(count, ensure_ascii=False))

if __name__ == '__main__':
    main()
