#!/usr/bin/env python3
"""Turns the reference photos of a block into `data/detail/spec/<bid>.json` and `data/detail/street/<i>_<j>.json`.

    uv run --no-project --with anthropic --with pillow --with jsonschema --with shapely python tools/street/survey.py z1-h01
        --only ID,...   these houses only        --no-street   houses only        --rules   no API: by rule (`inferred`)
        --fresh         only the houses made by rule that have a new photo
        --field N       only the field N of a field block

A house block goes through the Batch API. The code then checks each answer against the laser scan and fills the facades
that no photo shows with the rhythm of the visible one. A field block goes field by field, because each request carries
the stories that exist already. Its picture is the orthophoto 2010-2011 of LGIA (open data, 0.5 m, north up), which
stays in <workspace>/.street/ortho; only vectors leave it.
"""
import argparse, collections, glob, json, math, os, sys, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [HERE, os.path.join(ROOT, 'tools')]
import api, route, scan_roof, schema  # noqa: E402
from classify_town import h01  # noqa: E402
from geo import Frame, GridIndex, bbox, segs_cross  # noqa: E402

DETAIL = os.path.join(ROOT, 'data', 'detail')
PHOTOS = os.path.join(api.STREET, 'photos')
ORTHO = os.path.join(api.STREET, 'ortho')
ORTHO_URL = 'https://s3.storage.pub.lvdc.gov.lv/lgia-opendata/ortofoto_rgb_v4/2443/2443-{}.tif'
SHEET = 2500                                # metres of a sheet
SHEETS = {(650000, 192500): '41_1', (652500, 192500): '41_2', (650000, 195000): '41_3', (652500, 195000): '41_4',
          (655000, 192500): '42_1', (657500, 192500): '42_2', (655000, 195000): '42_3', (657500, 195000): '42_4',
          (652500, 190000): '31_4', (655000, 190000): '32_3', (657500, 190000): '32_4'}      # west edge, north edge
SCAN = scan_roof.Scan()
STOREY = {'house': 2.7, 'flats': 2.8, 'public': 3.3, 'industrial': 4.0}
WALL_OF = {'wall_wood': 'boards_h', 'wall_brick': 'brick_red', 'wall_plaster': 'plaster', 'wall_silicate': 'silicate', 'wall_panel': 'panel'}
WALL_COLOURS = {'boards_h': ['#8a6b45', '#5f7a52', '#a8894f', '#7a4a35'], 'boards_v': ['#8a6b45', '#6b5a48'], 'log': ['#7b5f43'],
                'brick_red': ['#9a5442', '#8d4a3b'], 'plaster': ['#c9bfa6', '#b9b09c', '#cdb98a'], 'silicate': ['#c9c5ba', '#bdb8ab'],
                'panel': ['#b5b1a6', '#a9a69d'], 'sheet': ['#8f989b']}
ROOF_COLOURS = {'slate': '#83847f', 'tile': '#8a4a36', 'metal': '#6d4a3d', 'felt': '#4a4a48'}

WORDS = """- `gable`: only when the wall under the roof at the ends has another material or colour than the wall below (boards on a brick house); null = it goes on like the wall. `wall.low`: only when the lower storey has another material or colour than the upper one. `colour2`: a second colour of the corners, else null. Light siding or panels are `boards_h`, `sheet` is bare corrugated steel.
- `parts`: what is built against the main house or is lower than it, each with its side, place, width, depth, height, roof and openings: an annex, a glazed or a boarded veranda, a wing with a cross gable, a garage, a terrace on posts (`open`). `inside` is true when it is a part of the measured rectangle: the main house is then shorter. Do not repeat it in `features`. `bare`: the sides where you see clearly that nothing is built against the house.
- `roof.fall` only for a shed roof. `roof.peak` and `roof.top` only when the photo contradicts the scan. `roof.chimney`: its kind and colour, when you see it.
- `door`: null when the side has none, also for the street side: the door is then on another side. `stair_door` = a door of the upper floor with an outside stair of steel (`side`, `u`). `gate` = the leaves of a garage in the main wall. `skylight` = a window in the slope. `dormer` with `roof`: `gable` or `shed`. `balcony` with its width and `rail`: sheet, bars or wood. A loggia is a balcony with `inside` true (an open room behind the wall line, very common over a garage or an entrance; not on floor 0), with the number of its `arches`; list no window at its place.
"""
HOUSE_SYSTEM = """You describe real houses in Kalkūni and Grīva (Daugavpils, Latvia) for a 3D reconstruction of the year 2011.
You get street photos of ONE house and its measured facts. The house is in the middle of the photo, at the given distance; other buildings are not your subject.

Rules
- Describe the state of autumn 2011. A newer photo can show later work: outside insulation, a new smooth facade, new metal cladding, solar panels, heat pumps, new fences of sheet steel or plastic. Give then the older look that such a house had (silicate or red brick, painted boards, grey plaster, asbestos slate, a picket fence), and lower the confidence.
- Describe only what you see. A thing that you cannot see is null or absent; do not invent it. Code fills the hidden facades later.
- `visible` is false when the house of the facts cannot be seen (hidden by trees or a fence, demolished, a ruin, another building in front). Then the other fields are your best guess.
- `facades`: only the sides that the photos show. `street` is the side with the given street-facade length, `left` and `right` are the sides at the left and right hand of a person who stands in the street and looks at the house. `u` is the centre of the opening from the left end (0) to the right end (1) of that side, seen from outside. Correct for perspective: use the length of the side as the ruler.
- List every window of a visible side, storey by storey. floor 0 = the ground storey. A window in the gable or in the roof has the floor number equal to `storeys`. Typical sizes: a window 1.2-1.5 m high, 0.9-1.8 m wide, sill 0.8-0.9 m; a door 0.9 x 2.0 m.
- `storeys` counts full storeys only; `attic` is true when the roof has rooms or a gable window. Compare with the scanned height (ground to the top of the roof).
- `roof.shape`: gable = the ends of the house are vertical walls up to the ridge; hip = the roof slopes down at the ends too; half_hip = only the top of the ends slopes. Judge the main roof, not the small roof of a bay or a porch. arch = a half barrel of corrugated steel down to the ground (a hangar, a depot): then `storeys` is 1, `attic` false, `kind` industrial, and `wall` is its flat end (`sheet` = corrugated steel).
- The size must fit: when the building in the middle of the photo is clearly larger or higher than the facts, it is another house: `visible` is false.
- Colours: the paint in neutral daylight, not the shaded pixel.
- `wall.mat`: brick_red only for red or brown clay brick. White, cream or grey brick is `silicate` (very common here).
""" + WORDS + """- `nalichnik`: carved or painted wooden trims round the windows.
- `fence` is the fence between the house and the street; `setback` is its distance from the edge of the carriageway.
- `plants`: up to 8 that matter in front of the house. `features`: only those you see; `shutters` with their own `colour`.
- Do not write names, faces, or car plates. The words painted on the road and the panels over the photo belong to the map program."""

