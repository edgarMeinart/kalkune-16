# The fences, the lamps and the signs fall, the gates open

Date: 2026-12-24. Protocol 14: the server of the same day is necessary. Pull request: https://github.com/edgarMeinart/kalkune-16/pull/79.

## What changes

- A car knocks down the fences, lamp posts, signs, bins and benches of the streets and yards when it is fast enough for them. An explosion and enough bullets do it too.
- What fell lies there for all players, also for those who come later, until the map is restored. Nobody and nothing is stopped by it.
- A lamp that falls goes dark and takes its wires with it.
- The gates and the wickets open and close with the key E for all players. They can be knocked down too.

| Thing | A Moskvich goes through from | Other ways |
| --- | --- | --- |
| Wire, wire mesh, rails, pickets | 4–8 km/h | bullets, a blast |
| Sheet steel | 11 km/h | bullets, a blast |
| Steel lamp post | 38 km/h | a near blast |
| Concrete lamp post | 60 km/h | a near blast |
| Concrete and brick walls | never | a near blast |

| Before | After |
| --- | --- |
| ![The yard with its picket fence, wicket and bench](img/2026-12-24-things-fall/yard-before.webp) | ![They fall](img/2026-12-24-things-fall/yard-after.webp) |
| ![The gate is closed](img/2026-12-24-things-fall/gate-closed.webp) | ![The gate is open](img/2026-12-24-things-fall/gate-open.webp) |
| ![Two lamps shine at the junction](img/2026-12-24-things-fall/lamps-night-before.webp) | ![They lie and are dark](img/2026-12-24-things-fall/lamps-night-after.webp) |

![Panels of sheet steel after a blow: one flies over the road, one leans on the house](img/2026-12-24-things-fall/panels.webp)

## Changes

- New: `web/src/thingKinds.js` (what breaks and how strong it is), `web/src/things.js` (the state, the fall, the gates). They read the rows of instances that the tiles have today: no tile is built again.
- The number of a thing is its place. The server has no list of the things and needs no release for a new tile.
- `townWorker.js` gives each thing a collision of its own; `physics.js` has boxes for the things only near a body.
- `AGENTS.md`, section 2v; requirement 85.

## Checks

- Two pages and one that joined later, on a local server, in Kalkūni at the crossing, with the published tiles: after the blows all three pages had the same 10 things down and the same gate open.
- The Moskvich at 36 km/h stopped at the concrete lamp post; at 86 km/h it felled two of them. At 30 km/h it felled a sign, at 36 km/h a panel of sheet steel. A rocket felled 3 panels and 2 posts; the AK-74M needed 2 magazines for a panel of sheet steel.
- On foot: the standing fence stopped the player, through the gap he walked.
- 19,845 things in the 173 detail files that could be read, 19,845 different numbers. 14 to 34 boxes in the physics round a car, none without a body.
- The fullest tile (3415 things): 3 to 7 ms on the page, about 40 ms in the worker, on a busy machine.
- `web/test/things.test.mjs`, `web/test/thingsFall.test.mjs` (the real physics without a picture), 6 new tests of the server.

## Known limits

- The site round house 16, the concrete fence on the border of the territory and the fences and wire poles of the lake do not fall: they are not instances.
- The game has no melee weapon and no vehicle heavier than the Moskvich.
- The flight is each page's own: a panel can come to rest at a slightly different place on two pages.
