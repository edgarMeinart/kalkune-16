"""Packs the people of the menu and adds them to the body files of web/public behind the old people (no Blender needed). The bones, the clips
and the other meshes do not change. The results go to data/glb/faces/out, not to web/public: the page of this repository is retired and
knows only 12 looks. The new game takes them (its `models/` and `models.lock.json`). chars_meta.json gets the numbers of the wire:
  0 .. 12   the looks of the menu, in the order of its portraits
  13        the grandfather in the quilted jacket: the server calls him 10
  14 .. 21  the people that the looks 0 .. 7 were before: those of the server keep their bodies
  `folk`    for each number of a person of the server his look; `mask` of a look: its bit in `_FEATURE_ID_0`, if it is not its number"""
import json
import os
import shutil

import numpy as np

from elders.merge import PUB, join, pack, write
from zombies.glb import Glb

from . import base as B, clothes
from .looks import LOOKS

OUT = os.path.join(B.CACHE, 'out')
# steps of a power of 2 (0.06 mm; 1/128 of a normal): the zeros at the end of the numbers are half of the download
DOWN = lambda a, k: (np.round(np.stack([a[:, 0], a[:, 2], -a[:, 1]], 1) * k) / k).astype(np.float32)


# published meshes with the colours of the portraits (a factor of the texture, linear): no new texture and no new points
TINTS = {'m': {'shoes01_y2': (.16, .17, .19)},
         'f': {'female_elegantsuit01_y5': (.80, .62, .50), 'bob02_y6': (.78, .50, .27), 'female_casualsuit01_y6': (.30, .27, .27), 'female_sportsuit01_y7': (.24, .22, .24)}}
JACKET = (.95, .42, .26)             # the quilted jacket of look 10: from olive to brown


def raw(body):
    """A GLB with the skeleton of the body file and the new meshes."""
    base, joints = B.published(body)['glb'], B.published(body)['joints']
    bones = [i for i, n in enumerate(base.nodes) if 'mesh' not in n]
    no = {b: k for k, b in enumerate(bones)}
    nodes = [{**{k: v for k, v in base.nodes[b].items() if k in ('name', 'translation', 'rotation', 'scale')},
              **({'children': c} if (c := [no[x] for x in base.nodes[b].get('children', ()) if x in no]) else {})} for b in bones]
    arm = next(i for i, n in enumerate(nodes) if n['name'] == 'armature')
    j = dict(asset=dict(version='2.0'), scene=0, scenes=[dict(nodes=[arm])], nodes=nodes, meshes=[], materials=[], textures=[], images=[],
             samplers=[dict(magFilter=9729, minFilter=9987)], accessors=[], bufferViews=[], skins=[], buffers=[])
    blob = bytearray()

    def view(b, target=None):
        blob.extend(b'\0' * (-len(blob) % 4))
        j['bufferViews'].append(dict(buffer=0, byteOffset=len(blob), byteLength=len(b), **({'target': target} if target else {})))
        blob.extend(b)
        return len(j['bufferViews']) - 1

    def acc(a, kind, comp, target=None, **more):
        d = dict(bufferView=view(a.tobytes(), target), componentType=comp, count=len(a), type=kind, **more)
        if kind == 'VEC3':
            d.update(min=a.min(0).tolist(), max=a.max(0).tolist())
        j['accessors'].append(d)
        return len(j['accessors']) - 1

    def tex(name):
        with open(os.path.join(B.CACHE, name + '.png'), 'rb') as f:
            j['images'].append(dict(name=name, mimeType='image/png', bufferView=view(f.read())))
        j['textures'].append(dict(source=len(j['images']) - 1, sampler=0))
        return dict(index=len(j['textures']) - 1)

    def material(name, **pbr):
        j['materials'].append(dict(name=name, doubleSided=True, pbrMetallicRoughness=dict(metallicFactor=0, **pbr)))
        return len(j['materials']) - 1

    def mesh(name, p, n, uv, f, w, mat):
        top = np.argsort(-w, 1)[:, :4]
        v = np.take_along_axis(w, top, 1)
        v = np.round(v / v.sum(1, keepdims=True) * 255)
        v[:, 0] += 255 - v.sum(1)
        top[v == 0] = 0
        at = dict(POSITION=acc(DOWN(p, 16384), 'VEC3', 5126, 34962), NORMAL=acc(DOWN(n, 128), 'VEC3', 5126, 34962), TEXCOORD_0=acc((np.round(uv * 4096) / 4096).astype(np.float32), 'VEC2', 5126, 34962),
                  JOINTS_0=acc(top.astype(np.uint8), 'VEC4', 5121, 34962), WEIGHTS_0=acc(v.astype(np.uint8), 'VEC4', 5121, 34962, normalized=True),
                  _FEATURE_ID_0=acc(np.zeros(len(p), np.float32), 'SCALAR', 5126, 34962))
        j['meshes'].append(dict(name=name, primitives=[dict(attributes=at, indices=acc(f.astype(np.uint32).ravel(), 'SCALAR', 5125, 34963), material=mat)]))
        nodes.append(dict(name=name, mesh=len(j['meshes']) - 1, skin=0))
        nodes[arm].setdefault('children', []).append(len(nodes) - 1)
    ibm = base.array(base.j['skins'][0]['inverseBindMatrices']).astype(np.float32)
    j['skins'].append(dict(joints=[no[i] for i in base.j['skins'][0]['joints']], inverseBindMatrices=acc(ibm, 'MAT4', 5126), name='armature'))
    flip = lambda uv: np.c_[uv[:, 0], 1 - uv[:, 1]]
    head = np.zeros(len(joints))
    head[joints.index('head')] = 1
    for i in (i for i, d in LOOKS.items() if d.get('body', 'm') == body):
        d = np.load(os.path.join(B.CACHE, f'{i}_mesh.npz'))
        mesh('skin_' + i, d['p'], d['n'], flip(d['uv']), d['f'], d['w'], material('face_' + i, baseColorTexture=tex(i + '_col'), metallicRoughnessTexture=tex(i + '_orm')))
        if 'h_p' not in d:
            continue
        k = material('hair_' + i, baseColorTexture=tex(i + '_hair'), roughnessFactor=.62)
        j['materials'][k]['alphaMode'] = 'BLEND'
        mesh('short_' + i, d['h_p'], d['h_n'], flip(d['h_uv']), d['h_f'], np.tile(head, (len(d['h_p']), 1)), k)
    if body == 'm':
        for name in clothes.SUITS:
            material(name, baseColorTexture=tex(name + '_col'), roughnessFactor=.8039)
        for name in ('cloth_y4', 'cloth_y10'):
            m = clothes.own(name)
            bit = next(d['bit'] for d in LOOKS.values() if name in d['suit'])
            f = m['f'] if bit is None else m['f'][~((m['m'][m['f']] >> bit) & 1).any(1)]
            used, f = np.unique(f, return_inverse=True)
            mesh(name, m['p'][used], m['n'][used], m['uv'][used], f.reshape(-1, 3), m['w'][used], 0)               # `dress` gives them their materials
    path = os.path.join(B.CACHE, f'faces_{body}.glb')
    write(path, j, blob, [dict(byteLength=len(blob))])
    return path


