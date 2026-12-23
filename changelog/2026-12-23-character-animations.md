# The animations of all actions

Date: 2026-12-23. Pull request: [#68](https://github.com/edgarMeinart/kalkune-16/pull/68). Server: [#21](https://github.com/edgarMeinart/kalkune-16-server/pull/21).

## Cause

A check of each action that a player can do showed 13 without an animation of their own. The other players saw a neighbour or nothing:

| Action | Before | Now |
| --- | --- | --- |
| Swim | the crawl of the floor, lifted into the water | strokes along the surface, a dive tilts the body; in place he treads water with the gun up |
| Ladder | slides up, upright | hands and feet on the rungs, the gun away, the face to the ladder |
| Jump | one pose in the air | push, air, landing in the knees by the speed of the fall |
| Run on a stair | the pose of a jump | a run |
| Jump out of a window | the pose of a jump | the left hand on the sill, the legs drawn in |
| Gun on a sill | stands upright | knees and hips bent, the eye at the sights |
| Lie down, get up | a blend of 0.25 s | over the knees and one hand (0.85 and 0.95 s) |
| Turn in place | the whole body spins | the chest first, then a step of 60° |
| Walk aside | the hips turn, the feet slide | a step aside, to 2 m/s |
| Sprint with a gun | aims in the run | the gun across the chest; a shot or a reload brings it up |
| Door, switch, charge, vest | nothing | the left hand reaches out |
| Change of the gun | the new gun is there | the draw clip of the gun |
| Thrown out of a car | a stiff body, rotated | face down along the flight, slides, gets up |

An armed player also moves the chest against the hips in a walk.

![Jump, window, lie down, get up](img/2026-12-23-character-animations/jump-window-prone.webp)
![Sprint, step aside, turn, sill](img/2026-12-23-character-animations/run-step-turn-sill.webp)
![A second client on a ladder of house 16](img/2026-12-23-character-animations/ladder.webp)
![Swimmers in the lake](img/2026-12-23-character-animations/swim.webp)

## Changes

- New: `tools/build_anims.mjs`, `tools/anim_lib.mjs`, `web/public/anims_m.glb`, `anims_f.glb` (27 clips for each body, 290 KB each). Motion capture: Quaternius Universal Animation Library (CC0).
- `actors.js` (one-shot clips over the pose, the new states), `game.js` (floor under the others, actions), `main.js` (the ladder of another player).
- Protocol 13: `act {a}`. The server and the client go online together.

## Checks

- `web/test/anims.test.mjs`, both bodies, on the packed files: closed loops, nothing under the floor, a held rung moves less than 15 mm, a planted foot less than 20 mm, the hands on the carried gun less than 8 mm, no jump of a joint between two frames.
- Production build in Chromium, a local server, a second client that walked, turned, ran, jumped, climbed, lay down and changed the gun; a run up and down a stair of house 16 is a run in each sample.
- 16 players near the camera: 0.54 ms (sprint) and 0.45 ms (standing) of CPU for a frame.
- The throw out of a car: the poses in steps on a test player, not in a real crash.
- Server: 96 tests.

## Known limits

- Getting into and out of a car has no animation: the player is in the seat at once.
- A player who lies moves only the magazine in a reload.
- The charge (C4) does not show in the hand of the others.
- `Sill` has one height: at a very low or high sill the gun is not exactly on it for the others.
