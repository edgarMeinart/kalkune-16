# World loading, collision memory and rendering

[Pull request #61](https://github.com/edgarMeinart/kalkune-16/pull/61) · Related issues [#23](https://github.com/edgarMeinart/kalkune-16/issues/23), [#37](https://github.com/edgarMeinart/kalkune-16/issues/37) and [#60](https://github.com/edgarMeinart/kalkune-16/issues/60)

## Reference build

The reference uses client `8583278b54593eb55788c73312fe905b8aaea0fb` and
server `0d26f5dfef9c6853212ea9fca91f42184476c50f`, both using protocol 11.
The old entry menu no longer provides `lookSelect`. A caught exception skipped
the effects rehearsal on the original revision. Both sides of the comparison
use the correction in `web/src/main.js`, which reads the loaded actor catalog.

A clean Blender 5.3.1 and gltfpack 1.3 export reproduced the metadata, 4,348 node
records, 1,861 numbered doors, 2,966 meshes and 1,296,953 triangles. The local
house file weighs 72,953,208 bytes and has SHA-256
`68f9583df195ecffe26aab7ab5574a01987221fb86ace70d7c2a7f08cb848f15`.
The tracked file weighs 72,710,052 bytes. Of the 121 KTX2 payloads, 115 differ.
Eight tints also differ. Decoded geometry checks found no collision changes.
Garage triangle winding and positions match after accounting for vertex order.
The brush pile moved by at most 0.0033 mm. The packed tree GLB matched exactly.
The timing comparison uses the local export to control for these differences.

All 370 local tile files for `ca9d5a4d03` passed the GLB header and length checks.
The startup smoke test loaded 16 of 16 requested tiles. The source check verified
184 Poly Haven inputs. The 20 optional weapon and vehicle downloads were absent.
The existing packaged versions were used. Regenerating the server data produced
no diff. The world check matched 219 apartments and 180 armor points.

## Isolated checks

- `web/src/octree.js` stores the collision tree in typed arrays. A branch records
  the offset past its descendants. Leaves refer to the original triangle objects.
  `web/src/physics.js` uses the same ordered query for Rapier collision cells.
  The comparison matched 1,209,283 node boxes, 986,519 leaves, 5,683,756
  references and 2,120 shape queries. In Node the index added 983.6 MB before
  and 43.5 MB after, counting heap and array buffers after collection. This
  excludes the original triangles, GPU allocations and other client memory.
- `web/sharedTextures.js` and `web/vite.config.js` share exact KTX2 images in
  the delivered GLBs. Source models remain self-contained. `web/src/gltf.js`
  shares each external decode and clones the sampler settings for each use.
  On the original tracked files, the net reduction including headers is 9,086,296 bytes. The combined build saves 9,085,116 bytes.
  The model test compares full mip chains, Meshopt streams and accessor data.
- `web/src/shadows.js` rebuilds the list of moving casters from attached meshes.
  The test covers 32 clone and removal cycles, reattachment, nested objects and
  restoring the shadow map after a caster leaves.
- Run `node --test web/test/*.mjs` for the focused regression tests. The baseline
  also passed 92 Rust tests, four street tests, 54 schema checks and floor-plan
  validation for 500 synthetic and 2,859 town buildings. Vite warned about the
  size of the main JavaScript chunk.

## Browser measurements

The test used Chrome 158 on a Ryzen 9 5900X and an RTX 4060 Ti, NVIDIA
620.73.04, ANGLE OpenGL and WebGL 2 on Linux. The desktop shared the GPU.
Clock rates and temperature were unrestricted. Vite, the game server and the
tile files ran locally. Fresh browser profiles may retain the driver's shader
cache. The warm run reopened the game in the same profile.

The normal entry test typed a name, entered play and held W. The end point
was the first outgoing player state with a different horizontal position.
This includes the menu interaction and any delay before the test sent W.
The time includes about one second in the menu. Response body sizes include
workers and extend 1.5 s into movement. Different yard spawns load different
nearby tiles. The browser's page-only Resource Timing log omits some worker
requests. The process measurement samples summed RSS of the whole browser
tree every 250 ms. It can count shared pages more than once and excludes
dedicated GPU memory.

| Version | Cold movement | Reload movement | Cold response bodies | Reload response bodies |
| --- | ---: | ---: | ---: | ---: |
| Reference | 121.34 s | 124.61 s | 294.56 MB | 287.21 MB |
| Runtime changes | 86.73 s | 86.32 s | 284.39 MB | 277.13 MB |
| Runtime and new detail | 89.74 s | 88.64 s | 282.32 MB | 279.81 MB |

| Peak summed browser RSS | Cold | Reload |
| --- | ---: | ---: |
| Reference | 5,790.6 MiB | 7,457.4 MiB |
| Runtime changes | 4,989.5 MiB | 5,762.6 MiB |
| Runtime and new detail | 5,041.2 MiB | 5,252.9 MiB |

With the new detail included, the cold run reached movement 26.0% sooner,
meeting the 25% goal in this single comparison. Peak cold RSS fell 12.9%
and the cold byte total fell 4.2%, short of the 20% and 25% targets.
The reference requested 18 town tiles and the final run requested 16.
Excluding these tiles gives 276.44 and 266.93 MB respectively, a 3.4% drop.
A separate cold run changing only the guard against drawing partial
scenes reached movement at 98.99 s. The browser linked 572 programs
and peaked at 5,986.5 MiB in that run.

With runtime changes alone, cold movement improved by 28.5%. The cold byte
reduction of 3.4% missed the 25% goal. The reference linked 587 WebGL
programs on the cold path and the optimized build linked 488. The loading
panel now skips drawing the half-built world. Undamaged houses share
shader programs. Damage restores the cut variant of each building plan.
The load phase from the collision message to the character message fell
from 42.86 to 4.29 s. That interval includes rendering and asset work.
Effect preparation rose from 69.15 to 74.66 s in the pair.

The debug routes use 1600 × 900, DPR 1, fixed 100% render scale, weather
2, 13:00 and a stopped clock. The five placements in metres and radians
are street (32, 0, −18, π), pond (30, 0, −12.5, 0), interior (3, 3, 5, 0),
upper (40, 11.2, 5, 0) and boundary (320, 0, 0, 0), with pitch 0.
The two indoor poses face a nearby wall and door. Separate wider views test
the room and the balcony. The player settled on the floor before measuring.
Each route has three samples of 600 intervals and a separate 600-frame
draw sample. The 16.7 ms refresh interval affects the percentiles.

The town worker now computes per-mesh bounds while indexing collision
triangles. Collision still covers triangles that cross tile edges. A short
reversible trial reduced street, pond and indoor draw calls from 733, 764
and 757 to 663, 717 and 702. Sorting all opaque geometry by depth increased
the GPU times from 20.48, 17.85 and 18.56 ms to 24.14, 21.85 and 22.24 ms.
That experiment was discarded. After the first runtime trial, transparent
materials retained their original sorting centres, as did shader-expanded
wires. The final run includes this precaution.

Each triple gives the three 600-frame samples in order. Intervals are in milliseconds. Calls, triangles and median frame time come from the separate draw run.

| Pose | Build | p50 | p95 | p99 | Calls | Triangles | Frame ms |
| --- | --- | --- | --- | --- | ---: | ---: | ---: |
| street | Reference | 33.3 / 33.3 / 33.3 | 33.4 / 33.4 / 33.4 | 49.9 / 49.9 / 50.0 | 733 | 1,257,007 | 28.6 |
| street | Runtime | 33.3 / 33.2 / 33.3 | 33.4 / 33.4 / 33.4 | 50.0 / 33.4 / 33.4 | 663 | 1,205,490 | 24.8 |
| street | Combined | 33.3 / 33.3 / 33.3 | 33.4 / 33.4 / 33.4 | 33.4 / 33.4 / 33.4 | 675 | 1,216,022 | 25.7 |
| pond | Reference | 33.3 / 33.3 / 33.3 | 33.4 / 33.4 / 33.4 | 33.5 / 33.5 / 33.4 | 765 | 1,641,200 | 26.4 |
| pond | Runtime | 16.7 / 16.7 / 16.7 | 33.4 / 33.4 / 33.4 | 33.4 / 49.9 / 33.4 | 717 | 1,598,337 | 22.5 |
| pond | Combined | 16.8 / 16.7 / 16.7 | 33.4 / 33.4 / 33.4 | 33.4 / 33.4 / 33.4 | 721 | 1,609,635 | 23.6 |
| interior | Reference | 33.3 / 33.3 / 33.3 | 33.4 / 33.4 / 33.4 | 49.9 / 33.4 / 49.9 | 757 | 1,400,266 | 26.9 |
| interior | Runtime | 16.7 / 16.7 / 16.7 | 33.4 / 33.4 / 33.4 | 33.4 / 33.4 / 33.4 | 702 | 1,361,345 | 23.2 |
| interior | Combined | 16.8 / 16.8 / 16.7 | 33.4 / 33.4 / 33.4 | 33.4 / 33.4 / 33.4 | 708 | 1,362,524 | 23.6 |
| upper | Reference | 33.3 / 33.3 / 33.3 | 33.4 / 33.4 / 33.4 | 33.4 / 33.5 / 33.4 | 740 | 1,355,838 | 26 |
| upper | Runtime | 16.7 / 16.7 / 16.7 | 33.4 / 33.4 / 33.4 | 33.4 / 33.4 / 33.4 | 683 | 1,309,861 | 23 |
| upper | Combined | 16.7 / 16.7 / 16.7 | 33.4 / 33.4 / 33.4 | 33.4 / 33.4 / 33.5 | 690 | 1,311,014 | 23.6 |
| boundary | Reference | 16.7 / 16.7 / 16.7 | 33.4 / 33.4 / 33.4 | 33.4 / 33.4 / 33.4 | 820 | 1,844,446 | 20.1 |
| boundary | Runtime | 16.7 / 16.7 / 16.7 | 33.2 / 16.8 / 16.8 | 33.4 / 33.3 / 33.4 | 661 | 1,712,749 | 17.2 |
| boundary | Combined | 16.7 / 16.7 / 16.7 | 33.4 / 33.3 / 33.3 | 33.4 / 33.4 / 33.4 | 676 | 1,750,684 | 18.1 |

No measured route had a higher median draw-run time than the reference.
The street had the highest reference mean interval. Its mean across 1,800
intervals went from 29.48 to 26.29 ms, but its p95 stayed at 33.4 ms.
The 20% p95 target was missed. One reading of the browser's smoothed GPU
timer before the street sample was 28.83 ms versus 23.43 ms on the
reference. A second visit with the same pose and 15 s to settle recorded
a median of 19.41 ms and p95 of 21.06 ms over 600 readings of that
moving average. The high initial value did not persist. These readings
cannot establish a sustained GPU improvement.

At the boundary the mean went from 20.62 ms to 17.39 ms with the runtime
changes alone and 18.35 ms with all changes. The last step costs 5.5%.
Intervals above 25 ms numbered 425, 78 and 182 respectively out of 1,800.
Crossing the 5% threshold explains the jump in p95. The final build draws
15 more calls and 37,935 more triangles here than the runtime trial.
At the boundary, seven transparent or wire meshes with 459 triangles
would leave the camera frustum if the original tight bounds were used.
They explain part of this difference. The rest has not been isolated.
The full timing runs precede two small placement corrections below.
They moved eight chairs and lowered root tips on sloping terrain. The
final export is eight bytes smaller and has the same triangle count.
Decoded attributes and indices changed only in `solid__K0_pond` out of
2,982 meshes. The collision, room and screenshot tests used the final
pack. The survey captures precede the root and chair corrections.

## Trees around Kalkūnes iela 16

The six large willows use named stem paths. Secondary growth is seeded by tree ID. Existing ground points, canopy limits and leaf counts stay fixed. All fork heights, trunk diameters and unseen branches are inferred. Scan peaks locate crowns and can differ from the base of a leaning stem.

| IDs | Evidence and limits |
| --- | --- |
| `house_c`, `house_b`, `house_d` | Views 7 and 17 show an uneven, drooping woodland edge. They hide individual forks. The model heights are 15.5, 13 and 12 m respectively. The scan peaks are 17.2, 13.2 and 11.9 m. The taller paired lobes and crown gaps are interpretations of the group. |
| `right`, `middle` | View 8 shows a broad union, a long left arm, a narrow gap and a second leader. These may belong to either foreground tree. The design assigns them to `right` and keeps the existing lean of `middle`. |
| `left`, `bush_south`, `bush_east` | The far bank has a lighter rounded crown with hanging sprays. Its exact divisions are uncertain. The two hidden bushes retain their original procedural growth. |

The table records the model, with coordinates in metres. Base diameters
refer to the first ring below the ground. The first fork is the lowest
attached primary limb. The paths in `WILLOW_PATHS` give the taper, lean
and branches at every bend. The bark texture remains the same.

| Tree | X, Z | Height | Stem diameters | First fork | Primary limbs |
| --- | --- | ---: | --- | ---: | ---: |
| `house_c` | 44.5, 38.5 | 15.5 | 0.70, 0.62, 0.60 | 2.67 | 15 |
| `right` | 35.6, -20.6 | 18.5 | 0.66, 0.58, 0.60, 0.54 | 2.84 | 17 |
| `house_b` | 40.5, 29.5 | 13.0 | 0.56, 0.54 | 2.67 | 10 |
| `house_d` | 50.5, 29.5 | 12.0 | 0.44, 0.42, 0.43 | 2.78 | 14 |
| `left` | 25.2, -45.4 | 20.0 | 0.68, 0.64, 0.62 | 3.08 | 14 |
| `middle` | 37.8, -28.7 | 14.0 | 0.47, 0.45 | 2.81 | 10 |

All 370 park placements remain. No instanced trunk lies inside a mesh willow’s crown exclusion area. The nearest one is 0.54 m beyond the nominal crown radius of `house_c`. Changes to solid branches can affect the room daylight values that Blender computes by tracing rays toward the sky.

Views 9 and 10 place a flowering crown about 3 m high at the D corner. View 9 also shows a narrow sapling beside the ground-floor window. View 16 shows a divided crown beside entrance B4 of house 18. The tree kinds approximate late-October silhouettes. The photos do not establish species. The low shrub beside entrance A stays. The tall birch visible near the drive in views 10 and 18 remains unresolved because its estimated base falls on the asphalt edge.

## Furniture provenance and fitting

GPA4's simplified [lounge chair](https://polyhaven.com/a/mid_century_lounge_chair),
[coffee table](https://polyhaven.com/a/modern_coffee_table_01) and
[dining chair](https://polyhaven.com/a/dining_chair_02) are Poly Haven
[CC0](https://polyhaven.com/license) meshes. The source file has an explicit
CC0 header. The wider product catalog had no equivalent redistribution
statement. Only those three CC0 shapes enter the game.

To reproduce the Meshopt pack with the optional original file, run
`python3 tools/pack_furniture.py path/to/gpa-shapes.js` with gltfpack 1.3.
The tool checks the original SHA-256, reverses the GPA4 Z reflection and
preserves the vertex colours and glTF winding. The game loads the shipped
pack and placement list after entry. The normal build needs no GPA4 files.

The Blender planner still reserves the original furniture footprints.
It omits the geometry and collision boxes of 177 armchairs and 15 coffee
tables, including the linked copy. The client places these replacements
and 27 additional dining chairs in the existing house cells, with one box
per piece. Each house uses its own material, damage state and collision
tag. In 20 the new pieces have a warmer finish and depth adjustments
within the original envelopes. Other furniture still follows 16's layout.

The runtime test loads the furniture GLB and uses the exported house transforms.
It finds one visual and one matching collision box in each of 12, 42, 60, 45
and 60 flats in houses 12, 14, 16, 18 and 20 respectively. It checks floor
heights and each footprint corner. The three source meshes share their
vertex attributes until the client assigns individual damage cells.
The batch buffers still contain 155,088 furniture triangles in total.
Small furniture visuals have a 35 m distance limit. The collision boxes
remain active.

The [room inventory](2026-12-23-furniture-omissions.csv) lists every skipped
piece from the Blender log. Both exports omit the same 589 pieces including
the copy in 20. The separate builder for 12 has no equivalent skip log.
These are omissions from the older room plans. The 219 new placements
all loaded in the model test.

A conservative grid test of the planner passed 200 flats on each version.
The flagged routes and details were identical. The odd-numbered flats of
12 have a balcony threshold warning. In both 16 and 20 the flagged flats
are B-F3-R, C-F4-R and C-F5-R. In 18 they are B3-F1-L and the L and R
flats on all three floors of B5. This test uses approximate door and
furniture envelopes. It does not simulate the open door leaves.

### Local packing trial

The earlier 33-model selection was unspecified. A fresh selection of 33
variants across 12 families provided 42 parts. The same selection went
through the custom Meshopt buffer and gltfpack GLB paths. The original
buffers totalled 780,188 bytes. The custom pack was 347,838 bytes with
part headers, excluding the catalog. Its round trip preserved all bytes.
The GLBs with their metadata took 626,268 bytes. A Chrome trial displayed
all 33 at once with a common unlit material. Both paths drew 42 calls.
The custom path drew 40,704 triangles with 1,893,304 decoded attribute
and index bytes. GLB drew 39,281 with 1,290,418 bytes. gltfpack changes
vertex and triangle counts, so the byte comparison includes that difference.
Median parse and geometry creation times over six passes with data in
memory were 3.35 and 5.55 ms respectively. The same 66,000 point versus
box checks gave 391 hits on both paths. The single passes took 4.0 and
0.7 ms respectively, with custom first. These times include JavaScript
warm-up and give no evidence of a gameplay difference. The shipped
three-model pack uses the existing GLB loader.

## Geometry and survey

The 30 image files represent 29 distinct views. Views 1 and 2 are identical.
There is no 27. The local camera review used separate estimates for the
eye height and field of view of the panorama. It kept the ordinary player
view for play tests. Cross-checking the step sequence of house 18 against
the rotated A end of house 20 improved the registration for view 13.
Source photos, original files, camera fits and machine traces stay outside
the repository.

- `blender/build_pond.py` and `web/src/pond.js` give the large willows their
  primary branches and distant leaf indices. A two-tree export for the
  C willow and the near pond willow removed 5,352 triangles and changed
  42 daylight values. `blender/build_site.py` appends the three small trees.
- `blender/build_k14.py` adds lintels at tower windows and drip edges to
  open loggias. The end walls remain brick. `blender/build_k18.py` refines
  the stepped brick returns, loggia panels, aggregate, gutters and drains.
- `blender/build_k16.py` adds slab edges, vent grilles, clips and repaired
  screens. The sixteen new trim nodes are children of their original
  decoration cells. The doors, plans, glazing and transforms stay in place.
- The combined export has 4,364 nodes, 2,982 meshes and 1,277,545 stored
  triangles before client-side furniture. It preserves all 1,861 door IDs.
  Reusing the 121 shipped KTX2 maps and eight corresponding tints gives
  a 72,374,452-byte model. The only other metadata change beyond three
  tree rows was 61 daylight values, each by at most 0.05. Rebuilding the
  separate server's data again produced no change.
- In the pre-furnishing run all nine house 20 furniture batches could
  have a zero-radius sphere when first drawn far away. The closet, couch
  and rugs then disappeared together from a nearby room in A. Computing
  bounds with every original transform in place restored visibility.

For a repeat export, run
`python3 tools/preserve_k16_maps.py shipped.glb clean-local.glb candidate.glb new-output.glb`
on the three versions before replacing the packaged model. The script
compares image bytes and material references between the two local exports.
It reads the original maps only for unchanged inputs. It verifies all
compressed geometry streams after writing.

View 30 shows the garage rows and view 25 the junction at Kalkūnes 1.
View 26 remains a tentative road match. Views 19–21 and 28 have few usable
control points. The pictures do not establish when the white parking lines
were painted or whether the more recent fence fits the earlier yard. The
parking area at 18 has different extents in the road data. The four regulator
covers in view 31 are already present. The road surfaces, parking divisions,
fences, garage rows and utilities are unchanged. Repaired balcony screens
use existing materials. Enclosing more balconies in glass or changing porch
openings would require new pane or access checks. The falling balcony proxy
still uses the generic screen.

## Local visual review

The comparison uses the criteria of `tools/street/review.py` as a written
rubric. The scores are estimates from the local images. They exclude season,
incidental objects and the owner's specified finishes. All 17 matched pairs
settled with the same rotations and fields of view. The largest displacement
of the camera was 0.14 mm. Stills cannot rule out flicker during motion.

| Subject | Before | After | Remaining difference |
| --- | ---: | ---: | --- |
| 14 entrance and towers | 9 | 9 | Small signs and ventilation details |
| 14 yard | 8.5 | 8.5 | Niche reveals and finishes |
| 16 entrance | 8 | 8.5 | Weathering and balcony hardware |
| 16 rear | 7 | 8 | Canopies, dishes and repairs |
| 18 bent wing | 8 | 8 | Repeated wall finishes |
| 18 entrance row | 7 | 8.5 | Detail of the base and brick joints |
| 18 loggia row | 7 | 7.5 | Mixed glazing and the opening below the lowest slab |
| 20 street | 7 | 7.5 | Enclosed brick porch returns and roof rail |

The last two views remain below the 8/10 target. View 8 shows the
pond crown more clearly than the rear trees. The reference hides the
forks of all three rear willows. The rendered tips are angular in places.
A check of the lowest ring on each root found one exposed tip on the
slope near `middle`. Each root now ends at least 12 cm below the ground
sampled at the end of the root.

## Gameplay checks

The reference, runtime and combined tests used the same short scenarios.
The table reports the longest of 40 frame intervals around each action.
These are single probes and include the first use of effects.

| Build | Shot | Wall blast | Ground crater | Median sight view over 64 frames |
| --- | ---: | ---: | ---: | ---: |
| Reference | 52.6 ms | 88.2 ms | 1,419.2 ms | 36.9 ms |
| Runtime | 41.3 ms | 37.4 ms | 1,206.5 ms | 26.7 ms |
| Combined | 47.6 ms | 40.3 ms | 1,233.3 ms | 28.1 ms |

The first ground crater still stalls the game for more than a second.
The street-wall probe went from 3.85 m to a clear 8 m and back after
rebuilding. Both cuts of the balconies on 16 and 20 removed two balconies
in the target house only. The restored views showed the fittings again.
The car reached 19 km/h after 1.5 s in each test. The outdoor map showed
the territory and the indoor map showed the floor. Switching from 13:00 to
23:00 changed the number of lit lamps from 0 to 385 in the room test.

- All 180 armor positions across 60 flats cleared the standing capsule.
  A flood from the apartment doors used the game's static collision data
  at 10 cm intervals. It reached 1,189 named rooms in 219 flats before
  and after furnishing. It excludes moving door leaves. The final pass
  used 467,364 capsule probes.
- With each moving leaf set to the open position, the movement test
  crossed 1,647 apartment, internal and balcony doors in at least one
  direction on both versions. In the final test 3,288 of 3,294 starting
  points worked in the two directions. At six narrow balconies of 12
  there was no free starting point 43 cm beyond the door. Walking out
  from the room and immediately back reached 30.0–30.9 cm beyond the
  threshold and returned at least 36 cm inside in all six cases. The
  standing radius is 30 cm. This leaves very little clearance.
- Testing the full depth of the folded drapes found eight chairs too close
  to windows in house 18. Their final centres are 23.5 cm farther into
  the rooms. The test checks the complete drape envelope. All 1,214
  switches in the five houses had a clear approach and sight line.
  The B5-F1-M switch toggled on and off in play. The game also opened
  or closed a curtain in each of 14, 16, 18 and 20.
- All six willow bases gave a hit on at least two of eight horizontal
  rays at 1 m above ground. The sound system found 782 leaf samples.
  The two groups together draw 99,824 leaf triangles near the player
  and 49,912 at distance. A scoped view restored the near geometry.
  Streaming from the site to X = 660 m and back settled at every stop
  with no pending or failed tiles.
- The three new entrance trunks blocked the test capsule. A crater at
  each base removed the collision after the next tree update. Rebuilding
  the ground restored it. The game checks the terrain every half second.
- A two-client test started with zero holes. The clients joined the
  same game and synchronized apartment door 159. One rocket produced
  the same new hole in 16 on both clients. Both reported a clear 2 m
  ray through it. Reconnecting the second player restored the same door
  angle, hole and clear ray. The protocol and server files are unchanged.

## Before and after

The lawn, balcony and pond use the reference build on the left. The
facades and rooms use the runtime build before the new detail on the
left. Views 1–18 here use the survey camera. The other images use the
player camera. In 12, 18 and 20 the left view also shows the fault that
hid distant furniture batches when the player returned.

| View | Before | After |
| --- | --- | --- |
| Park from the lawn | ![Park from the lawn before](img/2026-12-23-world-performance/lawn-before.webp) | ![Park from the lawn after](img/2026-12-23-world-performance/lawn-after.webp) |
| Park from the fifth floor | ![Park from the fifth floor before](img/2026-12-23-world-performance/balcony-before.webp) | ![Park from the fifth floor after](img/2026-12-23-world-performance/balcony-after.webp) |
| Pond bank | ![Pond bank before](img/2026-12-23-world-performance/pond-before.webp) | ![Pond bank after](img/2026-12-23-world-performance/pond-after.webp) |
| 14 stair towers | ![14 stair towers before](img/2026-12-23-world-performance/view-1-before.webp) | ![14 stair towers after](img/2026-12-23-world-performance/view-1-after.webp) |
| 16 entrance D | ![16 entrance D before](img/2026-12-23-world-performance/view-9-before.webp) | ![16 entrance D after](img/2026-12-23-world-performance/view-9-after.webp) |
| 16 rear facade | ![16 rear facade before](img/2026-12-23-world-performance/view-18-before.webp) | ![16 rear facade after](img/2026-12-23-world-performance/view-18-after.webp) |
| 18 loggias | ![18 loggias before](img/2026-12-23-world-performance/view-13-before.webp) | ![18 loggias after](img/2026-12-23-world-performance/view-13-after.webp) |
| 18 stair fronts | ![18 stair fronts before](img/2026-12-23-world-performance/view-16-before.webp) | ![18 stair fronts after](img/2026-12-23-world-performance/view-16-after.webp) |
| 20 street facade | ![20 street facade before](img/2026-12-23-world-performance/view-15-before.webp) | ![20 street facade after](img/2026-12-23-world-performance/view-15-after.webp) |
| 12 flat 1 | ![12 flat 1 before](img/2026-12-23-world-performance/12-1-before.webp) | ![12 flat 1 after](img/2026-12-23-world-performance/12-1-after.webp) |
| 14 S1-F1-L | ![14 S1-F1-L before](img/2026-12-23-world-performance/14-S1-F1-L-before.webp) | ![14 S1-F1-L after](img/2026-12-23-world-performance/14-S1-F1-L-after.webp) |
| 16 A-F1-L | ![16 A-F1-L before](img/2026-12-23-world-performance/16-A-F1-L-before.webp) | ![16 A-F1-L after](img/2026-12-23-world-performance/16-A-F1-L-after.webp) |
| 16 A-F2-M | ![16 A-F2-M before](img/2026-12-23-world-performance/16-table-before.webp) | ![16 A-F2-M after](img/2026-12-23-world-performance/16-table-after.webp) |
| 18 B5-F1-M | ![18 B5-F1-M before](img/2026-12-23-world-performance/18-B5-F1-M-before.webp) | ![18 B5-F1-M after](img/2026-12-23-world-performance/18-B5-F1-M-after.webp) |
| 20 A-F1-L | ![20 A-F1-L before](img/2026-12-23-world-performance/20-A-F1-L-before.webp) | ![20 A-F1-L after](img/2026-12-23-world-performance/20-A-F1-L-after.webp) |
