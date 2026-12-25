#!/usr/bin/env python3
"""Rounds the normals and the texture coordinates of raw GLB files in place, before gltfpack (tools/pack_detail.sh).

The files of the detail layer keep their positions as floats: a border must equal that of the base tile bit by bit, so gltfpack
does not quantize (`-noq`). Normals in steps of 1/256 and texture coordinates in steps of 1/2048 (a quarter of a pixel of a
texture of 512) leave the low bytes of the floats empty: the packed file becomes smaller and nobody sees a difference.

    tools/round_glb.py a.glb [b.glb ...]"""
import json
import struct
import sys

import numpy as np

STEP = {'NORMAL': 256.0, 'TEXCOORD_0': 2048.0}


def rounded(path):
    data = bytearray(open(path, 'rb').read())
    size = struct.unpack_from('<I', data, 12)[0]
    js, start = json.loads(data[20:20 + size]), 20 + size + 8
    done = set()
    for mesh in js.get('meshes', []):
        for prim in mesh['primitives']:
            for name, step in STEP.items():
                a = prim['attributes'].get(name)
                if a is None or a in done:
                    continue
                done.add(a)
                acc = js['accessors'][a]
                view = js['bufferViews'][acc['bufferView']]
                n = {'VEC2': 2, 'VEC3': 3}[acc['type']]
                if acc['componentType'] != 5126 or view.get('byteStride', 4 * n) != 4 * n:
                    raise SystemExit(f'{path}: {name} is not a plain array of floats')
                v = np.frombuffer(data, np.float32, acc['count'] * n, start + view.get('byteOffset', 0) + acc.get('byteOffset', 0))
                v[:] = np.round(v * step) / step
    with open(path, 'wb') as f:
        f.write(data)


for p in sys.argv[1:]:
    rounded(p)
