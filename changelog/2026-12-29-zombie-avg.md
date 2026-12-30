# Six people on the average rig

[Kalkune issue 274](https://github.com/edgarMeinart/Kalkune/issues/274) · [Pull request #96](https://github.com/edgarMeinart/kalkune-16/pull/96)

The previous shoulder shape stretched the cloth out past the arm. The fabric now follows the shoulder, gathers below the waist and creases at the bent joints. Mud darkens the cuffs and the knees. Hair grows from scattered roots, with shorter locks round a receding hairline. The workman wears a bib, the man in the rust jacket has lost his jaw and the barefoot man holds his lips shut. An old suit hangs off a sloping shoulder. The striped walker protects his injured side. The crawler drags two different stumps.

There are three uneven walks, two runs, a catch step, a braced shove, a sweeping left and a two-handed strike. The head and neck take the bite forward. The chest starts the recoil. Elbows and fingertips catch up later. At the end of the prone and rising actions the body meets the next pose. The feet roll over contact patches on the actual boots. The new [worker report](../zreport/report.md) includes the measured contact and the first eight tracks.

![avg · Walk1](img/2026-12-29-zombie-avg/motion.webp)

## Review

The [draft review release](https://github.com/edgarMeinart/kalkune-16/releases/tag/untagged-dcc21398e7f54d70357d) is available to repository editors. The archive `avg-review.zip` contains 29 separate 30 fps films and one continuous reel, 1,392 frames in total. The two views show the same motion at game speed. The game supplies forward travel. The archive includes the same-camera Godot comparisons and the check log. The raw and packed GLB files are in `avg-models.zip`.

The shared code is in `blender/build_zombies.py` and `blender/zombies/`. The fit and wear are in `looks.py`, `sculpt.py`, `stage.py`, `bake.py` and `paint.py`. Motion and export are in `clips.py`, `walker.py`, `motion.py`, `locomotion.py`, `combat.py` and `rigfile.py`. The expanded `check.py` reads back the exported joints, surfaces and tracks. Use `review.py`, `proofs.py`, `reel.py`, `tools/zombie_reference.mjs` and `tools/zombie_review.mjs` for the comparisons. `web/public/LICENSE_zombies.txt` lists the sources.

## Ground contact

The closest point on the near mesh stayed between 0.50 and 1.85 mm above the floor through the 11 supported actions. The test takes the lowest point across the appearances on the same skeleton. It checks every exported frame, including the fingers and the backs of the boots. Only the emergence from the ground may start below it.

A second measurement used the packed meshes and half-precision matrices produced by the browser worker. Across 105 retained appearance and clip pairs with feet, the minimum boot clearance was 0.440 mm. The fastest slide of a planted sole during locomotion was 0.479 mm per frame.

The old roll could take the right arm over the shoulder and lift the whole body. In `clips.py` the elbow now braces before the shoulder turns. The feet take the load of a landing before the arms swing back. `support.py` uses joint rotations to fit the floor in the close mesh after the motion capture and IK passes. `rigfile.py` solves the resting poses before the transitions that use them. `check.py` checks the surface and the seams of the exported tracks.

The earlier pass is above, the revised one below. Both show the suit at frame 6 of `GetUpBack` in Blender.

![The elbow catches the body during the roll](img/2026-12-29-zombie-avg/brace.webp)

## Checks

The local web build used the packed rig (12.06 MB). The camera was in the yard. The run saved 156 views, including daylight, night and the flashlight at 1.5, 3, 9, 15, 24 and 60 m. It compared both detail levels at each switch and applied the five loss bits through the game’s cut and stump code. No connection to a public game server was made.

`python3 blender/zombies/check.py --contract original.json avg` returned `OK 0`. The reference is a copy of the unchanged live `zombies_meta.json`. All 53 joints, their parents and their rest transforms match the original within tolerance. The rig uses 2440 of 3,072 rows with the existing binary clips. Each person has one material and four 1,024 px maps. At the near level, the largest measured horizontal step of a supporting sole is 0.3967 mm per frame. Minimum measured clearance in the gaits is 0.550 mm.

| Look | Height (m) | Radius (m) | Near triangles | Medium | Far |
|---|---:|---:|---:|---:|---:|
| avg_worker | 1.8 | 0.32 | 13873 | 3403 | 1077 |
| avg_jacket | 1.79 | 0.32 | 13298 | 3431 | 1072 |
| avg_vest | 1.78 | 0.32 | 13927 | 3497 | 1098 |
| avg_suit | 1.83 | 0.32 | 13853 | 3404 | 1075 |
| avg_maimed | 1.79 | 0.32 | 13780 | 3458 | 1064 |
| avg_crawler | 1.82 | 0.32 | 13342 | 3472 | 1059 |

![Day, night and flashlight from 3 metres](img/2026-12-29-zombie-avg/worker-light.webp)

![Head, both forearms and both calves in the game](img/2026-12-29-zombie-avg/worker-cuts.webp)

## Comparisons

In the game the original is on the left. In Blender it is in the top row.

### `avg_worker`

![Game comparison for avg_worker](img/2026-12-29-zombie-avg/worker-game.webp)

![Blender comparison for avg_worker](img/2026-12-29-zombie-avg/avg_worker.webp)

### `avg_jacket`

![Game comparison for avg_jacket](img/2026-12-29-zombie-avg/avg_jacket-game.webp)

![Blender comparison for avg_jacket](img/2026-12-29-zombie-avg/avg_jacket.webp)

### `avg_vest`

![Game comparison for avg_vest](img/2026-12-29-zombie-avg/avg_vest-game.webp)

![Blender comparison for avg_vest](img/2026-12-29-zombie-avg/avg_vest.webp)

### `avg_suit`

![Game comparison for avg_suit](img/2026-12-29-zombie-avg/avg_suit-game.webp)

![Blender comparison for avg_suit](img/2026-12-29-zombie-avg/avg_suit.webp)

### `avg_maimed`

![Game comparison for avg_maimed](img/2026-12-29-zombie-avg/avg_maimed-game.webp)

![Blender comparison for avg_maimed](img/2026-12-29-zombie-avg/avg_maimed.webp)

### `avg_crawler`

![Game comparison for avg_crawler](img/2026-12-29-zombie-avg/avg_crawler-game.webp)

![Blender comparison for avg_crawler](img/2026-12-29-zombie-avg/avg_crawler.webp)

## Limits

The jaw opening stays fixed on a given body. The rig has no jaw bone. The lower levels simplify teeth, hair and individual fingers. In the yard the grass can hide the bottom of a foot. The cut test isolates the rendering path by applying the same loss bits as a hit. It does not test bullet ballistics. The combined size and 128-body benchmark apply to the complete seven-rig set. The live models stay unchanged pending owner review.
