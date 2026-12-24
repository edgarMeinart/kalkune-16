#!/usr/bin/env python3
"""The yards of a block: data/detail/yards/<plot>.json (schema.YARD).

    uv run --no-project --with anthropic --with pillow --with jsonschema --with shapely --with numpy python tools/street/yards.py z5-h07
        --missing   only groups without a file        --only PLOT,...   the groups with these plots        --show DIR   writes the pictures of the requests, no API

Neighbours are described together (at most GROUP plots in one request), because a fence, a hedge or a row of trees goes on
from one to the next. The model gets the orthophotos of 2010-2011 and of 2016-2018 (LGIA, open data), the same picture with
the numbered borders (plots.py) and the numbered plants of the laser scan (greenery.py), and all street photos of these
houses and of the road beside them. Places come from the measurement; the model says what stands there.
"""
import argparse, base64, collections, io, json, math, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [HERE, os.path.join(ROOT, 'tools')]
import api, route, schema, survey  # noqa: E402
from geo import Frame, inside, ring_dist  # noqa: E402
from survey import read, text, write  # noqa: E402

DETAIL = survey.DETAIL
MODEL = os.environ.get('K16_YARDS', api.HERO)
GROUP, WIDE, SIDE = 4, 75.0, 1200            # plots of a request, m of a group, px of a picture
SHOTS = 9                                    # street photos of a request

SYSTEM = """You read the yards of real houses in Kalkūni and Grīva (Daugavpils, Latvia) for an exact 3D copy of late October 2011. Every small thing counts: fences, gates, trees, bushes, beds, paths, sheds, greenhouses, wood piles.
You get pictures of the same land from above (north is up): A = 2010-2011 (the year that counts, 0.5 m), B = 2016-2018 (sharper, 0.25 m; things can be newer), C = picture B with yellow numbered lines (`borders`: the borders of the plots, a number at the middle) and green numbered circles (plants of a laser scan). Red outlines are the houses that exist already in the model. Then photos from the street, each with the place of the camera in thousandths of the pictures.
Positions are [right, down] in thousandths of the picture. The grey grid with its numbers gives them.

Borders
- One row for EVERY yellow number. What stands on this line in 2011: picket, sheet, chainlink, concrete, brick_posts, wire, rail, wall, hedge or none. From above a fence is a thin line with a shadow, or the sharp edge between two uses of land. The street photos show its type, height and colour.
- A fence goes on: neighbours of one street often have the same fence, and one side of a plot continues in the next plot. When no picture shows a line, judge by the plots beside it, `seen` false. The side to a street has nearly always a fence at a private house; blocks of flats have none.
- `gate`: the middle of the gate for a car, `wicket`: of the small door, each on its line; a drive or a path leads to them. `gap`: the part of the line without a fence, else null. A shed that stands on the line replaces the fence there: give a gap.
- A new fence of sheet steel or plastic on a photo after 2014: give the older fence that such a yard had.

Plants
- One row in `plants` for EVERY green number: its kind. Fruit trees of a garden are low and round and stand in rows (apple). thuja = a slim dark cone, spruce, pine, birch, linden, maple, willow, rowan, else broadleaf. Low ones: lilac, currant (beds of berry bushes), conifer, flowers, vine, else shrub. `no_plant` when the circle lies on a car, a roof, a wire, a pile or a greenhouse.
- `more_plants`: trees and bushes of picture A or of the photos that have no circle. `hedges`: closed rows of bushes.

The ground and the things
- `areas`: vegetable beds, flower beds, orchard, gravel, concrete, bare dirt, tall_grass; trace their outline. Lawn is the default: leave it out. `lines`: paths and drives, from the gate to the door, the garage and the sheds.
- `things`: what you see in the yards, at its place and in its size: greenhouses, wood piles, wells, outhouses, small sheds WITHOUT a red outline (shed_small, carport, arbour), dog houses, cars, benches, swings, clothes lines, barrels, compost... `seen` true for what a picture shows. Add 1-4 small things for each yard that such a home of 2011 surely had (`seen` false), where they are free and make sense: no two yards alike.
- Nothing inside a red outline, nothing on the street. Things of one yard stay inside its lines.
- No names, faces or car plates. The words on the photos belong to the map program."""


