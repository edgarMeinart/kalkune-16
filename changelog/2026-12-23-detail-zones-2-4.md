# Nīderkūni, Lower Kalkūni and Randene in detail

Date: 2026-12-23. All house blocks of the zones 2, 3 and 4 (`z2-h01` to `z4-h12`) and the field blocks `z1-f01` to `z1-f07` of `data/detail/blocks.json` in one release. Pull request: [#63](https://github.com/edgarMeinart/kalkune-16/pull/63) (client). The server does not change.

## What changes for the player

- 1893 more buildings have their real size, material and roof instead of the simple box: 665 houses, flats and works of Nīderkūni, Lower Kalkūni and Randene, and 1228 other buildings in their yards (1079 sheds, 73 garages, 61 houses, 13 blocks of flats, 2 halls).
- 479 of them can be entered. With the houses of the earlier releases that is 518 of 1983 buildings, with 5501 rooms: furniture of 2011 with the spirit of the USSR, a lamp and a switch in each room, doors, windows that break, walls that a rocket opens.
- The other 1414 new buildings are closed. No photo shows 185 of the 665 houses; one more is seen but stays closed, because its outline lies in that of another house. The 1228 in the yards are made by rule from the map: sheds of old boards, tar paper or brick with plank doors, garages with two leaves, a woodpile or a stove pipe here and there.
- The roads of 62 more tiles have their real surface: asphalt with patches, gravel, dirt with ruts, setts.
- The fields of Kalkūni are not empty: 109 fields in 28 tiles (two of them were there before), drawn after the aerial photo of 2010–2011, many with a scene of their own: a tractor that stopped in the meadow, haystacks, a scarecrow, a well, old poles.

## Fixes

- The doors of the flats and the glazed doors of kitchens and living rooms (1300 doors, some of them already in the game) showed only their handle and could not be opened. The loader looked for the name of a door leaf only one level above a mesh, and the packer puts a leaf of several materials two levels deep.
- A block of flats with its narrow end to the street has its stair halls on the long side.
- Fences: a post and a panel, or two panels, had faces in one plane. They stand apart now.
- The new road surface no longer buries a curb and has no holes or spikes at the long thin triangles of the base ground.
- Two houses that the cadastre draws over each other: the smaller one stays closed, so no room lies in another one.

## Checks

In the game, after the last merge of `main`:

| Check | Result |
|---|---|
| `tools/street/play.mjs`, 10 of the 47 house blocks of the zones 1 to 4 (`z1-h01`, `z1-h09`, `z2-h04`, `z2-h11`, `z2-h15`, `z3-h01`, `z3-h02`, `z4-h04`, `z4-h08`, `z4-h10`), 799 views: doubled faces | 0 |
| The same: placeholder houses left under a detailed one; tiles that failed; materials without light; errors of the page; `checkCells(4096).differ` | 0 |
| The control of that test (a planted face) | found in 389 of 391 views; in 2 views the test was blind |
| Two players at Sliežu iela 62: door, light, broken pane, hole of a rocket | the same for both |
| One of them leaves by 1080 m and comes back | door, panes and hole are kept |
| "Восстановить карту" | all of it is mended for both |
| After the fix of the doors: a kitchen door (Sliežu iela 62) and a flat door (Sliežu iela 44) open with E; block `z2-h04` again | yes; 0 doubled faces |

Before that merge the same test ran on 43 of these blocks: 2612 views, 0 doubled faces. `tools/check_detail.py` stops a tile with a fault before it is built.

The test goes into every fourth house of a block and looks at the others from the outside. The two-player test was done at one house.

Frame time in headless Chromium at 1280 × 720 (a timer of 16 ms is in each number, another game ran on the same GPU, so the numbers are rough; four directions at each place):

| Place | Simple houses (`?nodetail`) | Detailed |
|---|---|---|
| Sliežu iela, Nīderkūni | 19–26 ms | 22–41 ms |
| Strādnieku iela, Randene | 20–27 ms | 24–31 ms |
| House 16 | 19–29 ms | 22–28 ms |

## Screenshots

| Before | After |
|---|---|
| ![](img/2026-12-23-detail-zones-2-4/n1_before.webp) | ![](img/2026-12-23-detail-zones-2-4/n1_after.webp) |
| ![](img/2026-12-23-detail-zones-2-4/n4_before.webp) | ![](img/2026-12-23-detail-zones-2-4/n4_after.webp) |
| ![](img/2026-12-23-detail-zones-2-4/n6_before.webp) | ![](img/2026-12-23-detail-zones-2-4/n6_after.webp) |
| ![](img/2026-12-23-detail-zones-2-4/k1_before.webp) | ![](img/2026-12-23-detail-zones-2-4/k1_after.webp) |
| ![](img/2026-12-23-detail-zones-2-4/k3_before.webp) | ![](img/2026-12-23-detail-zones-2-4/k3_after.webp) |
| ![](img/2026-12-23-detail-zones-2-4/r2_before.webp) | ![](img/2026-12-23-detail-zones-2-4/r2_after.webp) |
| ![](img/2026-12-23-detail-zones-2-4/r4_before.webp) | ![](img/2026-12-23-detail-zones-2-4/r4_after.webp) |
| ![A back yard](img/2026-12-23-detail-zones-2-4/y1_before.webp) | ![A back yard](img/2026-12-23-detail-zones-2-4/y1_after.webp) |

![A field with a tractor](img/2026-12-23-detail-zones-2-4/field_tractor.webp)
![A haystack](img/2026-12-23-detail-zones-2-4/field_haystack.webp)
![A scarecrow on the winter crop](img/2026-12-23-detail-zones-2-4/field_scarecrow.webp)
![The door of a flat](img/2026-12-23-detail-zones-2-4/flat_door.webp)
![A glazed kitchen door](img/2026-12-23-detail-zones-2-4/kitchen_door.webp)
![The hole of a rocket](img/2026-12-23-detail-zones-2-4/hole.webp)

## Known limits

- 37 sheds beside the detailed houses stand in 6 tiles that have no block. They are still simple boxes, and some of these boxes lie in each other and can flicker.
- The fields of Nīderkūni, Lower Kalkūni and Randene, and all of Grīva and the north, are not done.
- The plans and the furniture are invented.
- API cost: $7.53 for the houses, $4.29 for the fields.
