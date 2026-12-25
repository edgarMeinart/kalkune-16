#!/usr/bin/env python3
"""What the photos say about the roads: `data/detail/roads_photo/<i>_<j>.json` for the tiles of a road block. roads.py reads it.

    uv run --no-project --with anthropic --with pillow --with jsonschema --with shapely --with numpy python tools/street/survey_roads.py z1-r01
        --scope gaps    only the junctions, the plates without a number and the segments that survey.py never described, and all main roads (their lines)
        --estimate      no request: the tokens and the price of the block (without a block: of all blocks)
        --mock FILE     answers from {key: answer} instead of the API (the tests, a reading by eye)
        --dump DIR      writes what each request would send, without sending it

The scan says WHERE a thing stands, the photo says WHAT it is. Each request has the numbers of the measured things and the
place across the photo where each one must appear, small photos of the road, and one sheet of near cuts of the plates. So the
model compares, it does not measure. A thing that only a photo shows gets its place from the ray of the camera.
K16_ROADS = the model (claude-sonnet-5-5). Nothing runs without the budget of api.py.
"""
import argparse, base64, collections, io, json, math, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [HERE, os.path.join(ROOT, 'tools')]
import api, road_views as V, route, schema  # noqa: E402
from geo import Frame  # noqa: E402

OUT = os.path.join(ROOT, 'data', 'detail', 'roads_photo')
PHOTOS = os.path.join(V.STREET, 'photos')
SMALL, CUT, POINTS = 960, 224, 5            # px of a road photo and of a near cut; points in one request
LEFT = 20                                   # thousandths of the width: Sonnet says each post that much too far left (28 posts of 30 looked at)
LATE = '2014'                               # a photo of this year or later shows a newer road: it is used only where no older one exists, and it paints no line
EYE = 2.5                                   # m: the height of the camera
WIDE = {'main': 7.5, 'street': 5.5, 'service': 3.5, 'track': 2.8}      # m: a road without a measured width
KINDS = ['sign', 'lamp', 'pole', 'signal', 'advert', 'cabinet', 'bus_shelter', 'post', 'tree', 'nothing', 'unseen']
# the numbers of the Latvian road traffic rules (Cabinet regulation 279)
CODES = {
    '103': 'dangerous bend', '107': 'road narrows', '110': 'steep way down', '115': 'slippery road', '121': 'children', '123': 'traffic lights ahead', '132': 'level crossing with barriers',
    '133': 'level crossing without barriers', '134': 'level crossing, one track (a cross)', '135': 'level crossing, more tracks (a double cross)', '201': 'main road (yellow diamond)', '202': 'end of the main road',
    '203': 'crossing with a side road', '204': 'side road from the right', '205': 'side road from the left', '206': 'give way (white triangle, red border, point down)', '207': 'STOP',
    '301': 'no entry (red disc, white bar)', '302': 'closed to all vehicles (white disc, red ring)', '306': 'closed to lorries', '311': 'height limit', '312': 'weight limit', '315': 'no right turn', '316': 'no left turn',
    '323': 'speed limit (the number in `text`)', '326': 'no stopping (blue, red cross)', '327': 'no parking (blue, one red bar)', '401': 'straight on only', '402': 'right only', '403': 'left only',
    '409': 'roundabout (blue disc, arrows in a ring)', '410': 'pass on the right side (blue disc, ONE slanted arrow)', '411': 'pass on the left side (one slanted arrow)', '412': 'pass on either side (blue disc, TWO slanted arrows, one to each side: on the nose of an island)', '413': 'cycle track', '415': 'foot way',
    '501': 'one-way street', '513': 'directions of the lanes', '519': 'begin of a settlement', '520': 'end of a settlement', '521': 'name of a town (in `text`)', '533': 'living zone', '535': 'pedestrian crossing (blue square, walker)',
    '537': 'parking', '541': 'bus stop', '603': 'filling station', '701': 'direction board', '706': 'direction arrow (names in `text`)', '803': 'a small white plate with a text or an arrow',
    '906': 'red and white chevrons (a bend, the island of a roundabout, the nose of a splitter island)', '907': 'red and white slanted stripes on an obstacle', '000': 'a plate, but the photo does not show which (also: its back)'}

