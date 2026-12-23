#!/usr/bin/env python3
"""Preserve shipped KTX2 maps and matching tints across local Blender exports.

Pass the unmodified shipped model, its clean local rebuild, a candidate packed by
the same toolchain and a new output path. Never write into any input. The output
must still pass visual review. Only this project's packed k16 layout is supported.
"""
import argparse
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import struct

MESHOPT = 'EXT_meshopt_compression'
BASIS = 'KHR_texture_basisu'


def require(test, message):
    if not test:
        raise ValueError(message)


def named(rows):
    names = {r['name']: r for r in rows}
    require(len(names) == len(rows) and all(names), 'Missing or duplicate names')
    return names


def payload(view):
    entry = view if view['buffer'] == 0 else view['extensions'][MESHOPT]
    require(entry['buffer'] == 0, 'Unknown buffer')
    return entry


class Pack:
    def __init__(self, path):
        self.path = path
        with path.open('rb') as f:
            magic, version, size, n, typ = struct.unpack('<4sIII4s', f.read(20))
            require((magic, version, size, typ) == (b'glTF', 2, path.stat().st_size, b'JSON'), 'Invalid GLB')
            self.doc = j = json.loads(f.read(n))
            length, typ = struct.unpack('<I4s', f.read(8))
            self.start = f.tell()
            require(length == size - self.start == j['buffers'][0]['byteLength'] and typ == b'BIN\0', 'Invalid BIN')
            require(set(j['extensionsUsed']) == {MESHOPT, BASIS}, 'Unsupported pack extensions')
            require(len(j['buffers']) == 2 and j['buffers'][1]['extensions'][MESHOPT]['fallback'], 'Unexpected buffers')
            self.images = named(j['images'])
            self.materials = named(j['materials'])
            self.names = {im['bufferView']: name for name, im in self.images.items()}
            require(len(self.names) == len(self.images) and all(i['mimeType'] == 'image/ktx2' for i in j['images']),
                    'Expected one view per KTX2 image')
            require(not (set(self.names) & {a['bufferView'] for a in j['accessors']}), 'An image view also carries geometry')
            self.blocks, self.headers = [], {}
            offset = 0
            for i, view in enumerate(j['bufferViews']):
                block = payload(view)
                require(block.get('byteOffset', 0) == offset, 'Gap, alias or overlap in BIN')
                require((i in self.names) == (view['buffer'] == 0), 'Unexpected uncompressed data')
                b = f.read(block['byteLength'])
                require(len(b) == block['byteLength'], 'Truncated view')
                self.blocks.append(sha256(b).hexdigest())
                if i in self.names:
                    require(b.startswith(b'\xabKTX 20\xbb\r\n\x1a\n'), 'Invalid KTX2 header')
                    dfd, ndfd = struct.unpack_from('<II', b, 48)
                    self.headers[self.names[i]] = (b[:48], b[dfd:dfd+ndfd])
                n = -len(b) % 4
                require(f.read(n) == bytes(n), 'Unexpected padding')
                offset += len(b) + n
            require(offset == length, 'Unaccounted bytes in BIN')

    def content(self, name):
        return self.blocks[self.images[name]['bufferView']]

    def signature(self, mat, ignore_tint=False):
        """Resolve local texture indices to stable names and sampler data."""
        record = deepcopy(self.materials[mat])
        if ignore_tint:
            record.get('extras', {}).pop('k16_tint', None)
        maps = set()
        for part in (record, record.get('pbrMetallicRoughness', {})):
            for key, value in part.items():
                if not key.endswith('Texture'):
                    continue
                tex = deepcopy(self.doc['textures'][value['index']])
                if 'sampler' in tex:
                    tex['sampler'] = self.doc['samplers'][tex['sampler']]
                basis = tex['extensions'][BASIS]
                image = self.doc['images'][basis['source']]['name']
                basis['source'] = image
                maps.add(image)
                value['index'] = tex
        return record, maps


def preserve(shipped, clean, candidate, out, skip_materials=(), skip_images=()):
    require(not out.exists(), f'Output exists: {out}')
    old, ref, new = (Pack(p) for p in (shipped, clean, candidate))
    require(old.images.keys() == ref.images.keys() and old.materials.keys() == ref.materials.keys(),
            'Clean rebuild does not match shipped image and material inventories')
    skip = set(skip_images)
    stable = {}
    for name in old.materials.keys() | new.materials.keys():
        if name in new.materials and name in old.materials and name not in skip_materials:
            if old.signature(name, True) == ref.signature(name, True) and ref.signature(name) == new.signature(name):
                stable[name] = new.signature(name)[1]
                continue
        for model in (old, ref, new):
            if name in model.materials:
                skip.update(model.signature(name)[1])
    eligible = {image for maps in stable.values() for image in maps if image not in skip
                and old.headers[image] == ref.headers[image] == new.headers[image]
                and new.content(image) == ref.content(image)}
    # Apply a tint only with its original source maps. One changed input leaves
    # every other material parameter and all vertex/index payloads untouched.
    doc = deepcopy(new.doc)
    tints = []
    for m in doc['materials']:
        name = m['name']
        if name not in stable or not stable[name] or not stable[name] <= eligible:
            continue
        tint = old.materials[name].get('extras', {}).get('k16_tint')
        current = m.get('extras', {}).get('k16_tint')
        if tint is not None and current is not None and current != tint:
            m['extras']['k16_tint'] = tint
            tints.append(name)

    offset, sources, expected = 0, [], []
    for i, v in enumerate(doc['bufferViews']):
        image = new.names.get(i)
        src, idx = (old, old.images[image]['bufferView']) if image in eligible else (new, i)
        b = payload(src.doc['bufferViews'][idx])
        size = b['byteLength']
        sources.append((src.path, src.start + b.get('byteOffset', 0), size))
        expected.append(src.blocks[idx])
        payload(v).update(byteOffset=offset, byteLength=size)
        offset += size + (-size % 4)
    doc['buffers'][0]['byteLength'] = offset
    js = json.dumps(doc, separators=(',', ':'), ensure_ascii=False, allow_nan=False).encode()
    js += b' ' * (-len(js) % 4)
    length = 28 + len(js) + offset
    with out.open('xb') as f:
        f.write(struct.pack('<4sIII4s', b'glTF', 2, length, len(js), b'JSON'))
        f.write(js)
        f.write(struct.pack('<I4s', offset, b'BIN\0'))
        for path, start, size in sources:
            with path.open('rb') as s:
                s.seek(start)
                f.write(s.read(size))
                f.write(bytes(-size % 4))
    check = Pack(out)
    require(check.doc == doc and check.blocks == expected, 'Output verification failed')
    return {'size': length, 'sha256': sha256(out.read_bytes()).hexdigest(),
            'reused': len(eligible), 'preserved_tints': tints,
            'candidate_maps': sorted(new.images.keys() - eligible),
            'checked_blocks': len(expected), 'geometry_bytes_equal': True}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('shipped', 'clean', 'candidate', 'output'):
        parser.add_argument(name, type=Path)
    parser.add_argument('--exclude-material', action='append', default=[])
    parser.add_argument('--exclude-image', action='append', default=[])
    args = parser.parse_args()
    print(json.dumps(preserve(args.shipped, args.clean, args.candidate, args.output, args.exclude_material,
                              args.exclude_image), indent=2))