STREET_SYSTEM = """You describe the surface of real roads in Kalkūni and Grīva (Daugavpils, Latvia) for a 3D reconstruction of the year 2011.
You get photos from points on one road, 25 m apart. Each caption gives the number `n` of the point and the direction: `forward` is along the road, `backward` is against it.

Rules
- One item of `segments` for each point, about the 12 m of road before and behind the point. The road under the camera is the subject, not a side road.
- `surface`: asphalt (even), asphalt_patched (patches or many cracks), concrete_slab, gravel (crushed stone), dirt, dirt_grass (dirt with a strip of grass in the middle), sett.
- `width` of the carriageway in metres. A car is 1.8 m wide.
- `wear`, `potholes`, `puddles`, `loose_stone`: 0 none, 1 a little, 2 clear, 3 bad. `ruts`: null when there are none; `gauge` is the distance between the two ruts (a car 1.5 m), `depth` 0.02-0.12 m, `grass_mid` true with grass between them.
- `shoulder`: what lies at the edge of the carriageway. `marking`: painted lines that you can see.
- A value that you cannot see is null. The street name on the road and the arrows belong to the map program.
- `manholes`: how many on the carriageway. `features`: objects beside the road, `side` seen in the forward direction, also in the backward photos (there it is mirrored). Only objects within 12 m before or behind the point. Electric poles, street lamps, fences, gates, trees and houses are known already: leave them out. A road_sign is a traffic sign that you can see clearly."""

FIELD_SYSTEM = """You design one piece of open land for a 3D game: Kalkūni near Daugavpils, Latvia, late October 2011, a place that still has the spirit of the USSR.
You get an orthophoto (north is up) of 2010-2011. The red line is the land that is yours; roads, houses, woods and water are already cut out of it. Positions are [right, down] in thousandths of the picture; the grey grid with yellow numbers gives them (it is not on the ground).

Measured: trace what the photo shows. `ring` of each part with another use (one part is normal; at most 4; together they fill the red line and do not overlap), the direction of the rows or of the mowing, wheel tracks and foot paths, ditches, groups of shrubs and trees with their radius. Follow each line with 4-12 points that lie on it: read every point against the grid. Land with clearly different uses (a yard, a mown meadow, narrow allotments) is several parts. Do not trace what you do not see: empty lists are fine.
Invented: use a rich imagination. Choose the kind for late October, and 0-14 props that tell ONE story: what happened here, who works or plays here, what was left behind. Think of hay rolls, a haystack, a forgotten seeder or harrow, the frame of a tractor or a trailer, concrete rings, a hunting tower, a silage pit, the poles of an old line, a pasture fence with a trough, a scarecrow, a fire place, home-made football goals, the apple trees of a farm that is gone with its foundation and well, a triangulation sign. A story is concrete and quiet, not a list. A small wasteland between blocks of flats needs a different story than a wide field.
- Stand props inside the red line, at least 4 m from it and not on a track. Things that belong together stand together; hay rolls lie in rows; two goals face each other.
- `story`: one line in Russian, 60-160 characters, without names of real people.
- The stories that exist are given: do not repeat their idea or their main object."""


def read(path):
    return json.load(open(path, encoding='utf-8'))


def write(path, doc, kind):
    if bad := schema.errors(doc, kind):
        raise SystemExit(f'{path}: ' + '\n'.join(bad))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(doc, f, ensure_ascii=False, indent=1)
        f.write('\n')


def text(s):
    return {'type': 'text', 'text': s}


# ---------------------------------------------------------------- houses

class House:
    def __init__(self, town, bid):
        self.b, self.bid = town.houses[bid], bid
        self.dist, self.road = town.road_of(self.b)
        self.n, self.L, self.W, self.front = route.street_side(self.b, self.road)
        self.addr = ', '.join(town.addr[self.b['addr']]['std'].split(', ')[:2]) if self.b['addr'] is not None else None
        self.kind = route.ENTER[self.b['type']]
        self.roof = SCAN.of(self.n, self.front, self.L, self.W)

    def seen_from(self, frame, pos):
        """Where a camera stands: degrees from the normal of the street facade, positive = to the right of a viewer in the street."""
        x, z = frame.wgs_to_game(*pos)
        dx, dz = x - self.b['rect'][0], z - self.b['rect'][1]
        right = (self.n[1], -self.n[0])           # the right hand of a viewer who looks at the facade (x east, z south)
        return math.degrees(math.atan2(dx * right[0] + dz * right[1], dx * self.n[0] + dz * self.n[1]))


    def hidden_from(self, town, frame, pos):
        """True when other buildings stand between the camera and the whole street facade."""
        eye = frame.wgs_to_game(*pos)
        right = (self.n[1], -self.n[0])
        for t in (-0.35, 0, 0.35):
            p = (self.front[0] + right[0] * t * self.L + self.n[0] * 0.5, self.front[1] + right[1] * t * self.L + self.n[1] * 0.5)
            box = (min(eye[0], p[0]), min(eye[1], p[1]), max(eye[0], p[0]), max(eye[1], p[1]))
            walls = [b for b in town.near_house.near(*box) if b is not self.b and b['area'] > 25 and (b['h'] is None or b['h'] > 2.8)]
            if not any(segs_cross(eye, p, c, d) for b in walls for c, d in zip(b['pts'], b['pts'][1:] + b['pts'][:1])):
                return False
        return True


