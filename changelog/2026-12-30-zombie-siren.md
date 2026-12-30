# Let the Siren look through the wet hair

[Kalkune issue 274](https://github.com/edgarMeinart/Kalkune/issues/274) · [Pull request #101](https://github.com/edgarMeinart/kalkune-16/pull/101)

The first version had a black curtain of hair over the entire face. Separating the wet fringe from the hair at the back exposes one eye first, then the torn cheek. The pale dress has darker folds, mud at the torn hem and a hole over the ribs.

The 2.12 m Siren runs with a long hooking reach, a tilted head and a short catch on one foot. In `Weep` the hands track her moving face, then one hand parts from it. The smaller screamer has a different rhythm. Each long lock belongs to the head, so the neck cut carries the whole fringe away.

![siren · Weep](img/2026-12-30-zombie-siren/motion.webp)

## Review

The [draft review release](https://github.com/edgarMeinart/kalkune-16/releases/tag/untagged-dcc21398e7f54d70357d) is available to repository editors. The archive `siren-review.zip` contains 31 separate 30 fps films and one continuous reel, 1,552 frames in total. The two views show the same motion at game speed. The game supplies forward travel. The archive includes the same-camera Godot comparisons and the check log. The raw and packed GLB files are in `siren-models.zip`.

`blender/zombies/looks.py` and `sculpt.py` separate the two groups of hair. `bake.py` retains wider locks at both distance changes. `locomotion.py` places the wrist against the hair. In `clips.py` the two arms trade the lead while she runs and the neck stays more upright through the deep sob.

## Ground contact

The closest point on the near mesh stayed between 0.50 and 1.61 mm above the floor through the 11 supported actions. The test takes the lowest point across the appearances on the same skeleton. It checks every exported frame, including the fingers and the backs of the boots. Only the emergence from the ground may start below it.

A second measurement used the packed meshes and half-precision matrices produced by the browser worker. Across 21 retained appearance and clip pairs with feet, the minimum boot clearance was 0.439 mm. The fastest slide of a planted sole during locomotion was 0.584 mm per frame.

## Checks

The local web build used the packed rig (2.03 MB). The camera was in the yard. The run saved 26 views, including daylight, night and the flashlight at 1.5, 3, 9, 15, 24 and 60 m. It compared both detail levels at each switch and applied the five loss bits through the game’s cut and stump code. No connection to a public game server was made.

`python3 blender/zombies/check.py --contract original.json siren` returned `OK 0`. The reference is a copy of the unchanged live `zombies_meta.json`. All 53 joints, their parents and their rest transforms match the original within tolerance. The rig uses 1116 of 3,072 rows with the existing binary clips. Each person has one material and four 1,024 px maps. At the near level, the largest measured horizontal step of a supporting sole is 0.3921 mm per frame. Minimum measured clearance in the gaits is 0.550 mm.

| Look | Height (m) | Radius (m) | Near triangles | Medium | Far |
|---|---:|---:|---:|---:|---:|
| siren | 2.12 | 0.4 | 14182 | 3998 | 1298 |

![Day, night and flashlight from 3 metres](img/2026-12-30-zombie-siren/siren-light.webp)

![Head, both forearms and both calves in the game](img/2026-12-30-zombie-siren/siren-cuts.webp)

## Comparisons

In the game the original is on the left. In Blender it is in the top row.

### `siren`

![Game comparison for siren](img/2026-12-30-zombie-siren/siren-game.webp)

![Blender comparison for siren](img/2026-12-30-zombie-siren/siren.webp)

## Limits

The jaw opening stays fixed on a given body. The rig has no jaw bone. The lower levels simplify teeth, hair and individual fingers. In the yard the grass can hide the bottom of a foot. The cut test isolates the rendering path by applying the same loss bits as a hit. It does not test bullet ballistics. The combined size and 128-body benchmark apply to the complete seven-rig set. The live models stay unchanged pending owner review.
