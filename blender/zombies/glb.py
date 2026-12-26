"""Reads glTF files (skeleton and clips) and adds clips to a raw GLB, in numpy."""
import json
import os
import struct

import numpy as np

from . import quat as Q

TYPES = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4, 'MAT4': 16}
COMPS = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
# glTF (Y up, faces +Z) -> Blender (Z up, faces -Y) and back, as quaternions
UP = Q.axis((1, 0, 0), 90.0)
DOWN = Q.conj(UP)


class Glb:
    def __init__(self, path):
        with open(path, 'rb') as f:
            data = f.read()
        if data[:4] == b'glTF':
            n = struct.unpack('<I', data[12:16])[0]
            self.j = json.loads(data[20:20 + n])
            self.bin = data[28 + n:28 + n + struct.unpack('<I', data[20 + n:24 + n])[0]]
        else:
            self.j = json.loads(data)
            with open(os.path.join(os.path.dirname(path), self.j['buffers'][0]['uri']), 'rb') as f:
                self.bin = f.read()
        self.nodes = self.j['nodes']
        self.parent = {}
        for i, n in enumerate(self.nodes):
            for c in n.get('children', ()):
                self.parent[c] = i

    def array(self, i):
        a = self.j['accessors'][i]
        v = self.j['bufferViews'][a['bufferView']]
        k, t = TYPES[a['type']], COMPS[a['componentType']]
        off = v.get('byteOffset', 0) + a.get('byteOffset', 0)
        step = v.get('byteStride', 0)
        w = k * np.dtype(t).itemsize
        if step and step != w:
            raw = np.frombuffer(self.bin, np.uint8, step * (a['count'] - 1) + w, off)
            idx = np.arange(a['count'])[:, None] * step + np.arange(w)
            out = raw[idx].copy().view(t).reshape(a['count'], k)
        else:
            out = np.frombuffer(self.bin, t, a['count'] * k, off).reshape(a['count'], k)
        if a.get('normalized'):
            out = np.maximum(out / np.iinfo(t).max, -1.0)
        return out

    def order(self):
        """All nodes, parents first."""
        out, stack = [], [i for i in range(len(self.nodes)) if i not in self.parent]
        while stack:
            i = stack.pop()
            out.append(i)
            stack.extend(self.nodes[i].get('children', ()))
        return out

    def world(self, clip=None, times=None):
        """({node: rotation}, {node: place}) of the rest pose, or of the clip at `times` (arrays), Blender axes."""
        tracks = {}
        if clip is not None:
            for ch in clip['channels']:
                s = clip['samplers'][ch['sampler']]
                tracks[(ch['target']['node'], ch['target']['path'])] = (self.array(s['input'])[:, 0], self.array(s['output']))
        n = 1 if times is None else len(times)
        R, T = {}, {}
        for i in self.order():
            nd = self.nodes[i]
            q = np.array(nd.get('rotation', (0, 0, 0, 1)), float)[[3, 0, 1, 2]] * np.ones((n, 1))
            t = np.array(nd.get('translation', (0, 0, 0)), float) * np.ones((n, 1))
            if (i, 'rotation') in tracks:
                q = sample_q(*tracks[(i, 'rotation')], times)
            if (i, 'translation') in tracks:
                kt, kv = tracks[(i, 'translation')]
                t = np.stack([np.interp(times, kt, kv[:, k]) for k in range(3)], -1)
            p = self.parent.get(i)
            if p is None:
                R[i], T[i] = Q.mul(UP, q), Q.rot(UP, t)
            else:
                R[i], T[i] = Q.mul(R[p], q), T[p] + Q.rot(R[p], t)
        return R, T

    def add(self, arr, kind):
        """A new accessor for a float array."""
        arr = np.ascontiguousarray(arr, np.float32)
        self.bin = bytes(self.bin) + b'\0' * (-len(self.bin) % 4)
        self.extra = getattr(self, 'extra', [])
        off = len(self.bin) + sum(len(e) for e in self.extra)
        raw = arr.tobytes()
        self.extra.append(raw)
        self.j['bufferViews'].append(dict(buffer=0, byteOffset=off, byteLength=len(raw)))
        acc = dict(bufferView=len(self.j['bufferViews']) - 1, componentType=5126, count=len(arr), type=kind)
        if kind == 'SCALAR':
            acc.update(min=[float(arr.min())], max=[float(arr.max())])
        self.j['accessors'].append(acc)
        return len(self.j['accessors']) - 1

    def save(self, path):
        body = bytes(self.bin) + b''.join(getattr(self, 'extra', []))
        body += b'\0' * (-len(body) % 4)
        self.j['buffers'] = [dict(byteLength=len(body))]
        head = json.dumps(self.j, separators=(',', ':'), ensure_ascii=False).encode()
        head += b' ' * (-len(head) % 4)
        with open(path, 'wb') as f:
            f.write(struct.pack('<4sII', b'glTF', 2, 28 + len(head) + len(body)))
            f.write(struct.pack('<I4s', len(head), b'JSON') + head + struct.pack('<I4s', len(body), b'BIN\0') + body)


def sample_q(kt, kv, times):
    q = Q.steady(np.asarray(kv, float)[:, [3, 0, 1, 2]])
    i = np.clip(np.searchsorted(kt, times, 'right') - 1, 0, max(len(kt) - 2, 0))
    if len(kt) == 1:
        return np.repeat(q, len(times), 0)
    k = np.clip((times - kt[i]) / np.maximum(kt[i + 1] - kt[i], 1e-9), 0, 1)
    return Q.slerp(q[i], q[i + 1], k)