def house_request(h, shots, frame):
    b = h.b
    facts = [f'Street facade {h.L:.1f} m long, depth {h.W:.1f} m.',
             f'Height by the laser scan, ground to the top of the roof: {b["h"]:.1f} m.' if b['h'] else 'No height by the laser scan.',
             scan_roof.facts(h.roof), f'Use by the cadastre rule: {b["type"]}.']
    content = [text('Facts\n' + '\n'.join(facts))]
    for s in shots:
        wide = 2 * math.degrees(math.atan(math.tan(math.radians(s['fov'] / 2)) * 1365 / 768))
        a = h.seen_from(frame, s['pos'])
        where = 'in front of the street facade' if abs(a) < 12 else f'{abs(a):.0f} degrees to the {"right" if a > 0 else "left"} of its middle'
        content += [text(f'Photo of {s["date"]}, {wide:.0f} degrees wide; the camera stands {s["dist"]:.0f} m from the facade, {where}.'),
                    api.picture(os.path.join(PHOTOS, s['file']))]
    return api.request(api.SURVEY, HOUSE_SYSTEM, content, 8000, schema.HOUSE_ANSWER, 'low', loose=True)         # as a form the API refuses it: "grammar too large"


def pale(colour):
    """A light, nearly grey colour: no clay brick looks so."""
    c = [int(colour[i:i + 2], 16) for i in (1, 3, 5)]
    return min(c) > 120 and max(c) - min(c) < 75


def second_look(h, a):
    """Why the cheap model is not enough for this house, or None (measured on 40 houses against Opus: 38 of 40 right about `visible`,
    94 % the storeys, 88 % the roof; its one habit, white brick called red, is corrected by `pale`)."""
    if not isinstance(a, dict):
        return 'no answer'
    if not a['visible']:
        return None
    if h.b['h'] and a['roof']['shape'] != 'arch':
        top = a['plinth_h'] + a['storeys'] * STOREY[a['kind']] + rise(h, {**a['roof'], 'ridge': a['roof']['ridge'] or 'along'})
        if abs(top - h.b['h']) / h.b['h'] > 0.25:
            return 'the scan does not fit'
    return 'not sure' if a['confidence'] < 0.45 else None


def rise(h, roof):
    if roof['shape'] == 'flat':
        return 0.5
    span = h.L if roof['ridge'] == 'across' else h.W
    return 0.4 * min(span, 14) * (0.6 if roof['shape'] == 'shed' else 1)


def fit_height(h, spec, notes):
    """The scan wins when the storeys of the photo miss its height by more than 25 %."""
    top = h.b['h']
    if not top or spec['roof']['shape'] == 'arch':
        return
    of = lambda n: spec['plinth_h'] + n * STOREY[spec['kind']] + rise(h, spec['roof'])
    if abs(of(spec['storeys']) - top) / top <= 0.25:
        return
    best = min(range(1, 10), key=lambda n: abs(of(n) - top))
    if best != spec['storeys']:
        notes.append(f'storeys {spec["storeys"]} -> {best}: the scan gives {top} m')
        spec['storeys'] = best


def tidy(facade, length, spec, notes):
    """The openings of one facade inside its ends, with a pier between two of them."""
    sh = STOREY[spec['kind']]
    top = spec['storeys'] - (0 if spec['attic'] else 1)
    door, kept = facade['door'], collections.defaultdict(list)
    if door:
        door['u'] = min(1 - 0.8 / length, max(0.8 / length, door['u'])) if length > 1.8 else 0.5
        kept[0].append((door['u'] * length, 0.55))
    out = []
    for w in sorted(facade['win'], key=lambda w: (w['floor'], w['u'])):
        w['w'] = min(w['w'], length - 0.8)
        w['h'] = min(w['h'], sh - 0.25 - w['sill'])
        half = w['w'] / 2
        x = min(length - half - 0.35, max(half + 0.35, w['u'] * length))
        if w['floor'] > top or w['w'] < 0.3 or w['h'] < 0.3 or any(abs(x - q) < half + r + 0.2 for q, r in kept[w['floor']]):
            notes.append(f'{facade["side"]}: window at u {w["u"]:.2f}, floor {w["floor"]} left out (no room)')
            continue
        kept[w['floor']].append((x, half))
        out.append({**w, 'u': round(x / length, 3), 'w': round(w['w'], 2), 'h': round(w['h'], 2), 'sill': round(w['sill'], 2)})
    facade['win'] = out
    facade['balcony'] = [q for q in facade['balcony'] if q['floor'] < spec['storeys']]


def length_of(h, side, spec):
    """The length of a facade of the main body: without the lower parts that stand within the measured rectangle."""
    ends = ('left', 'right') if side in ('street', 'back') else ('street', 'back')
    whole = h.L if side in ('street', 'back') else h.W
    return max(2.5, whole - sum(p['d'] for p in spec['parts'] if p['inside'] and p['side'] in ends))


