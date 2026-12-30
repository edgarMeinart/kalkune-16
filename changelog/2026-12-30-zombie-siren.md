# Let the Siren look through the wet hair

[Kalkune issue 274](https://github.com/edgarMeinart/Kalkune/issues/274) · [Pull request #101](https://github.com/edgarMeinart/kalkune-16/pull/101)

The first version had a black curtain of hair over the entire face. Separating the wet fringe from the hair at the back exposes one eye first, then the torn cheek. The pale dress has darker folds, mud at the torn hem and a hole over the ribs.

The 2.12 m Siren runs with a long hooking reach, a tilted head and a short catch on one foot. In `Weep` the hands track her moving face, then one hand parts from it. The smaller screamer has a different rhythm. Each long lock belongs to the head, so the neck cut carries the whole fringe away.

![siren · Weep](img/2026-12-30-zombie-siren/motion.webp)

## Review

The [draft review release for #274](https://github.com/edgarMeinart/kalkune-16/releases) is available to repository editors. Its name is **Zombie realism · local owner review for Kalkune #274**. The archive `siren-review.zip` contains 31 separate 30 fps films and one continuous reel, 1,552 frames in total. The two views show the same motion at game speed. The game supplies forward travel. The archive includes the same-camera Godot comparisons and the check log. The raw and packed GLB files are in `siren-models.zip`.

`blender/zombies/looks.py` and `sculpt.py` separate the two groups of hair. `bake.py` retains wider locks at both distance changes. `locomotion.py` places the wrist against the hair. In `clips.py` the two arms trade the lead while she runs and the neck stays more upright through the deep sob.

## Ground contact

The closest point on the near mesh stayed between 0.50 and 1.49 mm above the floor through the 11 supported actions. The test takes the lowest point across the appearances on the same skeleton. It checks every exported frame, including the fingers and the backs of the boots. Only the emergence from the ground may start below it.

A second measurement used the packed meshes and half-precision matrices produced by the browser worker. Across 21 retained appearance and clip pairs with feet, the minimum boot clearance was 0.439 mm. The fastest slide of a planted sole during locomotion was 0.584 mm per frame.

## Hands and forearms

The fingers now curl toward the cheek and part to brush the hair instead of bending back from the palm. The hand opens to support the body when the Siren crawls. The upper row shows the gesture during `Weep` and the lower row shows the crawl.

The earlier pass is on the left and the final one on the right, with the same cameras in Blender.

![Hand positions before and after the change](img/2026-12-30-zombie-siren/hands.webp)

`motion.py` and `clips.py` set the fingers and the weight on each palm. After the body settles, `support.py` and `rigfile.py` solve the elbow and wrist again using the surface of the hand. `check.py` checks the direction of flexion on both hands in every clip. In 262 loaded hand samples across `Crawl`, `CrawlIdle` and `CrawlAttack`, the largest horizontal wrist drift was 0.0066 mm per frame. The closest point on the supporting hand stayed within 3.94 mm of the floor on the shared near skin.

## From flight to contact

The first pass held the knees up until the end of `Leap`. A point on the near mesh could move 1.56 m between its final frame and the first frame of `LeapLand`. The legs now extend before the arms finish their reach. `support.py` and `rigfile.py` match both ends of flight to the fitted landing pose. `check.py` verifies the joint rotations and the root at both ends.

The web build uses compressed geometry and half-precision matrices. The largest displacement across the two frames after compression was 0.0499 mm, measured across 16,178 vertices at all three levels. The separate client change synchronizes the loop with the physical jump. An older client can still enter the loop at a random time.

## Checks

The packed rig takes 2.00 MB. The web export reduces it to 1.82 MB. The camera was in the yard. The run saved 26 views, including daylight, night and the flashlight at 1.5, 3, 9, 15, 24 and 60 m. It compared both detail levels at each switch and applied the five loss bits through the game’s cut and stump code. No connection to a public game server was made.

`python3 blender/zombies/check.py --contract original.json siren` returned `OK 0`. The reference is a copy of the unchanged live `zombies_meta.json`. All 53 joints, their parents and their rest transforms match the original within tolerance. The rig uses 1116 of 3,072 rows with the existing binary clips. Each person has one material and four 1,024 px maps. At the near level, the largest measured horizontal step of a supporting sole is 0.3921 mm per frame. Minimum measured clearance in the gaits is 0.550 mm.

| Look | Height (m) | Radius (m) | Near triangles | Medium | Far |
|---|---:|---:|---:|---:|---:|
| siren | 2.12 | 0.4 | 14182 | 3998 | 1298 |

![Day, night and flashlight from 3 metres](img/2026-12-30-zombie-siren/siren-light.webp)

![Head, both forearms and both calves in the game](img/2026-12-30-zombie-siren/siren-cuts.webp)

## Comparisons

The second game comparison under each appearance shows both versions at 1.5 m on the road. The gun and HUD are hidden. The review archive includes three angles for each version, 6 extra views.

In the game the original is on the left. In Blender it is in the top row.

### `siren`

![Game comparison for siren](img/2026-12-30-zombie-siren/siren-game.webp)

![Same camera on the road, original and revised siren](img/2026-12-30-zombie-siren/siren-portrait.webp)

![Blender comparison for siren](img/2026-12-30-zombie-siren/siren.webp)

## Limits

The jaw opening stays fixed on a given body. The rig has no jaw bone. The lower levels simplify teeth, hair and individual fingers. In the yard the grass can hide the bottom of a foot. The cut test isolates the rendering path by applying the same loss bits as a hit. It does not test bullet ballistics. The combined size and 128-body benchmark apply to the complete seven-rig set. The live models stay unchanged pending owner review.
