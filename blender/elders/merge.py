"""Packs the old people and adds them to web/public/chars_{m,f}.glb (python3 blender/elders/merge.py; no Blender needed). The
data of the other looks and of the clips does not change, and a second run replaces the old people."""
import json
import os
import struct
import subprocess
import sys

import numpy as np

if not __package__:
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from zombies.glb import Glb                  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CACHE = os.path.join(ROOT, 'data', 'glb', 'elders')
PUB = os.path.join(ROOT, 'web', 'public')
PACK = os.environ.get('GLTFPACK') or os.path.expanduser('~/.local/bin/gltfpack')
LOOKS = {'e8': 'f', 'e9': 'f', 'e10': 'm', 'e11': 'm'}         # in the order of the wire numbers 8 .. 11
NAMES = {'e8': 'Бабушка · платок', 'e9': 'Бабушка · пальто', 'e10': 'Дед · ватник', 'e11': 'Дед · борода'}
LISTS = ('bufferViews', 'accessors', 'images', 'textures', 'materials', 'meshes', 'nodes')
MESHES = lambda i: [('skin_' + i, 'skin'), ('head_' + i, 'head'), ('cloth_' + i, 'cloth'), ('eyes_' + i, 'eyes'), ('short_' + i, 'hair')]      # the names: actors.js


def unpack():
    """The body files without compression (bones and clips to read), in the cache."""
    os.makedirs(CACHE, exist_ok=True)
    for b in 'mf':
        out = os.path.join(CACHE, f'base_{b}.glb')
        if not os.path.exists(out):
            subprocess.run([PACK, '-i', os.path.join(PUB, f'chars_{b}.glb'), '-o', out, '-kn', '-km', '-ke', '-kv', '-noq', '-ac', '-af', '0'], check=True)


def linear(c):
    c = np.asarray(c, float)
    return np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4)


