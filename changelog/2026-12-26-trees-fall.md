# Trees that bend, lean and fall

Date: 2026-12-26. The server of the same day is necessary.

## What changes for the player

- **Vehicles.** A bush bows under a car and comes up again, not all the way. A trunk breaks when the vehicle is heavy and fast enough for its thickness; else it stops the vehicle, leans a little and is weaker for the next time. The BTR goes through birches that stop a Moskvich.
- **Bullets.** A trunk that is hit shakes and leans more and more away from the shooter, then it breaks at the place of the hits.
- **Blasts.** Rockets, C4, grenades and cars that explode break the thin trunks near them and lean the others. A rocket explodes at a trunk.
- A tree that leans goes down under the next vehicle; the crown of a tree that lies is pressed flat. A tree can come to rest against a house.
- All players see the same trees, also those who join later. A restored map has its trees again.

| | |
| --- | --- |
| ![A BTR drives through a birch](img/2026-12-26-trees-fall/btr.webp) | ![A maple of 26 cm stops a Moskvich](img/2026-12-26-trees-fall/car.webp) |
| ![The stump](img/2026-12-26-trees-fall/stump.webp) | ![The tree on the ground](img/2026-12-26-trees-fall/lying.webp) |
| ![A birch felled by a rifle (right)](img/2026-12-26-trees-fall/shot.webp) | |

## Checks

- `web/test/treeFall.test.mjs`: the real physics with a BTR and a car at a birch, a bush, a fall against a wall, a late page.
- In the page with a local server: a rifle fells a birch of 24 cm, a rocket a maple of 29 cm, a maple of 26 cm stops a Moskvich at 25 km/h, a page that joins later has the same trees.
- The module takes 0.03 ms of a frame with 33 changed trees and no vehicle that moves.

## Known limits

- A tree that falls hurts nobody, and players walk through a log.
- The willows of the pond, the hedges and the far tree lines are other models and stand.
