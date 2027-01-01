# The brick works at Ķieģeļu iela

Date: 2026-12-30. Pull request: [#105](https://github.com/edgarMeinart/kalkune-16/pull/105). Issue: [Kalkune #303](https://github.com/edgarMeinart/Kalkune/issues/303). Made for the new game.

## What changes for the player

- The brick works of Kalkūni at Ķieģeļu iela stand in the town as they were in September 2011. Before, the map had their halls as blocks of flats with windows.
- The north half is a ruin: the west hall (a frame of concrete with 4 trusses and a bridge crane), the long hall of 2 naves, the 4 round bins with a shed between them, the high bins at the siding, the low brick walls of the chamber kiln.
- The south half works: 2 halls with rooms (houses 4456 and 4465), a store (4458), the trestle, the booth at the gate.
- West of the works there are 2 water towers: one of concrete with a round tank and one of red brick.
- A player can go into each part. Steel stairs go to the deck on the bins (17 m) and to the deck of the trestle (9 m). The halls have ramps at their gates. The tunnel kiln in the long hall has a door on each side every 12 m.

## What is real and what is not

- Measured on the laser scan and the orthophoto of 2010-2011: the place, the turn, the size and the height of each part.
- Seen on photos of the roads (2011): the trusses, the bands of wall panels, the bins and their deck, the trestle, the towers, the booth.
- Invented for the game: the steel stairs, the tunnel kiln with its cars, the press, the fork-lift, the pallets, the plan of the chambers. The photos do not show the insides.
- Not built: the fences, the low wall at the road, the shop, a chimney (the photos of 2011 show none), wagons (the siding is empty on the photos).

## How it was checked

- `tools/check_detail.py` of `kalkune-16`: 0 faults on tiles 18 × 7, 19 × 7 and 19 × 8. No two faces of the works are in one plane.
- `tools/doubled.mjs`: 386 views (22 of them at the works, 12 from the points of the photos), 0 reports.
- A player in the page (physics of the game): 14 ways, all good. Each of the 7 gates of the 2 halls with its ramp, the way from one hall into the other, the stairs of the trestle and the step to its deck. The rail at the top of the stairs holds the player.
- `tools/walk.mjs`: the bot went through all rooms of houses 4456, 4465 and 4458 and used a switch. It went up the stairs of the bins (8 of 8 parts) and between the long hall, the chambers and the kiln (13 of 15 parts; the bot stopped on 2 parts, and the player in the page went through the same gates).
- `tools/tour.mjs`: the 3 tiles load with 96 interiors, and 15 of 15 falling players meet the ground.
- `tools/sectors.py`: the sector `brick_end` does not change (one place for a breach is 2 cm higher).

## Known limits

- `tools/walk.mjs` reports that a rocket makes no hole in one wall of house 4456, at (647.1, −13.5, −366.2).
- The effect of a blast on the ruin was not tested.
- The server needs new doors for houses 4456 and 4465 (`tools/doors.mjs`) before the merge.
- 4 questions to the owner in the issue have no answer. The work used: the state of 2011, the whole works with the towers, no change of the sectors.

## Pictures

Left before, right after, from 3 points of the roads. Screenshots of the game.

![](img/2026-12-30-brick-works/before-after.webp)

In the works: the west hall, the long hall, the kiln, the stairs of the bins, the fork-lift, the chambers.

![](img/2026-12-30-brick-works/inside.webp)
