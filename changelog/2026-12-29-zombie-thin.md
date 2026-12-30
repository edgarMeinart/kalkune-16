# Two gaunt runners and a lurker

[Kalkune issue 274](https://github.com/edgarMeinart/Kalkune/issues/274) · [Pull request #97](https://github.com/edgarMeinart/kalkune-16/pull/97)

The rib cage stands out under a shallow breath. A short dark crop sweeps down the brow of one runner and a grey fringe sits low behind the ears of the other. The lurker keeps the mouth shut under a torn nose. The skin is taut along the spine. The three backs lean by different amounts. Light feet change support early, the right arm reaches out ahead and the chest twists hard against the hip turn. The head snaps back after impact.

![thin · Run2](img/2026-12-29-zombie-thin/motion.webp)

## Review

The [draft review release for #274](https://github.com/edgarMeinart/kalkune-16/releases) is available to repository editors. Its name is **Zombie realism · local owner review for Kalkune #274**. The archive `thin-review.zip` contains 29 separate 30 fps films and one continuous reel, 1,382 frames in total. The two views show the same motion at game speed. The game supplies forward travel. The archive includes the same-camera Godot comparisons and the check log. The raw and packed GLB files are in `thin-models.zip`.

The thin presets in `blender/zombies/looks.py` use the shared sculpt, texture and motion tools from the average rig. The game still selects two runners and one lurker on this skeleton.

## Ground contact

The closest point on the near mesh stayed between 0.50 and 1.13 mm above the floor through the 11 supported actions. The test takes the lowest point across the appearances on the same skeleton. It checks every exported frame, including the fingers and the backs of the boots. Only the emergence from the ground may start below it.

A second measurement used the packed meshes and half-precision matrices produced by the browser worker. Across 60 retained appearance and clip pairs with feet, the minimum boot clearance was 0.456 mm. The fastest slide of a planted sole during locomotion was 0.408 mm per frame.

## Hands and forearms

The narrow hand closes from the little finger inwards. It opens again to carry weight on a crawl. Both views show the same instant of the blow on the exposed-rib runner.

The earlier pass is on the left and the final one on the right, with the same cameras in Blender.

![Hand positions before and after the change](img/2026-12-29-zombie-thin/hands.webp)

`motion.py` and `clips.py` set the fingers and the weight on each palm. After the body settles, `support.py` and `rigfile.py` solve the elbow and wrist again using the surface of the hand. `check.py` checks the direction of flexion on both hands in every clip. In 262 loaded hand samples across `Crawl`, `CrawlIdle` and `CrawlAttack`, the largest horizontal wrist drift was 0.0100 mm per frame. The closest point on the supporting hand stayed within 1.00 mm of the floor on the shared near skin.

## From flight to contact

The lurker can attack from just 2.8 m. Its hands reach out earlier than on the long hop over a fence. The first pass held the knees up until the end of `Leap`. A point on the near mesh could move 1.28 m between its final frame and the first frame of `LeapLand`. The legs now extend before the arms finish their reach. `support.py` and `rigfile.py` match both ends of flight to the fitted landing pose. `check.py` verifies the joint rotations and the root at both ends.

The web build uses compressed geometry and half-precision matrices. The largest displacement across the two frames after compression was 0.0000 mm, measured across 37,998 vertices at all three levels. The separate client change synchronizes the loop with the physical jump. An older client can still enter the loop at a random time.

## Checks

The packed rig takes 5.64 MB. The web export reduces it to 5.21 MB. The camera was in the yard. The run saved 78 views, including daylight, night and the flashlight at 1.5, 3, 9, 15, 24 and 60 m. It compared both detail levels at each switch and applied the five loss bits through the game’s cut and stump code. No connection to a public game server was made.

`python3 blender/zombies/check.py --contract original.json thin` returned `OK 0`. The reference is a copy of the unchanged live `zombies_meta.json`. All 53 joints, their parents and their rest transforms match the original within tolerance. The rig uses 2154 of 3,072 rows with the existing binary clips. Each person has one material and four 1,024 px maps. At the near level, the largest measured horizontal step of a supporting sole is 0.1600 mm per frame. Minimum measured clearance in the gaits is 0.550 mm.

| Look | Height (m) | Radius (m) | Near triangles | Medium | Far |
|---|---:|---:|---:|---:|---:|
| thin_ribs | 1.79 | 0.28 | 13706 | 3499 | 1100 |
| thin_jaw | 1.8 | 0.28 | 13302 | 3436 | 1056 |
| thin_lurker | 1.79 | 0.28 | 12630 | 3499 | 1100 |

![Day, night and flashlight from 3 metres](img/2026-12-29-zombie-thin/thin_ribs-light.webp)

![Head, both forearms and both calves in the game](img/2026-12-29-zombie-thin/thin_ribs-cuts.webp)

## Comparisons

The second game comparison under each appearance shows both versions at 1.5 m on the road. The gun and HUD are hidden. The review archive includes three angles for each version, 18 extra views.

In the game the original is on the left. In Blender it is in the top row.

### `thin_ribs`

![Game comparison for thin_ribs](img/2026-12-29-zombie-thin/thin_ribs-game.webp)

![Same camera on the road, original and revised thin_ribs](img/2026-12-29-zombie-thin/thin_ribs-portrait.webp)

![Blender comparison for thin_ribs](img/2026-12-29-zombie-thin/thin_ribs.webp)

### `thin_jaw`

![Game comparison for thin_jaw](img/2026-12-29-zombie-thin/thin_jaw-game.webp)

![Same camera on the road, original and revised thin_jaw](img/2026-12-29-zombie-thin/thin_jaw-portrait.webp)

![Blender comparison for thin_jaw](img/2026-12-29-zombie-thin/thin_jaw.webp)

### `thin_lurker`

![Game comparison for thin_lurker](img/2026-12-29-zombie-thin/thin_lurker-game.webp)

![Same camera on the road, original and revised thin_lurker](img/2026-12-29-zombie-thin/thin_lurker-portrait.webp)

![Blender comparison for thin_lurker](img/2026-12-29-zombie-thin/thin_lurker.webp)

## Limits

The jaw opening stays fixed on a given body. The rig has no jaw bone. The lower levels simplify teeth, hair and individual fingers. In the yard the grass can hide the bottom of a foot. The cut test isolates the rendering path by applying the same loss bits as a hit. It does not test bullet ballistics. The combined size and 128-body benchmark apply to the complete seven-rig set. The live models stay unchanged pending owner review.
