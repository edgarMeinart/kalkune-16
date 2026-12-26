"""The reading of the roads: the photo says what, the scan says where. No request leaves.
    uv run --no-project --with anthropic --with pillow --with jsonschema --with shapely --with numpy python -m unittest discover -s tools/street
"""
import contextlib, io, json, math, os, sys, tempfile, types, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE))]
import review_roads as W, road_place, road_views as V, roads, schema, survey_roads as S  # noqa: E402
import numpy as np  # noqa: E402
import road_rasters as R, road_things, road_verge, shapely  # noqa: E402
from geo import Frame  # noqa: E402

SIGN = dict(kind='sign', x=20.0, z=0.0, h=2.8, yaw=270.0, source='lidar', id='sign:20_0', code='206')


def world():
    """One photo at the origin of the game frame that looks along +x, a road there, and one scanned plate 20 m ahead."""
    frame = Frame()
    photos = V.Photos(frame, {'r7_0f': dict(visible=True, file='a.webp', date='2011-09', pano='p', pos=frame.game_to_wgs(0, 0), dist=1.0, heading=0.0, fov=65, pitch=-12)})
    photos.all['r7_0f']['heading'] = photos.bearing(1, 0)
    town = types.SimpleNamespace(roads={7: dict(id=7, name=None, cls='street', pts=[[0, 0], [100, 0]])}, tile=lambda x, z: (17, 9), t=dict(roads=[dict(id=7, name=None, cls='street', pts=[[0, 0], [100, 0]])]))
    docs = {(17, 9): dict(areas=[], things=[SIGN], quality=[])}
    return S.Block(town, dict(id='z1-r01', tiles=[[17, 9]]), photos, docs, {})


def shots(b):
    return {'r7_0': ('segments', dict(road=b.town.roads[7], points=[(0, (17, 9))]), [(b.photos.all['r7_0f'], 'point n = 0, forward')])}


def answer(things=(), more=(), segments=()):
    return dict(things=list(things), more=list(more), segments=list(segments), marks=[])


def thing(n, kind, code=None, **more):
    return {'n': n, 'is': kind, 'code': code or 'none', 'second': 'none', 'text': '', 'post': 'unknown', 'arms': 0, 'head': 'unknown', 'sure': 'yes', **more}


def segment(n=0, **more):
    return {**dict(n=n, surface='unknown', sure='yes', wear=-1, potholes=-1, puddles=-1, loose_stone=-1, rut_cm=-1, shoulder='unknown', centre='unknown', edges='unknown',
                   rail='unknown'), **more}