def groups(block, plots, borders):
    """The plots of the block in groups of neighbours."""
    ids = set(block['houses'])
    mine = {c for c, p in plots.items() if ids & set(p['houses']) and p['ring']}
    # a plot belongs to the block of its biggest house: no plot is read two times
    mine = {c for c in mine if plots[c]['houses'][0] in ids}
    near = collections.defaultdict(set)
    for b in borders:
        if b['a'] in mine and b['b'] in mine:
            n = math.dist(b['line'][0], b['line'][-1])
            near[b['a']].add((n, b['b']))
            near[b['b']].add((n, b['a']))
    size = lambda g: max(max(p[k] for c in g for p in plots[c]['ring']) - min(p[k] for c in g for p in plots[c]['ring']) for k in (0, 1))
    out, left = [], set(mine)
    while left:
        g = [min(left, key=lambda c: (len([1 for _, q in near[c] if q in left]), c))]              # begin at the end of a row
        left.discard(g[0])
        while len(g) < GROUP:
            more = sorted(((-n, q) for c in g for n, q in near[c] if q in left and size(g + [q]) < WIDE))
            if not more:
                break
            g.append(more[0][1])
            left.discard(more[0][1])
        out.append(sorted(g))
    return out


class Sheet:
    """The square picture round a group: LKS-92, north up."""
    def __init__(self, frame, rings):
        P = [frame.to_lks(*p) for r in rings for p in r]
        self.f = frame
        self.e, self.n = ((min(p[k] for p in P) + max(p[k] for p in P)) / 2 for k in (0, 1))
        self.half = max(max(p[k] for p in P) - min(p[k] for p in P) for k in (0, 1)) / 2 + 9
        self.box = (self.e - self.half, self.n - self.half, self.e + self.half, self.n + self.half)

    def mil(self, p):
        E, N = self.f.to_lks(*p)
        return (E - self.box[0]) / (2 * self.half) * 1000, (self.box[3] - N) / (2 * self.half) * 1000

    def px(self, p):
        return tuple(v * SIDE / 1000 for v in self.mil(p))

    def game(self, m):
        return self.f.to_game(self.box[0] + m[0] / 1000 * 2 * self.half, self.box[3] - m[1] / 1000 * 2 * self.half)


def image(im):
    buf = io.BytesIO()
    im.save(buf, 'WEBP', quality=88)
    return {'type': 'image', 'source': {'type': 'base64', 'media_type': 'image/webp', 'data': base64.b64encode(buf.getvalue()).decode()}}


def grid(im):
    from PIL import ImageDraw
    d = ImageDraw.Draw(im)
    for t in range(100, 1000, 100):
        q = t * SIDE / 1000
        d.line([(q, 0), (q, SIDE)], fill=(170, 170, 170), width=1)
        d.line([(0, q), (SIDE, q)], fill=(170, 170, 170), width=1)
        d.text((q + 3, 2), str(t), fill=(255, 255, 255), font_size=17, stroke_width=2, stroke_fill=(0, 0, 0))
        d.text((2, q + 1), str(t), fill=(255, 255, 255), font_size=17, stroke_width=2, stroke_fill=(0, 0, 0))
    return d


