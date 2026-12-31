# Eleven specialists for a local siege

This package builds on the seven ordinary rigs for [Kalkune #274](https://github.com/edgarMeinart/Kalkune/issues/274). It is optional. The ordinary build and the published model list have no dependency on it.

## Play or review

The [client PR](https://github.com/edgarMeinart/Kalkune/pull/306) includes the offline [camera studies](gallery.md) for all 28 appearances. The [client guide](https://github.com/artworklv/Kalkune/blob/feat/zombie-specialists/docs/zombie-specialists.md) explains how to play a siege on one machine with the [matching server](https://github.com/edgarMeinart/kalkune-16-server/pull/70). A regular server, the public site and the ordinary web export all leave the expansion off.

The [review draft for #274](https://github.com/edgarMeinart/kalkune-16/releases) needs repository write access. Use `gh release download zombie-realism-review-274 -R edgarMeinart/kalkune-16 -p specialists-pack.zip` for the local installer. Every zip includes its own SHA-256 list. To play with the current ordinary enemies, take only `specialists-pack.zip`. For all 28 looks add `zombie-set-274.zip` and use the guide's `--base` option.

| File | Contents |
| --- | --- |
| `specialists-pack.zip` | Eleven packed GLBs, their manifest and credits |
| `specialists-raw.zip` | Eleven raw GLBs and the timings of each rig, for inspection or repacking |
| `specialists-reels.zip` | One continuous film per actor, at 30 frames a second |
| `specialists-clips.zip` | A separate two-angle film for every clip and a contact sheet per actor |
| `specialists-review.zip` | Blender views, Godot web captures, model checks and results of the second build |
| `zombies-avif.zip` | All 28 animated AVIFs, their four-view plates and the local gallery |

## Rebuild from source

Use the specialist branch of this repository, Blender 5.3 with the MPFB profile, Python 3 with NumPy, SciPy and Pillow, gltfpack 1.3 and ffmpeg. In a new worktree first get the unmodified reference rigs for `data/glb/zombies-live`. The WIP zip supplies these. Keep it outside a directory with pending work. On a shared machine run Blender and the packer under a `heavy` lease as in the repository instructions.

```sh
gh release download zombie-realism-wip -p zombie-realism-wip.zip
unzip zombie-realism-wip.zip
python3 tools/fetch_assets.py
BLENDER=$(command -v blender) tools/setup_mpfb.sh
export BLENDER_USER_RESOURCES="$PWD/.blender-user"
blender -b --python-exit-code 1 -P blender/build_specialists.py -- look paint rig check pack
```

Look for eleven `OK 0` results and `11 of 11 specialists`. Use `data/glb/specialists/pack` as the input to `tools/specialists.mjs` in the Godot client. All packed outputs stay outside `web/public`. The binary files for wall, vehicle, door and dodge clips stay byte for byte as supplied by the game.

To work on one role, append its ID after the stages. For example, to rebuild the frog and inspect its hop and bite, use these commands.

```sh
blender -b --python-exit-code 1 -P blender/build_specialists.py -- look paint rig check pack frog
python3 blender/build_specialists.py check frog
blender -b --python-exit-code 1 -P blender/zombies/review.py -- \
  data/glb/specialists/zombies_frog.glb frog /tmp/frog-stills specimen gpu
blender -b --python-exit-code 1 -P blender/zombies/reel.py -- \
  data/glb/specialists/zombies_frog.glb frog /tmp/frog-films Leap Bite
```

Omit the clip names to render the full set. Keep the matching JSON next to the raw GLB. The bite timing comes from that file. For a full local playtest the installer requires all eleven roles. After unpacking the raw archive in `data/glb/specialists`, `python3 blender/build_specialists.py check pack` rechecks and packs the set without a new sculpt.

## Movement and surface detail

The body and clothing come from the shared MakeHuman recipes with role-specific proportions, wear, scars, hair, cloth tension and pose. The additions in `blender/zombies/specialists/` use original geometry and paint. The [credits](../web/public/LICENSE_zombies.txt) identify the sources.

- A torn reflective shirt, an uneven arm drive and a clenched hand identify the sprinter. The jumper folds its knees high. The frog opens its stance, inflates the silhouette of the throat and reaches forward with webbed hands.
- The spewer grips its stomach and retches. The carrier leans into the vent, with a seal, canisters and a filter over the face. Both use the same release time as the existing spit.
- Sharkhead leads the bite with its snout. The shark and the frog open their lower jaws before contact, snap shut and settle. A second UV set holds each vertex's offset from the hinge. In the client both visible tracks contribute to the angle, including transitions into and out of the bite.
- The chainsaw has an engine case, cooling fins, guard, exhaust and a loop of cutters around the guide bar. A second UV set encodes a position on the rail and a radial offset. The chain runs in the vertex shader. Pinhead's small skull sits between two fans of shuttering pins. Its main attack is a heavy two-handed slam.
- The succubus folds the wings around the bite. The incubus opens the spars as it calls. Wings follow the clavicles with a smaller contribution from the upper arms. The witch rolls her antlered head and lifts one arm as she calls from beneath a collar of leaves.

`performances.py` applies these changes over the source family tracks. The 331 tracks include shared behaviours such as falling and crawling. A counted track is a role and clip pair. The two-angle films show the authored poses at clip speed. The client also supplies travel, a clock for airborne movement and hit reactions. The films add the height of a jump to the leap clip and keep the actor in frame.

## Measurements

Each rig keeps the source family's 53 joints, event times and clip names. Each look uses one material, four 1,024 px maps, three meshes and at most four weights per vertex. The worker keeps Spit on the two carriers and Scream on the incubus. Four roles also keep Run1 when their family would usually discard it. They run across the fields with the witch and slow to a walk near the player. The left foot lands at time zero across the gaits. The client matches that phase through each transition. The row counts below include the existing binary tracks. The limit is 3,072. Slide is the largest measured displacement in a frame across the planted portions of the level-zero gaits.

| ID | Family rig | Near / middle / far triangles | Tracks | Rows | Slide (mm) |
| --- | --- | ---: | ---: | ---: | ---: |
| sprinter | thin | 13965 / 3426 / 1045 | 29 | 2154 | 0.0613 |
| jumper | thin | 13099 / 3483 / 1072 | 29 | 2154 | 0.1471 |
| frog | thin | 13405 / 3473 / 1020 | 29 | 2154 | 0.1755 |
| vomit | fat | 13813 / 3435 / 1047 | 31 | 1260 | 0.1019 |
| gas | fat | 13181 / 3426 / 1013 | 31 | 1260 | 0.3335 |
| sharkhead | thin | 13467 / 3430 / 978 | 29 | 2154 | 0.1567 |
| chainsawhead | avg | 13377 / 3420 / 971 | 29 | 2459 | 0.1093 |
| pinhead | brute | 12391 / 4167 / 1201 | 33 | 1526 | 0.1849 |
| succubus | fem | 13484 / 3435 / 1032 | 31 | 2762 | 0.2554 |
| incubus | avg | 13442 / 3410 / 1014 | 29 | 2526 | 0.1399 |
| witch | fem | 13611 / 3442 / 980 | 31 | 2762 | 0.2215 |

The 61 gait checks measured at least 0.180 mm of clearance. The eleven packed GLBs total 26,031,404 bytes, separate from the 36,154,076 bytes of the ordinary set. A fresh build in a second worktree passed the same checks with identical clip timings and row counts. Blender's simplifier retained one extra middle triangle and five extra far triangles on the spewer. Use the archive hashes to identify the reviewed files. Repack the manifest together with the models if you rebuild.

Each actor braces on the ground through the 11 prone, rising and low poses. The solver uses the lowest skinned vertex at each frame. It accounts for the headgear, hands and wings. The next check reads the compressed meshes with the half-precision animation matrices the web worker sends to Godot. In the 229 retained pairs with feet, the minimum boot clearance was 0.3318 mm. The fastest slide of a planted sole was 0.6828 mm per frame. The sample rates and results are in the review archive.

The five cuts use the existing head, lower arm and lower leg joints. The head comes off with its mask, antlers or engine. Wings and back pins stay with the torso. The worker extracts the five rigid pieces from each near mesh, including its material coordinates and ground contacts. Each loose part keeps the appearance of the body it came from. Secondary motion on the detached jaws and chain stops. Antlers, the saw blade, the spikes and the ends of wings are decorative and give no extra hit region. The silhouettes are wider than the underlying movement capsules, so wing tips and tools can pass through narrow door frames.
