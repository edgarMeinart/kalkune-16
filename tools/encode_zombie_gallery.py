#!/usr/bin/env python3
"""Turn a camera study from blender/zombies/gallery.py into a looping AVIF."""
import argparse
from fractions import Fraction
import json
from pathlib import Path
import subprocess as sp
import tempfile


def verify(file, meta):
    """Count decoded frames, including the final frame of the action."""
    probe = sp.check_output([
        'ffprobe', '-v', 'error', '-count_frames', '-select_streams', 'v',
        '-show_packets', '-show_entries',
        'stream=index,codec_name,width,height,nb_read_frames,duration,time_base,'
        'pix_fmt,color_range,color_space,color_transfer,color_primaries:packet=stream_index,pts,duration',
        '-of', 'json', file])
    # Some versions of ffprobe expose the primary still as stream 0.
    # Inspect the full sequence even if the cover is a separate stream.
    info = json.loads(probe)
    stream = max(info['streams'], key=lambda s: int(s.get('nb_read_frames', 0)))
    required = {'codec_name': 'av1', 'pix_fmt': 'yuv420p', 'color_range': 'tv',
                'color_space': 'bt709', 'color_primaries': 'bt709', 'color_transfer': 'iec61966-2-1',
                'width': meta['width'], 'height': meta['height']}
    for field, expected in required.items():
        if stream.get(field) != expected:
            raise ValueError(f'{file}: expected {field}={expected}, received {stream.get(field)}')
    if int(stream['nb_read_frames']) != meta['frames']:
        raise ValueError(f'{file}: incomplete animation')
    if abs(float(stream['duration']) - meta['frames'] / meta['fps']) >= .001:
        raise ValueError(f'{file}: animation duration changed')
    packets = [p for p in info['packets'] if p['stream_index'] == stream['index']]
    if len(packets) != meta['frames']:
        raise ValueError(f'{file}: packet count differs from the number of frames')
    tick = Fraction(stream['time_base']) * meta['fps']
    for index, packet in enumerate(packets):
        if packet['pts'] * tick != index or packet['duration'] * tick != 1:
            raise ValueError(f'{file}: wrong time or duration at frame {index}')
    details = sp.check_output(['avifdec', '-j', '2', '--info', file], stderr=sp.STDOUT, text=True)
    if 'infinite' not in details.lower():
        raise ValueError(f'{file}: expected an infinite loop')


def encode(src, dest, options):
    meta = json.loads((src / 'camera.json').read_text())
    name = meta['id']
    if name != src.name or not name.replace('_', '').isalnum():
        raise ValueError(f'{src}: wrong actor name in camera.json')
    fps = str(meta['fps'])
    file = dest / (name + '.avif')
    if not options.check:
        for n in range(meta['frames']):
            path = src / f'{n:04d}.png'
            if not path.is_file():
                raise FileNotFoundError(path)
        with tempfile.TemporaryDirectory(dir=dest) as tmp:
            out = Path(tmp) / file.name
            with sp.Popen([
                    'ffmpeg', '-v', 'error', '-xerror', '-threads', '3', '-framerate', fps,
                    '-start_number', '0', '-i', src / '%04d.png', '-frames:v', str(meta['frames']),
                    '-vf', 'scale=out_color_matrix=bt709:out_range=tv,format=yuv420p',
                    '-f', 'yuv4mpegpipe', '-'], stdout=sp.PIPE) as pipe:
                sp.run([
                    'avifenc', '-c', 'aom', '-j', str(options.jobs),
                    '-q', str(options.quality), '-s', str(options.speed), '-k', fps,
                    '--timescale', fps, '--duration', '1', '--repetition-count', 'infinite',
                    '--cicp', '1/13/1', '--stdin', out], stdin=pipe.stdout, stdout=sp.DEVNULL, check=True)
                if pipe.wait() != 0:
                    raise RuntimeError(f'Cannot decode {name} PNGs')
            verify(out, meta)
            out.replace(file)
    else:
        verify(file, meta)
    print(f"{name} {meta['frames']} frames at {fps} fps, {file.stat().st_size} bytes", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('dest', type=Path)
    parser.add_argument('actors', nargs='*')
    parser.add_argument('--check', action='store_true')
    parser.add_argument('-j', '--jobs', type=int, default=4)
    parser.add_argument('-q', '--quality', type=int, default=68)
    parser.add_argument('-s', '--speed', type=int, default=2)
    options = parser.parse_args()
    options.dest.mkdir(exist_ok=True, parents=True)
    names = options.actors or sorted(p.parent.name for p in options.source.glob('*/camera.json'))
    if not names:
        parser.error('No camera studies')
    for actor in names:
        encode(options.source / actor, options.dest, options)


if __name__ == '__main__':
    main()
