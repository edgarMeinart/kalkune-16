# The city on the other bank, a look round a corner, tyre marks

Date: 2026-12-24. Pull request: [#78](https://github.com/edgarMeinart/kalkune-16/pull/78). The server does not change.

## What changes

- Daugavpils stands on the other bank of the Daugava in place of a wood: 6008 houses with the outline of the map and the height and roof of the laser scan, the heating plant with its chimney, the cathedral of Boris and Gleb, the cathedral of Martin Luther, the church of the Virgin Mary, the church of the Old Believers, the TV tower, Vienības tilts and the railway bridge. At night it shines and the river reflects it.
- Q and X (held) look round a corner. The body of the player bends for the others too.
- Tyres leave marks: rubber when a car brakes, slides, uses the handbrake or spins its wheels at the start; prints in soft ground; earth on the road.
- The patches of asphalt are no longer dark rectangles.
- The fog is thinner, the panels of the fence in the river are not drawn (nobody can pass there, as before).

## Pictures

| Before | After |
| --- | --- |
| ![](img/2026-12-24-city-lean-tyres/bank-before.webp) | ![](img/2026-12-24-city-lean-tyres/bank-after.webp) |
| ![](img/2026-12-24-city-lean-tyres/patches-before.webp) | ![](img/2026-12-24-city-lean-tyres/patches-after.webp) |

![The river from above](img/2026-12-24-city-lean-tyres/river.webp)
![At night](img/2026-12-24-city-lean-tyres/night.webp)
![The railway bridge](img/2026-12-24-city-lean-tyres/rail-bridge.webp)
![Round the corner of house 16](img/2026-12-24-city-lean-tyres/lean.webp)
![Left, upright, right](img/2026-12-24-city-lean-tyres/lean-bodies.webp)
![Braking](img/2026-12-24-city-lean-tyres/tyres-top.webp)
![Earth on the road](img/2026-12-24-city-lean-tyres/tyres-earth.webp)

## Checks

- Unit tests of the web code and the build of the page.
- In the game: the lean moves the eye 0.45 m to each side and back to 0; beside a wall it stops at 0.17 of the way; a sprint and lying down end it. A stop from 54 km/h leaves 120 pieces of marks.
- The city costs 1 to 4 ms of a frame (RTX 4060, 1280 x 720, other programs running).

## Known limits

- The facades of most houses have windows and a colour by rule; only the houses that Street View shows from the river have their real colour. The state of the city is that of the scan and the map of today, not 2011.
- Nobody can go to the other bank; a bullet leaves no hole there.
- The lean of another player was checked with test players, not with two connected pages.
