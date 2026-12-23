"""Inventory local screenshots without decoding or modifying them."""
import argparse
import hashlib
import json
from pathlib import Path


CLIENT = Path(__file__).resolve().parents[4]
FORMATS = {'.png', '.jpeg', '.jpg', '.webp', '.avif', '.bmp', '.tiff', '.tif'}


def sha256(path):
    digest = hashlib.sha256()
    with path.open('rb') as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def inventory(directory):
    files = []
    by_hash = {}
    by_number = {}
    for path in sorted(directory.iterdir()):
        if path.suffix.lower() not in FORMATS or not path.is_file():
            continue
        digest = sha256(path)
        files.append({'filename': path.name, 'sha256': digest})
        by_hash.setdefault(digest, []).append(path.name)
        if path.stem.isdecimal():
            by_number.setdefault(int(path.stem), []).append(path.name)

    numbers = sorted(by_number)
    return {
        'files': files,
        'duplicates': [names for names in by_hash.values() if len(names) > 1],
        'duplicate_numbers': [names for names in by_number.values() if len(names) > 1],
        'gaps': [[a + 1, b - 1] for a, b in zip(numbers, numbers[1:]) if b > a + 1],
    }


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', nargs='?', type=Path, default=CLIENT.parent / 'screenshots')
    args = parser.parse_args()
    try:
        print(json.dumps(inventory(args.directory), indent=2))
    except OSError as error:
        parser.error(str(error))
