# Steady shadows, a slower day, one sound for one shot

Date: 2026-12-23. Pull request: PRLINK.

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

MEASURED
