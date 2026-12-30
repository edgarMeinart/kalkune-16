# Give the heavy walkers a rolling stride

[Kalkune issue 274](https://github.com/edgarMeinart/Kalkune/issues/274) · [Pull request #99](https://github.com/edgarMeinart/kalkune-16/pull/99)

Two heavy bodies share the wide stance and the new roll of the shoulders. The jersey is taut across the chest. Its bands sag over the waist and end at a torn hem. On the other body the skin bunches under the ribs and the low trousers leave a deep flank wound open. The first review exposed a square patch on the lip. The second version pulls the lip up over the incisors and leaves the other man's jaw set.

`BellyWalk` has a long transfer onto the right foot. The back turns late and the belly rises after the pelvis. `Spit` starts with two contractions, an intake of breath and a brief squeeze. Release is at 1.00 s. The Glutton's version tips the other way and holds its belly.

![fat · BellyWalk](img/2026-12-30-zombie-fat/motion.webp)

## Review

The [draft review release](https://github.com/edgarMeinart/kalkune-16/releases/tag/untagged-dcc21398e7f54d70357d) is available to repository editors. The archive `fat-review.zip` contains 31 separate 30 fps films and one continuous reel, 1,517 frames in total. The two views show the same motion at game speed. The game supplies forward travel. The archive includes the same-camera Godot comparisons and the check log. The raw and packed GLB files are in `fat-models.zip`.

`blender/zombies/sculpt.py` shapes the waist under the clothing. `paint.py` adds worn jersey bands. `looks.py` gives the two men different injuries and hair. `clips.py` makes both special actions.

## Ground contact

The closest point on the near mesh stayed between 0.50 and 1.57 mm above the floor through the 11 supported actions. The test takes the lowest point across the appearances on the same skeleton. It checks every exported frame, including the fingers and the backs of the boots. Only the emergence from the ground may start below it.

A second measurement used the packed meshes and half-precision matrices produced by the browser worker. Across 32 retained appearance and clip pairs with feet, the minimum boot clearance was 0.444 mm. The fastest slide of a planted sole during locomotion was 0.521 mm per frame.

## Checks

The local web build used the packed rig (4.10 MB). The camera was in the yard. The run saved 52 views, including daylight, night and the flashlight at 1.5, 3, 9, 15, 24 and 60 m. It compared both detail levels at each switch and applied the five loss bits through the game’s cut and stump code. No connection to a public game server was made.

`python3 blender/zombies/check.py --contract original.json fat` returned `OK 0`. The reference is a copy of the unchanged live `zombies_meta.json`. All 53 joints, their parents and their rest transforms match the original within tolerance. The rig uses 1186 of 3,072 rows with the existing binary clips. Each person has one material and four 1,024 px maps. At the near level, the largest measured horizontal step of a supporting sole is 0.3335 mm per frame. Minimum measured clearance in the gaits is 0.550 mm.

| Look | Height (m) | Radius (m) | Near triangles | Medium | Far |
|---|---:|---:|---:|---:|---:|
| fat_shirt | 1.78 | 0.46 | 13178 | 3443 | 1081 |
| fat_bare | 1.76 | 0.46 | 13779 | 3499 | 1100 |

![Day, night and flashlight from 3 metres](img/2026-12-30-zombie-fat/fat_shirt-light.webp)

![Head, both forearms and both calves in the game](img/2026-12-30-zombie-fat/fat_shirt-cuts.webp)

## Comparisons

In the game the original is on the left. In Blender it is in the top row.

### `fat_shirt`

![Game comparison for fat_shirt](img/2026-12-30-zombie-fat/fat_shirt-game.webp)

![Blender comparison for fat_shirt](img/2026-12-30-zombie-fat/fat_shirt.webp)

### `fat_bare`

![Game comparison for fat_bare](img/2026-12-30-zombie-fat/fat_bare-game.webp)

![Blender comparison for fat_bare](img/2026-12-30-zombie-fat/fat_bare.webp)

## Limits

The jaw opening stays fixed on a given body. The rig has no jaw bone. The lower levels simplify teeth, hair and individual fingers. In the yard the grass can hide the bottom of a foot. The cut test isolates the rendering path by applying the same loss bits as a hit. It does not test bullet ballistics. The combined size and 128-body benchmark apply to the complete seven-rig set. The live models stay unchanged pending owner review.