def scan_ridge(h, spec, notes):
    """The scan sees the ridge from above: its direction and its place win over a guess from the street. Only
    a strong scan wins over an attic window that a photo shows in the wall under the ridge of the spec."""
    r, roof = h.roof, spec['roof']
    if roof['shape'] not in ('gable', 'half_hip', 'hip') or not scan_roof.clear(r):
        return
    if r['ridge'] != roof['ridge']:
        of = lambda ridge: ('left', 'right') if ridge == 'along' else ('street', 'back')
        high = {f['side']: [w for w in f['win'] if w['floor'] >= spec['storeys']] for f in spec['facades']}
        seen = {f['side'] for f in spec['facades'] if not f.get('inferred')}
        shown = max((len(high.get(n, ())) for n in of(roof['ridge']) if n in seen), default=0)          # two in one wall: that is its gable
        if roof['shape'] != 'hip' and (shown > 1 or shown and not scan_roof.strong(r)):
            return
        notes.append(f'ridge {roof["ridge"]} -> {r["ridge"]}: the scan')
        # the attic windows go to the new ends (a view at an angle: the end of the house was taken for its street side)
        attic = next((q for n in (*seen, *high) if (q := high.get(n))), [])
        roof['ridge'] = r['ridge']
        ends = [n for n in of(r['ridge']) if n in seen] or of(r['ridge'])
        for f in spec['facades']:
            f['win'] = [w for w in f['win'] if w['floor'] < spec['storeys']] + ([dict(w) for w in attic] if f['side'] in ends else [])
    if roof['shape'] != 'hip' and 'peak' not in roof and r['error'] < 0.15 and abs(r['peak'] - 0.5) > 0.05 and not any(p['inside'] for p in spec['parts']):
        roof['peak'] = r['peak']


def rows(side, length, pitch, like, spec, bid):
    """A facade that nobody saw: windows with the pitch and the size of the visible ones."""
    blind = spec['kind'] == 'flats' and side in ('left', 'right')
    n = 0 if blind else max(1, round((length - 1) / pitch))
    win = []
    for f in range(spec['storeys']):
        size = like[min(f, len(like) - 1)]
        for k in range(n):
            if spec['kind'] == 'house' and n > 1 and h01(bid, side, f, k) < 0.2:
                continue                            # an old house has no window in each bay
            win.append({**size, 'u': (k + 0.5) / n, 'floor': f})
    gable = side in (('left', 'right') if spec['roof']['ridge'] != 'across' else ('street', 'back'))
    if spec['attic'] and gable and spec['roof']['shape'] in ('gable', 'half_hip'):
        win.append({'u': 0.5, 'floor': spec['storeys'], 'w': 0.9, 'h': 1.0, 'sill': 0.8, 'type': 'attic'})
    return {'side': side, 'win': win, 'door': None, 'balcony': [], 'inferred': True}


