"""All clips of the zombies that are not in zombies_<rig>.glb -> web/public/clips_<rig>.bin, one file for each skeleton (no Blender needed):

  python3 blender/build_clips.py <dir of the unpacked zombies_<rig>.glb> [rig ...]

The group `pulls` also needs the unpacked players in data/glb/players (blender/build_pulls.py says how).

A new group of clips is a module blender/zombies/<group>.py that stands in GROUPS below. It has
  make(d) -> {name: Clip}    the clips of the skeleton d.name (one of RIGS), {} for a skeleton that does not need them.
                             d.r = the skeleton (bones.Rig), d.skin = points of the skin, d.clip('Idle1') = a clip of the published file.
  SLOW = {names}             optional: loops and slow clips that need only 15 rows a second (an odd number of frames at 30)
  INFO = {name: {...}}       optional: what the game reads as body.info(name): hit (s of the contact), speed (m/s of the feet)
A texture has 3072 rows at most (each graphics card takes 4096), and all clips of a skeleton share it: this script counts them and stops when there are too many.
"""
import os
import sys
import types

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
if 'bpy' not in sys.modules:
    try:
        import bpy     # noqa: F401
    except ImportError:         # the clips need only numpy
        sys.modules['bpy'] = types.ModuleType('bpy')

from zombies import climb, clipfile, crush, dodge, doors, heave, on_cars, pulls, walls     # noqa: E402
from zombies.check import read_clip     # noqa: E402
from zombies.glb import Glb     # noqa: E402
from zombies.rigfile import PUB, Skin, rig_of, tracks     # noqa: E402

GROUPS = (climb, doors, dodge, crush, pulls, walls, on_cars, heave)
RIGS = ('thin', 'avg', 'fat', 'fem', 'brute', 'siren', 'glutton')
MOST_ROWS = 3072
# Clips of zombies_<rig>.glb that no kind of this skeleton plays (game/zombies/kinds.gd, brain.gd, zombies.gd): they take no rows.
# `Bash` can go out when the page of Kalkune #190 is on main: until then the page plays it at a door.
NOBODY = {'LieFront', 'GetUpFront', 'DigOut'}
HUMAN_WALKS, RUNS = {'Walk1', 'Walk2', 'Walk3'}, {'Run1', 'Run2'}
BOSS = RUNS | {'Hide', 'Eat', 'AttackL'}
OUT = {'thin': HUMAN_WALKS | {'Scream'}, 'avg': RUNS | {'Scream'}, 'fem': {'SirenRun'},
       'fat': HUMAN_WALKS | RUNS | {'AttackL', 'Scream', 'Spit', 'Hide', 'Eat'},
       'brute': BOSS | HUMAN_WALKS | {'Scream', 'AttackBoth'}, 'glutton': BOSS | HUMAN_WALKS | {'Scream'}, 'siren': RUNS | {'Hide', 'Eat', 'Walk2'}}
SLOW = {'Idle1', 'Idle2', 'CrawlIdle', 'Hide', 'Eat', 'Weep'}        # 15 rows a second: the eye sees no difference


class Files:
    """What a group needs of the published file of a skeleton."""

    def __init__(self, d, name):
        self.name, self.g = name, Glb(os.path.join(d, f'zombies_{name}.glb'))
        self.r, self.node, self.R, self.T = rig_of(self.g)
        self.old = {a['name']: a for a in self.g.j['animations']}
        self.skin = Skin(self.g, self.r, ('siren_hair',))

    def clip(self, name):
        return read_clip(self.g, self.r, self.node, self.R, self.T, self.old[name])

    def tracks(self, c):
        return tracks(self.g, c, self.r, self.node, self.R, self.T)

    def frames(self, name):
        return round(max(self.g.array(s['input']).max() for s in self.old[name]['samplers']) * 30) + 1


def old_rows(d):
    out = NOBODY | OUT[d.name]
    return sum(-(-(d.frames(k) - 1) // (2 if k in SLOW else 1)) + 1 for k in d.old if k not in out)


def build(folder, only=()):
    for name in only or RIGS:
        d = Files(folder, name)
        clips, slow, info, of = {}, set(), {}, {}
        for group in GROUPS:
            made = group.make(d)
            both = set(made) & (set(clips) | set(d.old) - NOBODY - OUT[name])
            assert not both, f'{name}: two clips have the name {both}'
            clips.update(made)
            slow |= getattr(group, 'SLOW', set()) & set(made)
            info.update({k: v for k, v in getattr(group, 'INFO', {}).items() if k in made})
            of[group.__name__.split('.')[-1]] = made
        path = os.path.join(PUB, f'clips_{name}.bin')
        n = clipfile.write(path, d.r.bones, {k: d.tracks(c) for k, c in clips.items()}, slow, info, (NOBODY | OUT[name]) & set(d.old), SLOW & set(d.old))
        old = old_rows(d)
        total = old + sum(n.values())
        print(f'{name}: {total} of {MOST_ROWS} rows (published {old},', ', '.join(f'{k} {sum(n[c] for c in v)}' for k, v in of.items()) + f'), {os.path.getsize(path)} bytes')
        assert total <= MOST_ROWS, f'{name}: {total} rows'


if __name__ == '__main__':
    build(sys.argv[1], sys.argv[2:])
