# Windows, the flight after a death, the quick run of the time

Date: 2026-12-23. Pull request: [#67](https://github.com/edgarMeinart/kalkune-16/pull/67). Server: [#20](https://github.com/edgarMeinart/kalkune-16-server/pull/20).

## What changes for the player

- At a window the HUD shows `Space` with a pictogram: the player jumps out. Whole glass breaks for all players. Shift jumps farther. It also works from outside, where the sill is low enough.
- `V` at a window puts the gun on the sill. A gun with a bipod stands on it, another one lies on the frame. The view then turns only as far as the gun does. A step, Space, C, Z or V takes it up. The RPG-7 and C4 cannot lie there.
- After a death the camera goes up from the body, over the roofs to the place of the respawn and down into the new eyes, without colour until the last second. It takes the same 5 s as before.
- A chosen time of day runs there in 3.5 to 7 s: the sun and the clouds move, the windows light up, the page shows the clock. A chosen weather comes in the same time (before: at once and 20 s).

![The prompts, the bipod on the sill, the sights](img/2026-12-23-windows-death-time/window.webp)
![The flight after a death in a flat](img/2026-12-23-windows-death-time/death.webp)
![The run from the day to the evening](img/2026-12-23-windows-death-time/time.webp)

## Research

- PUBG: Space jumps through a window only toward a free opening; bars and obstacles stop it. [Inven Global](https://www.invenglobal.com/articles/3549/pubg-pbe-all-about-vaulting-and-climbing)
- Call of Duty: Modern Warfare (2019): the rested gun has less recoil; a move lets it go. [Activision](https://blog.activision.com/call-of-duty/2019-08/Modern-Warfare-Multiplayer-First-Look-New-Gameplay-Mechanics)
- Battlefield 6: a prompt shows where a bipod can stand. [IGN](https://www.ign.com/wikis/battlefield-6/How_to_Deploy_Bipod)

## Changes

- New: `web/src/windows.js` (which window, is the way free), `web/src/deathView.js` (the flight).
- `main.js` (the jump, the rested gun), `game.js` (factors, glass, death), `autumn.js` (the run), `glass.js`, `detail.js`, `hud.js`, `menu.js`, `net.js`.
- Protocol 12: `smash`, `next`, a state flag for the gun on a sill. The server and the client go online together.

## Checks

Production build in Chromium on an RTX 4060, a local server, a second client that watched and shot.

- Windows where a player can stand: jump possible at 1898 of 1908 on the site (in 10 windows of the quarter something stands in the way) and at 67 of 67 in 4 detailed houses.
- Bullets of a burst of 1.5 s, standard deviation sideways / up (mrad), standing → on the sill:

| Gun | From the hip | In the sights |
| --- | --- | --- |
| ПКП «Печенег», bipod | 63 / 144 → 16 / 38 | 14 / 117 → 5 / 28 |
| АК-74М, no bipod | 26 / 62 → 13 / 33 | 8 / 49 → 2 / 27 |

- Also: back to the window, lying, RPG-7 in the hand, a shot during the jump, a jump from the rested gun, broken glass, a death in a flat, in the yard, in a car and during a jump.
- After the merge with the new sun shadows (other agents used the machine at the same time): time from 14:34 to 09:01 with rain in 6.3 s, median frame 16.7 ms, 95 % under 33.4 ms, longest 83 ms; flight after a death: median 33 ms (16.7 ms before the merge), longest 50 ms.
- `web/test`: windows and flight; server: 95 tests.

## Known limits

- The game has no damage of a fall, so a jump from the 5th floor does not hurt.
- The other players see a player at a sill upright, with the bipod open: there is no pose for it.
