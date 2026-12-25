"""The road files are one map: `uv run --no-project --with shapely --with numpy --with jsonschema python tools/street/test_roads.py [i,j ...]`."""
import collections, glob, json, os, sys, unittest

import numpy as np
import shapely

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [HERE]
import schema  # noqa: E402

X0, Z0, SIDE = -4352, -2304, 256
ONLY = {tuple(map(int, a.split(','))) for a in sys.argv[1:] if ',' in a}
sys.argv = [a for a in sys.argv if ',' not in a]


def files():
    for f in sorted(glob.glob(os.path.join(ROOT, 'data', 'detail', 'roads', '*.json'))):
        t = tuple(map(int, os.path.basename(f)[:-5].split('_')))
        if not ONLY or t in ONLY:
            yield t, json.load(open(f, encoding='utf-8'))


class Roads(unittest.TestCase):
    docs = dict(files())

    def each(self):
        return self.docs.items()

    def test_schema(self):
        for t, d in self.each():
            self.assertEqual(schema.errors(d, schema.ROADS), [])
            self.assertEqual(tuple(d['tile']), t)

    def test_one_map(self):
        """Areas of a level never overlap, and neighbours share each point of their common line."""
        for t, d in self.each():
            x0, z0 = X0 + t[0] * SIDE, Z0 + t[1] * SIDE
            box = shapely.box(x0, z0, x0 + SIDE, z0 + SIDE)
            levels = collections.defaultdict(list)
            for a in d['areas']:
                p = shapely.Polygon(a['ring'], a['holes'])
                self.assertTrue(p.is_valid, f'{a["id"]}: {shapely.is_valid_reason(p)}')
                self.assertTrue(box.covers(p), a['id'])
                levels[a.get('level', 0)].append((a['id'], p))
            for rows in levels.values():
                g = [p for _, p in rows]
                bad = shapely.coverage_invalid_edges(g)
                bad = [(rows[k][0], shapely.get_point(shapely.get_geometry(b, 0), 0).wkt) for k, b in enumerate(bad) if not shapely.is_empty(b)]
                self.assertEqual(bad, [], t)
                holes = [h for p in shapely.get_parts(shapely.coverage_union_all(g)) for h in p.interiors]
                cracks = [h.representative_point().wkt if hasattr(h, 'representative_point') else h.wkt[:60] for h in holes if shapely.Polygon(h).area / h.length < 0.02]
                self.assertEqual(cracks, [], t)

    def test_across_the_border(self):
        """Where both tiles have an area at their common border, each point of one is a point of the other."""
        def on(d, axis, line):
            """(points on the line, pieces of rings on it)"""
            pts, runs = set(), []
            for a in d['areas']:
                if a.get('level'):
                    continue
                for r in (a['ring'], *a['holes']):
                    for p, q in zip(r, r[1:] + r[:1]):
                        if abs(p[axis] - line) < 1e-6:
                            pts.add(p[1 - axis])
                            if abs(q[axis] - line) < 1e-6:
                                runs.append(sorted((p[1 - axis], q[1 - axis])))
            return pts, runs
        for (i, j), d in self.docs.items():
            for other, axis, line in (((i + 1, j), 0, X0 + (i + 1) * SIDE), ((i, j + 1), 1, Z0 + (j + 1) * SIDE)):
                if other in self.docs:
                    here, there = on(d, axis, line), on(self.docs[other], axis, line)
                    for (pts, _), (_, runs) in ((here, there), (there, here)):
                        bad = [p for p in pts if any(u + 1e-6 < p < v - 1e-6 for u, v in runs)]
                        self.assertEqual(bad, [], ((i, j), other))

    def test_edges_are_parts_of_the_rings(self):
        for t, d in self.each():
            pts = collections.defaultdict(set)
            for a in d['areas']:
                pts[a['id']] = {tuple(p) for r in (a['ring'], *a['holes']) for p in r}
            for e in d['edges']:
                for n in (e['a'], e['b']):
                    if n:
                        self.assertLessEqual({tuple(p) for p in e['pts']}, pts[n], (e['a'], e['b']))

    def test_no_points_too_near(self):
        for t, d in self.each():
            for a in d['areas']:
                r = np.array(a['ring'] + a['ring'][:1])
                self.assertGreaterEqual(np.hypot(*np.diff(r, axis=0).T).min(), 0.049, a['id'])

    def test_nothing_stands_on_the_road(self):
        for t, d in self.each():
            road = shapely.unary_union([shapely.Polygon(a['ring'], a['holes']) for a in d['areas'] if a['kind'] in ('carriage', 'driveway')])
            for q in d['things']:
                if q['kind'] not in ('manhole', 'drain', 'guardrail', 'railing'):
                    p = shapely.Point(q['x'], q['z'])
                    self.assertFalse(road.contains(p), q['id'])
            self.assertEqual(len({q['id'] for q in d['things']}), len(d['things']))


if __name__ == '__main__':
    unittest.main()