class Reading(unittest.TestCase):
    def test_a_point_and_its_ray_agree(self):
        b = world()
        p = b.photos.all['r7_0f']
        for x, z in ((20, 0), (15, 6), (12, -5)):
            u, d = b.photos.where(p, x, z)
            q = b.ray(p, u, d)
            self.assertLess(math.dist(q, (x, z)), 0.05)
        self.assertGreater(b.photos.where(p, 15, 6)[0], 500)            # +z is to the right of a person who looks along +x

    def test_the_photo_names_the_plate_and_the_scan_keeps_its_place(self):
        b = world()
        d = b.merge(shots(b), {'r7_0': answer([thing(1, 'sign', '535')])})[17, 9]
        self.assertEqual([(q['code'], q['x'], q['z'], q['source']) for q in d['things']], [('535', 20.0, 0.0, 'photo')])
        self.assertEqual(schema.errors(d, schema.ROADS_PHOTO), [])

    def test_a_tree_leaves_the_map_and_unseen_changes_nothing(self):
        b = world()
        self.assertEqual(b.merge(shots(b), {'r7_0': answer([thing(1, 'tree')])})[17, 9]['drop'], [[20.0, 0.0]])
        d = b.merge(shots(b), {'r7_0': answer([thing(1, 'unseen')])})[17, 9]
        self.assertEqual((d['drop'], d['things']), ([], []))

    def test_a_plate_that_nobody_can_read_gets_no_number(self):
        b = world()
        d = b.merge(shots(b), {'r7_0': answer([thing(1, 'sign', '000')])})[17, 9]
        self.assertEqual((d['things'], d['drop']), ([], []))            # and the number that the map has stays

    def test_a_doubtful_word_against_the_scan_changes_nothing(self):
        b = world()
        for v in (thing(1, 'tree', sure='likely'), thing(1, 'signal', sure='likely'), thing(1, 'sign', '207', sure='likely')):
            d = b.merge(shots(b), {'r7_0': answer([v])})[17, 9]
            self.assertEqual((d['things'], d['drop']), ([], []), v['is'])

    def test_a_later_photo_paints_no_line_and_names_nothing(self):
        b = world()
        b.photos.all['r7_0f']['date'] = '2021-07'
        d = b.merge(shots(b), {'r7_0': answer([thing(1, 'sign', '207')], [dict(photo=1, u=700, dist=10, kind='sign', code='535', second='none', text='', sure='yes')],
                                              [segment(surface='asphalt', centre='dashed', edges='both')])})[17, 9]
        [s] = d['segments']
        self.assertEqual((d['things'], d['drop'], s['road']['surface'], s['centre'], s['edges'], s['road']['marking']), ([], [], 'asphalt', None, None, None))

    def test_setts_at_one_point_only_are_the_island(self):
        b = world()
        d = b.merge(shots(b), {'r7_0': answer(segments=[segment(surface='sett')])})[17, 9]
        self.assertIsNone(d['segments'][0]['road']['surface'])

    def test_a_thing_of_the_photo_alone_stands_on_its_ray_and_not_twice(self):
        b = world()
        more = [dict(photo=1, u=500 - S.LEFT, dist=20, kind='sign', code='535', second='none', text='', sure='yes'), dict(photo=1, u=700, dist=10, kind='bench', code='none', second='none', text='', sure='yes')]
        d = b.merge(shots(b), {'r7_0': answer([thing(1, 'sign', '206')], more)})[17, 9]
        self.assertEqual(sorted(q['kind'] for q in d['things']), ['bench', 'sign'])        # the 535 is the measured plate again
        bench = next(q for q in d['things'] if q['kind'] == 'bench')
        self.assertGreater(bench['z'], 1)
        self.assertAlmostEqual(math.hypot(bench['x'], bench['z']), 10, delta=0.1)

    def test_one_post_on_one_ray_is_one_sign(self):
        b = world()
        more = [dict(photo=1, u=700 + k, dist=9 + 5 * k, kind='sign', code='206', second='none', text='', sure='yes') for k in (0, 1)]
        self.assertEqual(len(b.merge(shots(b), {'r7_0': answer([], more)})[17, 9]['things']), 1)

    def test_an_answer_for_a_point_that_was_not_asked_is_left_out(self):
        b = world()
        rows = [segment(n) for n in (0, 3)]
        self.assertEqual([s['s0'] for s in b.merge(shots(b), {'r7_0': answer(segments=rows)})[17, 9]['segments']], [0.0])

    def test_unknown_is_null_and_a_guess_changes_nothing(self):
        b = world()
        d = b.merge(shots(b), {'r7_0': answer([thing(1, 'tree', sure='guess')], segments=[segment(surface='gravel', sure='guess', centre='dashed', edges='both')])})[17, 9]
        self.assertEqual((d['drop'], d['things']), ([], []))
        [s] = d['segments']
        self.assertEqual((s['road']['surface'], s['road']['wear'], s['centre'], s['edges'], s['road']['marking']), (None, None, 'dashed', 'both', 'centre_dashed'))
        self.assertEqual(schema.errors(d, schema.ROADS_PHOTO), [])

    def test_the_api_takes_each_schema(self):
        rows = {n: v for n, v in vars(schema).items() if n.endswith('_ANSWER')} | {'survey_roads': S.ANSWER, 'review_roads': W.ANSWER}
        self.assertGreater(len(rows), 8)
        for name, s in rows.items():
            unions, options = schema.load(schema.for_api(s))
            self.assertLessEqual(unions, schema.UNIONS, name)
            self.assertLessEqual(options, schema.OPTIONS, name)

    def test_the_schema_goes_to_the_api_without_ranges(self):
        text = str(schema.for_api(S.ANSWER))
        for word in ("'minimum'", "'maxItems'", "'pattern'"):
            self.assertNotIn(word, text)

    def test_a_correction_changes_what_a_thing_is_and_never_its_place(self):
        docs, t = {(17, 9): dict(tile=[17, 9], segments=[], junctions=[], things=[], drop=[])}, ('thing', '', ((17, 9), dict(SIGN, post='steel')))
        self.assertIsNone(W.apply(docs, t, 'code', '"207"'))
        self.assertEqual([(q['code'], q['x']) for q in docs[17, 9]['things']], [('207', 20.0)])
        self.assertIsNotNone(W.apply(docs, t, 'x', '3'))                # measured
        self.assertIsNotNone(W.apply(docs, t, 'code', 'stop'))          # no such number
        self.assertIsNone(W.apply(docs, t, 'drop', 'true'))
        self.assertEqual((docs[17, 9]['things'], docs[17, 9]['drop']), ([], [[20.0, 0.0]]))

    def test_a_correction_of_a_surface_makes_the_segment(self):
        docs, road = {(17, 9): dict(tile=[17, 9], segments=[], junctions=[], things=[], drop=[])}, dict(id=7, pts=[[0, 0], [60, 0]])
        t = ('segment', '', ((17, 9), road, 2, None))
        self.assertIsNone(W.apply(docs, t, 'surface', 'gravel'))
        self.assertIsNone(W.apply(docs, t, 'wear', '3'))
        self.assertIsNotNone(W.apply(docs, t, 'surface', 'marble'))
        [s] = docs[17, 9]['segments']
        self.assertEqual((s['s0'], s['s1'], s['road']['surface'], s['road']['wear']), (50.0, 60.0, 'gravel', 3))


