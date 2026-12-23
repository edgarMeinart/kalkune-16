# The drives, trees and apartment blocks at Kalkūnes 16

[Pull request #61](https://github.com/edgarMeinart/kalkune-16/pull/61)

Views 7 and 17–18 set the parking edges, turns and walk beside 18. View 31
shows a different lane. The owner selected its cracked and patched finish
for these drives. Individual potholes, repairs and paint losses are estimates.

The asphalt, grass and walk share one ground mesh. The curb stones turn with
the road and have short, open joints. Five bays sit at the west end of 16.
Another row follows the drive toward 18. A tree that stood in a bay now
stands on the verge. The existing raised concrete ramp beside the pond
clears the new curb by 38 cm. It keeps its smoother grey finish.

A single 565,996-byte map locates the repairs, cracks, broken edges and worn
paint. The shader changes the colour, surface normals, roughness and pooling
of rain. The apparent depth adds no pits to the height field or collision
mesh. Explosions still cut the terrain.

![Dry asphalt in the drive beside 18](img/2026-12-23-exteriors/dry.webp)
![The same surface in rain](img/2026-12-23-exteriors/wet.webp)
![The drive from the Moskvich](img/2026-12-23-exteriors/driver2.webp)

## Matched game views

The left and right cameras share the same position, orientation and field
of view. The numbered views use the owner's photo numbers. The game keeps
the late October foliage and overcast light at 13:00. The original owner
photos remain outside the repository.

| View | Before | After |
|---|---|---|
| 7 · West bays | ![7 · West bays before](img/2026-12-23-exteriors/7-before.webp) | ![7 · West bays after](img/2026-12-23-exteriors/7-after.webp) |
| 18 · Rear of 16 and east bays | ![18 · Rear of 16 and east bays before](img/2026-12-23-exteriors/18-before.webp) | ![18 · Rear of 16 and east bays after](img/2026-12-23-exteriors/18-after.webp) |
| 9 · Screens at 16 | ![9 · Screens at 16 before](img/2026-12-23-exteriors/9-before.webp) | ![9 · Screens at 16 after](img/2026-12-23-exteriors/9-after.webp) |
| 10 · Birch and wing of 18 | ![10 · Birch and wing of 18 before](img/2026-12-23-exteriors/10-before.webp) | ![10 · Birch and wing of 18 after](img/2026-12-23-exteriors/10-after.webp) |
| 13 · Loggias of 18 | ![13 · Loggias of 18 before](img/2026-12-23-exteriors/13-before.webp) | ![13 · Loggias of 18 after](img/2026-12-23-exteriors/13-after.webp) |
| 15 · Entrances of 20 | ![15 · Entrances of 20 before](img/2026-12-23-exteriors/15-before.webp) | ![15 · Entrances of 20 after](img/2026-12-23-exteriors/15-after.webp) |
| 8 · Pond and yard of 14 | ![8 · Pond and yard of 14 before](img/2026-12-23-exteriors/8-before.webp) | ![8 · Pond and yard of 14 after](img/2026-12-23-exteriors/8-after.webp) |
| Pond bank | ![Pond bank before](img/2026-12-23-exteriors/pond-before.webp) | ![Pond bank after](img/2026-12-23-exteriors/pond-after.webp) |
| Rear lawn | ![Rear lawn before](img/2026-12-23-exteriors/lawn-before.webp) | ![Rear lawn after](img/2026-12-23-exteriors/lawn-after.webp) |
| Upper balcony | ![Upper balcony before](img/2026-12-23-exteriors/balcony-before.webp) | ![Upper balcony after](img/2026-12-23-exteriors/balcony-after.webp) |

## Facades

- At 14 the loggia fronts show uneven weathering. The ends retain the
  brick specified by the owner.
- At 16 the split balcony screens use eight finishes derived from sheet
  12. New trim, eleven rear dishes and six top-floor covers follow the
  rear view. The door positions and the gaps at the middle posts remain.
- At 18 dark recessed bases and paired bays retain the structural piers.
  The loggias have mixed green and white frames, railings and 33 glazed
  fronts. Some bays are hidden in the photographs, so the distribution
  along the row is approximate.
- At 20 four entrances have brick returns with arched openings. A roof
  rail, repaired joints and one top-floor cover distinguish this building
  from 16. The two houses retain their shared plan.

Local visual review used the rubric in `tools/street/review.py`. Scores
describe the visible elevations. They do not measure survey accuracy.

| Elevation | Reference views | Score out of 10 |
|---|---|---:|
| 14 entrance towers | 1, 6 | 9 |
| 14 yard | 8 | 8.5 |
| 16 entrance | 7, 9, 10 | 8.5 |
| 16 rear | 17, 18 | 8.5 |
| 18 wing | 10 | 8 |
| 18 stairs | 16, 17 | 8.5 |
| 18 loggias | 12–14 | 8 |
| 20 street | 14–15 | 8 |

The end wall at 16 remains greyer than in the photographs. The repeated
frames at 18 and the relative widths at 20 still reflect the plans.

## Trees

The six willows have curved primary limbs, distinct forks, roots and
asymmetric clusters of hanging foliage. Hidden branches and the backs of
the crowns are inferred. The same tree IDs seed the smaller branches.
Bark triangles fell from 59,648 to 56,256 across the six large trees.
Their leaves still use 84,440 triangles.

| Tree | What the views support and what remains uncertain |
|---|---|
| Pond `right` | Four stems lean from the near bank. The estimated base moved to (33.2, −21.7) with the same crown centre. |
| Pond `middle` | Two stems lean across the water. Overlap in view 8 obscures which tree carries one fork. |
| Pond `left` | Three stems and a rounder outline. More water shows through than in the leafy June view. |
| `house_c` | The highest fork rises above the rear group. The 15.5 m model stays below the 17.2 m scan peak. |
| `house_b` | The fork leans away from its base, leaving space between the stems at chest height. |
| `house_d` | The 12 m crown spreads sideways. Some fine tips still read as straight segments. |
| `16_D_corner` and `16_D_sapling` | The divided corner crown stays. The smaller tree has a narrow, upright outline. Its top is still conical. |
| `18_B4_lilac` | A lower, wider flowering shrub replaces the rowan shape. The lower stems are obscured. |
| `18_B5_birch` | Views 10 and 18 suggest a leaning white trunk on the verge. Its base is approximate to several metres and the crown is compact. |

## Model and multiplayer data

The Blender generators for houses 14, 16, 18, the site and the pond produce
`k16.glb` and `k16_meta.json`. The model grew from 72,374,452 to 73,158,656
bytes and from 1,277,545 to 1,286,895 triangles. The packer retained 120
unchanged compressed maps. Run `tools/make_drive_wear.py` for the separate
asphalt map. The client uses it in `autumn.js`. The tree transforms in
`trees.js` and `vehicles.js` share the lean used for contact.

The site and quarter retain all 2,104 existing pane numbers. The new panes
at 18 use 2,104 through 2,202. The client assigns them after the quarter
loads in `houses.js`. The glass and join logic in `glass.js` and `game.js`
use the additional ownership data. The matching server changes are in
`tools/points.py`, `data/points.json` and `src/game.rs`. Use the two builds
together. Protocol 11 keeps the same fields, but a stale build fails
the join count check. The world validator also rejects stale server data.

## Checks

- All 17 matched game cameras settled without tile failures. A separate
  check covered the rear lawn, balcony and pond. Stills cannot rule out
  flicker at all distances.
- All 1,861 door names and transforms matched the reference. The terrain
  heights, 219 flats and 180 armor positions stayed fixed. Additional
  shading changed 56 lamp daylight factors by at most 0.04.
- Collision probes passed at 1,647 door passages and all 180 armor
  positions. Walking 6.15 m across the worn drive kept the same foot
  height. The car reached 26.3 km/h in three seconds at a stable height.
- The six willow trunks registered ray hits. The leaning birch had contact
  at three heights and cleared at 1.2 m. The distant leaf meshes switched
  during the outbound and return passes.
- Two local blasts per apartment block affected only the targeted house.
  Rebuilding cleared the damage. A separate mesh probe hit all 99 panes
  from both sides and checked breakage and restoration.
- Tree collisions at the corner and sapling at 16 and the lilac at 18
  disappeared in craters. After the terrain rebuild the first check ran
  too early. At 1.5 seconds all three contacts matched the initial depths.
  Curtains opened and closed in each of the four houses. Five streaming
  checks out to X = 660 m and back reported zero failed tiles.
- The first browser join used a development port missing from the test
  server's allowed origins. With the local port configured, two browser
  clients shared door 159 and a rocket hole at 16. The door, hole and
  collision through the hole matched on reconnect. The server test
  client in `tools/join.mjs` now counts extra panes too. Its houses test
  preserved two craters, two holes and the curtain on a late join.
- The production build completed with the existing large chunk warning.
  Eight Node tests, 93 Rust tests, four server data tests, the plan
  checks and 112 file schema checks passed.
- In a separate live game a shot from 7.19 m broke loggia pane 2111 at
  house 18. An observer received that pane number at impact. A new
  connection received the same number in the broken glass list.
  The corresponding local server commit is `c5f627d`.

## Frame times

The first timing pass after the camera tour retained 24 tiles at the
street. The earlier series had 17 and also predated the addition of 46
neighbouring buildings. To make the comparison reproducible, both builds
started in fresh browser sessions with the updated neighbourhood.
The reference was the integrated client `4526390`. Both runs used Chrome
158 on the RTX 4060 Ti, 1600 × 900, scale 1, overcast at 13:00 and local
tile set `ca9d5a4d03`. Each pair had identical loaded tile IDs, camera
positions within a micrometre, equal rotations and 72° fields of view.

Each pair below reads **before → after**. Frame times are in milliseconds.
Means cover 1,800 intervals per view. The p95 and p99 columns give the
median of three 600-frame percentiles. The final three columns use a
separate 600-frame run of the renderer counters.

| View | Tiles | Mean | p95 | p99 | Calls | Triangles | Median render time |
|---|---:|---|---|---|---|---|---|
| Street | 17 | 31.60 → 31.33 | 33.4 → 33.4 | 50.0 → 50.0 | 760 → 763 | 1,340,454 → 1,343,856 | 31.4 → 30.5 |
| Pond | 17 | 28.90 → 29.07 | 33.4 → 33.4 | 33.5 → 49.9 | 782 → 786 | 1,763,996 → 1,740,379 | 27.4 → 29.4 |
| Interior | 17 | 30.01 → 29.25 | 33.4 → 33.4 | 50.0 → 33.4 | 772 → 773 | 1,517,353 → 1,521,337 | 29.0 → 30.3 |
| Upper floor | 18 | 29.37 → 29.98 | 33.4 → 33.4 | 50.0 → 50.0 | 754 → 755 | 1,465,835 → 1,469,140 | 29.7 → 28.6 |
| Town boundary | 20 | 22.76 → 21.88 | 33.4 → 33.4 | 33.4 → 33.4 | 671 → 674 | 1,743,258 → 1,754,214 | 22.7 → 20.9 |

The pond render sample rose 7.3%. Its separate frame samples had 5, 6 and
15 intervals over 41.7 ms before and 14, 3 and 7 after. At 600 frames,
the seventh long interval pushes p99 into the next refresh interval.
That explains the change in median p99 even as the total fell from 26 to
24. Mean pond time rose 0.6%. Four more calls and 23,617 fewer triangles
do not establish the cause of the slower render sample.

The p95 target remains open. This comparison checks the additional
exteriors. The [earlier measurements](2026-12-23-world-performance.md)
cover cold loading, memory and transfer. The raw traces and survey files
remain in the sibling `exterior-evidence` folder.
