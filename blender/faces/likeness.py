"""Finds the shape of a head from its portrait of the menu: the amounts of the MakeHuman targets and the camera, by least squares
over places that were read in the picture (90 x 90 px, x to the right, y down). Writes heads.json.

  python3 blender/faces/likeness.py [look ...]
"""
import json
import os
import sys

import numpy as np
from scipy.optimize import least_squares

if not __package__:
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from faces import base as B                                    # noqa: E402
from faces.looks import LOOKS                                  # noqa: E402

# left and right are those of the picture. jaw: (y, x left, x right) of the outline of the face; ear: (x out, y top, y bottom)
MARKS = {
    'y0': dict(eyes=((33, 42), (51.5, 42)), brow=((31.5, 38.5), (52, 38)), ala=((37, 54.5), (46.5, 54.5)), base=(41.5, 56), mouth=((33.5, 62), (50, 61.5)), slit=(41.5, 62), low=(42, 66.5),
               chin=(42.5, 73.5), jaw=((50, 26, 61), (56, 27.5, 60.5), (62, 29, 60), (68, 32.5, 56)), ears=((19, 36.5, 53), (70, 36.5, 54)), top=8, yaw=0),
    'y1': dict(eyes=((40.5, 34.3), (58, 35.8)), brow=((40.5, 29.5), (58, 30.5)), ala=((42.5, 45), (54.5, 45.5)), base=(48.5, 47), mouth=((39.5, 54.8), (56, 55.5)), slit=(48, 53.7), low=(48.5, 58.5),
               chin=(47.5, 69.5), jaw=((46, 25, 66.5), (52, 26, 65.5), (58, 28, 63.5), (64, 32, 58.5)), ears=((17, 36, 51), (70.5, 40, 55)), top=5, yaw=5),
    'y2': dict(eyes=((32, 42), (51, 39.7)), brow=((31, 37.5), (51.5, 35)), ala=((36.5, 53.5), (47, 52.5)), base=(42, 55), mouth=((35, 61.5), (50.5, 60)), slit=(43, 61), low=(43, 65.5),
               chin=(43, 74), jaw=((50, 23.5, 64), (56, 25.5, 63.5), (62, 28.5, 61.5), (68, 32, 56.5)), ears=((20, 38, 51), (71, 40, 57)), top=11, yaw=0),
    'y3': dict(eyes=((30, 39.7), (48.5, 41)), brow=((29, 34.5), (50, 36.5)), ala=((32, 51.5), (45, 52)), base=(38.5, 53.5), mouth=((29.5, 59.3), (47, 60)), slit=(38, 58), low=(38.5, 62.5),
               chin=(39, 72), jaw=((50, 20, 61), (56, 20.5, 60), (62, 23.5, 58), (67, 28, 54)), ears=((14, 39, 55), (69, 44, 59)), top=11, yaw=-5),
    'y4': dict(eyes=((32, 43), (49.5, 43)), brow=((31.5, 40), (50, 39.5)), ala=((35, 53.5), (46.5, 53.5)), base=(41, 55), mouth=((34, 61.7), (49.5, 61.2)), slit=(42, 60.5), low=(42, 64.5),
               chin=(42, 73), jaw=((50, 24.5, 63), (56, 25, 63), (62, 27.5, 61.5), (68, 31.5, 57)), ears=((19, 41.5, 56), (69, 40, 56)), top=14, yaw=0),
    'y10': dict(eyes=((31.5, 41.8), (50, 38.8)), brow=((30, 37), (50.5, 33.5)), ala=((36.5, 52), (48.5, 50.5)), base=(42.5, 53), mouth=((34, 61.7), (54, 57.8)), slit=(44, 59.3), low=(44.5, 64),
                chin=(45, 74.5), jaw=((50, 23, 66), (56, 25, 65.5), (62, 27.5, 64), (68, 31.5, 59.5)), ears=((19.5, 41, 58), (73, 35, 52)), top=9, yaw=2),
    'y12': dict(eyes=((40.8, 45.6), (57, 46.4)), brow=((40.5, 42), (57.5, 43.2)), ala=((43.5, 60), (54, 60.5)), base=(50, 63), mouth=((39, 67.7), (54.5, 67.5)), slit=(48, 67.5), low=(47.5, 71.5),
                chin=(47.5, 77.5), jaw=((56, 29, 61.5), (62, 30, 59.5), (68, 32.5, 57), (73, 37, 54.5)), ears=((16.5, 36, 53), (67, 46, 55)), top=10, yaw=15),
    'y5': dict(eyes=((31, 44.6), (48.8, 44.6)), brow=((30.5, 42), (49.5, 41)), ala=((35, 59), (45.5, 59)), base=(39.5, 61), mouth=((34, 65.8), (49, 64.7)), slit=(41.3, 65.4), low=(41.5, 70),
               chin=(42.5, 76), jaw=((50, 24.7, 61), (56, 26.5, 60.5), (62, 29, 59), (68, 33, 55.5)), ears=((19.5, 39, 53), (68, 38, 53)), top=11, yaw=-3),
    # the left eye of the picture is under the hair: the mirror of the other one
    'y6': dict(eyes=((34, 48), (52.8, 47.6)), brow=((34, 45), (53, 44.6)), ala=((38.5, 60.7), (48.5, 60.2)), base=(43.7, 62), mouth=((37.5, 68.8), (51, 67.9)), slit=(44, 68), low=(44.5, 71.8),
               chin=(45, 78.5), jaw=((56, 26, 64), (62, 28, 62.5), (68, 30.5, 60), (73, 34, 56)), ears=((21, 43, 57), (69, 43, 57)), top=15, yaw=0),
    'y7': dict(eyes=((32, 45), (50.3, 45)), brow=((30.5, 42.3), (51, 41.7)), ala=((35.5, 59), (46.5, 58.8)), base=(41, 61), mouth=((34.5, 65.7), (49.5, 65.2)), slit=(42, 65.3), low=(42, 69.7),
               chin=(43, 76), jaw=((50, 25, 62.3), (56, 27, 61.5), (62, 30, 60), (68, 34, 56)), ears=((22, 38, 51), (70.5, 36.5, 53)), top=9, yaw=-3),
}
TARGETS = ['head/head-scale-horiz-decr|incr', 'head/head-scale-vert-decr|incr', 'head/head-scale-depth-decr|incr', 'head/head-fat-decr|incr', 'head/head-oval', 'head/head-round', 'head/head-square',
           'head/head-rectangular', 'head/head-triangular', 'head/head-invertedtriangular', 'head/head-diamond', 'chin/chin-width-decr|incr', 'chin/chin-height-decr|incr', 'chin/chin-bones-decr|incr',
           'chin/chin-jaw-drop-decr|incr', 'chin/chin-prominent-decr|incr', 'cheek/*-cheek-volume-decr|incr', 'cheek/*-cheek-bones-decr|incr', 'forehead/forehead-scale-vert-decr|incr',
           'forehead/forehead-temple-decr|incr', 'nose/nose-scale-vert-decr|incr', 'nose/nose-scale-horiz-decr|incr', 'nose/nose-nostrils-width-decr|incr', 'nose/nose-trans-down|up', 'nose/nose-volume-decr|incr',
           'mouth/mouth-scale-horiz-decr|incr', 'mouth/mouth-trans-down|up', 'mouth/mouth-angles-down|up', 'mouth/mouth-lowerlip-volume-decr|incr', 'mouth/mouth-upperlip-volume-decr|incr',
           'mouth/mouth-lowerlip-height-decr|incr', 'mouth/mouth-upperlip-height-decr|incr', 'eyes/*-eye-trans-down|up', 'eyes/*-eye-trans-in|out', 'eyes/*-eye-scale-decr|incr', 'eyes/*-eye-height2-decr|incr',
           'eyebrows/eyebrows-trans-down|up', 'eyebrows/eyebrows-angle-down|up', 'ears/*-ear-scale-decr|incr', 'ears/*-ear-trans-down|up', 'ears/*-ear-wing-decr|incr', 'ears/*-ear-scale-vert-decr|incr']