def defect(what='marking', weight='visible', fixes=(), adds=()):
    return dict(what=what, weight=weight, where='x', photo='y', render='z', fixes=list(fixes), adds=list(adds))


class Review(unittest.TestCase):
    """The comparison of photo and game: never good with an open defect."""

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        d = self.dir.name
        for m, k, v in ((W, 'STATE', os.path.join(d, 'state.json')), (W, 'RENDERS', d), (S, 'OUT', os.path.join(d, 'out'))):
            p = mock.patch.object(m, k, v)
            p.start()
            self.addCleanup(p.stop)
        open(os.path.join(d, 'r7_0f.webp'), 'wb').close()

    def block(self, date='2011-09', look=1, tiles=None):
        b = world()
        p = b.photos.all['r7_0f']
        p.update(date=date, heading=b.photos.bearing(look, 0))
        r = b.town.roads[7]
        b.town.near_road = types.SimpleNamespace(near=lambda *a: [r])
        if tiles:                                               # the road ahead of the camera is in the next block
            b.town.tile = tiles
        return b

    def run_(self, b, defects=(), score=5, name='r7_0f'):
        file = os.path.join(self.dir.name, 'mock.json')
        with open(file, 'w') as f:
            json.dump({name: dict(score=score, defects=list(defects))}, f)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            W.review(b, self.dir.name, file)
        return {k: json.loads(v) for k, _, v in (q.partition(' ') for q in out.getvalue().splitlines()) if k in ('CHANGED', 'UNSEEN', 'COVER', 'JSON')}

    ITEM = 'z1-r01:r7'

    def test_the_false_pass_of_z1_r10(self):
        """Three visible defects, one correction with a target that does not exist: open, not good."""
        rows = [defect(fixes=[dict(target='s99', field='marking', value='centre_dashed', sure='yes')]), defect('paved_area'), defect('sign'), defect('railing', 'minor')]
        r = self.run_(self.block(), rows)['JSON'][self.ITEM]
        self.assertEqual((r['good'], r['changed'], [d['what'] for d in r['open']]), (False, False, ['marking', 'paved_area', 'sign']))

    def test_a_view_out_of_the_block_costs_nothing_and_is_unseen(self):
        r = self.run_(self.block(tiles=lambda x, z: (17, 9) if x < 25 else (18, 9), look=-1))
        self.assertEqual((r['JSON'], list(r['UNSEEN']), r['COVER']['seen']), ({}, [self.ITEM], 0))
        self.assertGreater(r['COVER']['unseen'], 0)

    def test_a_photo_that_is_newer_than_the_game_is_not_compared(self):
        r = self.run_(self.block(date='2026-08'), [defect('sign')])
        self.assertEqual(r['JSON'], {})
        self.assertIn('2026', r['UNSEEN'][self.ITEM])

    def test_only_an_answer_without_a_visible_defect_is_good(self):
        r = self.run_(self.block(), [defect('shoulder', 'minor')], 8)
        self.assertEqual((r['JSON'][self.ITEM]['good'], r['JSON'][self.ITEM]['open'], r['CHANGED']), (True, [], []))
        self.assertEqual(r['COVER']['places'], r['COVER']['seen'] + r['COVER']['unseen'])

    def test_a_correction_asks_again_and_an_open_defect_does_not(self):
        b = self.block()
        r = self.run_(b, [defect(fixes=[dict(target='s1', field='marking', value='centre_dashed', sure='yes')])])
        self.assertEqual((r['JSON'][self.ITEM]['good'], r['JSON'][self.ITEM]['changed'], r['CHANGED']), (False, True, ['17,9']))
        [s] = json.load(open(os.path.join(S.OUT, '17_9.json')))['segments']
        self.assertEqual((s['centre'], s['road']['marking']), ('dashed', 'centre_dashed'))
        r = self.run_(b, [defect('sign')])['JSON'][self.ITEM]       # the second round
        self.assertEqual((r['round'], r['changed'], len(r['open'])), (2, False, 1))
        r = self.run_(b, [], 10)['JSON'][self.ITEM]                 # not asked again: the verdict stays
        self.assertEqual((r['round'], r['good'], len(r['open'])), (2, False, 1))

    def test_a_doubtful_correction_is_refused_and_a_thing_of_a_photo_is_not_dropped(self):
        r = self.run_(self.block(), [defect(fixes=[dict(target='s1', field='surface', value='gravel', sure='likely')])])['JSON'][self.ITEM]
        self.assertEqual((r['changed'], len(r['open'])), (False, 1))
        self.assertIsNotNone(W.apply({}, ('thing', '', ((17, 9), dict(SIGN, source='photo'))), 'drop', 'true'))

    def test_another_kind_of_surface_needs_less_certainty_than_patches(self):
        for have, value, out in (('asphalt', 'gravel', True), ('asphalt', 'asphalt_patched', False), ('gravel', 'dirt', False)):
            why = W.doubt(('segment', '', ((17, 9), {}, 0, have)), dict(field='surface', value=value, sure='likely'))
            self.assertEqual(why is None, out, (have, value))

    def test_an_old_verdict_that_was_good_with_defects_is_asked_again(self):
        json.dump({self.ITEM: dict(round=2, score=5, good=True, defects=[defect('sign')])}, open(W.STATE, 'w'))
        r = self.run_(self.block(), [], 9)['JSON'][self.ITEM]
        self.assertEqual((r['round'], r['good']), (1, True))

    def test_a_thing_is_added_on_its_side_of_the_road(self):
        stop = lambda **k: {**dict(kind='sign', code='541', side='right', ahead=30, sure='yes'), **k}
        for look, side, z in ((1, 'right', 1), (1, 'left', -1)):
            docs = {}
            self.assertIsNone(W.add(self.block(look=look), docs, dict(name='r7_0f'), stop(side=side)))
            [t] = docs[17, 9]['things']
            self.assertEqual((t['code'], t['x'], math.copysign(1, t['z']), t['yaw']), ('541', 30.0, z, 270.0 if z > 0 else 90.0))         # at the right it looks at the camera, at the left at who comes
            self.assertGreater(abs(t['z']), 2.75)
            self.assertEqual(schema.errors(docs[17, 9], schema.ROADS_PHOTO), [])
            self.assertIn('already', W.add(self.block(look=look), docs, dict(name='r7_0f'), stop(side=side, ahead=32)))
        for bad in (stop(sure='likely'), stop(code='000'), stop(ahead=60, side='right', kind='bench', sure='guess')):
            self.assertIsNotNone(W.add(self.block(), {}, dict(name='r7_0f'), bad))

    def test_a_refused_thing_leaves_its_defect_open(self):
        r = self.run_(self.block(), [defect('sign', adds=[dict(kind='sign', code='541', side='right', ahead=30, sure='likely')])])['JSON'][self.ITEM]
        self.assertEqual((r['changed'], len(r['open'])), (False, 1))