def raw(body, looks):
    """A GLB with the skeleton of the body file and the meshes of `looks`."""
    base = Glb(os.path.join(CACHE, f'base_{body}.glb'))
    names = [base.nodes[i]['name'] for i in base.j['skins'][0]['joints']]
    bones = [i for i, n in enumerate(base.nodes) if 'mesh' not in n]
    no = {b: k for k, b in enumerate(bones)}
    nodes = [{**{k: v for k, v in base.nodes[b].items() if k in ('name', 'translation', 'rotation', 'scale')},
              **({'children': c} if (c := [no[x] for x in base.nodes[b].get('children', ()) if x in no]) else {})} for b in bones]
    arm = next(i for i, n in enumerate(nodes) if n['name'] == 'armature')
    j = dict(asset=dict(version='2.0'), scene=0, scenes=[dict(nodes=[arm])], nodes=nodes, meshes=[], materials=[], textures=[], images=[],
             samplers=[dict(magFilter=9729, minFilter=9987)], accessors=[], bufferViews=[], skins=[], buffers=[])
    blob = bytearray()

    def view(b, target=None):
        while len(blob) % 4:
            blob.append(0)
        j['bufferViews'].append(dict(buffer=0, byteOffset=len(blob), byteLength=len(b), **({'target': target} if target else {})))
        blob.extend(b)
        return len(j['bufferViews']) - 1

    def acc(a, kind, comp, target=None):
        d = dict(bufferView=view(a.tobytes(), target), componentType=comp, count=len(a), type=kind)
        if kind == 'VEC3':
            d.update(min=a.min(0).tolist(), max=a.max(0).tolist())
        j['accessors'].append(d)
        return len(j['accessors']) - 1

    def tex(path):
        n = os.path.basename(path)[:-4]
        for k, i in enumerate(j['images']):
            if i['name'] == n:
                return k
        with open(path, 'rb') as f:
            j['images'].append(dict(name=n, mimeType='image/png', bufferView=view(f.read())))
        j['textures'].append(dict(source=len(j['images']) - 1, sampler=0))
        return len(j['textures']) - 1
    ibm = base.array(base.j['skins'][0]['inverseBindMatrices']).astype(np.float32)
    j['skins'].append(dict(joints=[no[i] for i in base.j['skins'][0]['joints']], inverseBindMatrices=acc(ibm, 'MAT4', 5126), name='armature'))
    for i in looks:
        with open(os.path.join(CACHE, f'{i}.json')) as f:
            info = json.load(f)
        d = np.load(os.path.join(CACHE, f'{i}_mesh.npz'))
        m = len(j['materials'])
        for sheet in 'AB':
            t = {k: dict(index=tex(os.path.join(CACHE, f'{i}{sheet}_{k}.png'))) for k in ('col', 'nrm', 'orm')}
            j['materials'].append(dict(name=f'elder_{i}{sheet}', doubleSided=True, normalTexture=t['nrm'], occlusionTexture=t['orm'],
                                       pbrMetallicRoughness=dict(baseColorTexture=t['col'], metallicFactor=0, metallicRoughnessTexture=t['orm'])))
        j['materials'].append(
            dict(name='hair_' + i, doubleSided=True, alphaMode='BLEND', pbrMetallicRoughness=dict(
                baseColorTexture=dict(index=tex(os.path.join(CACHE, 'hair.png'))), baseColorFactor=[*np.minimum(linear(info['hair']) * 1.25, 1).round(4).tolist(), 1], metallicFactor=0, roughnessFactor=.62)))
        order = [names.index(b) for b in info['bones']]
        for name, g in MESHES(i):
            p, n, uv, f, w = (d[f'{g}_{k}'] for k in ('p', 'n', 'uv', 'f', 'w'))
            w = np.array(w, float)
            W = np.zeros((len(w), len(names)))
            W[:, order] = w
            top = np.argsort(-W, 1)[:, :4]
            v = np.take_along_axis(W, top, 1)
            v = np.round(v / v.sum(1, keepdims=True) * 255)
            v[:, 0] += 255 - v.sum(1)
            top[v == 0] = 0
            yup = lambda a: np.stack([a[:, 0], a[:, 2], -a[:, 1]], 1).astype(np.float32)
            n = n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)
            at = dict(POSITION=acc(yup(p), 'VEC3', 5126, 34962), NORMAL=acc(yup(n), 'VEC3', 5126, 34962), TEXCOORD_0=acc(np.c_[uv[:, 0], 1 - uv[:, 1]].astype(np.float32), 'VEC2', 5126, 34962),
                      JOINTS_0=acc(top.astype(np.uint8), 'VEC4', 5121, 34962), WEIGHTS_0=acc(v.astype(np.uint8), 'VEC4', 5121, 34962), _FEATURE_ID_0=acc(np.zeros(len(p), np.float32), 'SCALAR', 5126, 34962))
            j['accessors'][at['WEIGHTS_0']]['normalized'] = True
            j['meshes'].append(dict(name=name, primitives=[dict(attributes=at, indices=acc(f.astype(np.uint32).ravel(), 'SCALAR', 5125, 34963), material=m + dict(cloth=1, hair=2).get(g, 0))]))
            nodes.append(dict(name=name, mesh=len(j['meshes']) - 1, skin=0))
            nodes[arm].setdefault('children', []).append(len(nodes) - 1)
    path = os.path.join(CACHE, f'elders_{body}.glb')
    write(path, j, blob, [dict(byteLength=len(blob))])
    return path


def write(path, j, blob, buffers):
    blob = bytes(blob) + b'\0' * (-len(blob) % 4)
    buffers[0]['byteLength'] = len(blob)
    j['buffers'] = buffers
    head = json.dumps(j, separators=(',', ':'), ensure_ascii=False).encode()
    head += b' ' * (-len(head) % 4)
    tmp = path + '.tmp'           # a new file: a snapshot of the tests can have a hard link to the old one
    with open(tmp, 'wb') as f:
        f.write(struct.pack('<4sII', b'glTF', 2, 28 + len(head) + len(blob)) + struct.pack('<I4s', len(head), b'JSON') + head + struct.pack('<I4s', len(blob), b'BIN\0') + blob)
    os.replace(tmp, path)


def views(g, images):
    """[(view, its bytes)] of a packed file: first the images, then the Meshopt streams (the layout that sharedTextures.js reads)."""
    out = []
    for i, v in enumerate(g.j['bufferViews']):
        s = v if i < images else v['extensions']['EXT_meshopt_compression']
        out.append((v, g.bin[s.get('byteOffset', 0):s.get('byteOffset', 0) + s['byteLength']]))
    return out


def add(body, looks):
    join(os.path.join(PUB, f'chars_{body}.glb'), pack(raw(body, looks)), 'elders')


