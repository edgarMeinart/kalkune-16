#!/usr/bin/env python3
"""The gardens by rule (tools/street/gardens.py): python3 tools/test_gardens.py"""
import glob
import json
import math
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
from geo import inside  # noqa: E402

DETAIL = os.path.join(ROOT, 'data', 'detail')
read = lambda *p: json.load(open(os.path.join(ROOT, *p), encoding='utf-8'))


def on(x, z, p, q, half):
    """The point is on the carriageway from p to q; beyond its end there is none."""
    dx, dz = q[0] - p[0], q[1] - p[1]
    n = math.hypot(dx, dz) or 1.0
    return 0 < (x - p[0]) * dx / n + (z - p[1]) * dz / n < n and abs((x - p[0]) * dz - (z - p[1]) * dx) / n < half


class Gardens(unittest.TestCase):
    def setUp(self):
        self.zones = [read('data', 'detail', 'gardens', os.path.basename(p)) for p in sorted(glob.glob(os.path.join(DETAIL, 'gardens', '*.json')))]
        self.town = read('data', 'town', 'town.json')

    def test_numbers_of_borders_are_unique(self):
        """A fence finds its line by the number: a number in two files would put one fence on the line of another town."""
        ids = [b['id'] for p in ('plots.json', 'plots_hand.json') for b in read('data', 'detail', p)['borders']] + [b['id'] for z in self.zones for b in z['borders']]
        self.assertEqual(len(ids), len(set(ids)))

    def test_no_fence_on_a_carriageway_or_in_a_water(self):
        roads = [(r['pts'], r['width'] / 2, min(p[0] for p in r['pts']) - 9, max(p[0] for p in r['pts']) + 9, min(p[1] for p in r['pts']) - 9, max(p[1] for p in r['pts']) + 9) for r in self.town['roads'] if r['cls'] != 'path']
        waters = [w['rings'][0] for w in self.town['water']]
        bad = []
        for z in self.zones:
            kinds = {f['id']: f['type'] for y in z['yards'] for f in y['fences']}
            for b in z['borders']:
                if kinds.get(b['id'], 'none') == 'none':
                    continue
                for (ax, az), (bx, bz) in zip(b['line'], b['line'][1:]):
                    x, y = (ax + bx) / 2, (az + bz) / 2
                    if any(inside(w, x, y) for w in waters) or any(x0 < x < x1 and z0 < y < z1 and any(on(x, y, p, q, half) for p, q in zip(pts, pts[1:])) for pts, half, x0, x1, z0, z1 in roads):
                        bad.append((b['id'], round(x, 1), round(y, 1)))
        self.assertEqual(bad, [])

    def test_gate_and_wicket_fit_in_their_fence(self):
        for z in self.zones:
            lines = {b['id']: sum(math.dist(p, q) for p, q in zip(b['line'], b['line'][1:])) for b in z['borders']}
            for y in z['yards']:
                for f in y['fences']:
                    at = [(f[k] * lines[f['id']], w) for k, w in (('gate', 3.2), ('wicket', 1.0)) if f[k] is not None]
                    self.assertTrue(all(w / 2 <= s <= lines[f['id']] - w / 2 for s, w in at), f)
                    self.assertTrue(len(at) < 2 or abs(at[0][0] - at[1][0]) >= 2.1, f)


if __name__ == '__main__':
    unittest.main()
