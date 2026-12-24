# Into the car, a reload on the floor, the charge in the hand, the height of a sill

Date: 2026-12-24. Pull request: [#69](https://github.com/edgarMeinart/kalkune-16/pull/69).

## Cause

The four known limits of [the animations of all actions](2026-12-23-character-animations.md):

| Action | Before | Now |
| --- | --- | --- |
| Get into a car, get out | in the seat, or beside the car, at once | he steps to the door, bends under the roof, sits down and draws the leg in (1.0 s); out: 0.75 s |
| The same in the own view | a jump of the camera | the eye goes by the open door in 0.8 s, out in 0.5 s; no gun and no shot on the way |
| Reload while he lies | only the magazine moved | both hands: the gun turns, the left hand changes the magazine |
| C4 | empty hands | the charge lies on the right hand; the hand puts it on the wall, and the next one comes out of the bag |
| Gun on a sill | one height | 6 heights from 0.5 m to 1.25 m and the poses between them; he kneels at a low sill |

![Into the car and out](img/2026-12-24-car-prone-c4-sill/car.webp)
![Reload on the floor: AK-74M, PM](img/2026-12-24-car-prone-c4-sill/reload-prone.webp)
![The charge on the wall, in a walk; sills of 0.5 to 1.25 m](img/2026-12-24-car-prone-c4-sill/c4-sill.webp)

## Changes

- New clips in `anims_m.glb` and `anims_f.glb` (290 KB to 780 KB each; most of it are the 26 reloads).
- New: `web/src/ride.js`. The seat is taken and freed at once as before; only the picture takes time, in the frame of the car, so it can drive off. The door stays open until the body is in.
- The page finds the window of another player and takes the height of its sill. No change of the protocol or the server.

## Checks

- `web/test/anims.test.mjs`, both bodies, on the packed files: hands and elbows of each reload over the floor, no jump of a joint, the eye 0.4 m over the sill, the head under the edge of the roof, the end of the clip in the seat. `web/test/ride.test.mjs`: the steps to the door, a car that drives, a blocked door, a player who runs away.
- Production build in Chromium with a local server and a second client: took a seat, got out and ran, put a charge on the ground, reloaded it, laid the gun on a sill of 0.93 m.
- The own eye in and out: at most 0.11 m between two frames.
- 16 players near the camera: 0.45 ms (standing), 0.56 ms (sprint), 0.52 ms (sill), 0.44 ms (C4) of CPU for a frame.

## Known limits

- A player who takes a seat on the far side of the car starts at that door: he does not walk round the car.
- At a sill of 0.5 m the eye of the others is up to 0.15 m too high: a man does not sit lower on his heel.
- A new gun drawn while he lies has no clip of the arms.
