"""The grounds that replace grass (blender/detail_drone_west.lay): python3 tools/test_drone_ground.py"""
import os
import sys
import unittest
from types import SimpleNamespace

import numpy as np

sys.path[:0] = [os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'blender')]
import detail_drone_west as west  # noqa: E402
import detail_street as ds  # noqa: E402


def hill(n=12, step=2.0):
    """A hilly lawn of n x n squares with its borders cut on the other diagonal now and then."""
    at = lambda i, k: (i * step, 0.3 * np.sin(i * 0.9) + 0.2 * np.cos(k * 1.3), k * step)
    V = np.array([at(i, k) for k in range(n + 1) for i in range(n + 1)], float)
    T = []
    for k in range(n):
        for i in range(n):
            a, b, c, d = (k * (n + 1) + i, k * (n + 1) + i + 1, (k + 1) * (n + 1) + i + 1, (k + 1) * (n + 1) + i)
            T += [(a, c, b), (a, d, c)] if (i + k) % 3 else [(a, d, b), (b, d, c)]
    G = ds.Ground(V, np.array(T), np.array([ds.GRASS] * len(T), object))
    R = SimpleNamespace(G=G, rect=(0.0, 0.0, n * step, n * step), cut=np.zeros(len(T), bool), tag=np.full(len(T), -2))
    return SimpleNamespace(R=R, solid=ds.Shape())


class Lay(unittest.TestCase):
    RINGS = [[(3.1, 2.7), (15.3, 4.9), (17.7, 13.1), (5.2, 11.4)], [(14.0, 9.0), (21.0, 10.0), (20.0, 19.5), (12.5, 18.0)]]

    def setUp(self):
        self.c = hill()
        west.lay(self.c, [(self.RINGS[0], west.GROUND['asphalt'][0], (0.15, 0.15, 0.14)), (self.RINGS[1], west.GROUND['dirt'][0], (0.3, 0.2, 0.1))])

    @staticmethod
    def size(P):
        P = np.array(P)[:, [0, 2]]
        return ds.area2([tuple(p) for p in P]) / 2

    def faces(self, mat=None):
        return [(m, [g['V'][i] for i in f]) for m, g in self.c.solid.by.items() for f in g['F'] if mat in (None, m)]

    def test_no_gap_and_no_overlap(self):
        G, cut = self.c.R.G, self.c.R.cut
        gone = sum(abs(self.size(G.V[t])) for t in G.T[cut])
        self.assertAlmostEqual(sum(abs(self.size(P)) for _, P in self.faces()), gone, places=3)
        signs = {np.sign(round(self.size(P), 9)) for _, P in self.faces()} - {0.0}
        self.assertEqual(len(signs), 1)                          # all look up

    def test_the_first_ground_wins(self):
        first = sum(abs(self.size(P)) for _, P in self.faces(west.GROUND['asphalt'][0]))
        self.assertAlmostEqual(first, abs(ds.area2(self.RINGS[0])) / 2, places=2)
        both = first + sum(abs(self.size(P)) for _, P in self.faces(west.GROUND['dirt'][0]))
        self.assertLess(both, abs(ds.area2(self.RINGS[0])) / 2 + abs(ds.area2(self.RINGS[1])) / 2 - 1.0)

    def test_it_lies_on_the_old_planes(self):
        for _, P in self.faces():
            for x, y, z in P:
                self.assertLess(min(abs(self.c.R.G.heights(x, z) - y)), 1e-6)


if __name__ == '__main__':
    unittest.main()
