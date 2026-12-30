#!/usr/bin/env python3
"""Compares the renders of the built houses with the photos, corrects the specs, and says which houses are good.

    review.py z1-h01 --cameras [--most 3] [--only ID,…]  writes <workspace>/.street/renders/cameras_z1-h01.json: one camera for each photo
    review.py z1-h01 [--only ID,…]  sends the renders of --renders DIR (<workspace>/.street/renders) with their photos:
                                    <name>.png|webp|jpg, or <bid>_0_street.jpg of `build_detail.py --render DIR`

(run with `uv run --no-project --with anthropic --with pillow --with jsonschema python tools/street/…`)
The reviewer fills a checklist instead of a free opinion: a defect counts only when it names the place and what photo and
render show there. A house passes with no `blocker` and no `visible` defect that the spec can cure. After ROUNDS rounds the
rest goes to a person (`needs_review`). The last line of the output is JSON for the harness: {house: {round, score, good, defects}}.
"""
import argparse, json, math, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [HERE, os.path.join(ROOT, 'tools')]
import api, codex, route, schema, survey  # noqa: E402
from geo import Frame  # noqa: E402

SPECS = os.path.join(ROOT, 'data', 'detail', 'spec')
PHOTOS = os.path.join(api.STREET, 'photos')
RENDERS = os.path.join(api.STREET, 'renders')
STATE = os.path.join(RENDERS, 'checklist.json')         # reviews.json has the scores of the earlier form
ROUNDS, EYE = int(os.environ.get('K16_ROUNDS', 2)), 2.5
LOCKED = {'id', 'addr', 'inferred', 'road', 'street_normal', 'length', 'width', 'photos', 'notes', 'needs_review', 'visible', 'layout'}
SYSTEM = """You compare a render of a 3D model with a street photo of the same real house, taken from the same point.
The model shows the late autumn of 2011. These differences are right and cost nothing: season, light, weather, people, cars, other houses, later insulation or fences in a newer photo, simple vegetation, the panels of the map program.

Go through this checklist: shape and pitch of the roof; storeys; number, size and rhythm of the windows on the visible side; the door; wall material; wall colour; roof colour; chimneys; porch, veranda, annexes; fence; trims.
What the spec can say beside its plain fields:
""" + survey.WORDS + """- When the spec has no `gable`, the program chose the wall of the gable itself: write one, or null for "like the wall". When it has no `parts` or `bare`, add to `/parts/-`, `/bare/-`.
- `defects`: only differences that you can point at in BOTH pictures. Say what the photo shows and what the render shows at that place. A thing that trees or a fence hide in the photo is no defect.
- Do not report: thin eaves, clean walls, repeated or simple textures, dark bands of shadow, an antenna without a mount, the exact shade of grey, vegetation, light, the empty horizon. They are the style of the game.
- `model_error` only for a clear fault: a hole, a part in the air, parts inside each other, a black face.
- `weight`: be strict, but honest. `visible` = a neighbour would notice it from the road.
- `fixes`: JSON pointers into the spec that cure the defect; an item of a list is written whole. Examples:
  add /parts/- {"side":"left","u":0.5,"w":4,"d":2.5,"h":2.3,"inside":false,"open":false,"roof":{"shape":"shed","ridge":"along"},"wall":{"mat":"boards_v","colour":"#6b5a48"},"face":"street","win":[],"door":null}
  replace /facades/0/door null; add /gable {"mat":"boards_v","colour":"#7a4a35"}; add /roof/chimney {"kind":"pipe","colour":"#8b8d8c"}
  add /features/- {"kind":"stair_door","side":"right","u":0.5,"colour":"#8a3a2a"}; replace /roof/ridge "across"
  Do not change what you cannot see. An empty list of defects is a good answer."""


def spread(names, views, most):
    """At most `most` photos of a house: the first one, then always the one that looks in the most different direction."""
    turn = lambda a, b: abs((views[a]['heading'] - views[b]['heading'] + 180) % 360 - 180)
    out = names[:1]
    while len(out) < min(most, len(names)):
        out.append(max((n for n in names if n not in out), key=lambda n: min(turn(n, k) for k in out)))
    return out


