# The new zombies go into the game

[Kalkune #274](https://github.com/edgarMeinart/Kalkune/issues/274)

The owner said yes to the new zombies on 2026-12-31. `web/public/` has the files that the new game takes with `tools/models.mjs take`:

- the 7 models of the 17 looks of #96 to #102;
- the 11 models of the specialists of #103, with their looks and clips in the same `zombies_meta.json`;
- the 7 libraries `clips_<rig>.bin`, built again with `blender/build_clips.py` from the new models.

The libraries had to be new: a climb out of the ground ends in the first pose of `Idle1`, and the new `Idle1` was 28 to 78 cm away from the old one at a hand or the head. Now the gap is 0.0 cm for all 7 skeletons.

## Checks

- `make` or `numbers` of `build_climb.py`, `build_dodge.py`, `build_walls.py`, `build_cars.py` and `build_heave.py` gives exactly the tables that the game and the server have now.
- `check` of the same five scripts: no fault with the new models.
- `bun test` in `web/`: 140 tests pass.

No screenshots here: they are in the changelog of the game.
