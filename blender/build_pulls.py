"""The half of the player when a zombie pulls him out of a car (Kalkune #186), and the ways of both bodies -> one JSON for the game:

  python3 blender/build_pulls.py <game/players/pulls.json of Kalkune>

It needs the unpacked files of the players in data/glb/players: `bun tools/unpack.mjs models/chars_m.glb ...` of Kalkune, for m and f, and
zombies_avg.glb in data/glb/zombies. The clips of the zombie are in the module blender/zombies/pulls.py (build_clips.py).
  out = m from the middle of the car to the place where he lies; fps = the rows of `ways`, `eyes` and `faces`
  ways[clip] = [[x, y, turn], ...]     the root of the body in the scene of pulls.py (m, degrees)
  eyes[body][clip], faces[clip]        his eyes and the face of the zombie in the scene, m
  clips[body][clip] = {rows, fps, q, p}      base64 of i16: the turns of `bones[body]` x 32767, the place of the pelvis x 8192
"""
import base64
import json
import os
import sys

import numpy as np

import build_clips as B
from zombies import pulls
from zombies.rigfile import tracks

STEP = 2


def pack(a, k):
    a = np.round(np.asarray(a) * k)
    assert np.abs(a).max() < 32768
    return base64.b64encode(a.astype('<i2').tobytes()).decode()


def main(path):
    d = B.Files(os.path.join(os.path.dirname(pulls.GAME), 'zombies'), 'avg')
    z = pulls.zombie(d.r, d.clip('Idle1'))
    short = lambda p: np.round(p, 3).tolist()
    out = dict(out=pulls.OUT, fps=30, ways={k: a.way() for k, a in z.items()}, faces={k: short(a.out('head', (0, -.09, .08))) for k, a in z.items()}, eyes={}, bones={}, clips={})
    for who in 'mf':
        p, v = pulls.people(who), pulls.victim(who, z)
        out['bones'][who] = list(p['r'].bones)
        out['clips'][who], out['eyes'][who] = {}, {}
        for name, a in v.items():
            out['ways'][name] = a.way()
            turns, place = tracks(p['g'], a.c, p['r'], p['node'], p['R'], p['T'])
            out['clips'][who][name] = dict(rows=len(turns[::STEP]), fps=30 // STEP, q=pack(turns[::STEP], 32767), p=pack(place[::STEP], 8192))
            out['eyes'][who][name] = short(a.out('head', (0, -.10, .09)))
    with open(path, 'w') as f:
        json.dump(out, f, separators=(',', ':'))
    print(path, os.path.getsize(path), 'bytes')


if __name__ == '__main__':
    main(sys.argv[1])