def cameras(block, views, most=99, houses=None):
    frame, out = Frame(), []
    own = {}
    for name in sorted(views):
        if views[name]['visible']:
            own.setdefault(name.split('_')[0], []).append(name)
    keep = {n for h, names in own.items() if houses is None or h in houses for n in spread(names, views, most)}
    for name, v in views.items():
        head = name.split('_')[0]
        if name not in keep or not head.isdigit() or int(head) not in block['houses']:
            continue
        x, z = frame.wgs_to_game(*v['pos'])
        far = [v['pos'][0] + math.cos(math.radians(v['heading'])) * 1e-3,
               v['pos'][1] + math.sin(math.radians(v['heading'])) * 1e-3 / math.cos(math.radians(v['pos'][0]))]
        fx, fz = frame.wgs_to_game(*far)
        ln = math.hypot(fx - x, fz - z)
        out.append({'name': name, 'bid': int(head), 'x': round(x, 2), 'z': round(z, 2), 'above_ground': EYE,
                    'dir': [round((fx - x) / ln, 4), round((fz - z) / ln, 4)], 'pitch': v['pitch'], 'vfov': v['fov'], 'size': [1365, 768]})
    return out


def render_of(folder, name):
    """(file, True when it is from the point of the photo). `build_detail.py --render` gives `<bid>_0_street.jpg` from its own point."""
    for e in ('png', 'webp', 'jpg'):
        if os.path.exists(p := os.path.join(folder, f'{name}.{e}')):
            return p, True
    p = os.path.join(folder, f'{name.split("_")[0]}_0_street.jpg')
    return (p, False) if name.endswith('_0') and os.path.exists(p) else None