SYSTEM = """You read street photos of Kalkūni and Grīva (Daugavpils, Latvia) for a 3D reconstruction of the year 2011. You say WHAT things are; WHERE they stand is measured already.

You get
- photos of a road, in their order, each with a number. `forward` is along the road, `backward` against it. The street name painted on the road, the arrows and the panels belong to the map program.
- for each photo the measured things that must appear in it: `#n at u, d m` = thing n, u thousandths of the width of the photo from its left edge, d metres from the camera.
- maybe a sheet with near cuts of some of the things, each with its #n.

`things`: one row for each #n of the list.
- `is`: sign = a traffic sign on a post; lamp = a street lamp; pole = a pole for wires without a lamp; signal = traffic lights; post = a low or thin post; tree, nothing = the scan was wrong here; unseen = no photo shows the place (hidden, too far, too dark). Prefer unseen to a guess. The scan is of 2017: a lamp or a sign can be newer than the photos; when a photo of 2011-2013 clearly shows its place free, say nothing. `u` can be wrong by 40, d by 1 m.
- `code` (only a sign, else none): the number of the Latvian sign from the list in the schema. `second`: the plate below it, or none. 000 when you see a plate and cannot read it, or only its back. `text`: a number or a place name on it, else "".
- `post`: its material, or unknown. `arms` (0 when it is no lamp) and `head` only for a lamp: sodium = the old round or long glass bowl, led = a flat plate. A pole of wires with a lamp on it is a lamp with post concrete or wood.
- `sure`: yes = you see it clearly; likely; guess. A guess is not used.
`more`: signs, signals, bus shelters, benches, bins, hydrants, cabinets, adverts that you see clearly and that have no #n: the photo, `u` of its foot, and its distance (a car is 1.8 m wide, a sign post stands 0.5-2 m beside the road). Each thing once, from the photo where it is nearest; `second` is the plate below a sign on the same post (one row for a post, never two).
`segments`: one row for each point `n` of the road, about 12 m before and behind it.
- `surface`: asphalt (even), asphalt_patched (patches or many cracks), concrete_slab, gravel (crushed stone, pale, no edge), dirt, dirt_grass (grass in the middle), sett, unknown. `sure` is about the surface.  `wear`, `potholes`, `puddles`, `loose_stone`: 0 none .. 3 bad, -1 unknown. `rut_cm`: the depth of the wheel ruts, 0 = none, -1 = unknown. `shoulder`: what lies at the edge.
- `centre`: the painted line in the middle: dashed (also a worn one, also when only some dashes are left), solid, none, unknown. `edges`: painted white lines along the edges of the road, seen forward: left, right, both, none, unknown. Look for both along the whole road in the photo: near the camera, and far away where the line is thin. A row of patches or a seam of the asphalt is no line.
- `rail`: the side with a low railing between the road and the walkers, or with a steel crash barrier.
`marks`: only at a junction: what is painted there; `railing` when low railings stand along its curbs.
Never write names of people, faces or car plates."""

