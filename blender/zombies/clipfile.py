"""clips_<rig>.bin: the clips that come after the zombies were built, for the game Kalkune (web/src/zombieRig.js reads it).

A GLB needs 100 kB of names and numbers for 9 clips; this file has a short head and the poses: the turns of all bones as 4 numbers of 14 bits
and the place of the pelvis in 1/8192 m, each as the difference to the frame before, low bytes first and high bytes after them, deflated.
Head: u32 = its length, then JSON {bones, out: [clips of zombies_<rig>.glb that go out], slow: [those that need 15 rows a second],
clips: [{name, rows, fps, ...what the game wants to know}]}."""
import json
import struct
import zlib

import numpy as np

FPS, SLOW_FPS = 30, 15
TURN, PLACE = 8191, 8192


def numbers(turns, place, step):
    """[rows, bones * 4 + 3]"""
    a = np.concatenate([turns.reshape(len(turns), -1) * TURN, place * PLACE], 1)[::step]
    assert np.abs(a).max() < 32767, 'a pelvis is more than 4 m from its root'
    return np.round(a).astype(np.int32)


def write(path, bones, clips, slow=(), info=None, out=(), old_slow=()):
    """`clips` = {name: rigfile.tracks(...)}, `slow` = names that get 15 rows a second, `info` = {name: {hit: s, speed: m/s ...}}. Returns {name: rows}."""
    head, runs = [], []
    for name, c in clips.items():
        step = 2 if name in slow else 1
        assert (len(c[0]) - 1) % step == 0, f'{name}: a clip with 15 rows a second needs an odd number of frames, it has {len(c[0])}'
        a = numbers(*c, step)
        runs.append(np.diff(a, axis=0, prepend=0).astype('<i2').T.tobytes())
        head.append(dict(name=name, rows=len(a), fps=FPS // step, **(info or {}).get(name, {})))
    pairs = np.frombuffer(b''.join(runs), np.uint8).reshape(-1, 2)
    text = json.dumps(dict(bones=list(bones), out=sorted(out), slow=sorted(old_slow), clips=head), separators=(',', ':')).encode()
    with open(path, 'wb') as f:
        f.write(struct.pack('<I', len(text)) + text + zlib.compress(pairs.T.tobytes(), 9))
    return {h['name']: h['rows'] for h in head}
