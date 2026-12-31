#!/usr/bin/env python3
"""Build a static alternative to each film and one portrait sheet for the local browser."""
import argparse
import json
from pathlib import Path
import subprocess as sp
import tempfile


def image(*args):
    sp.run(['magick', *map(str, args)], check=True)


def webp(destination, *args):
    for quality in (88, 84, 80, 76, 72, 68, 64, 60, 55, 50):
        image(*args, '-strip', '-quality', quality, '-define', 'webp:method=5', destination)
        size = destination.stat().st_size
        if 0 < size <= 295000:
            print(destination.name, quality, size, flush=True)
            return
    raise ValueError(f'{destination} exceeds the screenshot budget')


def plate(directory, output, portrait, selected):
    def frame(n):
        file = directory / f'{n:04d}.png'
        if not file.is_file():
            raise FileNotFoundError(file)
        return file

    meta = json.loads((directory / 'camera.json').read_text())
    width, height = meta['width'], meta['height']
    assert height * 4 == width * 5 and directory.name == meta['id']
    hit = meta['shots'][-1]['contact']
    views = selected.get('plate', [14, 54, 82, hit])
    assert len(views) == 4
    w = min(width // 2, 560)
    h = w * 5 // 4
    webp(output, 'montage', *map(frame, views), '-background', '#121819',
         '-tile', '2x2', '-geometry', f'{w}x{h}+1+1')

    # The crop is always in the original 4:5 ratio. The centre is expressed
    # as a fraction of each dimension so that a proof can use fewer pixels.
    n, x, y, fraction = selected['portrait']
    assert 0 < fraction <= 1 and 0 <= x <= 1 and 0 <= y <= 1
    pw = max(4, round(width * fraction / 4) * 4)
    ph = 5 * pw // 4
    left = min(width - pw, max(0, round(x * width - pw / 2)))
    top = min(height - ph, max(0, round(y * height - ph / 2)))
    image(frame(n), '-crop', f'{pw}x{ph}+{left}+{top}', '+repage', '-resize', '208x260', portrait)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('dest', type=Path)
    parser.add_argument('--selection', type=Path, default=Path('zreport/gallery-frames.json'))
    options = parser.parse_args()
    # The object order matches the portrait coordinates in the gallery.
    selection = json.loads(options.selection.read_text())
    assert len(selection) == 7 * 4
    folder = options.dest / 'plates'
    folder.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory() as work:
        portraits = []
        for name, selected in selection.items():
            assert name.replace('_', '').isalnum()
            portrait = Path(work) / (name + '.png')
            plate(options.source / name, folder / (name + '.webp'), portrait, selected)
            portraits.append(portrait)
        webp(options.dest / 'portraits.webp', 'montage', *portraits, '-tile', '7x4',
             '-geometry', '208x260+0+0', '-background', '#101719')


if __name__ == '__main__':
    main()
