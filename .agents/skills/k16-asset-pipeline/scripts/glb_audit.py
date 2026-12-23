#!/usr/bin/env python3
"""Measure packed GLBs and their embedded image buffer views without decoding them."""

import argparse
import hashlib
import json
from pathlib import Path
import struct
from collections import defaultdict


PUBLIC = Path(__file__).resolve().parents[4] / 'web' / 'public'
KTX2 = b'\xabKTX 20\xbb\r\n\x1a\n'


def embedded_images(data):
    magic, version, length, size, kind = struct.unpack_from('<4sIII4s', data)
    if (magic, version, length, kind) != (b'glTF', 2, len(data), b'JSON'):
        raise ValueError('invalid GLB 2 header')
    end = 20 + size
    doc = json.loads(data[20:end])
    if end == len(data):
        binary = memoryview(b'')
    else:
        size, kind = struct.unpack_from('<I4s', data, end)
        binary = memoryview(data)[end + 8:end + 8 + size]
        if kind != b'BIN\0' or len(binary) != size:
            raise ValueError('invalid BIN chunk')
    seen = set()
    for i, image in enumerate(doc.get('images', [])):
        if 'bufferView' not in image:
            continue
        view = doc['bufferViews'][image['bufferView']]
        if view['buffer'] != 0:
            continue
        start, length = view.get('byteOffset', 0), view['byteLength']
        if start < 0 or length <= 0 or start + length > len(binary):
            raise ValueError(f'image {i} outside BIN chunk')
        if (start, length) not in seen:
            seen.add((start, length))
            yield f"{i}:{image.get('name', '')}", binary[start:start + length]


def duplicates(groups):
    return sorted((dict(bytes=n, copies=refs) for (n, _), refs in groups.items() if len(refs) > 1),
                  key=lambda row: row['bytes'] * (len(row['copies']) - 1), reverse=True)


def audit(root):
    files, images = defaultdict(list), defaultdict(list)
    rows = []
    for path in sorted(root.rglob('*.glb')):
        name = path.relative_to(root).as_posix()
        data = path.read_bytes()
        files[len(data), hashlib.sha256(data).digest()].append(name)
        row = dict(path=name, glb_bytes=len(data), images=0, image_bytes=0, ktx2_bytes=0)
        try:
            for label, payload in embedded_images(data):
                images[len(payload), hashlib.sha256(payload).digest()].append(f'{name}#{label}')
                row['images'] += 1
                row['image_bytes'] += len(payload)
                if payload[:12] == KTX2:
                    row['ktx2_bytes'] += len(payload)
        except (ValueError, KeyError, IndexError, TypeError, struct.error) as error:
            raise ValueError(f'{path}: {error}') from error
        rows.append(row)
    if not rows:
        raise ValueError(f'no GLBs under {root}')
    totals = {k: sum(row[k] for row in rows) for k in ('glb_bytes', 'images', 'image_bytes', 'ktx2_bytes')}
    totals['glbs'] = len(rows)
    totals['duplicate_image_bytes'] = sum(n * (len(refs) - 1) for (n, _), refs in images.items())
    return dict(totals=totals, files=sorted(rows, key=lambda row: -row['glb_bytes']),
                duplicate_files=duplicates(files), duplicate_images=duplicates(images))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', nargs='?', type=Path, default=PUBLIC,
                        help='directory to scan recursively (default: this worktree’s web/public)')
    try:
        print(json.dumps(audit(parser.parse_args().root), separators=(',', ':')))
    except (OSError, ValueError) as error:
        parser.error(str(error))
