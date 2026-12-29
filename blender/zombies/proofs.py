"""Combine review.py frames with Pillow and ffmpeg.

python3 blender/zombies/proofs.py avg_worker data/glb/zombies/old data/glb/zombies/final zreport
"""
import json
from fractions import Fraction
from pathlib import Path
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from zombies.motion import FPS
from zombies.rigfile import CACHE, PUB


def sheet(path, rows, labels):
    def size(p):
        with Image.open(p) as im:
            return im.size

    w = sum(size(f)[0] + 3 for f in rows[0]) + 13
    h = sum(size(row[0])[1] + 48 for row in rows) + 10
    im = Image.new('RGB', (w, h), (21, 27, 32))
    draw = ImageDraw.Draw(im)
    font = ImageFont.truetype('DejaVuSans-Bold.ttf', 17)
    y = 4
    for row, titles in zip(rows, labels):
        x = 8
        for j, (f, title) in enumerate(zip(row, titles)):
            with Image.open(f) as a:
                im.paste(a.convert('RGB'), (x, y + 39))
                draw.text((x + 10, y + 9), title, font=font, fill=(228, 185, 118) if j == 0 else (165, 179, 187))
                x += a.width + 3
        y += size(row[0])[1] + 48
    im.save(path)


def movie(folder, name, frames, path):
    count = min(60, max(24, frames))
    rate = str(Fraction(count * FPS, frames))
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-threads', '3', '-framerate', rate, '-i', str(folder / (name + '_%02d.png')),
                    '-frames:v', str(count), '-c:v', 'libx264', '-threads', '3', '-pix_fmt', 'yuv420p', '-crf', '15',
                    '-movflags', '+faststart', str(path)], check=True)


def build(look, old, new, dest, only=()):
    dest.mkdir(parents=True, exist_ok=True)
    titles = ('ORIGINAL', 'REVISED')
    if not only or 'body' in only:
        sheet(dest / 'before_after.png', [[f / f'view{i}.png' for i in range(4)] for f in (old, new)],
              [[a + '    /    FRONT', 'SIDE', 'BACK', 'HEAD    /    IDLE 01'] for a in titles])
        sheet(dest / 'levels.png', [[new / f'level{i}.png' for i in range(3)]], [['LEVEL 0', 'LEVEL 1', 'LEVEL 2']])
        sheet(dest / 'range.png', [[new / 'range0.png', new / 'range2.png']], [['1.5 m    /    LEVEL 0', '15 m    /    LEVEL 2']])
        sheet(dest / 'textures.png', [[Path(CACHE) / f'{look}_{t}.png' for t in ('col', 'nrm', 'orm')]],
              [['ALBEDO', 'TANGENT NORMAL', 'OCCLUSION    /    ROUGHNESS    /    METALLIC']])
    if tuple(only) == ('body',):
        return
    with open(Path(PUB) / 'zombies_meta.json') as f:
        rig = next(a['rig'] for a in json.load(f)['looks'] if a['id'] == look)
    with open(Path(CACHE) / f'slice_{rig}.json') as f:
        clips = json.load(f)['clips']
    for name, info in clips.items():
        if only and name not in only:
            continue
        out = {'AttackR': 'attack', 'HitChest': 'hit'}.get(name, name.lower())
        frames = round(info['dur'] * FPS)
        times = [i / (8 if info['loop'] else 7) * frames / FPS for i in range(8)]
        labels = [f'{t:.3f} s' for t in times]
        if 'hit' in info:
            labels[3] = 'HIT    %.3f s' % info['hit']
        sheet(dest / (out + '.png'), [[f / f'{name}-{i}.png' for i in range(8)] for f in (old, new)],
              [[a + '    /    ' + name.upper()] + labels[1:] for a in titles])
        movie(new, name, frames, dest / (out + '.mp4'))


if __name__ == '__main__':
    build(sys.argv[1], *map(Path, sys.argv[2:5]), sys.argv[5:])
