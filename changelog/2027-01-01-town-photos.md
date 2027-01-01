# 477 more houses closer to their photos

Date: 2027-01-01. Pull request: [#108](https://github.com/edgarMeinart/kalkune-16/pull/108). Made for the new game.

## What changes for the player

- 477 houses in the other 65 blocks of Grīva and Lower Kalkūni and in block `z5-h40` look more like the real ones: roofs, storeys, walls, windows, chimneys, annexes and fences. 58 tiles of 256 m change. Now each block was compared with its photos.
- Examples: houses 833, 1084 and 2214 had one storey too many, and garage 3802 has its red gates.
- Block `z5-h40` had simple boxes only. Its houses have rooms, yards and fences now.

## How the houses were compared

The same way as on 2026-12-30: two cheap models looked at each house beside its photos, and only a claim that both confirmed changed a house. A check by eye of the 93 large corrections took 41 back. The geometry check took six parts or corrections more back, some of them parts that both models had added, so that they stood there twice.

## How it was checked

- `tools/check_detail.py` of `kalkune-16`: 0 faults on the changed tiles.
- `tools/doubled.mjs`: 5163 views, 2 reports, both a greenhouse in a yard (754 and 2353). The first one is on the list of the next work.
- `tools/walk.mjs` at the 68 houses with large corrections and of block `z5-h40`. `tools/tour.mjs` in the web build: the 58 tiles load with their rooms, and a falling player meets the ground.
- `tools/foot_ways.py` of the server: each breach place is reached on foot.

## Known limits

- The bot could not make or repair a hole with a rocket at 13 houses. Two houses that did not change show the same now and did not show it on 2026-12-30, so the cause is in the game and not in the houses. It is looked for.
- One can run through a wall into house 7001, and the switch of the hall in houses 617 and 1435 does not change the light.
- About 400 smaller corrections (colours, windows, chimneys) had no check by eye.

## Pictures

Left before, right after: houses 2214, 833, 1084 and 3802. Renders of the models.

![](img/2027-01-01-town-photos/houses.webp)