def fill(h, spec, notes):
    """All 4 facades, in the order street, left, right, back; each entrance has a door."""
    have = {}
    for f in spec['facades']:
        have.setdefault(f['side'], {**f, 'inferred': False})
    main = max(have.values(), key=lambda f: len(f['win']), default=None)
    like, pitch = [{'w': 1.3, 'h': 1.4, 'sill': 0.85, 'type': 'two_sash'}], 3.2
    if main and main['win']:
        length = length_of(h, main['side'], spec)
        for f in range(spec['storeys']):
            row = [w for w in main['win'] if w['floor'] == f and w['type'] not in ('attic', 'balcony_door')]
            if row:
                w = sorted(row, key=lambda w: w['w'])[len(row) // 2]
                size = {k: w[k] for k in ('w', 'h', 'sill', 'type')}
                like = [size] if f == 0 else [*like, size]
        most = max(collections.Counter(w['floor'] for w in main['win']).values())
        pitch = min(5.0, max(2.2, length / most))
    spec['facades'] = [have.get(s) or rows(s, length_of(h, s, spec), pitch, like, spec, h.bid) for s in schema.SIDES]
    doors = [f for f in spec['facades'] if f['door']]
    if not doors:
        seen_front = not spec['facades'][0]['inferred']
        k = 3 if seen_front else 0                  # the front is seen and has no door: it is at the back
        if spec['kind'] == 'house' and seen_front:
            k = 1 if h01(h.bid, 'door') < 0.5 else 2
        if not spec['facades'][k]['inferred']:      # a photo shows this side too
            k = next((q for q in (3 - k, 3) if q and spec['facades'][q]['inferred']), k)
        spec['facades'][k]['door'] = {'u': 0.5 if spec['kind'] != 'house' else round(0.25 + 0.5 * h01(h.bid, 'door u'), 2), 'style': 'board', 'canopy': True}
        notes.append(f'door on the {spec["facades"][k]["side"]} side: no photo shows one')
    for f in spec['facades']:
        tidy(f, length_of(h, f['side'], spec), spec, notes)


def kind_by_size(h):
    """The map calls most buildings a house: a store of 45 m or a block of 12 m height is none."""
    b, short, long = h.b, min(h.L, h.W), max(h.L, h.W)
    if h.kind == 'house':
        if (b.get('h') or 0) > 13 or b['levels'] <= 2 and (short * long > 260 or long > 25):
            return 'industrial'
        return 'flats' if b['levels'] >= 3 and short >= 9 and long >= 15 else 'house'
    return 'industrial' if h.kind == 'flats' and short > 16 else h.kind


def by_rule(h, known):
    """The spec without a photo: the measured data, and the materials that are usual in the same street."""
    b, h.kind = h.b, kind_by_size(h)
    mates = [s for s in known if s['road'] == h.road['id'] and not s['inferred'] and s['kind'] == h.kind]
    wall = max(collections.Counter(s['wall']['mat'] for s in mates).items(), key=lambda v: (v[1], v[0]))[0] if len(mates) >= 3 else WALL_OF[b['style']]
    colours = WALL_COLOURS[wall]
    pitched = b['roof'] == 'gabled'
    mat = 'felt' if not pitched else ('slate' if h01(h.bid, 'roof') < 0.7 else 'metal')
    spec = {'visible': False, 'confidence': 0.2, 'kind': h.kind, 'storeys': b['levels'], 'attic': pitched and h.kind == 'house' and h01(h.bid, 'attic') < 0.5,
            'wall': {'mat': wall, 'colour': colours[int(h01(h.bid, 'wall colour') * len(colours))], 'colour2': None, 'wear': 1 + int(2 * h01(h.bid, 'wear'))},
            'plinth_h': 0.4, 'roof': {'shape': 'gable' if pitched else 'flat', 'mat': mat, 'colour': ROOF_COLOURS[mat],
                                      'ridge': ('along' if h.L >= h.W else 'across') if pitched else None,
                                      'chimneys': 1 if h.kind == 'house' else 0},
            'frame_colour': '#e8e6df' if h01(h.bid, 'frame') < 0.7 else '#6b4a35', 'nalichnik': wall.startswith('boards') and h01(h.bid, 'nal') < 0.5,
            'features': [], 'fence': None, 'plants': [], 'entrances': max(1, round(h.L / 15)) if h.kind == 'flats' else 1, 'facades': []}
    return spec


def finish(h, spec, shots, inferred, notes):
    spec = json.loads(json.dumps(spec))
    if spec['roof']['shape'] == 'flat':
        spec['roof']['ridge'], spec['attic'] = None, False
    elif spec['roof']['shape'] == 'arch':               # one hall with its axis along the long side
        spec.update(kind='industrial', storeys=1, attic=False)
        spec['roof']['ridge'] = 'along' if h.L >= h.W else 'across'
    elif spec['roof']['ridge'] is None:
        spec['roof']['ridge'] = 'along' if h.L >= h.W else 'across'
    for k, v in (('gable', None), ('parts', []), ('bare', [])):
        spec.setdefault(k, v)
    scan_ridge(h, spec, notes)
    fit_height(h, spec, notes)
    fill(h, spec, notes)
    head = {'id': h.bid, 'addr': h.addr, 'inferred': inferred, 'road': h.road['id'], 'street_normal': [round(v, 4) for v in h.n],
            'length': round(h.L, 2), 'width': round(h.W, 2)}
    return {**head, **spec, 'photos': [{k: s[k] for k in ('file', 'date', 'pano', 'dist')} for s in shots], 'notes': notes[:20]}


def defaults(town, block):
    """The parts, the gable and the ridge of the scan for specs of an earlier form. A house that is live keeps its look:
    only for a block that is not built yet."""
    if block.get('status') == 'done':
        raise SystemExit(f'{block["id"]} is live')
    n = 0
    for i in block['houses']:
        path = os.path.join(DETAIL, 'spec', f'{i}.json')
        if not os.path.exists(path) or 'parts' in (spec := read(path)):
            continue
        spec.update(gable=spec.get('gable'), parts=[], bare=[])
        scan_ridge(House(town, i), spec, spec['notes'])
        spec['notes'] = spec['notes'][:20]
        write(path, spec, schema.SPEC)
        n += 1
    print(f'{n} specs of {block["id"]} have the new fields')


def known_specs():
    return [read(f) for f in glob.glob(os.path.join(DETAIL, 'spec', '*.json'))]


def clear_shots(town, frame, views, ids):
    """(houses, all photos of each, those that no other building hides)"""
    houses = {i: House(town, i) for i in ids}
    town.near_house = GridIndex(50)
    for b in town.houses:
        town.near_house.add(b, bbox(b['pts']))
    taken = {i: [v for k, v in sorted(views.items()) if k.split('_')[0] == str(i) and v['visible']] for i in ids}
    return houses, taken, {i: [v for v in taken[i] if not houses[i].hidden_from(town, frame, v['pos'])] for i in ids}


def fresh(town, frame, block, views):
    """The houses made by rule that a photo shows now which was not there when their spec was made. The others stay: the
    review corrected them."""
    path = lambda i: os.path.join(DETAIL, 'spec', f'{i}.json')
    old = {i: s for i in block['houses'] if os.path.exists(path(i)) and (s := read(path(i)))['inferred']}
    shots = clear_shots(town, frame, views, list(old))[2]
    return [i for i, s in old.items() if {v['file'] for v in shots[i]} - {p['file'] for p in s['photos']}]


def sound(answers):
    """The answers of the houses inside the ranges of the schema; one that does not fit it is no answer."""
    out = {}
    for k, a in answers.items():
        if isinstance(a, dict):
            try:
                a = schema.clamp(a, schema.HOUSE_ANSWER)
                bad = schema.errors(a, schema.HOUSE_ANSWER)
            except (KeyError, TypeError, AttributeError, ValueError) as e:
                bad = [f'not the form: {e!r}']
            a = api.Refused(bad[0]) if bad else a
        out[k] = a
    return out


def survey_houses(town, frame, block, views, ids, rules):
    houses, taken, shots = clear_shots(town, frame, views, ids)
    ask = {} if rules else {f'h{i}': house_request(houses[i], shots[i], frame) for i in ids if shots[i]}
    client = api.Api()
    first = os.environ.get('K16_DESCRIBE', api.SURVEY)
    answers = sound(client.batch({k: {**p, 'model': first} for k, p in ask.items()}, block['id'], 'survey'))
    if first != api.SURVEY:                             # the cheap model first, the better one where it is in doubt
        why = {k: second_look(houses[int(k[1:])], answers.get(k)) for k in ask}
        again = {k: ask[k] for k, w in why.items() if w}
        print(f'{len(again)} of {len(ask)} houses go to {api.SURVEY}: ' + ', '.join(f'{k[1:]} ({why[k]})' for k in again))
        answers.update(sound(client.batch(again, block['id'], 'survey')))
    known, todo = [s for s in known_specs() if s['id'] not in ids], []
    for i in ids:
        a = answers.get(f'h{i}')
        if isinstance(a, dict):
            if a['wall']['mat'] == 'brick_red' and pale(a['wall']['colour']):
                a['wall']['mat'] = 'silicate'
        if not isinstance(a, dict) or not a['visible']:
            todo.append((i, 'no photo' if not taken[i] else 'another house stands in front' if not shots[i]
                         else 'the photos do not show the house' if isinstance(a, dict) else f'no answer: {a}'))
            continue
        spec = finish(houses[i], a, shots[i], False, [])
        if spec['storeys'] != a['storeys'] and a['confidence'] < 0.5:
            todo.append((i, 'the photo seems to show another house: the scan refuses its height'))
            continue
        known.append(spec)
        write(os.path.join(DETAIL, 'spec', f'{i}.json'), spec, schema.SPEC)
    for i, why in todo:                                 # after the others: the rule looks at the neighbours
        write(os.path.join(DETAIL, 'spec', f'{i}.json'), finish(houses[i], by_rule(houses[i], known), shots[i], True, [why]), schema.SPEC)
    print(f'{len(ids)} houses: {len(ids) - len(todo)} from photos, {len(todo)} by rule ' + ', '.join(f'{i} ({w})' for i, w in todo))


# ---------------------------------------------------------------- roads

def street_file(tile):
    path = os.path.join(DETAIL, 'street', f'{tile[0]}_{tile[1]}.json')
    return path, read(path) if os.path.exists(path) else {'tile': list(tile), 'segments': [], 'fields': []}


def survey_roads(town, block, views):
    groups, ask = {}, {}
    for r, k in route.segments_of(town, block):
        shots = [(way, v) for way in 'fb' if (v := views.get(f'r{r["id"]}_{k}{way}')) and v['visible']]
        if shots:
            groups.setdefault(r['id'], []).append((k, shots))
    for rid, points in groups.items():
        r = town.roads[rid]
        for a in range(0, len(points), 5):
            part = points[a:a + 5]
            content = [text(f'Road: {r["name"] or "no name"}; class {r["cls"]}, about {r["width"]} m wide in the map. Points: {[k for k, _ in part]}.')]
            for k, shots in part:
                for way, v in shots:
                    content += [text(f'n = {k}, {"forward" if way == "f" else "backward"}, photo of {v["date"]}'), api.picture(os.path.join(PHOTOS, v['file']), 1100)]
            ask[f'r{rid}_{a}'] = (rid, dict(part), api.request(api.SURVEY, STREET_SYSTEM, content, 6000, schema.STREET_ANSWER, 'low'))
    answers = api.Api().batch({k: v[2] for k, v in ask.items()}, block['id'], 'road')
    tiles, n = {}, 0
    for key, (rid, part, _) in ask.items():
        a = answers.get(key)
        if not isinstance(a, dict):
            print(f'{key}: {a}')
            continue
        pts = town.roads[rid]['pts']
        ln = route.length(pts)
        for seg in schema.clamp(a, schema.STREET_ANSWER)['segments']:
            k = seg['n']
            if k not in part:
                continue
            s0, s1 = k * route.STEP, min(ln, (k + 1) * route.STEP)
            mid = min(ln, (k + 0.5) * route.STEP)
            row = {'id': rid, 's0': round(s0, 2), 's1': round(s1, 2), 'road': seg['road'], 'manholes': seg['manholes'],
                   'features': [{'kind': f['kind'], 'side': f['side'], 'd': round(f['d'], 1), 's': round(min(ln, max(0, mid + f['ahead'])), 1)} for f in seg['features']],
                   'photos': [{q: v[q] for q in ('file', 'date', 'pano', 'dist')} for _, v in part[k]]}
            n += 1
            for tile in {town.tile(*route.at(pts, s)[0]) for s in (s0, mid, s1)}:
                path, doc = tiles.setdefault(tile, street_file(tile))
                doc['segments'] = [o for o in doc['segments'] if (o['id'], o['s0']) != (rid, row['s0'])] + [row]
    for path, doc in tiles.values():
        doc['segments'].sort(key=lambda o: (o['id'], o['s0']))
        write(path, doc, schema.STREET)
    print(f'{n} road segments in {len(tiles)} tiles')


# ---------------------------------------------------------------- fields

def ortho(e0, n0, e1, n1, size, cycle=4):
    """The orthophoto of an LKS-92 box, north up, `size` px wide. Cycle 4: 2010-2011, 0.5 m; cycle 6: 2016-2018, 0.25 m."""
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = None
    px = {4: 0.5, 6: 0.25}[cycle]
    out = Image.new('RGB', (round((e1 - e0) / px), round((n1 - n0) / px)))
    for (we, nn), name in SHEETS.items():
        if e0 >= we + SHEET or e1 <= we or n0 >= nn or n1 <= nn - SHEET:
            continue
        path = os.path.join(ORTHO, f'{"" if cycle == 4 else "v6-"}2443-{name}.tif')
        if not os.path.exists(path):
            os.makedirs(ORTHO, exist_ok=True)
            url = ORTHO_URL.format(name).replace('_v4/', f'_v{cycle}/')
            print('download', url, flush=True)
            urllib.request.urlretrieve(url, path + '.part')
            os.replace(path + '.part', path)
        im = Image.open(path)                                   # only the needed part: a sheet is 300 MB
        box = (max(0, round((e0 - we) / px)), max(0, round((nn - n1) / px)), min(im.width, round((e1 - we) / px)), min(im.height, round((nn - n0) / px)))
        out.paste(im.crop(box).convert('RGB'), (box[0] - round((e0 - we) / px), box[1] - round((nn - n1) / px)))
    return out.resize((size, round(size * (n1 - n0) / (e1 - e0))), Image.BICUBIC)


def field_request(frame, area, stories, shots):
    """(params, function from thousandths of the picture to the game frame, metres of the picture)"""
    import base64, io
    from PIL import ImageDraw
    pts = [frame.to_lks(*p) for p in area['ring']]
    ce, cn = (min(p[0] for p in pts) + max(p[0] for p in pts)) / 2, (min(p[1] for p in pts) + max(p[1] for p in pts)) / 2
    half = max(max(p[0] for p in pts) - ce, max(p[1] for p in pts) - cn) + 15
    e0, n1 = ce - half, cn + half
    im = ortho(e0, cn - half, ce + half, n1, 1100)
    to_px = lambda p: ((p[0] - e0) / (2 * half) * 1100, (n1 - p[1]) / (2 * half) * 1100)
    d = ImageDraw.Draw(im)
    for r in [area['ring'], *area['holes']]:
        q = [to_px(frame.to_lks(*p)) for p in r]
        d.line(q + q[:1], fill=(255, 0, 0), width=3)
    for t in range(100, 1000, 100):                     # a labelled grid: the model reads positions far better with it
        q = t * 1.1
        d.line([(q, 0), (q, 1100)], fill=(255, 255, 255) if t == 500 else (190, 190, 190), width=1)
        d.line([(0, q), (1100, q)], fill=(255, 255, 255) if t == 500 else (190, 190, 190), width=1)
        d.text((q + 3, 2), str(t), fill=(255, 255, 0), font_size=18)
        d.text((2, q + 1), str(t), fill=(255, 255, 0), font_size=18)
    buf = io.BytesIO()
    im.save(buf, 'WEBP', quality=88)
    folder = os.path.join(api.STREET, 'photos', 'fields')
    os.makedirs(folder, exist_ok=True)
    im.save(os.path.join(folder, f'{area["tile"][0]}_{area["tile"][1]}_{area["area"]}.webp'))
    block = {'type': 'image', 'source': {'type': 'base64', 'media_type': 'image/webp', 'data': base64.b64encode(buf.getvalue()).decode()}}
    content = [text(f'The picture is {2 * half:.0f} m wide and high. The land inside the red line: {area["area"]} m².'), block]
    for s in shots:
        content += [text(f'Street photo of {s["date"]} from the nearest road, compass bearing {s["heading"]:.0f}. It shows the same land in another year.'),
                    api.picture(os.path.join(PHOTOS, s['file']), 1100)]
    content.append(text('Stories that exist:\n' + ('\n'.join(f'- {s}' for s in stories) or '- none')))
    to_game = lambda p: frame.to_game(e0 + p[0] / 1000 * 2 * half, n1 - p[1] / 1000 * 2 * half)
    return api.request(api.HERO, FIELD_SYSTEM, content, 12000, schema.FIELD_ANSWER, 'medium'), to_game


def along_bearing(frame, deg):
    """The unit vector (x, z) of a compass direction of the grid."""
    e, n = math.sin(math.radians(deg)), math.cos(math.radians(deg))
    a, b = frame.to_game(frame.E, frame.N), frame.to_game(frame.E + e, frame.N + n)
    return b[0] - a[0], b[1] - a[1]


# for a part that the model left without a story
PLAIN = {'stubble': 'Сжатое поле: ровная стерня до самой межи, осенью на ней кормятся вороны.', 'ploughed': 'Зябь: землю подняли под зиму, борозды блестят после дождя.',
         'meadow': 'Луг скосили в августе, отава успела подняться и пожелтеть.', 'hay': 'Сено убрали поздно, на покосе остались клочья и следы телеги.',
         'winter_crop': 'Озимые взошли ровной зеленью, по краю пробита звериная тропа.', 'fallow': 'Залежь: который год никто не пашет, по колено сухая трава.',
         'potato': 'Картошку выкопали в сентябре, на грядах осталась почерневшая ботва.', 'orchard': 'Старый сад: яблони давно не стригут, под ними гниют яблоки.',
         'wasteland': 'Пустырь: бурьян, битый кирпич и тропинка напрямик к дороге.'}


def field_rows(frame, area, answer, to_game):
    import shapely
    from shapely.geometry import LineString, Point, Polygon
    from shapely.ops import nearest_points
    grid = lambda g: shapely.set_precision(g.buffer(0), 0.01)          # GEOS fails on crossings that are nearly equal
    land = grid(Polygon(area['ring'], area['holes']))
    r1 = lambda q: [round(q[0], 1), round(q[1], 1)]
    polys = lambda g: [p for p in getattr(g, 'geoms', [g]) if p.geom_type == 'Polygon' and p.area > 300]

    def outline(line, most=schema.STREET['properties']['fields']['items']['properties']['ring']['maxItems']):
        for step in (0, 0.1, 0.2, 0.4, 0.8, 1.6, 3.2):          # the smallest loss of the shape that the schema takes
            pts = list(line.simplify(step).coords)[:-1]
            if len(pts) <= most:
                break
        return [r1(q) for q in pts]
    rings = [grid(Polygon([to_game(p) for p in f['ring']])) if len(f['ring']) > 2 else Polygon() for f in answer['fields']]
    out, left = [], land
    for f, ring in zip(answer['fields'], rings):
        parts = [land] if len(rings) == 1 else polys(grid(grid(left.intersection(ring)).buffer(-4).buffer(4)).intersection(left))      # one use: the measured outline
        if not parts:
            continue
        part = max(parts, key=lambda p: p.area)
        left = grid(left.difference(part))
        clip = lambda lines: [[r1(q) for q in g.coords] for ln in lines if len(ln) > 1
                              for g in [LineString([to_game(p) for p in ln]).intersection(part)] for g in getattr(g, 'geoms', [g])
                              if g.geom_type == 'LineString' and g.length > 8]
        tracks = clip(f['tracks'])
        free, props = part.buffer(-2.5), []
        for t in tracks:
            free = free.difference(LineString(t).buffer(2.5))
        for p in f['props']:                            # a prop of the story is moved to the nearest free place, not lost
            q = Point(to_game(p['at']))
            if free.is_empty or free.distance(q) > 25:
                print(f'  {p["kind"]} left out: no free place within 25 m')
                continue
            q = nearest_points(free, q)[0]
            free = free.difference(q.buffer(2.5))
            dx, dz = along_bearing(frame, p['yaw'])
            props.append({'kind': p['kind'], 'x': r1(q.coords[0])[0], 'z': r1(q.coords[0])[1], 'yaw': round(math.atan2(-dz, dx), 3)})
        shrubs = [[*r1(q.coords[0]), round(s['r'], 1)] for s in f['shrubs'] for q in [Point(to_game(s['at']))] if part.contains(q)]
        dx, dz = along_bearing(frame, f['rows'])
        out.append({'ring': outline(part.exterior), 'holes': [outline(h) for h in part.interiors],
                    'kind': f['kind'], 'rows_deg': round(math.degrees(math.atan2(dz, dx)) % 180, 1), 'tracks': tracks[:20], 'ditches': clip(f['ditches'])[:20],
                    'shrubs': shrubs[:60], 'props': props, 'story': f['story'].strip() if len(f['story'].strip()) >= 8 else PLAIN[f['kind']], 'inferred': False})
    return out


THEMES = """козы и овцы соседей|лось или косули и охотник|рыбаки у костра|детский футбол и самодельные ворота|пропавший хутор: фундамент, яблони, колодец|пасека старого колхозника
картофель выкопали, ботву жгут|сенокос вручную, стога|рулоны на продажу, покупатель не приехал|сломанная сеялка ждёт весны|трактор разобрали на запчасти|пугало, которое нарядили дети
силосная яма бывшей фермы|мелиорация бросила бетонные кольца|триангуляционный знак и геодезисты|столбы старой линии пилят на дрова|загон для рабочей лошади|водопой и дождевая вода в корыте
грибники греют руки|субботник: собрали мусор и сожгли|военные учения девяностых|изгородь чинят к весне|огород, который больше некому копать|яблоки никто не собрал
первый заморозок и иней на отаве|кабаны перерыли край поля|охотничья вышка и солонец|трава, скошенная для кроликов|прицеп с дровами застрял в грязи|жерди для новой изгороди
перегон скота через просёлок|свадебный костёр прошлым летом|зимняя горка для санок|старая дорога к броду|пустое поле и одинокая ива|озимые взошли ровно, хозяин доволен
борозды вспахали криво, хозяин был выпивши|борона забыта у межи|сад без дома|колодец с журавлём пересох|аисты жили на столбе|следы мотоциклов подростков""".replace(chr(10), '|').split('|')


def survey_fields(frame, block, views, only):
    """All fields of the block in one batch (half price; Opus writes clearly better stories than the smaller models: 10 fields compared).
    The requests do not see the answers of each other: each gets its own theme by a hash, and the last stories."""
    from shapely.geometry import Polygon
    ask, back, seen = {}, {}, set()
    known = [f['story'] for p in sorted(glob.glob(os.path.join(DETAIL, 'street', '*.json'))) for f in read(p)['fields']]
    for n, area in enumerate(block['fields']):
        if only is not None and n != only:
            continue
        shots = [v for k, v in views.items() if k == f'f{block["id"]}_{n}' and v['visible']]
        params, back[n] = field_request(frame, area, known[-30:], shots)
        k = int(h01(block['id'], n, 'theme') * len(THEMES))
        while k in seen and len(seen) < len(THEMES):
            k = (k + 1) % len(THEMES)
        seen.add(k)
        params['messages'][0]['content'].append(text(f'A hint for the idea of this land (take it when it fits what the photo shows, else choose your own): {THEMES[k]}.'))
        ask[f'f{n}'] = params
    answers = api.Api().batch(ask, block['id'], 'field')
    for n, to_game in back.items():
        area, answer = block['fields'][n], answers.get(f'f{n}')
        if not isinstance(answer, dict):
            print(f'field {n} of tile {area["tile"]}: {answer}')
            continue
        path, doc = street_file(area['tile'])
        shape = Polygon(area['ring'])
        rows_ = field_rows(frame, area, schema.clamp(answer, schema.FIELD_ANSWER), to_game)
        doc['fields'] = [f for f in doc['fields'] if not Polygon(f['ring']).representative_point().within(shape)] + rows_
        write(path, doc, schema.STREET)
        for f in rows_:
            print(f'tile {area["tile"]} field {n}: {f["kind"]}, {len(f["props"])} props, {len(f["shrubs"])} shrubs, {len(f["tracks"])} tracks: {f["story"]}')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('block')
    ap.add_argument('--only')
    ap.add_argument('--field', type=int)
    ap.add_argument('--no-street', action='store_true')
    ap.add_argument('--rules', action='store_true')
    ap.add_argument('--defaults', action='store_true', help='no request: the fields that the specs of an earlier form do not have')
    ap.add_argument('--fresh', action='store_true', help='only the houses made by rule that have a photo now which their spec has not seen')
    a = ap.parse_args()
    town, frame = route.Town(), Frame()
    block = next(b for b in read(route.BLOCKS)['blocks'] if b['id'] == a.block)
    index = os.path.join(PHOTOS, 'index.json')
    views = read(index)['views'] if os.path.exists(index) else {}
    if a.defaults:
        return defaults(town, block)
    if a.fresh:
        ids = fresh(town, frame, block, views)
        print(f'FRESH {len(ids)}')
        if ids:
            survey_houses(town, frame, block, views, ids, False)
    elif block['kind'] == 'fields':
        survey_fields(frame, block, views, a.field)
    else:
        survey_houses(town, frame, block, views, [int(v) for v in a.only.split(',')] if a.only else block['houses'], a.rules)
        if not a.no_street and not a.rules:
            survey_roads(town, block, views)
    print(f'ledger: block ${api.Api().spent(a.block):.4f}, total ${api.Api().spent():.4f}')


if __name__ == '__main__':
    main()
