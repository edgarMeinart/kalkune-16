"""Builds the vehicles that are made from numbers: data/glb/veh_<name>.glb (tools/pack_glb.sh veh_<name>.glb writes web/public/).

    blender -b -P blender/build_fleet.py -- mtz80                 the glb and the pictures blender/previews/veh_mtz80_*.png
    blender -b -P blender/build_fleet.py -- mtz80 look            only pictures, without the bake
    blender -b -P blender/build_fleet.py -- mtz80 look left fl    only these views (Kit.review)
    ... mtz80,gaz53 look                                          several in one Blender

blender/vehicles/<name>.py has `build(Kit)` and returns the kit with all parts; blender/vehicles/fleet_kit.py has the rest.
"""
import importlib, os, sys, traceback

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'vehicles'))
import fleet_kit

args = sys.argv[sys.argv.index('--') + 1:]
os.makedirs(fleet_kit.PREV, exist_ok=True)
look = args[1:2] == ['look']
failed = []
for name in args[0].split(','):
    try:
        kit = importlib.import_module(name).build(fleet_kit.Kit)
        kit.finish(bake=not look)
        kit.review([v for v in args[2:] if v != 'open'] or None, doors=0.9 if 'open' in args else 0.0)
        failed += [f'{name}: {f}' for f in kit.fail]
    except Exception:                    # the other vehicles of the list are built all the same
        traceback.print_exc()
        failed.append(name)
if failed:
    raise SystemExit('FAILED: ' + '; '.join(failed))