class Standing(unittest.TestCase):
    """A road along x, 6 m wide, a house 4.5 m beside it, a fence at 7 m on the other side."""

    def setUp(self):
        self.place = road_place.Place([[[10, 4.5], [20, 4.5], [20, 12], [10, 12]]], [[[-50, -7], [50, -7]]], [[[-50, -3], [50, -3], [50, 3], [-50, 3]]], [[[-50, 0], [50, 0]]])

    def test_a_free_place_is_kept(self):
        self.assertEqual(self.place('sign', 0, 3.8, 270.0, '206'), (0, 3.8, 270.0))         # z > 0 is the right hand of who goes along +x

    def test_a_ray_that_ends_in_a_house_or_on_the_road_moves_to_the_verge(self):
        for z in (5.5, 2.6):
            x, z, yaw = self.place('sign', 15, z, 270.0, '206')
            self.assertGreaterEqual(z, 3.39)
            self.assertLessEqual(z, 4.11)
        self.assertIsNone(self.place('bin', 15, 9.0, 0.0))                                  # the middle of the house
        self.assertGreater(self.place('bin', 0, -7.1, 0.0)[1], -7.6)
        self.assertGreaterEqual(abs(self.place('bin', 0, -7.1, 0.0)[1] + 7), 0.39)          # not in the fence

    def test_a_post_on_its_ray_comes_out_of_the_house(self):
        self.assertIsNone(self.place('sign', 15, 8.0, 270.0, '206'))
        x, z, yaw = self.place.along((-5, 1.0), 'sign', 15, 8.0, 270.0, '206')      # the camera looks past the corner
        self.assertTrue(self.place.free(x, z))
        self.assertLess(math.dist((x, z), (15, 8.0)), 0.3 * math.dist((-5, 1), (15, 8)) + 0.6)
        self.assertAlmostEqual((z - 1) / (x + 5), 7 / 20, delta=0.06)
        self.assertIsNone(self.place.along((15, 1.0), 'sign', 15, 11.0, 270.0, '206'))       # still in the house after 30 %

    def test_a_sign_never_looks_away_from_its_traffic(self):
        self.assertIsNone(self.place('sign', 0, 3.8, 90.0, '206'))
        self.assertEqual(self.place('sign', 0, 3.8, 300.0, '206')[2], 270.0)                # a photo from the side: the plate turns to its arm
        self.assertEqual(self.place('sign', 0, 3.8, 90.0, '535')[2], 90.0)                  # both sides read a crossing


