# Eleven optional opponents for a local siege

[Pull request #103](https://github.com/edgarMeinart/kalkune-16/pull/103) · [Kalkune #274](https://github.com/edgarMeinart/Kalkune/issues/274) · [Blender recipes and measurements](../zreport/specialists.md) · [Client PR #306](https://github.com/edgarMeinart/Kalkune/pull/306) · [Local play guide](https://github.com/artworklv/Kalkune/blob/feat/zombie-specialists/docs/zombie-specialists.md) · [Server PR #70](https://github.com/edgarMeinart/kalkune-16-server/pull/70)

Each new opponent has three levels of detail, one material and an animation library for its own proportions. The base seven skeletons and the public pack stay separate. The game and server must both opt in on this computer.

The left and middle frames show the ordinary outfit and the new specialist in the Godot web build. Both use the same camera at 1.5 m. The final column shows the whole model in Blender.

## The fast ones

The sprinter throws one shoulder forward to start its burst. The jumper tucks its legs for a long leap. The frog takes shorter hops from a low crouch. Its throat and webbed fingers change its profile even at rest.

![Sprinter](img/2026-12-30-zombie-specialists/sprinter.webp)
![Jumper](img/2026-12-30-zombie-specialists/jumper.webp)
![Bog frog](img/2026-12-30-zombie-specialists/frog.webp)

## The carriers

The spewer heaves against a stained shirt before spitting. The second carrier braces its arms and vents gas from the filters of a broken mask.

![Spewer](img/2026-12-30-zombie-specialists/vomit.webp)
![Fume carrier](img/2026-12-30-zombie-specialists/gas.webp)

## The heavy attacks

The shark leads the attack with its teeth. The mill worker sweeps a running chain across the target. A small head between fans of metal pins identifies the giant that charges and brings down both hands.

![Sharkhead](img/2026-12-30-zombie-specialists/sharkhead.webp)
![Chainsaw head](img/2026-12-30-zombie-specialists/chainsawhead.webp)
![Pinhead giant](img/2026-12-30-zombie-specialists/pinhead.webp)

## The winged pair and the witch

The succubus folds its wings for a draining bite. The incubus opens the wings to rally wounded allies. The witch turns her antlered head and raises a hand to call reinforcements.

![Succubus](img/2026-12-30-zombie-specialists/succubus.webp)
![Incubus](img/2026-12-30-zombie-specialists/incubus.webp)
![Swamp witch](img/2026-12-30-zombie-specialists/witch.webp)

## Fingers and ground contact

The witch closes her hand with her thumb across the fingers as she strikes. The carrier with the gas cylinders shifts its weight over a planted hand when crawling. The first export is on the left. The corrected hands are on the right, with the same cameras.

![The swamp witch and gas carrier in Blender](img/2026-12-30-zombie-specialists/hands.webp)

The exporter checks the bend at all three joints of each finger against the palm normal. The thumb moves into opposition as the hand closes. Over 2,882 loaded hand samples, the largest horizontal wrist drift was 0.0167 mm per frame. The closest point on the supporting hand stayed within 2.94 mm of the floor.

## From flight to contact

The frog and the long jumper already start and end their flight with the landing crouch. The other nine now gather their feet as they come over a fence. `performances.py` marks the two custom jumps so that the shared pose pass leaves them alone. In the 33 meshes of the compressed client preview the largest difference between the last flight frame and first contact was 0.0408 mm, measured across 168,710 vertices.

## Implementation and checks

`blender/build_specialists.py` combines the recipes in `blender/zombies/specialists/` with the shared sculpt, paint, bake, motion and rig export code. `tools/pack_glb.sh --specialists` writes to the specialist pack. `review.py` frames the new silhouettes. `reel.py` replays the jaw and chain motion from the exported vertices. `check.py` counts the extra tracks used in the client. The sources are in `web/public/LICENSE_zombies.txt`.

- Two Blender builds passed the geometry, joint, timing and contact checks. Each has 331 role and clip pairs. The maximum measured slide across 61 gaits was 0.3335 mm per frame. The highest row count from the Godot worker was 2,762 of 3,072. The eleven packed models take 26,031,404 bytes, or 24,281,824 after the web export. A lossless Zstandard pass saved 381,620 bytes. A separate readback compared all 121 levels of the normal maps and all mesh and clip streams byte for byte.
- After compression, 229 appearance and clip pairs with feet retained at least 0.3318 mm of boot clearance in the game palettes. Maximum foot drift was 0.6828 mm per planted frame. After the final web export the minimum was 0.330 mm and the maximum drift was 0.6831 mm. The contact solver also checks the fingers, wings and headgear when an actor lies down, hides or gets up.
- The ordinary pack and contract checks still returned `OK 0` for all seven rigs. The ordinary game has 36.15 MB of zombie models including the loose parts. The optional package has its own budget. The legacy web tests passed 140 of 140 tests and Vite built the game.
- The Godot debug web build recorded 336 views of the specialists. They include day, night and flashlight at 1.5, 3, 9, 15, 24 and 60 m, both meshes at each detail boundary and the five cuts. The [draft review](https://github.com/edgarMeinart/kalkune-16/releases/tag/untagged-dcc21398e7f54d70357d) holds the raw and packed models for repository editors.
- All 331 separate films matched their reels at every decoded frame, 16,036 in all. The review ZIP has the starting frames and SHA-256 digests in `checks/films.json`.
- On the web build of Kalkune `b88c6f9` the texture worker converted the 44 specialist images, 484 mip levels. The original, compressed and web files gave identical GPU bytes in the BPTC, S3TC, ETC2 and ETC2/ASTC configurations.

## Viewing the whole cast

The [camera studies](../zreport/gallery.md) show each full body from every side, followed by a closer action. `blender/zombies/gallery.py`, `gallery_stage.py` and `gallery_effects.py` pose the skinned mesh and set the cameras, lighting, floor and effects. The 64 shots passed a clearance and framing check at 18,954 shutter times. The source rigs came from the same raw archives as the review builds. `tools/encode_zombie_gallery.py` makes the animated AVIF files. `tools/zombie_plates.py` makes the still views for readers who prefer reduced motion.

The [28 animations and offline viewer](https://github.com/artworklv/Kalkune/tree/feat/zombie-specialists/samples/zombies) are in `samples/zombies/` in the preview client. The draft archive `zombies-avif.zip` also includes the two fonts and their licence. Both Firefox and Chromium played all 28 films from the extracted folder offline. The films have 6,318 distinct frames at 1080 × 1350 and 30 fps. Together they take 99,950,189 bytes.

The actors use the movement capsules of their families. A tool or a wing can extend through a doorway. The matching client makes 55 loose pieces from the near meshes and carries the current pose into each throw. The optional models and their clips have not been released to live players.
