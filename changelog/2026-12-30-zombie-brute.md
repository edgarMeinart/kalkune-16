# Bring both hands of the Brute down on the ground

[Kalkune issue 274](https://github.com/edgarMeinart/Kalkune/issues/274) · [Pull request #100](https://github.com/edgarMeinart/kalkune-16/pull/100)

The Brute has a broad right forearm, protruding knuckle bones, a close crop over one temple and exposed bone at the other. The fabric pulls over the heavy shoulder. There is still skin between the plates on either side of the right elbow. The head and the forearm can come off independently.

`BruteWalk` breaks the fall with the left foot. In `Charge` the shoulder drives forward while the elbow folds. In `Roar` the chest opens in two pulses. The first version of `Slam` missed the ground by half a metre. After a deeper squat, a step and an earlier downswing the right hand comes within 0.837 mm of the ground at frame 35 (hit at 1.16 s). The left hand is 0.638 mm above it at frame 36. These are measurements of the exported near mesh.

![brute · Slam](img/2026-12-30-zombie-brute/motion.webp)

## Review

The [draft review release for #274](https://github.com/edgarMeinart/kalkune-16/releases) is available to repository editors. Its name is **Zombie realism · local owner review for Kalkune #274**. The archive `brute-review.zip` contains 33 separate 30 fps films and one continuous reel, 1,648 frames in total. The two views show the same motion at game speed. The game supplies forward travel. The archive includes the same-camera Godot comparisons and the check log. The raw and packed GLB files are in `brute-models.zip`.

`blender/zombies/looks.py` shapes the body and its wounds. `clips.py` supplies the four boss actions and `check.py` now tests the time and height of each hand's contact.

## Ground contact

The closest point on the near mesh stayed between 0.50 and 1.16 mm above the floor through the 12 supported actions. The test takes the lowest point across the appearances on the same skeleton. It checks every exported frame, including the fingers and the backs of the boots. Only the emergence from the ground may start below it.

A second measurement used the packed meshes and half-precision matrices produced by the browser worker. Across 18 retained appearance and clip pairs with feet, the minimum boot clearance was 0.365 mm. The fastest slide of a planted sole during locomotion was 0.683 mm per frame.

## Hands and forearms

The fist closes under the bone plates. The knuckles arrive first. The open hand can still spread to catch the weight in a crawl. Both views show the same instant of the bash.

The earlier pass is on the left and the final one on the right, with the same cameras in Blender.

![Hand positions before and after the change](img/2026-12-30-zombie-brute/hands.webp)

`motion.py` and `clips.py` set the fingers and the weight on each palm. After the body settles, `support.py` and `rigfile.py` solve the elbow and wrist again using the surface of the hand. `check.py` checks the direction of flexion on both hands in every clip. In 262 loaded hand samples across `Crawl`, `CrawlIdle` and `CrawlAttack`, the largest horizontal wrist drift was 0.0115 mm per frame. The closest point on the supporting hand stayed within 2.96 mm of the floor on the shared near skin.

## From flight to contact

The first pass held the knees up until the end of `Leap`. A point on the near mesh could move 2.02 m between its final frame and the first frame of `LeapLand`. The legs now extend before the arms finish their reach. `support.py` and `rigfile.py` match both ends of flight to the fitted landing pose. `check.py` verifies the joint rotations and the root at both ends.

The web build uses compressed geometry and half-precision matrices. The largest displacement across the two frames after compression was 0.0266 mm, measured across 15,401 vertices at all three levels. The separate client change synchronizes the loop with the physical jump. An older client can still enter the loop at a random time.

## Checks

The packed rig takes 2.42 MB. The web export reduces it to 2.24 MB. The camera was in the yard. The run saved 26 views, including daylight, night and the flashlight at 1.5, 3, 9, 15, 24 and 60 m. It compared both detail levels at each switch and applied the five loss bits through the game’s cut and stump code. No connection to a public game server was made.

`python3 blender/zombies/check.py --contract original.json brute` returned `OK 0`. The reference is a copy of the unchanged live `zombies_meta.json`. All 53 joints, their parents and their rest transforms match the original within tolerance. The rig uses 1526 of 3,072 rows with the existing binary clips. Each person has one material and four 1,024 px maps. At the near level, the largest measured horizontal step of a supporting sole is 0.1849 mm per frame. Minimum measured clearance in the gaits is 0.550 mm.

| Look | Height (m) | Radius (m) | Near triangles | Medium | Far |
|---|---:|---:|---:|---:|---:|
| brute | 2.44 | 0.75 | 13891 | 4199 | 1290 |

![Day, night and flashlight from 3 metres](img/2026-12-30-zombie-brute/brute-light.webp)

![Head, both forearms and both calves in the game](img/2026-12-30-zombie-brute/brute-cuts.webp)

## Comparisons

The second game comparison under each appearance shows both versions at 1.5 m on the road. The gun and HUD are hidden. The review archive includes three angles for each version, 6 extra views.

In the game the original is on the left. In Blender it is in the top row.

### `brute`

![Game comparison for brute](img/2026-12-30-zombie-brute/brute-game.webp)

![Same camera on the road, original and revised brute](img/2026-12-30-zombie-brute/brute-portrait.webp)

![Blender comparison for brute](img/2026-12-30-zombie-brute/brute.webp)

## Limits

The jaw opening stays fixed on a given body. The rig has no jaw bone. The lower levels simplify teeth, hair and individual fingers. In the yard the grass can hide the bottom of a foot. The cut test isolates the rendering path by applying the same loss bits as a hit. It does not test bullet ballistics. The combined size and 128-body benchmark apply to the complete seven-rig set. The live models stay unchanged pending owner review.