def camera(q, raw, up=0.0):
    """Pixels of points: yaw, pitch, roll (degrees), px in a metre, the middle; from 1.3 m. `up`: how much
    higher the eyes of the body are than those of the men."""
    yaw, pitch, roll, s, cx, cy = q
    p = raw - np.array([0, -.10, 1.66 + up])
    a, b, c = np.radians([yaw, pitch, roll])
    x, y, z = p[:, 0] * np.cos(a) - p[:, 1] * np.sin(a), p[:, 0] * np.sin(a) + p[:, 1] * np.cos(a), p[:, 2]
    y, z = y * np.cos(b) - z * np.sin(b), y * np.sin(b) + z * np.cos(b)
    x, z = x * np.cos(c) - z * np.sin(c), x * np.sin(c) + z * np.cos(c)
    d = s * 1.3 / (1.3 + y)
    return np.stack([cx + x * d, cy - z * d], 1)


class Fit:
    def __init__(self, body='m'):
        self.h = B.Human(body)
        raw, up = self.h.raw, self.h.up
        self.eyes, self.brows = B.proxy('low-poly', 'eyes'), B.proxy('eyebrow001', 'eyebrows')
        ear = np.zeros(len(raw), bool)
        i, d = B.target('ears/l-ear-trans-up')
        ear[i[np.linalg.norm(d, axis=1) > .012]] = True
        i, d = B.target('ears/r-ear-trans-up')
        ear[i[np.linalg.norm(d, axis=1) > .012]] = True
        near = np.zeros(len(raw), bool)
        near[:B.BODY] = True
        body = near & (raw[:, 2] > 1.555 + up) & (raw[:, 1] < -.005)
        self.ear = [np.nonzero(near & ear & (raw[:, 0] * s > 0))[0] for s in (-1, 1)]
        # the skin of the face in front of the ears and over the jaw, without the neck
        jaw = raw[:, 2] > 1.565 + up + np.clip(raw[:, 1] + .13, 0, 1) * .55
        soft = np.zeros(len(raw), bool)
        for s in 'lr':
            soft[B.target(f'ears/{s}-ear-trans-up')[0]] = True
        self.face = np.nonzero(body & jaw & ~soft)[0]
        mir = lambda v: int(np.argmin(np.linalg.norm(raw[:B.BODY] - raw[v] * (-1, 1, 1), axis=1)))
        self.pair = dict(ala=(mir(11753), 11753), mouth=(mir(7128), 7128))
        self.D = []
        for n in TARGETS:
            for sign in ((1, -1) if '|' in n else (1,)):
                m = np.zeros_like(raw)
                for f, a in B.names(n, sign):
                    i, d = B.target(f)
                    m[i] += d * a
                self.D.append(m)
        self.n, self.D = len(TARGETS), np.array(self.D)
        self.slot = []
        k = 0
        for n in TARGETS:
            two = '|' in n
            self.slot.append((k, k + 1 if two else None))
            k += 2 if two else 1

    def raw(self, w):
        c = np.zeros(len(self.D))
        for (a, b), x in zip(self.slot, w):
            if b is None:
                c[a] = max(x, 0)
            else:
                c[a], c[b] = max(x, 0), max(-x, 0)
        return self.h.raw + np.tensordot(c, self.D, 1)

    def points(self, raw):
        e = B.fit(self.eyes, raw)
        b = B.fit(self.brows, raw)
        half = lambda p, s: p[p[:, 0] * s > 0]
        P = [half(e, -1).mean(0), half(e, 1).mean(0), half(b, -1).mean(0), half(b, 1).mean(0)]
        P += [raw[i] for i in (*self.pair['ala'], *self.pair['mouth'], 474)]
        return np.array(P)

    def residual(self, x, m, lam):
        cam, w = x[:6], x[6:]
        raw = self.raw(w)
        q = camera(cam, self.points(raw), self.h.up)
        want = [*m['eyes'], *m['brow'], *m['ala'], *m['mouth'], m['slit']]
        k = np.array([2, 2, 1, 1, 1, 1, 1.4, 1.4, 1.2])[:, None]
        r = [((q - np.array(want)) * k).ravel()]
        f = camera(cam, raw[self.face], self.h.up)
        r.append(1.2 * np.array([f[np.abs(raw[self.face][:, 0]) < .02][:, 1].max() - m['chin'][1]]))
        r.append(np.array([camera(cam, raw[[5054]], self.h.up)[0, 0] - (m['base'][0])]) * .6)
        for y, a, b in m['jaw']:
            t = f[np.abs(f[:, 1] - y) < 2.2]
            r.append(.9 * np.array([t[:, 0].min() - a, t[:, 0].max() - b]) if len(t) else np.array([9., 9.]))
        for i, side, (xo, top, bot) in zip(self.ear, (-1, 1), m['ears']):
            g = camera(cam, raw[i], self.h.up)
            r.append(.45 * np.array([(g[:, 0] * side).max() - xo * side, g[:, 1].min() - top, g[:, 1].max() - bot]))
        hd = camera(cam, raw[:B.BODY][raw[:B.BODY, 2] > 1.75 + self.h.up], self.h.up)
        r.append(.4 * np.array([hd[:, 1].min() - m['top'] - 1.5]))
        r.append(lam * w)
        r.append(np.array([.25, .1, .05]) * (cam[:3] - (m['yaw'], 0, 0)))
        return np.concatenate(r)

    def solve(self, m, lam=2.4):
        x0 = np.r_[m['yaw'], 0, 0, 290, 42, 41, np.zeros(self.n)]
        lo = np.r_[-35, -25, -15, 200, 20, 20, [(-1 if b is not None else 0) - 1e-6 for _, b in self.slot]]
        hi = np.r_[35, 25, 15, 420, 65, 65, np.ones(self.n)]
        return least_squares(self.residual, x0, args=(m, lam), bounds=(lo, hi), x_scale=np.r_[5, 5, 5, 20, 3, 3, np.full(self.n, .3)], diff_step=1e-3, max_nfev=60)


def main(looks):
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'heads.json')
    heads = {}
    if os.path.exists(path):
        with open(path) as fp:
            heads = json.load(fp)
    fits = {}
    for i in looks:
        body = LOOKS[i].get('body', 'm')
        f = fits[body] = fits.get(body) or Fit(body)
        r = f.solve(MARKS[i])
        e = np.linalg.norm(r.fun[:18].reshape(-1, 2) / np.array([2, 2, 1, 1, 1, 1, 1.4, 1.4, 1.2])[:, None], axis=1)
        print(i, f'the places differ by {e.mean():.2f} px in the mean, {e.max():.2f} px at most')
        heads[i] = dict(camera=r.x[:6].round(3).tolist(), targets={n: round(float(w), 3) for n, w in zip(TARGETS, r.x[6:]) if abs(w) > .02})
    with open(path, 'w') as fp:
        json.dump(heads, fp, indent=1)


if __name__ == '__main__':
    main(sys.argv[1:] or list(MARKS))