class Work:
    def __init__(self):
        self.town, self.frame = route.Town(), Frame()
        doc = read(os.path.join(DETAIL, 'plots.json'))
        self.plots, self.borders = doc['plots'], doc['borders']
        self.views = read(os.path.join(survey.PHOTOS, 'index.json'))['views']
        self.where = {k: self.frame.wgs_to_game(*v['pos']) for k, v in self.views.items() if v['visible']}
        self.near_house = route.GridIndex(50)
        for b in self.town.houses:
            self.near_house.add(b, route.bbox(b['pts']))

    def plants(self, rings, far=4.0):
        """The measured plants in the plots and at their edge: [(kind, row)], and the hedges."""
        xs, zs = [p[0] for r in rings for p in r], [p[1] for r in rings for p in r]
        a, b = self.town.tile(min(xs) - far, min(zs) - far), self.town.tile(max(xs) + far, max(zs) + far)
        near = lambda x, z: any(inside(r, x, z) or ring_dist(r, x, z) < far for r in rings)
        out, hedges = [], []
        for i in range(a[0], b[0] + 1):
            for j in range(a[1], b[1] + 1):
                path = os.path.join(DETAIL, 'greenery', f'{i}_{j}.json')
                if not os.path.exists(path):
                    continue
                g = read(path)
                out += [('tree', t) for t in g['trees'] if near(*t[:2])] + [('low', t) for t in g['shrubs'] if near(*t[:2])]
                hedges += [h for h in g['hedges'] if near(*[(h['line'][0][k] + h['line'][1][k]) / 2 for k in (0, 1)])]
        return out, hedges

    def shots(self, group, rings):
        """The photos that show the front of these plots: of their houses, then of the road beside them."""
        ids = [str(i) for c in group for i in self.plots[c]['houses']]
        own = sorted((k for k in self.where if k.split('_')[0] in ids and not k.startswith('r')), key=lambda k: ('_w' not in k, k))
        turn = [k for q in range(5) for i in ids for k in [v for v in own if v.split('_')[0] == i][q:q + 1]]
        cx, cz = (sum(p[k] for r in rings for p in r) / sum(map(len, rings)) for k in (0, 1))
        road = []
        for k, (x, z) in self.where.items():
            if k.startswith('r'):
                d = min(ring_dist(r, x, z) for r in rings)
                h = math.radians(self.views[k]['heading'])
                dx, dz = survey.along_bearing(self.frame, self.views[k]['heading'])
                ahead = ((cx - x) * dx + (cz - z) * dz) / max(1.0, math.dist((x, z), (cx, cz)))
                if d < 22 and ahead > 0.35:
                    road.append((d - 12 * ahead, k))
        return turn[:SHOTS - 3] + [k for _, k in sorted(road)][:max(3, SHOTS - len(turn))]

    def request(self, group, show=None):
        rings = [self.plots[c]['ring'] for c in group]
        s = Sheet(self.frame, rings)
        old, new = survey.ortho(*s.box, SIDE), survey.ortho(*s.box, SIDE, cycle=6)
        mark = new.copy()
        for im in (old, new):
            grid(im)
        d = grid(mark)
        x, z = s.game((500, 500))
        for b in self.near_house.near(x - s.half * 1.5, z - s.half * 1.5, x + s.half * 1.5, z + s.half * 1.5):
            q = [s.px(p) for p in b['pts']]
            d.line(q + q[:1], fill=(255, 40, 40), width=2)
        numbers = sorted({n for c in group for n in self.plots[c]['borders']})
        for n in numbers:
            d.line([s.px(p) for p in self.borders[n]['line']], fill=(255, 235, 0), width=2)
        plants, hedges = self.plants(rings)
        for k, (what, t) in enumerate(plants):
            (px, py), r = s.px(t[:2]), max(5, t[3] / (2 * s.half) * SIDE)
            d.ellipse((px - r, py - r, px + r, py + r), outline=(60, 255, 60) if what == 'tree' else (60, 230, 255), width=2)
            d.text((px, py), str(k), fill=(255, 255, 255), font_size=14, stroke_width=2, stroke_fill=(0, 60, 0), anchor='mm')
        for n in numbers:
            ln = self.borders[n]['line']
            from shapely.geometry import LineString
            m = LineString(ln).interpolate(0.5, normalized=True).coords[0]
            d.text(s.px(m), str(n), fill=(255, 235, 0), font_size=19, stroke_width=3, stroke_fill=(0, 0, 0), anchor='mm')
        content = [text(f'Each picture is {2 * s.half:.0f} m wide and high. Picture A, 2010-2011:'), image(old), text('Picture B, 2016-2018:'), image(new), text('Picture C, B with numbers:'), image(mark)]
        side = {'street': 'to a street', 'between': 'between two plots', 'back': 'to open land'}
        content.append(text('Borders: ' + '; '.join(f'{n} {side[self.borders[n]["kind"]]}, {LineString(self.borders[n]["line"]).length:.0f} m' for n in numbers)
                            + '\nPlants (number: height m): ' + ', '.join(f'{k}: {t[2]}' for k, (_, t) in enumerate(plants))
                            + '\nBuildings on the plots: ' + '; '.join(f'{self.town.houses[i]["type"]}' for c in group for i in self.plots[c]['houses'])))
        shots = self.shots(group, rings)
        for k in shots:
            v, at = self.views[k], s.mil(self.where[k])
            content += [text(f'Street photo of {v["date"]}: camera at [{at[0]:.0f}, {at[1]:.0f}], compass bearing {v["heading"]:.0f}.'), api.picture(os.path.join(survey.PHOTOS, v['file']), 1000)]
        if show:
            os.makedirs(show, exist_ok=True)
            for n, im in (('A', old), ('B', new), ('C', mark)):
                im.save(os.path.join(show, f'{group[0]}_{n}.webp'), quality=88)
        return api.request(MODEL, SYSTEM, content, 16000, schema.YARD_ANSWER, 'medium'), (group, s, numbers, plants, hedges, shots)

    def finish(self, a, back):
        """The answer as one YARD for each plot of the group; returns what was changed."""
        from shapely.geometry import LineString, Point, Polygon
        group, s, numbers, plants, hedges, shots = back
        r2 = lambda p: [round(p[0], 2), round(p[1], 2)]
        land = {c: Polygon(self.plots[c]['ring']).buffer(0) for c in group}
        whose = lambda p, far=5.0: next((c for c in group if land[c].contains(Point(p))), None) or min((c for c in group if land[c].distance(Point(p)) < far), key=lambda c: land[c].distance(Point(p)), default=None)
        walls = [Polygon(b['pts']).buffer(0) for b in self.near_house.near(*route.bbox([p for c in group for p in self.plots[c]['ring']]))]
        out = {c: dict(plot=c, fences=[], areas=[], lines=[], things=[], trees=[], hedges=[], drop=[], photos=[self.views[k]['file'] for k in shots], inferred=False) for c in group}
        lost = collections.Counter()
        rows = {r['n']: r for r in a['borders'] if r['n'] in numbers}
        lost['border without an answer'] = len(set(numbers) - set(rows))
        for n in numbers:
            b, r = self.borders[n], rows.get(n)
            ln = LineString(b['line'])
            on = lambda p: None if p is None or ln.distance(Point(s.game(p))) > 6 else round(ln.project(Point(s.game(p)), normalized=True), 3)
            if r is None:
                r = dict(type='picket' if b['kind'] == 'street' else 'chainlink', h=1.2, colour='#7a6a55', gate=None, wicket=None, gap=None, seen=False)
            gap = [on(p) for p in r['gap']] if r['gap'] and len(r['gap']) == 2 else None
            gap = sorted(gap) if gap and None not in gap and abs(gap[0] - gap[1]) * ln.length > 0.5 else None
            row = dict(id=n, type=r['type'], h=round(r['h'], 2), colour=r['colour'], gate=on(r['gate']), wicket=on(r['wicket']), gap=gap, inferred=not r['seen'])
            for c in {b['a'], b['b']} & set(group):
                out[c]['fences'].append(row)
        for q in a['areas']:
            if len(q['ring']) < 3:
                continue
            g = Polygon([s.game(p) for p in q['ring']]).buffer(0)
            for c in group:                                     # an area does not pass a border or a wall
                part = g.intersection(land[c].buffer(-0.3))
                for w in walls:
                    part = part.difference(w.buffer(0.3))
                for p in getattr(part, 'geoms', [part]):
                    if p.geom_type == 'Polygon' and p.area > 1.5:
                        ring = list(p.simplify(0.15).exterior.coords)[:-1]
                        if 3 <= len(ring) <= 24:
                            out[c]['areas'].append(dict(kind=q['kind'], ring=[r2(v) for v in ring]))
        for q in a['lines']:
            pts = [s.game(p) for p in q['pts']]
            c = whose(pts[len(pts) // 2]) if len(pts) > 1 else None
            if c is None:
                lost['line outside'] += 1
                continue
            out[c]['lines'].append(dict(kind=q['kind'], pts=[r2(p) for p in pts], w=round(q['w'], 2)))
        streets = {i for c in self.plots.values() for i in c['houses']}
        p_in_shed = lambda p: not any(inside(self.town.houses[i]['pts'], *p) for i in streets if math.dist(self.town.houses[i]['rect'][:2], p) < 40)
        for q in a['things']:
            p = s.game(q['at'])
            c = whose(p, 1.0)
            house = [w for w in walls if w.contains(Point(p))]
            if c is None or house and not (q['kind'] == 'greenhouse' and q['seen'] and p_in_shed(p)):
                lost[f'{q["kind"]} outside or in a house'] += 1
                continue
            e = s.game(q['axis']) if q['axis'] else None
            yaw = math.atan2(-(e[1] - p[1]), e[0] - p[0]) if e and math.dist(e, p) > 0.2 else self.lie(c, p)
            out[c]['things'].append(dict(kind=q['kind'], x=round(p[0], 2), z=round(p[1], 2), yaw=round(yaw, 3), l=round(q['l'], 2), w=round(q['w'], 2), colour=q['colour'], inferred=not q['seen']))
        kind = {r['n']: r['kind'] for r in a['plants']}
        lost['plant without an answer'] = len(set(range(len(plants))) - set(kind))
        for k, (what, t) in enumerate(plants):
            c = whose(t[:2])
            kd = kind.get(k) or ('apple' if what == 'tree' and t[2] < 6 else 'broadleaf' if what == 'tree' else 'shrub')
            if c is None:
                continue
            if kd == 'no_plant':
                out[c]['drop'].append(r2(t[:2]))
            else:
                out[c]['trees'].append(dict(x=t[0], z=t[1], h=t[2], r=t[3], kind=kd))
        for q in a['more_plants']:
            p = s.game(q['at'])
            c = whose(p)
            if c is None or any(w.contains(Point(p)) for w in walls) or any(math.dist(p, t[:2]) < max(0.8, 0.6 * t[3]) for _, t in plants):
                lost['plant again or outside'] += 1
                continue
            out[c]['trees'].append(dict(x=round(p[0], 2), z=round(p[1], 2), h=round(q['h'], 1), r=round(q['r'], 1), kind=q['kind']))
        for line, h, w, kd in [(h['line'], h['h'], h['w'], 'hedge') for h in hedges] + [([s.game(p) for p in q['pts']], q['h'], q['w'], q['kind']) for q in a['hedges'] if len(q['pts']) > 1]:
            g = LineString(line)
            c = whose(g.interpolate(0.5, normalized=True).coords[0])
            if c is None or g.length < 1.5 or any(LineString(o['line']).distance(g.interpolate(0.5, normalized=True)) < 1.2 for o in out[c]['hedges']):
                continue
            out[c]['hedges'].append(dict(line=[r2(p) for p in line], h=round(h, 1), w=round(min(w, 3), 1), kind=kd))
        for c, doc in out.items():
            doc.update(schema.clamp(doc, schema.YARD))
            write(os.path.join(DETAIL, 'yards', f'{c}.json'), doc, schema.YARD)
        return out, {k: v for k, v in lost.items() if v}

    def lie(self, c, p):
        """The direction of the nearest border: a thing stands along it."""
        from shapely.geometry import LineString, Point
        a, b = min(((u, v) for n in self.plots[c]['borders'] for u, v in zip(self.borders[n]['line'], self.borders[n]['line'][1:])), key=lambda q: LineString(q).distance(Point(p)))
        return math.atan2(-(b[1] - a[1]), b[0] - a[0])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('block')
    ap.add_argument('--only')
    ap.add_argument('--show')
    ap.add_argument('--missing', action='store_true')
    a = ap.parse_args()
    w = Work()
    block = next(b for b in read(route.BLOCKS)['blocks'] if b['id'] == a.block)
    todo = groups(block, w.plots, w.borders)
    if a.only:
        todo = [g for g in todo if set(g) & set(a.only.split(','))]
    if a.missing:
        todo = [g for g in todo if not all(os.path.exists(os.path.join(DETAIL, 'yards', f'{c}.json')) for c in g)]
    ask, back = {}, {}
    for k, g in enumerate(todo):
        ask[f'y{k}'], back[f'y{k}'] = w.request(g, a.show)
        print(f'y{k}: plots {g}, {len(back[f"y{k}"][2])} borders, {len(back[f"y{k}"][3])} plants, {len(back[f"y{k}"][5])} photos, at most ${api.estimate(ask[f"y{k}"], True):.3f}', flush=True)
    if a.show or not ask:
        print('YARDS {}')
        return
    total = collections.Counter()
    for k, answer in api.Api().batch(ask, a.block, 'yard').items():
        if not isinstance(answer, dict):
            print(f'{k}: {answer}')
            total['error'] += 1
            continue
        out, lost = w.finish(answer, back[k])
        for doc in out.values():
            total['plots'] += 1
            for q in ('trees', 'things', 'areas', 'lines', 'hedges'):
                total[q] += len(doc[q])
        ids = {f['id']: f for doc in out.values() for f in doc['fences']}
        total['borders'] += len(ids)
        total['borders seen'] += sum(not f['inferred'] for f in ids.values())
        print(f'{k}: {dict(collections.Counter(f["type"] for f in ids.values()))} {lost or ""}')
    print('YARDS ' + json.dumps(total))


if __name__ == '__main__':
    main()