class Twins(unittest.TestCase):
    def test_one_sign_in_two_photos_stands_once_two_signs_in_one_photo_stay(self):
        sign = lambda x, *photos, code='206': dict(id=f'sign:{x}_0', kind='sign', x=float(x), z=0.0, code=code, photos=list(photos))
        two = [sign(0, 'a', 'b'), sign(5, 'c')]
        self.assertEqual([t['x'] for t in road_things.Things.alone(two)], [0.0])
        for both in ([sign(0, 'a'), sign(5, 'a')], [sign(0, 'a'), sign(5, 'c', code='301')], [sign(0, 'a'), sign(9, 'c')]):
            self.assertEqual(len(road_things.Things.alone(both)), 2)


class Curbs(unittest.TestCase):
    def writer(self, shoulder):
        w = roads.Writer.__new__(roads.Writer)
        w.m = types.SimpleNamespace(town=dict(roads=[dict(id=7, pts=[[5000, 5000], [5200, 5000]])]))
        w.photos = types.SimpleNamespace(rows={7: {0: dict(s0=0.0, s1=25.0, road=dict(shoulder=shoulder))}})
        return w

    def test_the_photo_says_whether_a_street_has_curbs_but_only_near_it(self):
        self.assertEqual([self.writer(q).curbs(5020, 5003) for q in ('grass', 'gravel', 'curb', None)], ['no', 'no', 'yes', None])
        self.assertIsNone(self.writer('grass').curbs(5120, 5003))


class Recut(unittest.TestCase):
    def cut(self, kinds, echo):
        """A straight road of 100 m with a photo for each 25 m; echo(x) of the scan."""
        line = lambda l, a=0.0, b=100.0: (np.array([[a, 3.0], [b, 3.0]]), np.array([[a, -3.0], [b, -3.0]]))
        link = types.SimpleNamespace(road=dict(id=7), n=0)
        m = types.SimpleNamespace(bodies=[(shapely.box(0, -3, 100, 3), link, 0.0, 100.0)], run=line, shapes=lambda: None)
        rows = [dict(s0=25.0 * k, s1=25.0 * k + 25, photos=['r7_%d_2011-09.webp' % k], road=dict(surface=q)) for k, q in enumerate(kinds)]
        photos = types.SimpleNamespace(of=lambda road, a, b: rows)
        with mock.patch.object(roads.Writer, 'road_run', staticmethod(lambda l, a, b: (a, b))), mock.patch.object(roads.Writer, 'look_of', staticmethod(lambda m, l, a, b: (0.0, echo((a + b) / 2)))):
            roads.recut(m, photos)
        return [(a, b) for _, _, a, b in m.bodies]

    def test_cut_where_the_echo_jumps(self):
        got = self.cut(['asphalt', 'asphalt_patched', 'gravel', 'dirt'], lambda x: 100 if x < 56 else 190)
        self.assertEqual(len(got), 2)
        self.assertAlmostEqual(got[0][1], 56, delta=5)

    def test_one_photo_against_the_scan_does_not_cut(self):
        self.assertEqual(self.cut(['asphalt', 'asphalt', 'gravel', 'asphalt'], lambda x: 100), [(0.0, 100.0)])


