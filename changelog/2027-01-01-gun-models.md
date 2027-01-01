# Eight guns that are modelled here

`web/public/arsenal2.glb` has eight guns for the new game (numbers 17 to 24): АКМ (АКМН), СКС, винтовка Мосина 1891/30 with the PU on the mount of Kochetov,
ТОЗ-34, Сайга-12, ППШ-41, ДП-27, РГ-6. No outside model or texture is in them.

![The guns from the side and near](img/2027-01-01-gun-models/guns.webp)
![Through the sights of each gun](img/2027-01-01-gun-models/eyes.webp)

## What is new

- `blender/weapons/gun_kit.py`: modelling tools in mm (carved wood between curves, pressed steel, springs, checkering, rounds, leaf sights) and the
  materials (blued steel, worn enamel, shellac on birch, walnut, resin). `blender/weapons/w_<id>.py` has one gun each.
- `blender/build_guns.py` builds them, tests the sizes and the line of the sights, bakes one set of maps for each gun and writes the GLB. An empty map stops
  the build: without free memory on the graphics card Cycles only logs an error.
- Moving parts are nodes of their own: bolt, magazine, trigger, selector, the barrels of the ТОЗ-34, the cylinder and the swinging front of the РГ-6, the pan of
  the ДП-27 with its bipod, the stripper clip of the СКС.
- `tools/gun_moves.mjs` and `tools/gun_clips.mjs` make the arms on six of them: the places of the hands on a straight stock, the bolt of the Mosin rifle after each
  shot and its single rounds under the scope, the clip of the СКС, the broken barrels of the ТОЗ-34, the drum, the pan, six grenades into the РГ-6. When an arm is
  too short for a place, the gun comes nearer. АКМ and Сайга-12 use the clips of the АК-74М.
- The atlas of `build_attachments.py` can cut long parts (`step`); the modules do not use it.

## Checks

Sizes of the models against the real ones, mm:

| Gun | Length | Barrel | Sight radius | Triangles |
| --- | --- | --- | --- | --- |
| АКМ | 880 (880) | 415 (415) | 378 (378) | 27 728 |
| СКС | 1020 (1020) | | 480 (480) | 30 477 |
| Мосин | 1232 (1232) | 730 (730) | | 38 944 |
| ТОЗ-34 | 1160 (1160) | 711 (711) | | 45 725 |
| Сайга-12 | 910 (910) | 430 (430) | 356 | 27 587 |
| ППШ-41 | 843 (843) | | 368 | 24 700 |
| ДП-27 | 1270.5 (1270) | | 610 (615) | 36 104 |
| РГ-6 | 690.5 (690) | | | 35 282 |

The build sends a ray from the eye over the tip of each front sight: no line is blocked. The game test is in the pull request of Kalkune.

## Known limits

- The sight radius of the Mosin rifle follows the photo (596 mm), not the data sheet (622 mm).
- The chambers of the РГ-6 look empty: the front disc covers them, and the grenades show only in the hand.
- The textures are 2048 px in the file; the game shows 512 px, as for all guns (requirement 80).
- `GUNS_BAKE` with some guns is only for the computer that baked the others: another one packs the UV islands in another way. Bake all guns there.

The photos for the proportions come from Wikimedia Commons (Armémuseum and others). They are not in the repository.