def patch(spec, fixes):
    """The spec with the fixes that keep it valid, and the ones that do not."""
    refused = []
    for f in fixes:
        trial = json.loads(json.dumps(spec))
        keys = [k.replace('~1', '/').replace('~0', '~') for k in f['path'].strip('/').split('/')]
        try:
            if keys[0] in LOCKED:
                raise ValueError('measured')
            if keys[0] in ('parts', 'bare', 'bays') and len(keys) > 1:
                trial.setdefault(keys[0], [])
            node = trial
            for k in keys[:-1]:
                node = node[int(k) if isinstance(node, list) else k]
            last = keys[-1]
            if f['op'] == 'remove':
                if isinstance(node, list):
                    node.pop(int(last))
                else:
                    node.pop(last, None) if last in ('low', 'fall', 'peak', 'top', 'chimney') else node.__setitem__(last, None)
            else:
                value = json.loads(f['value'])
                old = node.get(last) if isinstance(node, dict) else None
                if isinstance(value, str) and isinstance(old, (int, float)):
                    value = json.loads(value)           # a number in quotes
                if isinstance(node, list):
                    node.insert(len(node) if last == '-' else int(last), value) if f['op'] == 'add' else node.__setitem__(int(last), value)
                else:
                    node[last] = value
            if keys[0] == 'facades' and len(keys) > 2:
                trial['facades'][int(keys[1])]['inferred'] = False       # the photo shows this side
            if bad := schema.errors(trial, schema.SPEC):
                raise ValueError(bad[0])
            spec = trial
        except (LookupError, ValueError, TypeError, AttributeError) as e:          # also a path that goes on below a plain value
            refused.append(f'{f["path"]}: {e}')
    return spec, refused


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('block')
    ap.add_argument('--cameras', action='store_true')
    ap.add_argument('--only')
    ap.add_argument('--most', type=int, default=99, help='photos for one house')
    ap.add_argument('--renders', default=RENDERS)
    a = ap.parse_args()
    block = next(b for b in json.load(open(route.BLOCKS, encoding='utf-8'))['blocks'] if b['id'] == a.block)
    views = json.load(open(os.path.join(PHOTOS, 'index.json'), encoding='utf-8'))['views']
    os.makedirs(RENDERS, exist_ok=True)
    if a.cameras:
        rows, out = cameras(block, views, a.most, a.only and a.only.split(',')), os.path.join(RENDERS, f'cameras_{a.block}.json')
        json.dump(rows, open(out, 'w', encoding='utf-8'), indent=1)
        print(f'{len(rows)} cameras -> {out}')
        return
    state = json.load(open(STATE, encoding='utf-8')) if os.path.exists(STATE) else {}
    ask, specs = {}, {}
    first, _, second = os.environ.get('K16_REVIEW', api.SURVEY).partition('+')          # `a+b`: b is a model of Codex, and they check the claims of each other
    for bid in [int(v) for v in a.only.split(',')] if a.only else block['houses']:
        spec = json.load(open(os.path.join(SPECS, f'{bid}.json'), encoding='utf-8'))
        shots = [(v, r) for n, v in sorted(views.items()) if n.split('_')[0] == str(bid) and v['visible'] and (r := render_of(a.renders, n))]
        if spec['inferred'] or not shots or state.get(str(bid), {}).get('good') or state.get(str(bid), {}).get('round', 0) >= ROUNDS or second and state.get(str(bid), {}).get('pair'):
            continue
        specs[bid] = spec
        content = [{'type': 'text', 'text': 'Spec of the model:\n' + json.dumps({k: v for k, v in spec.items() if k not in LOCKED}, ensure_ascii=False)}]
        for v, r in shots:
            content += [{'type': 'text', 'text': f'Photo of {v["date"]}:'}, api.picture(os.path.join(PHOTOS, v['file'])),
                        {'type': 'text', 'text': 'Render from the same point:' if r[1] else 'Render from the street, from another distance and angle:'}, api.picture(r[0])]
        ask[f'v{bid}'] = api.request(first, SYSTEM, content, 6000, schema.REVIEW_ANSWER, 'low')
    if second:
        def fits(k, f):
            spec, refused = patch(specs[int(k[1:])], [f])
            return not refused and spec != specs[int(k[1:])]
        paid = api.Api()
        answers = codex.pair(first, second, ask, fits, lambda p: paid.ask(p, a.block, 'review'))
    else:
        answers = api.Api().batch(ask, a.block, 'review')
    for bid, spec in specs.items():
        r = answers.get(f'v{bid}')
        if not isinstance(r, dict):
            print(f'{bid}: no answer ({r})')
            continue
        r = schema.clamp(r, schema.REVIEW_ANSWER)
        was = state.get(str(bid), {'round': 0})
        refused, left, changed = [], [], False
        for d in r['defects']:
            if d['weight'] == 'minor':
                continue
            spec2, bad = patch(spec, d['fixes'])
            refused += bad
            d['cured'] = bool(d['fixes']) and len(bad) < len(d['fixes'])
            if d['cured']:
                spec, changed = spec2, True
            left.append(d)                      # also what the spec cannot say: the house is not like the photo
        good = not left
        now = {'round': was['round'] + 1, 'score': r['score'], 'defects': r['defects'], 'good': good, 'changed': changed, **({'pair': True} if second else {})}
        state[str(bid)] = now
        if good:
            spec.pop('needs_review', None)
        else:
            if second:
                spec.pop('needs_review', None)       # two reviewers agree on what is corrected: nothing is left to ask
            elif now['round'] >= ROUNDS:
                spec['needs_review'] = True
            for fc in spec['facades']:            # a correction may name a window that is there already: two panes in one place
                fc['win'] = [w for k, w in enumerate(fc['win']) if not any(abs(w['u'] - q['u']) < 0.02 and w['floor'] == q['floor'] for q in fc['win'][:k])]
            with open(os.path.join(SPECS, f'{bid}.json'), 'w', encoding='utf-8') as f:
                json.dump(spec, f, ensure_ascii=False, indent=1)
                f.write('\n')
        json.dump(state, open(STATE, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        print(f'{bid}: {r["score"]}/10, round {now["round"]}, ' + ('good' if good else f'{len(left)} defects') +
              ''.join(f'\n    {q["weight"]} {q["what"]} ({q["where"]}): {q["photo"]} / {q["render"]}' for q in r['defects']) + ''.join(f'\n    refused {q}' for q in refused))
    mine = {str(b): state[str(b)] for b in block['houses'] if str(b) in state}
    print(f'{sum(s["good"] for s in mine.values())} of {len(mine)} reviewed houses are good; ledger total ${api.Api().spent():.4f}')
    print('JSON ' + json.dumps({str(b): mine[str(b)] for b in specs if str(b) in mine}, ensure_ascii=False))


if __name__ == '__main__':
    main()