def join(path, packed, key):
    """Adds the meshes and textures of `packed` behind those of the body file. The mark `key` in its extras tells where they begin: a second
    run replaces them."""
    g, e = Glb(path), Glb(packed)
    a, b = g.j, e.j
    arm = next(i for i, n in enumerate(a['nodes']) if n.get('name') == 'armature')
    old = views(g, len(a['images']))
    mark = a.get('extras', {}).get(key)
    if mark:                    # the file as it was before
        streams = len(a['images'])
        old = old[:mark['images']] + old[streams:streams + mark['bufferViews'] - mark['images']]
        for x in a['accessors']:
            x['bufferView'] += mark['images'] - streams
        a['nodes'][arm]['children'] = [c for c in a['nodes'][arm]['children'] if c < mark['nodes']]
        for k in LISTS[1:]:
            del a[k][mark[k]:]
    n = {**{k: len(a[k]) for k in LISTS}, 'bufferViews': len(old), 'fallback': mark['fallback'] if mark else a['buffers'][1]['byteLength']}
    a.setdefault('extras', {})[key] = n
    bones = lambda j: [j['nodes'][i]['name'] for i in j['skins'][0]['joints']]
    assert bones(a) == bones(b), 'the order of the bones differs'
    assert b['samplers'] == a['samplers'][:1], b['samplers']
    new = views(e, len(b['images']))
    n0, n1 = n['images'], len(b['images'])
    fb = -(-n['fallback'] // 16) * 16
    for v, _ in new[n1:]:
        v['byteOffset'] = v.get('byteOffset', 0) + fb
    blob, lst = bytearray(), []
    for i, (v, data) in enumerate(old[:n0] + new[:n1] + old[n0:] + new[n1:]):
        blob += b'\0' * (-len(blob) % (4 if i < n0 + n1 else 16))
        (v if i < n0 + n1 else v['extensions']['EXT_meshopt_compression'])['byteOffset'] = len(blob)
        blob += data
        lst.append(v)
    a['bufferViews'] = lst
    for x in a['accessors']:
        x['bufferView'] += n1
    for x in b['accessors']:
        x['bufferView'] += len(old)
    for i, x in enumerate(b['images']):
        x['bufferView'] = n0 + i
    for x in b['textures']:
        for q in (x, *x.get('extensions', {}).values()):
            if 'source' in q:
                q['source'] += n0
    for m in b['materials']:
        r = m['pbrMetallicRoughness']
        for q in (m.get('normalTexture'), m.get('occlusionTexture'), r.get('baseColorTexture'), r.get('metallicRoughnessTexture')):
            if q:
                q['index'] += n['textures']
    for m in b['meshes']:
        for p in m['primitives']:
            p['attributes'] = {k: i + n['accessors'] for k, i in p['attributes'].items()}
            p['indices'] += n['accessors']
            p['material'] += n['materials']
    nodes = [dict(name=x['name'], mesh=x['mesh'] + n['meshes'], skin=0) for x in b['nodes'] if 'mesh' in x]
    for k in LISTS[1:-1]:
        a[k] += b[k]
    a['nodes'][arm]['children'] += range(n['nodes'], n['nodes'] + len(nodes))
    a['nodes'] += nodes
    size = os.path.getsize(path)
    write(path, a, blob, [a['buffers'][0], dict(a['buffers'][1], byteLength=fb + b['buffers'][1]['byteLength'])])
    print(os.path.basename(path), f'{size / 1e6:.2f} -> {os.path.getsize(path) / 1e6:.2f} MB, {key}', f'{len(e.bin) / 1e6:.2f} MB', [x['name'] for x in nodes])


def pack(path):
    out = path[:-4] + '_packed.glb'
    subprocess.run([PACK, '-i', path, '-o', out, '-kn', '-km', '-ke', '-kv', '-noq', '-cc', '-ce', 'ext', '-tc', '-tp', '-tu', 'normal', '-tq', 'normal', '5', '-tq', 'color', '9'], check=True)
    return out


def main():
    unpack()
    for body in 'mf':
        add(body, [i for i, b in LOOKS.items() if b == body])
    path = os.path.join(PUB, 'chars_meta.json')
    with open(path, encoding='utf-8') as f:
        meta = json.load(f)
    meta['looks'] = [k for k in meta['looks'] if not k.get('own')] + [dict(body=b, name=NAMES[i], own=True, meshes=[n for n, _ in MESHES(i)]) for i, b in LOOKS.items()]
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(meta, f, ensure_ascii=False, indent=1)


if __name__ == '__main__':
    main()
