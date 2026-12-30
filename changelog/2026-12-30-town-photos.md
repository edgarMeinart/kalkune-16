# 229 houses closer to their photos

Date: 2026-12-30. Pull request: [#104](https://github.com/edgarMeinart/kalkune-16/pull/104). Made for the new game.

## What changes for the player

- 229 houses in 25 blocks of Grīva and Lower Kalkūni look more like the real ones: the form of the roof, the number of storeys, the material and the colour of the walls, windows, chimneys, annexes and fences. 17 tiles of 256 m change.
- Examples: house 2898 was a hangar with a round roof and is a house now, and it has an outside door. Houses 283, 479 and 3245 had one storey too many. The roof of house 3236 ends in a gable.

## How the houses were compared

Two cheap models looked at each house, next to up to four photos and renders from the same points. Each one checked the claims of the other, and only a confirmed claim changed a house. Then a check by eye of the 50 large corrections (storeys, roofs, annexes, doors, many windows) took 11 back, and the geometry check took one more back.

## How it was checked

- `tools/check_detail.py` of `kalkune-16`: 0 faults on the changed tiles and on the tiles beside them.
- `tools/walk.mjs`: the bot went to each of the changed houses that one can enter, through its rooms, and used a switch.
- `tools/doubled.mjs`: 2223 views, 3 reports. In each of them the camera stands in a thing (a greenhouse, a clothes line, furniture).
- `tools/tour.mjs` in the web build: the 17 tiles load with their rooms, and a falling player meets the ground.
- `tools/check.sh`. One suite, `shell_sound`, ran out of time on the busy computer and passed alone.

## Known limits

- 65 blocks wait for their comparison. Block `z5-h40` has a description now, but it was not compared, so its houses stay simple.
- About 190 smaller corrections (colours, windows, chimneys) had no check by eye.
- There is no way on foot from the road to the doors of houses 3130 and 3359. It was so before this change.

## Pictures

Left before, right after: houses 2898, 283, 3245 and 3236. Renders of the models.

![](img/2026-12-30-town-photos/houses.webp)
