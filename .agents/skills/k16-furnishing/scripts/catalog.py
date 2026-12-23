#!/usr/bin/env python3
"""Check GPA4's prepared catalog and content-addressed geometry, read-only."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import re
import struct
import sys


CLIENT = Path(__file__).resolve().parents[4]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('gpa4', nargs='?', type=Path, default=CLIENT / '../../GPA4')
    root = parser.parse_args().gpa4.resolve() / 'public'
    catalog = json.loads((root / 'models/catalog.json').read_text())
    if not isinstance(catalog, dict) or not catalog:
        raise ValueError('empty or invalid catalog')
    files = {}
    first_options = set()
    options = 0
    for slot, entry in catalog.items():
        if not isinstance(entry, dict) or not isinstance(entry.get('options'), list) or not entry['options']:
            raise ValueError(f'{slot}: no options')
        for option in entry['options']:
            options += 1
            name = option['file']
            if not re.fullmatch(r'models/[0-9a-f]{20}\.bin', name):
                raise ValueError(f'{slot}: invalid path {name}')
            size = option['size']
            if len(size) != 3 or any(not isinstance(x, (int, float)) or not math.isfinite(x) or x <= 0 for x in size):
                raise ValueError(f'{slot}: invalid size')
            parts = option['parts']
            if not isinstance(parts, list) or not parts:
                raise ValueError(f'{slot}: no parts')
            layout = []
            for part in parts:
                v, i = part['vertices'], part['indices']
                if type(v) is not int or type(i) is not int or not 0 < v <= 65535 or i <= 0 or i % 3:
                    raise ValueError(f'{slot}: invalid part counts')
                layout.append((v, i))
            signature = (tuple(size), tuple(layout))
            if name in files and files[name] != signature:
                raise ValueError(f'{name}: inconsistent size or layout')
            files[name] = signature
        first_options.add(entry['options'][0]['file'])
    total = first_bytes = 0
    for name, (_, layout) in files.items():
        data = (root / name).read_bytes()
        if hashlib.sha256(data).hexdigest()[:20] != Path(name).stem:
            raise ValueError(f'{name}: digest mismatch')
        offset = 0
        for vertices, indices in layout:
            offset += vertices * 13 + vertices % 2
            end = offset + indices * 2
            if end > len(data):
                raise ValueError(f'{name}: truncated part')
            if max(struct.unpack_from(f'<{indices}H', data, offset)) >= vertices:
                raise ValueError(f'{name}: index out of bounds')
            offset = end
        if offset != len(data):
            raise ValueError(f'{name}: layout length mismatch')
        total += len(data)
        if name in first_options:
            first_bytes += len(data)
    print(json.dumps({
        'ok': True, 'slots': len(catalog), 'options': options,
        'unique_files': len(files), 'bytes': total,
        'first_option_files': len(first_options), 'first_option_bytes': first_bytes,
    }, sort_keys=True))


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(json.dumps({'ok': False, 'error': str(error)}, sort_keys=True), file=sys.stderr)
        sys.exit(1)