class Verge(unittest.TestCase):
    def test_the_ground_wins_over_an_unsure_grass_and_no_side_speaks_for_the_other(self):
        self.assertEqual([road_verge.verge(v, 'grass', 'dirt') for v in (0.02, 0.25)], ['dirt', 'grass'])
        self.assertEqual([road_verge.verge(v, 'gravel', 'dirt') for v in (0.02, 0.25, 0.45)], ['gravel', 'gravel', 'grass'])

    def test_nothing_seen_keeps_the_word_and_a_curb_stays(self):
        self.assertEqual((road_verge.verge(None, 'grass', 'dirt'), road_verge.verge(None, None, 'dirt'), road_verge.verge(0.01, 'curb', 'dirt')), ('grass', None, 'curb'))

    def test_grass_in_the_photo_is_not_bare_at_both_sides(self):
        self.assertEqual(road_verge.verges([0.02, 0.02], 'grass', 'dirt'), ['grass', 'grass'])
        self.assertEqual(road_verge.verges([0.02, 0.25], 'grass', 'dirt'), ['dirt', 'grass'])

    def test_a_highway_has_gravel_beside_its_line_a_town_street_with_a_curb_has_not(self):
        self.assertEqual(road_verge.verges([0.3, None], 'grass', 'gravel', True), ['gravel', 'gravel'])
        self.assertEqual(road_verge.verges([0.3, 0.3], 'curb', 'gravel', True), ['curb', 'curb'])

    def bays(self, echo, lane=()):
        """A paved square of 40 x 20 m in the middle of a tile, with a corner of 8 x 6 m that has another echo."""
        x0, z0 = R.X0 + 100, R.Z0 + 100
        at = lambda X, Z: dict(it=np.where((X < x0 + 8) & (Z < z0 + 6), echo, 70.0))
        m = types.SimpleNamespace(looks=types.SimpleNamespace(at=at))
        return x0, z0, road_verge.bays(m, [shapely.box(x0, z0, x0 + 40, z0 + 20)], [shapely.box(x0, z0 + a, x0 + 40, z0 + b) for a, b in lane], [(0, 0)])

    def test_a_corner_of_earth_is_a_bay(self):
        x0, z0, [g] = self.bays(180.0)
        self.assertAlmostEqual(g.intersection(shapely.box(x0, z0, x0 + 40, z0 + 20)).area, 48, delta=12)

    def test_a_bay_is_round_and_runs_out_into_the_ground_beside(self):
        road, side = shapely.box(0, 0, 40, 12), shapely.box(16, 12, 24, 30)
        jagged = shapely.Polygon([(13, 12), (14, 8), (16, 9.5), (18, 5), (20, 8), (23, 6), (24, 9), (27, 12)])
        g = road_verge.soft(jagged, road, side)
        self.assertGreater(road_verge.corner(g, side), 100)
        self.assertGreater(g.exterior.intersection(side.buffer(0.1)).length, 7)
        self.assertLess(g.symmetric_difference(jagged).area, 0.3 * jagged.area)
        self.assertEqual([p for p in shapely.get_parts(road.difference(g)) if p.area < road_verge.SPLINTER], [])

    def test_no_bay_in_the_middle_of_the_asphalt_and_none_that_is_small(self):
        road, none = shapely.box(0, 0, 40, 30), shapely.Polygon()
        self.assertIsNone(road_verge.soft(shapely.box(15, 10, 22, 17), road, none))
        self.assertIsNone(road_verge.soft(shapely.box(15, 0, 18, 3), road, none))

    def test_old_pale_asphalt_and_the_lanes_are_no_bay(self):
        self.assertEqual(self.bays(125.0)[2], [])
        self.assertEqual(self.bays(180.0, lane=[(0, 20)])[2], [])


