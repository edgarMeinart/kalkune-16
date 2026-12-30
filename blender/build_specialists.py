"""Build the eleven optional opponents outside the public directory.

BLENDER_USER_RESOURCES=$PWD/.blender-user blender -b --python-exit-code 1 \
    -P blender/build_specialists.py -- [look paint rig check pack] [role ...]
Use 'check' and 'pack' with Python outside Blender too. The full command
writes data/glb/specialists/pack. A partial build can inspect a single role.
"""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from zombies import check, paint, rigfile  # noqa: E402
from zombies.specialists import ROLES, layout, materials, perform  # noqa: E402

STAGES = ('look', 'paint', 'rig', 'check', 'pack')
DEST = Path(rigfile.RAW) / 'specialists'
PUBLIC = Path(rigfile.PUB)
PACK = DEST / 'pack'
# Same overrides as web/src/specialists.js in the Godot preview.
KEEP = {'gas': ('Spit', 'Run1'), 'vomit': ('Spit', 'Run1'),
        'incubus': ('Scream', 'Run1'), 'chainsawhead': ('Run1',)}


def animate(role, source, radius):
    def style(maker, clips):
        perform(role, maker, clips)

    clips, meshes = rigfile.animate(source, name=role, adjust=style, output=DEST)
    height = round(float(meshes['z_' + role][0]), 2)
    counts = [meshes['z_' + role + suffix][1] for suffix in ('', '_1', '_2')]
    row = dict(id=role, rig=role, kinds=[role], source=source, h=height, r=radius, tris=counts)
    print(role, 'uses', source, 'height', height, 'triangles', counts, len(clips), 'clips')
    (DEST / (role + '.json')).write_text(json.dumps(dict(look=row, clips=clips), indent=1) + '\n')


def verify(role, source, times):
    from build_clips import Files
    row = json.loads((DEST / (role + '.json')).read_text())
    d = Files(str(DEST), role)
    live = Files(str(Path(rigfile.RAW) / 'zombies-live'), source)
    check.skeleton(d, live, source, KEEP.get(role, ()))
    check.ok(row['clips'] == times, role, 'clip times')
    # Use the source budgets and contact phases. Each file has one appearance.
    spec = dict(row['look'], rig=source)
    check.check_motion(d, live, source, [spec], times)
    print('FAIL' if check.bad else 'OK', len(check.bad), role)
    if check.bad:
        raise SystemExit(1)


def pack(selected):
    subprocess.run([str(Path(rigfile.ROOT) / 'tools' / 'pack_glb.sh'), '--specialists', *selected], check=True)
    pack = dict(revision=1, looks=[], clips={})
    for role in ROLES:
        file = PACK / f'zombies_{role}.glb'
        row = DEST / (role + '.json')
        if not (file.is_file() and row.is_file()):
            continue
        data = json.loads(row.read_text())
        data['look']['sha256'] = hashlib.sha256(file.read_bytes()).hexdigest()
        pack['looks'].append(data['look'])
        pack['clips'][role] = data['clips']
    (PACK / 'specialists.json').write_text(json.dumps(pack, indent=1) + '\n')
    print(len(pack['looks']), 'of', len(ROLES), 'specialists in', PACK)


def main(args):
    wrong = set(args) - set(STAGES) - set(ROLES)
    if wrong:
        raise SystemExit(f'Unknown stage or specialist {wrong}')
    stages = set(args).intersection(STAGES) or set(STAGES)
    selected = [k for k in ROLES if k in args] or list(ROLES)
    if stages.intersection(('look', 'rig')) and not os.getenv('BLENDER_USER_RESOURCES'):
        raise SystemExit('Use the MPFB profile of this checkout')
    DEST.mkdir(parents=True, exist_ok=True)
    reference = json.loads((PUBLIC / 'zombies_meta.json').read_text())
    materials.register()
    for role in selected:
        source, outfit = ROLES[role]
        if 'look' in stages:
            import build_zombies
            from zombies import looks
            looks.LOOKS[role] = layout(role)
            build_zombies.build_look(role)
        if 'paint' in stages:
            paint.paint(role)
        if 'rig' in stages:
            rigfile.meshes(source, [role], cache_as=role)
            radius = next(look['r'] for look in reference['looks'] if look['id'] == outfit)
            animate(role, source, radius)
        if 'check' in stages:
            verify(role, source, reference['clips'][source])
    if 'pack' in stages:
        pack(selected)


if __name__ == '__main__':
    main(sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else sys.argv[1:])