def dress(path):
    """The suits with other colours have the points of the suits that are there: a mesh of the same arrays with another material."""
    g = Glb(path)
    a = g.j
    node = {n.get('name'): n for n in a['nodes']}
    mat = {m['name']: i for i, m in enumerate(a['materials'])}
    arm = node['armature']
    jacket = json.loads(json.dumps(a['materials'][mat['elder_e10B']]))
    jacket['name'] = 'cloth_y10'
    jacket['pbrMetallicRoughness']['baseColorFactor'] = [*JACKET, 1]
    a['materials'].append(jacket)
    a['meshes'][node['cloth_y10']['mesh']]['primitives'][0]['material'] = len(a['materials']) - 1
    for name, (src,) in clothes.SUITS.items():
        p = a['meshes'][node[src]['mesh']]['primitives'][0]
        a['materials'][mat[name]]['normalTexture'] = dict(a['materials'][p['material']]['normalTexture'])
        if name in clothes.OWN:
            a['meshes'][node[name]['mesh']]['primitives'][0]['material'] = mat[name]
            continue
        a['meshes'].append(dict(primitives=[dict(p, material=mat[name])]))
        arm['children'].append(len(a['nodes']))
        a['nodes'].append(dict(name=name, mesh=len(a['meshes']) - 1, skin=0))
    write(path, a, g.bin, a['buffers'])


def dye(path, body):
    """Adds the meshes of TINTS: the same arrays with a material of another colour."""
    g = Glb(path)
    a = g.j
    arm = next(n for n in a['nodes'] if n.get('name') == 'armature')
    node = {n.get('name'): n for n in a['nodes']}
    for name, tint in TINTS[body].items():
        p = a['meshes'][node[name.rsplit('_', 1)[0]]['mesh']]['primitives'][0]
        m = json.loads(json.dumps(a['materials'][p['material']]))
        m['name'] += name[name.rindex('_'):]
        m['pbrMetallicRoughness']['baseColorFactor'] = [*tint, 1]
        a['materials'].append(m)
        a['meshes'].append(dict(primitives=[dict(p, material=len(a['materials']) - 1)]))
        arm['children'].append(len(a['nodes']))
        a['nodes'].append(dict(name=name, mesh=len(a['meshes']) - 1, skin=0))
    write(path, a, g.bin, a['buffers'])


def numbers(meta):
    """The looks by their number, from those of build_chars.py and build_elders.py."""
    old = meta['looks']
    new = {d['no']: dict(body=d.get('body', 'm'), name=d['name'], own=True, meshes=['skin_' + i, *([] if 'cap' in d else ['short_' + i]), *d['suit']], **({} if d['bit'] is None else {'mask': d['bit']})) for i, d in LOOKS.items()}
    looks = [new.get(i, old[min(i, 11)]) for i in range(13)] + [old[10]] + [dict(old[i], mask=i) for i in range(8)]
    meta['looks'], meta['folk'] = looks, [*range(14, 22), 8, 9, 13, 11]


def main():
    os.makedirs(OUT, exist_ok=True)
    m, f, info = (shutil.copy(os.path.join(PUB, n), OUT) for n in ('chars_m.glb', 'chars_f.glb', 'chars_meta.json'))
    for path, body in ((m, 'm'), (f, 'f')):
        join(path, pack(raw(body)), 'faces')
        if body == 'm':
            dress(path)
        dye(path, body)
    with open(info, encoding='utf-8') as fp:
        meta = json.load(fp)
    numbers(meta)
    with open(info, 'w', encoding='utf-8') as fp:
        json.dump(meta, fp, ensure_ascii=False, indent=1)