class Floor(unittest.TestCase):
    def test_a_lane_in_the_forecourt_is_no_floor_of_its_own_and_a_drive_beside_it_stays(self):
        link = lambda n, cls, pts, **tags: types.SimpleNamespace(n=n, cls=cls, tags=tags, level=0, pts=pts, road=dict(id=n, pts=pts))
        street, lane, drive, said = link(1, 'street', [(0, -3), (40, -3)], surface='asphalt'), link(2, 'service', [(10, 10), (16, 10)]), link(3, 'service', [(30, 20), (30, 34)]), link(4, 'service', [(20, 8), (26, 8)], surface='gravel')
        src = [roads.Source('carriage', shapely.box(0, -6, 40, 0), id='r1_0', link=street, s0=0, s1=40),
               roads.Source('junction', shapely.box(0, 0, 40, 20).difference(shapely.box(10, 8, 16, 12)), id='jct:1', junction=dict(arms=[types.SimpleNamespace(link=street)])),
               roads.Source('carriage', shapely.box(10, 8, 16, 12), id='r2_0', link=lane, s0=0, s1=6),
               roads.Source('carriage', shapely.box(28, 20, 32, 34), id='r3_0', link=drive, s0=0, s1=14),
               roads.Source('carriage', shapely.box(20, 6, 26, 10), id='r4_0', link=said, s0=0, s1=6)]
        photos = roads.Photos.__new__(roads.Photos)
        photos.rows = {}
        with mock.patch.object(roads.Writer, 'look_of', staticmethod(lambda m, l, a, b: (0.0, 60 if l.cls == 'street' else 130))), mock.patch.object(roads.Writer, 'road_run', staticmethod(lambda l, a, b: (a, b))):
            out = roads.one_floor(types.SimpleNamespace(town=dict(buildings=[dict(id=2451, pts=[[900, 900], [901, 900], [901, 901]])])), src, photos)
        self.assertEqual([s.data['id'] for s in out], ['r1_0', 'jct:1', 'r3_0', 'r4_0'])
        self.assertAlmostEqual(next(s for s in out if s.kind == 'junction').geom.area, 800, delta=1)


class Surface(unittest.TestCase):
    """Which word about a surface wins."""

    def photos(self, *rows):
        p = roads.Photos.__new__(roads.Photos)
        p.rows = {7: {k: dict(s0=k * 25.0, s1=k * 25.0 + 25, road=dict(surface=v), photos=[f'r7_{k}f_{day}.webp']) for k, v, day in rows}}
        return p

    def link(self, cls='street', **tags):
        return types.SimpleNamespace(tags=tags, cls=cls)

    def test_a_photo_of_2011_beats_the_map_and_a_newer_photo(self):
        p = self.photos((0, 'dirt', '2011-09'), (1, 'asphalt', '2023-05'), (2, 'gravel', '2011-09'))
        self.assertEqual(roads.surface_of(self.link(surface='asphalt'), 0.0, 120, p.surface(7, 0, 25)), ('dirt', 'photo'))
        self.assertIn(roads.surface_of(self.link(surface='asphalt'), 0.0, 120, p.surface(7, 25, 50))[0], roads.LOOSE)

    def test_a_road_that_was_paved_after_the_scan_is_not_paved(self):
        p = self.photos((4, 'asphalt', '2026-08'))
        self.assertEqual(roads.surface_of(self.link(), 0.0, 130, p.surface(7, 100, 125))[0], 'gravel')
        self.assertEqual(roads.surface_of(self.link(), 0.0, 60, p.surface(7, 100, 125)), ('asphalt', 'photo'))

    def test_a_reading_holds_for_the_road_beside_it(self):
        p = self.photos((0, 'dirt', '2011-09'), (12, 'dirt', '2011-09'), (30, 'asphalt', '2011-09'))
        self.assertEqual(p.surface(7, 150, 175), ('dirt', 'road'))          # between two that agree
        self.assertEqual(p.surface(7, 800, 825), ('asphalt', 'road'))       # past the last one
        self.assertIsNone(p.surface(7, 1000, 1025))                         # too far
        self.assertIsNone(p.surface(7, 450, 475))                           # it changes somewhere here

    def test_a_main_road_that_the_map_calls_unpaved_is_no_asphalt(self):
        self.assertEqual(roads.surface_of(self.link('main', surface='unpaved'), 0.0, 120, None)[0], 'gravel')
        self.assertEqual(roads.surface_of(self.link('main'), 0.0, 120, None)[0], 'asphalt_patched')


if __name__ == '__main__':
    unittest.main()
