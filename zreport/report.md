# Worker review for Kalkūnes iela 16

[Issue 274](https://github.com/edgarMeinart/Kalkune/issues/274) · [Average rig, web checks and films](../changelog/2026-12-29-zombie-avg.md)

![Live game on the left and the local build on the right, at 1.5 metres](../changelog/img/2026-12-29-zombie-avg/worker-game.webp)

The left half uses the live asset. The right half uses the local packed build in the same Godot yard, with the same camera and clock. The controller places the feet and the shader animates the body. The rifle remains in view. The camera in the Blender head shots instead follows the head joint.

![Old body in the top row and revised body below](../changelog/img/2026-12-29-zombie-avg/avg_worker.webp)

## Changes after the first Blender preview

1. The shirt follows the lower shoulder line and a narrower arm. A second fit pass keeps the underarm under the sleeve as it bends. The bib, knees, seat and ankle hems have different wear patterns. The jaw is partly open. The neck and head pull into the bite without another bone.
2. Short hair grows in tapered bundles with triangular sections, a buried root, fine lengthwise streaks and a split tip. The roots also drive the colour of the scalp. A height correction now carries both together. The bundles follow the head alone so the hair leaves with the head.
3. The reduction keeps teeth, hands and the bearing surfaces under the heel and ball. The far level keeps a selection of complete tufts. The sole rolls about the ball and heel. The largest far heel gap in the first preview was 21.3 mm.

![Full light and the flashlight](../changelog/img/2026-12-29-zombie-avg/worker-light.webp)

## First eight clips

Each film shows the exported motion at 30 Hz from two directions. It plays in place. In the game the controller supplies forward travel. The average rig archive also includes the other 21 films.

| Clip | Seconds | Review point |
|---|---:|---|
| Idle1 | 3.000 | Weight settles left, head searches and fingers twitch |
| Walk1 | 1.100 | Limp with a longer left stance at 1.224 m/s |
| Walk2 | 1.100 | Low right clearance at 1.531 m/s |
| Walk3 | 1.000 | Left leg gives way, right knee lifts at 1.326 m/s |
| AttackR | 1.200 | Right wrist reaches farthest on frame 18 at 0.600 s |
| Bite | 1.333 | At the 0.620 s event the mouth is 0.428 mm from peak extension |
| HitChest | 0.467 | Chest recoils before head, elbows and wrists |
| Stagger | 1.200 | Backward catch step and folding recovery |

## Export checks

The preview passes `python3 blender/zombies/check.py --slice avg_worker`. All 53 joint names, skin order, parents and inverse bind matrices match the unpacked live rig. The largest measured rest discrepancy was 0.000002 mm and 0.000002°. Height is 1.803 m including the hair, rounded to the published 1.80 m. Radius stays 0.32 m. Each level has one primitive, one shared mask material and at most four weights per vertex. Albedo, tangent normal, ORM and glow each use 1024 × 1024 pixels. The complete average rig including the unchanged auxiliary binary uses 2440 of 3072 texture rows.

| Level | Triangles | Export vertices | Height in metres |
|---:|---:|---:|---:|
| 0 | 13873 | 11286 | 1.803 |
| 1 | 3403 | 2969 | 1.803 |
| 2 | 1077 | 1165 | 1.803 |

The table gives the largest horizontal motion of the lowest skinned vertex tracked into the next stance frame, in mm per 30 Hz frame. It includes boot flex. The test removes the travel of the character controller.

| Walk | Level 0 L / R | Level 1 L / R | Level 2 L / R | Minimum clearance across levels |
|---|---:|---:|---:|---:|
| Walk1 | 0.089 / 0.021 | 0.089 / 0.019 | 0.059 / 0.019 | 0.5 mm |
| Walk2 | 0.108 / 0.000 | 0.108 / 0.000 | 0.072 / 0.000 | 0.5 mm |
| Walk3 | 0.021 / 0.109 | 0.021 / 0.100 | 0.019 / 0.093 | 0.5 mm |

![Three levels of detail](../changelog/img/2026-12-29-zombie-avg/worker-levels.webp)

## Ground contact after the full export

The [six-look check](../changelog/2026-12-29-zombie-avg.md#ground-contact) includes the moment the suit rolls onto an elbow. It tests the whole close mesh against the floor, then the feet against the half-precision skinning matrices made by the Godot worker.

## Limits

The game uses a single pose texture for each crowd rig. The jaw opening is sculpted into the face. The individual tips of hair, teeth and fingers lose detail with distance. They do not have separate simulated motion. The worker shares the average skeleton with five other people. The assets stay in local builds and review archives pending owner review.
