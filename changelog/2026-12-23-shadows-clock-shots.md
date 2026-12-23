# Steady shadows, a slower day, one sound for one shot

Date: 2026-12-23. Pull request: [#66](https://github.com/edgarMeinart/kalkune-16/pull/66).

## What changes for the player

- In a fast car the shadows no longer come and go. They fade in softly 100 to 70 m ahead.
- A day is 2 hours in place of 24 minutes, and the shadows of the sun move without jumps.
- A shot is one sound. The clink of the falling case after each own shot is gone, and a burst of an AK sounds like one gun.

## Causes

- Shadows in the car: the sun shadow map was a box of 160 × 160 m with a hard edge that jumped by 32 m, each 2 s at 60 km/h. At each jump the light was placed from the old middle of the map and aimed at the new one: the map had another direction of the sun until its next change. In the yards other boxes went on at 80 m from each house.
- Jumps of the sun: the map changed each 0.4° of the sun, each 1.6 s; the end of the shadow of a house jumped by some decimetres.
- Second sound: `shell` 0.35–0.55 s after each own shot, when the shot is already silent. `ak_5` and `ak_6` were another recording: 5 dB louder, the bang 50 ms later, 2.5 times as long.

## Changes

- `autumn.js`: one area of the map round the camera everywhere (`aimShadow`, `fitShadow`), a fade in the shader (`SHADOW_FADE`), `SUN_STEP`. `setRoam` and the boxes of `setDry` are gone.
- `DAY_RATE` 1/300 here and in the server.
- `audio.js`, `tools/fetch_sounds.py`, `web/public/sfx/`.

## Checks

Production build against the version that was online, Chromium on an RTX 4060, 1600 × 900.

| | Before | After |
| --- | --- | --- |
| Wrong direction of the sun in the map, on a road at 60 km/h | up to 7.57°, in 27 % of the frames | 0° |
| Lag of the map behind the sun, the clock runs | up to 0.25° | up to 0.046° |
| Frame on the road, median / 95 % | 17.0 / 22.1 ms | 16.7 / 20.4 ms |
| Frame in the yard of house 16, median / 95 % | 18.7 / 27.1 ms | 17.8 / 28.4 ms |
| Sounds of 10 own shots of the AK-74M | 10 `ak`, 10 `shell` | 10 `ak` |

`bun test test/`: 8 pass. `k16.lights.unpatched()`: `[]`. Server: 93 tests pass.

The same place and the same hour on the way, before (the shadow lies in a wrong place) and after:

![Before](img/2026-12-23-shadows-clock-shots/before.webp)
![After](img/2026-12-23-shadows-clock-shots/after.webp)

## Known limits

- Farther than 100 m from the camera there are no shadows of the sun, also at the houses of the yards.
- The night is longer too: from 16:45 to 07:15 it takes 72 minutes. The time menu (P) moves the clock.
- Not measured with a real drive in the car: the camera moved along a road at 60 km/h. The sound was checked by its events and levels, not by ear.

Server: [PR #19](https://github.com/edgarMeinart/kalkune-16-server/pull/19).