MARKS = ['zebra', 'stop_line', 'give_way', 'arrows', 'centre_solid', 'centre_dash', 'edge_lines', 'railing']
CODE = schema.one([*CODES, 'none'], '; '.join(f'{k} {v}' for k, v in CODES.items()))
SURE = schema.one(['yes', 'likely', 'guess'])
grade = lambda text='': schema.whole(-1, 3, text)
# no value of two types: the API takes 16 of them in one schema. "none", "unknown", "", 0 and -1 say that there is nothing; `plain` makes null of them
ANSWER = schema.obj({
    'things': schema.many(schema.obj({'n': schema.whole(0, 999), 'is': schema.one(KINDS), 'code': CODE, 'second': CODE, 'text': schema.TEXT,
                                      'post': schema.one(['concrete', 'steel', 'wood', 'lamp', 'signal', 'unknown']), 'arms': schema.whole(0, 4),
                                      'head': schema.one(['led', 'sodium', 'none', 'unknown']), 'sure': SURE}), 60),
    'more': schema.many(schema.obj({'photo': schema.whole(1, 40), 'u': schema.whole(0, 1000), 'dist': schema.num(2, 60, 'm'), 'kind': schema.one(['sign', 'signal', 'bus_shelter', 'bench', 'bin', 'hydrant', 'cabinet', 'advert', 'barrier']),
                                    'code': CODE, 'second': CODE, 'text': schema.TEXT, 'sure': SURE}), 16),
    'segments': schema.many(schema.obj({'n': schema.whole(0, 999), 'surface': schema.one(schema.SURFACES + ['unknown']), 'sure': SURE,
                                        'wear': grade(), 'potholes': grade(), 'puddles': grade(), 'loose_stone': grade(), 'rut_cm': schema.whole(-1, 12),
                                        'shoulder': schema.one(schema.SHOULDERS + ['unknown']), 'centre': schema.one(['none', 'dashed', 'solid', 'unknown']),
                                        'edges': schema.one(['none', 'left', 'right', 'both', 'unknown']),
                                        'rail': schema.one(['none', 'left', 'right', 'both', 'unknown'])}), 12),
    'marks': schema.many(schema.one(MARKS), 7)})


def plain(a):
    """The answer in the form of the files: null where the photo says nothing, and no guess."""
    known = lambda v: None if v in ('unknown', '', -1) else v
    plate = lambda q: dict(code=None if q['code'] == 'none' else q['code'], second=None if q['second'] in ('none', '000') else q['second'], text=known(q['text'].strip()))
    things = [dict(n=q['n'], **{'is': q['is'] if q['sure'] != 'guess' else 'unseen'}, **plate(q), post=known(q['post']), arms=q['arms'] or None, head=known(q['head']), sure=q['sure']) for q in a['things']]
    more = [dict(photo=q['photo'], u=q['u'], dist=q['dist'], kind=q['kind'], **plate(q)) for q in a['more'] if q['sure'] == 'yes']
    segments = []
    for q in a['segments']:
        surface, cm = known(q['surface']) if q['sure'] != 'guess' else None, q['rut_cm']
        paved = surface in ('asphalt', 'asphalt_patched', 'concrete_slab')
        line = known(q['centre'])
        road = dict(surface=surface, width=None, wear=known(q['wear']), potholes=known(q['potholes']),
                    ruts=dict(depth=cm / 100, gauge=1.5, grass_mid=surface == 'dirt_grass') if cm > 0 and not paved else None, puddles=known(q['puddles']),
                    shoulder=known(q['shoulder']), loose_stone=known(q['loose_stone']),
                    marking='centre_' + line if line in ('dashed', 'solid') else 'edge_lines' if q['edges'] in ('left', 'right', 'both') else line)
        segments.append(dict(n=q['n'], road=road, centre=line, edges=known(q['edges']), curb=None, rail=known(q['rail']), left=None, right=None))
    return dict(things=things, more=more, segments=segments, marks=a['marks'])


def of_its_time(rows, photo=lambda v: v):
    """The photos of 2011 to 2013 when there are some, else all."""
    return [v for v in rows if photo(v)['date'] < LATE] or rows


def text(s):
    return {'type': 'text', 'text': s}


def image(im, quality=80):
    buf = io.BytesIO()
    im.save(buf, 'WEBP', quality=quality)
    return {'type': 'image', 'source': {'type': 'base64', 'media_type': 'image/webp', 'data': base64.b64encode(buf.getvalue()).decode()}}


def small(p):
    from PIL import Image
    im = Image.open(os.path.join(PHOTOS, p['file'])).convert('RGB')
    im.thumbnail((SMALL, SMALL))
    return image(im)


def cut_box(p, u, d, h):
    """The square (pixels of a photo of 1365 x 768) round a plate: 4 m wide at its distance."""
    f = 384 / math.tan(math.radians(p['fov'] / 2))
    v = 384 - f * math.tan(math.atan2(h - EYE, d) - math.radians(p['pitch']))
    half = max(44, min(260, f / d * 2.0))
    x = u / 1000 * 1365
    return x - half, v - half, x + half, v + half


