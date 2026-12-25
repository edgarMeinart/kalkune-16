"""The reading of the roads: the photo says what, the scan says where. No request leaves.
    uv run --no-project --with anthropic --with pillow --with jsonschema --with shapely --with numpy python -m unittest discover -s tools/street
"""
import math, os, sys, types, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE))]
import review_roads as W, road_views as V, schema, survey_roads as S  # noqa: E402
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


def thing(n, kind, code=None):
    return {'n': n, 'is': kind, 'code': code, 'second': None, 'text': None, 'post': None, 'arms': None, 'head': None}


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
        self.assertEqual((d['things'], d['drop']), ([], [[20.0, 0.0]]))

    def test_a_thing_of_the_photo_alone_stands_on_its_ray_and_not_twice(self):
        b = world()
        more = [dict(photo=1, u=500, dist=20, kind='sign', code='535', second=None, text=None), dict(photo=1, u=700, dist=10, kind='bench', code=None, second=None, text=None)]
        d = b.merge(shots(b), {'r7_0': answer([thing(1, 'sign', '206')], more)})[17, 9]
        self.assertEqual(sorted(q['kind'] for q in d['things']), ['bench', 'sign'])        # the 535 is the measured plate again
        bench = next(q for q in d['things'] if q['kind'] == 'bench')
        self.assertGreater(bench['z'], 1)
        self.assertAlmostEqual(math.hypot(bench['x'], bench['z']), 10, delta=0.1)

    def test_an_answer_for_a_point_that_was_not_asked_is_left_out(self):
        b = world()
        road = {k: None for k in schema.ROAD}
        rows = [dict(n=n, road=road, curb=None, rail=None, left=None, right=None) for n in (0, 3)]
        self.assertEqual([s['s0'] for s in b.merge(shots(b), {'r7_0': answer(segments=rows)})[17, 9]['segments']], [0.0])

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
        t = ('segment', '', ((17, 9), road, 2))
        self.assertIsNone(W.apply(docs, t, 'surface', 'gravel'))
        self.assertIsNone(W.apply(docs, t, 'wear', '3'))
        self.assertIsNotNone(W.apply(docs, t, 'surface', 'marble'))
        [s] = docs[17, 9]['segments']
        self.assertEqual((s['s0'], s['s1'], s['road']['surface'], s['road']['wear']), (50.0, 60.0, 'gravel', 3))


if __name__ == '__main__':
    unittest.main()
