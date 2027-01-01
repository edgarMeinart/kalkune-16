#!/usr/bin/env python3
"""Checks the rules of the scenes of the zone Mid and of the spread of things: `python3 tools/test_drone_mid.py` (numpy, no Blender).

    spread    things in a row (islands, bales, bushes of a field) do not get nearly the same number (`mix01`)
    planes    each scene, built on a slope, has no two faces in one plane, and each of its parts has an area
    hits      what a player meets is a closed box with a volume"""
import os
import sys
from types import SimpleNamespace

import numpy as np

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sys.path[:0] = [os.path.join(ROOT, 'blender'), os.path.join(ROOT, 'tools')]
import detail_drone_mid as mid  # noqa: E402
import detail_street as ds  # noqa: E402


class Slope:
    def height(self, x, z):
        return 0.05 * np.asarray(x, float) + 0.3 * np.sin(np.asarray(z, float) / 7)


class River:
    def near(self, P):
        return dict(sd=P[:, 1] + 3.0, level=np.full(len(P), -0.6), half=np.full(len(P), 12.0))


def nowhere(P, gap):
    return np.zeros(len(P), bool)


def built(row):
    c = SimpleNamespace(tile=(0, 0), F=Slope(), R=SimpleNamespace(waters=River()), inst={}, trees=[], clear=[], wiped=[], own=set(), faults=[], keep=SimpleNamespace(points=[], house=nowhere, road=nowhere), soil=ds.Shape(), deco=ds.Shape(), col=ds.Shape())
    s = mid.Scene(c, row)
    mid.SCENES[row['scene']](s)
    s.done()
    return c


bad = []
for last in ('x', 'kind', 'gone'):
    v = np.array([ds.mix01('field', 3, n, last) for n in range(200)])
    step = float(np.abs(np.diff(v)).mean())                   # of independent numbers: 1/3
    if not 0.25 < step < 0.42 or not 0.24 < v.std() < 0.34:
        bad.append(f'spread of {last}: mean step {step:.2f}, deviation {v.std():.2f}')
for name in mid.SCENES:
    row = dict(scene=name, x=0.0, z=0.0, yaw=0.0)
    if name == 'pipes':
        row.update(line=[[-9, 0], [0, 0], [14, 3]], loop=1)
    c = built(row)
    bad += [f'{name}: {f}' for f in c.faults]
    if not any(c.deco.by.values()) or not c.keep.points:
        bad.append(f'{name}: nothing stands there, or it keeps no place free')
    for g in c.deco.by.values():
        V = np.asarray(g['V'], float)
        if not np.isfinite(V).all():
            bad.append(f'{name}: NaN')
    for g in c.col.by.values():
        for k in range(0, len(g['F']), 6):                    # six faces make a box
            P = np.array([g['V'][q] for f in g['F'][k:k + 6] for q in f])
            if np.linalg.matrix_rank(P - P.mean(0), 1e-4) < 3:
                bad.append(f'{name}: a flat box at {P.mean(0).round(1).tolist()}')
print(f'{len(mid.SCENES)} scenes, {len(bad)} faults')
for b in bad:
    print('FAULT', b)
sys.exit(bool(bad))