def sheet(cuts):
    """One picture of the near cuts [(number, photo, box)] with their numbers."""
    from PIL import Image, ImageDraw
    cols = min(4, len(cuts))
    im = Image.new('RGB', (cols * CUT, math.ceil(len(cuts) / cols) * CUT))
    d, open_ = ImageDraw.Draw(im), {}
    for k, (n, p, box) in enumerate(cuts):
        if p['file'] not in open_:
            open_[p['file']] = Image.open(os.path.join(PHOTOS, p['file'])).convert('RGB')
        x, y = k % cols * CUT, k // cols * CUT
        q = open_[p['file']].width / 1365                      # a tab with another pixel ratio
        im.paste(open_[p['file']].crop(tuple(round(v * q) for v in box)).resize((CUT, CUT), Image.BICUBIC), (x, y))
        d.rectangle([x, y, x + 46, y + 20], fill=(0, 0, 0))
        d.text((x + 4, y + 2), f'#{n}', fill=(255, 255, 0), font_size=15)
    return image(im, 85)


class Block:
    """The places of a road block that a model must look at."""

    def __init__(self, town, block, photos, docs, spare, scope='full'):
        self.town, self.block, self.photos, self.docs, self.scope = town, block, photos, docs, scope
        self.tiles = [tuple(t) for t in block['tiles'] if tuple(t) in docs]
        self.things = []                                    # what the scan shows in these tiles
        for t in self.tiles:
            self.things += [dict(kind=q['kind'], x=q['x'], z=q['z'], h=q['h'], yaw=q['yaw'], tile=t, id=q['id']) for q in docs[t]['things'] if q['source'] == 'lidar' and q['kind'] in ('lamp', 'pole', 'sign')]
            self.things += [dict(kind='sign', x=q['x'], z=q['z'], h=q['h'], yaw=q['yaw'], tile=t, id=None) for q in spare.get(f'{t[0]}_{t[1]}', [])]
        for n, q in enumerate(self.things, 1):
            q['n'] = n

    def asks(self):
        """{key: (kind, facts, photos [(photo, way)], numbers)}: the junctions, then the segments that are left."""
        out, shown = {}, set()
        spots, segs = V.junctions({t: self.docs[t] for t in self.tiles}), V.segments(self.town)
        for t in self.tiles:
            for jid, at, arms in spots.get(t, []):
                got, turned = [], []
                name = 'j' + jid[4:] + '_'
                own = [p for n, p in self.photos.all.items() if n.startswith(name)]
                middle = [p for p in self.photos.grid.near(at[0] - 15, at[1] - 15, at[0] + 15, at[1] + 15) if math.dist((p['x'], p['z']), at) < 15 and p['name'][0] in 'rj']
                for p in of_its_time(own + sorted(middle, key=lambda p: p['name']) + [p for _, _, p in self.photos.looks_at(*at, near=5, far=38, edge=200)]):
                    b = p['heading']
                    if len(got) < 6 and p not in got and all(abs((b - o + 180) % 360 - 180) > 35 for o in turned):
                        got.append(p)
                        turned.append(b)
                if got:
                    out[f'j{jid[4:]}'.replace('-', 'm')] = ('junction', dict(id=jid, at=at, tile=t, arms=len(arms)), [(p, 'at the junction') for p in got])
        # what an earlier look described needs no second one, unless the whole is wanted
        known = {} if self.scope == 'full' else {(s['id'], int(s['s0'] // route.STEP)) for t in self.tiles for s in (V.load(os.path.join(ROOT, 'data', 'detail', 'street', f'{t[0]}_{t[1]}.json')) or {'segments': []})['segments'] if s.get('photos')
                                                          and self.town.roads.get(s['id'], {}).get('cls') != 'main'}        # it had one word for all lines: a main road needs its centre and its edges
        by = collections.defaultdict(list)
        for t in self.tiles:
            for r, k in segs.get(t, []):
                got = [(self.photos.all[n], way) for n, way in ((f'r{r["id"]}_{k}f', 'forward'), (f'r{r["id"]}_{k}b', 'backward')) if n in self.photos.all]
                if got and (r['id'], k) not in known:
                    by[r['id']].append((k, of_its_time(got, lambda v: v[0]), t))
        for rid, rows in by.items():
            rows.sort(key=lambda v: v[0])
            for a in range(0, len(rows), POINTS):
                part = rows[a:a + POINTS]
                out[f'r{rid}_{part[0][0]}'] = ('segments', dict(road=self.town.roads[rid], points=[(k, t) for k, _, t in part]), [(p, f'point n = {k}, {way}') for k, got, _ in part for p, way in got])
        return out

    def params(self, kind, facts, shots):
        """(the content of the request, the numbers of the things in it)."""
        content, seen, near = [], [], {}
        if kind == 'junction':
            content.append(text(f'A junction with {facts["arms"]} arms. `segments` stays empty.'))
        else:
            r = facts['road']
            content.append(text(f'Road: {r["name"] or "no name"}, class {r["cls"]}. Points: {[k for k, _ in facts["points"]]}. `marks` stays empty.'))
        for k, (p, way) in enumerate(shots, 1):
            rows = []
            for q in self.things:
                u, d = self.photos.where(p, q['x'], q['z'])
                if 3 < d < 28 and 20 < u < 980:
                    rows.append(f'#{q["n"]} at {u:.0f}, {d:.0f} m')
                    if q['n'] not in seen:
                        seen.append(q['n'])
                    if q['kind'] == 'sign' and u > 240 and (          # the panel of the map program hides the upper left corner
                            q['n'] not in near or d < near[q['n']][0]):
                        near[q['n']] = (d, p, u)
            content.append(text(f'Photo {k}: {way}, {p["date"]}. ' + ('Things: ' + '; '.join(rows) if rows else 'No measured things.')))
            content.append(small(p))
        plates = [(n, p, cut_box(p, u, d, self.things[n - 1]['h'] - 0.4)) for n, (d, p, u) in sorted(near.items()) if d < 24][:12]
        if plates:
            content += [text('Near cuts: ' + ', '.join(f'#{n}' for n, *_ in plates)), sheet(plates)]
        content.append(text('The list of things: ' + (', '.join(f'#{n} (the scan supposes {self.things[n - 1]["kind"]}, {self.things[n - 1]["h"]:.1f} m high)' for n in seen) or 'none') + '.'))
        return content, seen

    # ---- the answers
    def merge(self, asks, answers):
        """{tile: document of roads_photo}"""
        docs = {t: dict(tile=list(t), segments=[], junctions=[], things=[], drop=[]) for t in self.tiles}
        votes, extra = collections.defaultdict(list), []
        for key, (kind, facts, shots) in asks.items():
            a = answers.get(key)
            if not isinstance(a, dict):
                print(f'{key}: {a}')
                continue
            a = plain(schema.clamp(a, ANSWER))
            files = [p['file'] for p, _ in shots]
            for v in a['things']:
                if 1 <= v['n'] <= len(self.things) and v['is'] != 'unseen':
                    q = self.things[v['n'] - 1]             # what only a later photo shows says nothing about 2011
                    if any(p['date'] < LATE and self.shows(p, q) for p, _ in shots):
                        votes[v['n']].append((v, files))
            for v in a['more']:
                if 1 <= v['photo'] <= len(shots) and shots[v['photo'] - 1][0]['date'] < LATE:
                    p = shots[v['photo'] - 1][0]
                    if not any(p is o and v['kind'] == w['kind'] and v['code'] == w['code'] and abs(v['u'] - w['u']) < 25 for _, w, o in extra):
                        extra.append((self.ray(p, v['u'] + LEFT, v['dist']), v, p))        # not one post twice, near and far on one ray
            if kind == 'junction':
                if shots[0][0]['date'] >= LATE:
                    a['marks'] = []
                docs[facts['tile']]['junctions'].append(dict(id=facts['id'], at=facts['at'], marks=sorted(set(a['marks'])), photos=files[:8]))
                continue
            r, points = facts['road'], dict(facts['points'])
            ln = route.length(r['pts'])
            for s in a['segments']:
                if s['n'] in points:
                    k = s['n']
                    if not any(p['date'] < LATE for p, way in shots if way.startswith(f'point n = {k},')):
                        s['centre'] = s['edges'] = s['road']['marking'] = None
                    docs[points[k]]['segments'].append(dict(id=r['id'], s0=round(k * route.STEP, 2), s1=round(min(ln, (k + 1) * route.STEP), 2), road=s['road'], centre=s['centre'], edges=s['edges'], curb=s['curb'], rail=s['rail'], left=s['left'], right=s['right'],
                                                            photos=[{q: p[q] for q in ('file', 'date', 'pano', 'dist')} for p, way in shots if way.startswith(f'point n = {k},')][:4]))
        for n, rows in sorted(votes.items()):
            q = self.things[n - 1]
            say = collections.Counter({q['kind']: 1})       # the scan has a voice too: a doubtful word against it changes nothing
            for v, _ in rows:
                say[v['is']] += 2 if v['sure'] == 'yes' else 1
            best = max(sorted(say), key=lambda k: (say[k], k == q['kind']))
            if best in ('tree', 'nothing', 'post'):
                docs[q['tile']]['drop'].append([q['x'], q['z']])
                continue
            rows = [(v, f) for v, f in rows if v['is'] == best]
            if best == 'sign':                              # a number counts when it was seen clearly, or twice
                codes = collections.Counter()
                for v, _ in rows:
                    codes[v['code']] += 2 if v['sure'] == 'yes' else 1
                rows = [(v, f) for v, f in rows if v['code'] not in (None, '000') and codes[v['code']] > 1]
            if not rows:
                continue
            v, files = max(rows, key=lambda w: (w[0]['sure'] == 'yes', sum(w[0][k] is not None for k in ('code', 'second', 'post', 'head'))))
            row = self.row(best, q['x'], q['z'], q['yaw'], q['h'], v, files)
            if row:
                docs[q['tile']]['things'].append(row)
        taken = [(t['x'], t['z']) for d in docs.values() for t in d['things']]
        for (x, z), v, p in extra:                          # only a photo shows it: a scan spot near the ray gives the place when there is one
            t = self.town.tile(x, z)
            twin = next((o for o in docs.get(t, dict(things=[]))['things'] if o['kind'] == v['kind'] == 'sign' and math.dist((x, z), (o['x'], o['z'])) < 1), None)
            if twin and v['code'] not in (None, '000', twin['code']) and 'second' not in twin:
                twin['second'] = v['code']                  # two rows for the two plates of one post
            if t not in docs or any(math.dist((x, z), o) < 3.5 for o in taken):
                continue
            taken.append((x, z))
            yaw = (math.degrees(math.atan2(p['x'] - x, p['z'] - z))) % 360
            h = {'sign': 2.8, 'signal': 3.4, 'bus_shelter': 2.5, 'bench': 0.8, 'bin': 0.9, 'hydrant': 0.8, 'cabinet': 1.4, 'advert': 3.0, 'barrier': 1.0}[v['kind']]
            row = self.row(v['kind'], x, z, yaw, h, v, [p['file']])
            if row:
                docs[t]['things'].append(row)
        # setts or slabs at one point of a road only: that photo looked at the island or at the yard beside it
        laid = collections.Counter((s['id'], s['road']['surface']) for d in docs.values() for s in d['segments'])
        for s in (s for d in docs.values() for s in d['segments']):
            if s['road']['surface'] in ('sett', 'concrete_slab') and laid[s['id'], s['road']['surface']] < 2:
                s['road']['surface'] = None
        return docs

    def shows(self, p, q):
        u, d = self.photos.where(p, q['x'], q['z'])
        return 3 < d < 28 and 20 < u < 980

    def ray(self, p, u, d):
        half = math.radians(V.width_of(p['fov']) / 2)
        a = math.radians(p['heading']) + math.atan((u - 500) / 500 * math.tan(half))
        n = self.photos.north
        north, east = math.cos(a), math.sin(a)              # east = north turned right: (-n[1], n[0])
        return p['x'] + d * (north * n[0] - east * n[1]), p['z'] + d * (north * n[1] + east * n[0])

    @staticmethod
    def row(kind, x, z, yaw, h, v, files):
        out = dict(id=f'{kind}:{x:.0f}_{z:.0f}', kind=kind, x=round(x, 2), z=round(z, 2), yaw=round(yaw % 360, 1) % 360, h=round(h, 1), source='photo', photos=files[:4])
        real = lambda c: c if c and c != '000' else None
        if kind == 'sign':
            if not real(v['code']):
                return None                                 # an unreadable plate gets no invented number
            out.update(code=v['code'], post=v.get('post') or 'steel', **({'second': v['second']} if real(v.get('second')) else {}))
        if v.get('text') and kind in ('sign', 'bus_shelter'):
            out['text' if kind == 'sign' else 'name'] = v['text'][:40]
        if kind == 'lamp':
            head = v.get('head') or 'sodium'
            out.update(post=v.get('post') if v.get('post') in ('concrete', 'steel', 'wood') else 'concrete', arms=max(1, v.get('arms') or 1), reach=1.6, head=head, lit=head != 'none')
        if kind == 'pole':
            out.update(post=v.get('post') if v.get('post') in ('concrete', 'steel', 'wood') else 'concrete', wires=[])
        if kind == 'signal':
            out.update(heads=1, arm=0)
        return out


def tokens(content):
    """What the API counts: an image by its area, a text by its length."""
    from PIL import Image
    n = 0
    for c in content:
        if c['type'] == 'image':
            w, h = Image.open(io.BytesIO(base64.b64decode(c['source']['data']))).size
            n += w * h / 750
        else:
            n += len(c['text']) / 3.3
    return n


def write(docs):
    os.makedirs(OUT, exist_ok=True)
    for t, d in docs.items():
        if not (d['segments'] or d['junctions'] or d['things'] or d['drop']):
            continue
        path = os.path.join(OUT, f'{t[0]}_{t[1]}.json')
        old = V.load(path) or dict(tile=list(t), segments=[], junctions=[], things=[], drop=[])
        # a new look at a place takes the place of the old one
        d['segments'] += [s for s in old['segments'] if (s['id'], s['s0']) not in {(q['id'], q['s0']) for q in d['segments']}]
        d['junctions'] += [s for s in old['junctions'] if s['id'] not in {q['id'] for q in d['junctions']}]
        now = [(q['x'], q['z']) for q in d['things']] + [tuple(q) for q in d['drop']]
        d['things'] += [q for q in old['things'] if all(math.dist((q['x'], q['z']), o) > 3 for o in now)]
        d['drop'] += [q for q in old['drop'] if all(math.dist(q, o) > 3 for o in now)]
        d['segments'].sort(key=lambda s: (s['id'], s['s0']))
        d['things'].sort(key=lambda s: s['id'])
        d['junctions'].sort(key=lambda s: s['id'])
        d['drop'].sort()
        if bad := schema.errors(d, schema.ROADS_PHOTO):
            raise SystemExit(f'{path}: ' + '\n'.join(bad[:9]))
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(d, f, ensure_ascii=False, indent=1)
            f.write('\n')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('block', nargs='?')
    ap.add_argument('--scope', choices=['full', 'gaps'], default='full')
    ap.add_argument('--estimate', action='store_true')
    ap.add_argument('--missing', action='store_true', help='only the places that no answer has described')
    ap.add_argument('--mock')
    ap.add_argument('--dump')
    a = ap.parse_args()
    town, docs = route.Town(), V.tile_docs()
    photos = V.Photos(Frame(), V.load(os.path.join(PHOTOS, 'index.json'), {'views': {}})['views'])
    spare = V.load(os.path.join(V.STREET, 'roads', 'candidates.json'), {})
    model = os.environ.get('K16_ROADS', api.SURVEY)
    todo = [b for b in V.load(V.BLOCKS, {'blocks': []})['blocks'] if a.block in (None, b['id'])]
    if not todo or not a.block and not a.estimate:
        raise SystemExit('name a road block of road_blocks.json')
    if a.estimate:
        return estimate(town, todo, photos, docs, spare, a.scope)
    b = Block(town, todo[0], photos, docs, spare, a.scope)
    asks = b.asks()
    if a.missing:
        have = {t: V.load(os.path.join(OUT, f'{t[0]}_{t[1]}.json')) or {'junctions': [], 'segments': []} for t in b.tiles}
        spots = {q['id'] for d in have.values() for q in d['junctions']}
        segs = {(s['id'], int(s['s0'] // route.STEP)) for d in have.values() for s in d['segments']}
        asks = {k: v for k, v in asks.items() if (v[1]['id'] not in spots if v[0] == 'junction' else any((v[1]['road']['id'], n) not in segs for n, _ in v[1]['points']))}
    if a.mock:
        answers = V.load(a.mock)
        asks = {k: v for k, v in asks.items() if k in answers}
    else:
        params = {k: api.request(model, SYSTEM, b.params(*v)[0], 4000, ANSWER, 'low') for k, v in asks.items()}
        if a.dump:
            return dump(a.dump, params)
        answers = api.Api().batch(params, b.block['id'], 'road')
    out = b.merge(asks, answers)
    write(out)
    n = collections.Counter(q['kind'] for d in out.values() for q in d['things'])
    bad = sum(not isinstance(answers.get(k), dict) for k in asks)
    print('ROADS ' + json.dumps(dict(asked=len(asks), errors=bad, segments=sum(len(d['segments']) for d in out.values()), junctions=sum(len(d['junctions']) for d in out.values()), things=sum(n.values()), signs=n['sign'], lamps=n['lamp'])))


def dump(folder, params):
    os.makedirs(folder, exist_ok=True)
    for k, p in params.items():
        lines = []
        for n, c in enumerate(p['messages'][0]['content']):
            if c['type'] == 'image':
                with open(os.path.join(folder, f'{k}_{n}.webp'), 'wb') as f:
                    f.write(base64.b64decode(c['source']['data']))
                lines.append(f'[{k}_{n}.webp]')
            else:
                lines.append(c['text'])
        with open(os.path.join(folder, f'{k}.txt'), 'w', encoding='utf-8') as f:
            f.write('\n'.join(lines) + '\n')
    print(f'{len(params)} requests -> {folder}')


def estimate(town, todo, photos, docs, spare, scope, answer=400):
    """The price of the stored photos and of those to come, from the real content of some requests."""
    head = len(SYSTEM) / 3.3 + len(json.dumps(schema.for_api(ANSWER))) / 3.3
    n, sizes, coming = collections.Counter(), collections.defaultdict(list), collections.Counter()
    for b in todo:
        k = Block(town, b, photos, docs, spare, scope)
        asks = k.asks()
        for key, v in asks.items():
            n[v[0]] += 1
            if len(sizes[v[0]]) < 40 and hash(key) % 3 == 0 or not sizes[v[0]]:
                sizes[v[0]].append((tokens(k.params(*v)[0]), len(v[2])))
        plan, _ = V.views(town, b['tiles'], photos, docs, spare)
        coming.update(q['kind'] for q in plan)
    mean = {k: sum(s for s, _ in v) / len(v) for k, v in sizes.items()}
    print(f'instructions and schema: {head:.0f} tokens (cached: read at 5 % of the price after the first request; Haiku 10 %)')
    for k in n:
        print(f'{k}: {n[k]} requests from stored photos, mean {mean[k]:.0f} tokens of photos and facts, {sum(q for _, q in sizes[k]) / len(sizes[k]):.1f} photos; largest {max(s for s, _ in sizes[k]):.0f}')
    # the views to come: half of the places of this land have a panorama
    more = {'segments': coming['segment'] / 2 / (2 * POINTS) * 0.5, 'junction': (coming['junction arm'] + coming['junction middle']) / 6 * 0.5}
    for model in (api.HERO, api.SURVEY, api.SCOUT):
        pin, pout = api.PRICE[model]
        one = {k: (mean.get(k, 3000) * pin + head * pin * api.READ.get(model, 0.05) + answer * pout) / 1e6 * api.BATCH for k in ('segments', 'junction')}
        now, later = sum(n[k] * one[k] for k in one), sum(more[k] * one[k] for k in one)
        print(f'{model}, batch: one request ${one["segments"]:.4f} (segments), ${one["junction"]:.4f} (junction); stored photos ${now:.2f}, photos to come about ${later:.2f}, all ${now + later:.2f}')


if __name__ == '__main__':
    main()
