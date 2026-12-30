# A walker, a runner and a screamer

[Kalkune issue 274](https://github.com/edgarMeinart/Kalkune/issues/274) · [Pull request #98](https://github.com/edgarMeinart/kalkune-16/pull/98)

The walker wears a striped blouse, a short torn skirt and brown shoes. Her head rests against the injured shoulder. The runner has a red top, ragged jeans and short black hair round the missing scalp. Her mouth is pressed shut. The screamer wears a torn gown. The gathers at the belt open into long pleats. Fine strands fall on either side of the torn mouth. In the first render the fringe hid both eyes. The new parting pulls one side away from the face and leaves a few loose strands.

In `Weep` the chest heaves twice. The second inhale catches, the wrists loosen and one hand drops as the head lifts. The next step of `SirenRun` lands late on the right, with a different arc of the arms and a smaller reach than the Siren’s. The two performances keep the same clip names.

![fem · SirenRun](img/2026-12-30-zombie-fem/motion.webp)

## Review

The [draft review release](https://github.com/edgarMeinart/kalkune-16/releases/tag/untagged-dcc21398e7f54d70357d) is available to repository editors. The archive `fem-review.zip` contains 31 separate 30 fps films and one continuous reel, 1,521 frames in total. The two views show the same motion at game speed. The game supplies forward travel. The archive includes the same-camera Godot comparisons and the check log. The raw and packed GLB files are in `fem-models.zip`.

`blender/zombies/looks.py` contains the three sets of proportions, clothing, wounds and hairstyle. The shared `sculpt.py` combs a parting into draped locks and shapes the gown. `clips.py` contains the two new performances.

## Ground contact

The closest point on the near mesh stayed between 0.50 and 1.13 mm above the floor through the 11 supported actions. The test takes the lowest point across the appearances on the same skeleton. It checks every exported frame, including the fingers and the backs of the boots. Only the emergence from the ground may start below it.

A second measurement used the packed meshes and half-precision matrices produced by the browser worker. Across 75 retained appearance and clip pairs with feet, the minimum boot clearance was 0.461 mm. The fastest slide of a planted sole during locomotion was 0.388 mm per frame.

## Checks

The local web build used the packed rig (6.26 MB). The camera was in the yard. The run saved 78 views, including daylight, night and the flashlight at 1.5, 3, 9, 15, 24 and 60 m. It compared both detail levels at each switch and applied the five loss bits through the game’s cut and stump code. No connection to a public game server was made.

`python3 blender/zombies/check.py --contract original.json fem` returned `OK 0`. The reference is a copy of the unchanged live `zombies_meta.json`. All 53 joints, their parents and their rest transforms match the original within tolerance. The rig uses 2762 of 3,072 rows with the existing binary clips. Each person has one material and four 1,024 px maps. At the near level, the largest measured horizontal step of a supporting sole is 0.3173 mm per frame. Minimum measured clearance in the gaits is 0.550 mm.

| Look | Height (m) | Radius (m) | Near triangles | Medium | Far |
|---|---:|---:|---:|---:|---:|
| fem_blouse | 1.7 | 0.28 | 12793 | 3454 | 1086 |
| fem_sport | 1.72 | 0.28 | 13468 | 3440 | 1069 |
| fem_scream | 1.7 | 0.28 | 12737 | 3496 | 1097 |

![Day, night and flashlight from 3 metres](img/2026-12-30-zombie-fem/fem_blouse-light.webp)

![Head, both forearms and both calves in the game](img/2026-12-30-zombie-fem/fem_blouse-cuts.webp)

## Comparisons

In the game the original is on the left. In Blender it is in the top row.

### `fem_blouse`

![Game comparison for fem_blouse](img/2026-12-30-zombie-fem/fem_blouse-game.webp)

![Blender comparison for fem_blouse](img/2026-12-30-zombie-fem/fem_blouse.webp)

### `fem_sport`

![Game comparison for fem_sport](img/2026-12-30-zombie-fem/fem_sport-game.webp)

![Blender comparison for fem_sport](img/2026-12-30-zombie-fem/fem_sport.webp)

### `fem_scream`

![Game comparison for fem_scream](img/2026-12-30-zombie-fem/fem_scream-game.webp)

![Blender comparison for fem_scream](img/2026-12-30-zombie-fem/fem_scream.webp)

## Limits

The jaw opening stays fixed on a given body. The rig has no jaw bone. The lower levels simplify teeth, hair and individual fingers. In the yard the grass can hide the bottom of a foot. The cut test isolates the rendering path by applying the same loss bits as a hit. It does not test bullet ballistics. The combined size and 128-body benchmark apply to the complete seven-rig set. The live models stay unchanged pending owner review.
