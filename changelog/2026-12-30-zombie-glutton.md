# Give the Glutton a lopsided gait and a double intake before it spits

[Kalkune issue 274](https://github.com/edgarMeinart/Kalkune/issues/274) · [Pull request #102](https://github.com/edgarMeinart/kalkune-16/pull/102)

The sagging waist pulls the trouser belt down on one side. A dark fringe breaks up the bald crown. Two passes at the lips left a flat patch over the mouth, so a third pass cut out the opening and left several broken teeth. The left arm guards the wound at rest.

In `BellyWalk` the weight pauses on both feet before the shoulder rolls across. `Spit` starts with two contractions. The back bows, the head snaps forwards at one second and the body rocks back to the side.

![glutton · Spit](img/2026-12-30-zombie-glutton/motion.webp)

## Review

The [draft review release for #274](https://github.com/edgarMeinart/kalkune-16/releases) is available to repository editors. Its name is **Zombie realism · local owner review for Kalkune #274**. The archive `glutton-review.zip` contains 31 separate 30 fps films and one continuous reel, 1,546 frames in total. The two views show the same motion at game speed. The game supplies forward travel. The archive includes the same-camera Godot comparisons and the check log. The raw and packed GLB files are in `glutton-models.zip`.

`blender/zombies/looks.py` shapes the waist and the head. `clips.py` gives the boss its own reach and balance. `blender/zombies/{walls,on_cars,dodge,heave}.py` adjust the grips and foot arcs of the contact tests for the finished bodies. The checks keep their existing limits.

## Ground contact

The closest point on the near mesh stayed between 0.50 and 2.15 mm above the floor through the 11 supported actions. The test takes the lowest point across the appearances on the same skeleton. It checks every exported frame, including the fingers and the backs of the boots. Only the emergence from the ground may start below it.

A second measurement used the packed meshes and half-precision matrices produced by the browser worker. Across 17 retained appearance and clip pairs with feet, the minimum boot clearance was 0.380 mm. The fastest slide of a planted sole during locomotion was 0.461 mm per frame.

## Hands and forearms

The swollen belly could lift the supporting hand 34 cm off the floor during the wind-up. The chest now rolls forward over the belly. The left palm takes the weight while the other arm swings clear. The upper row shows the bash and the lower row shows the wind-up on the ground.

The earlier pass is on the left and the final one on the right, with the same cameras in Blender.

![Hand positions before and after the change](img/2026-12-30-zombie-glutton/hands.webp)

`motion.py` and `clips.py` set the fingers and the weight on each palm. After the body settles, `support.py` and `rigfile.py` solve the elbow and wrist again using the surface of the hand. `check.py` checks the direction of flexion on both hands in every clip. In 262 loaded hand samples across `Crawl`, `CrawlIdle` and `CrawlAttack`, the largest horizontal wrist drift was 0.0117 mm per frame. The closest point on the supporting hand stayed within 1.00 mm of the floor on the shared near skin.

## From flight to contact

The first pass held the knees up until the end of `Leap`. A point on the near mesh could move 1.52 m between its final frame and the first frame of `LeapLand`. The legs now extend before the arms finish their reach. `support.py` and `rigfile.py` match both ends of flight to the fitted landing pose. `check.py` verifies the joint rotations and the root at both ends.

The web build uses compressed geometry and half-precision matrices. The largest displacement across the two frames after compression was 0.0001 mm, measured across 16,409 vertices at all three levels. The separate client change synchronizes the loop with the physical jump. An older client can still enter the loop at a random time.

## Checks

The packed rig takes 2.54 MB. The web export reduces it to 2.36 MB. The camera was in the yard. The run saved 26 views, including daylight, night and the flashlight at 1.5, 3, 9, 15, 24 and 60 m. It compared both detail levels at each switch and applied the five loss bits through the game’s cut and stump code. No connection to a public game server was made.

`python3 blender/zombies/check.py --contract original.json glutton` returned `OK 0`. The reference is a copy of the unchanged live `zombies_meta.json`. All 53 joints, their parents and their rest transforms match the original within tolerance. The rig uses 1036 of 3,072 rows with the existing binary clips. Each person has one material and four 1,024 px maps. At the near level, the largest measured horizontal step of a supporting sole is 0.1942 mm per frame. Minimum measured clearance in the gaits is 0.550 mm.

| Look | Height (m) | Radius (m) | Near triangles | Medium | Far |
|---|---:|---:|---:|---:|---:|
| glutton | 2.07 | 0.85 | 14270 | 4190 | 1268 |

![Day, night and flashlight from 3 metres](img/2026-12-30-zombie-glutton/glutton-light.webp)

![Head, both forearms and both calves in the game](img/2026-12-30-zombie-glutton/glutton-cuts.webp)

## Comparisons

The second game comparison under each appearance shows both versions at 1.5 m on the road. The gun and HUD are hidden. The review archive includes three angles for each version, 6 extra views.

In the game the original is on the left. In Blender it is in the top row.

### `glutton`

![Game comparison for glutton](img/2026-12-30-zombie-glutton/glutton-game.webp)

![Same camera on the road, original and revised glutton](img/2026-12-30-zombie-glutton/glutton-portrait.webp)

![Blender comparison for glutton](img/2026-12-30-zombie-glutton/glutton.webp)

## Limits

The jaw opening stays fixed on a given body. The rig has no jaw bone. The lower levels simplify teeth, hair and individual fingers. In the yard the grass can hide the bottom of a foot. The cut test isolates the rendering path by applying the same loss bits as a hit. It does not test bullet ballistics. The combined size and 128-body benchmark apply to the complete seven-rig set. The live models stay unchanged pending owner review.

## The complete set

All 17 appearances and 215 animation tracks are in `zombie-set-274.zip` on the draft release. It includes the seven raw files, the packed models in `models/`, the smaller files for the web in `web/`, the metadata, the license and the check logs. The seven separate review archives contain the individual films. The seven binary animation files and the live lock file stay unchanged. Only the owner can approve publication.

For a partial preview use the files from `web/`. All 128 combinations fit the budget with these files. Of the 128 mixtures made before web compression, nine partial sets go over budget. See `checks/sizes.json` in the archive.

### Silhouettes at 15 metres

Each row lies on a 15 m arc in the yard. From left to right the first row shows the worker, vest, jacket, suit, maimed man and crawler. Next are ribs, jaw, lurker, sport, blouse and screamer. The last row shows the two heavy figures, Brute, Siren and Glutton. The player aims low so the sights do not hide the figures.

| Original | Revised |
|---|---|
| ![Original group in the game](img/2026-12-30-zombie-glutton/live-lineup.webp) | ![Revised group in the game](img/2026-12-30-zombie-glutton/base-packed-lineup.webp) |
| ![Originals with labels](img/2026-12-30-zombie-glutton/before-fifteen.webp) | ![Revisions with labels](img/2026-12-30-zombie-glutton/fifteen.webp) |

### Cost and contact

- The seven packed models and the gore mesh total 36,154,076 bytes. The cap is 45,000,000 bytes. After the web export compresses the vertices, the full cast takes 33,415,996 bytes. The current cast takes 41,792,480 bytes at that stage. The busiest rig uses 2,762 of 3,072 texture rows. The near soles drift by at most 0.3967 mm per supported frame. The lowest sample of a supported gait is 0.550 mm above the ground.
- `tools/zombie_review.mjs` measured 128 visible bodies in the local Godot 4.7.2 web build at `43cf9ce8`. The two copies use identical game code. The same 22 near, 58 medium and 48 far bodies were on camera. Chromium used ANGLE OpenGL and the RTX 4060 Ti at 1280 × 720, with vsync and the frame cap off. The test used an exclusive browser lease. The tool checked the 3D viewport before each run and after each group. Both sets had a median of 825 draw calls, with the same render pipeline.
- After 18 seconds of warm-up each run measured seven groups of 500 frames. The first pair started with the original pack. The second started with the revised pack. Each set has 7,000 samples. The table gives the median of the fourteen group statistics in milliseconds. The median changed by +0.53%.
- After compression, 328 appearance and clip pairs with feet were sampled from the actual game palettes. The lowest boot was 0.3647 mm above the floor. Maximum slide of a planted sole was 0.6828 mm/frame. With the extra compression of the web build the lowest boot was 0.3640 mm above the floor and the greatest slide was 0.6831 mm per frame. The raw and packed measurements have different sample rates. See `checks/palette.log`, `checks/web-palette.log` and `checks/contracts.log` in the archive.

| Set | Median | 95th percentile |
|---|---:|---:|
| Original | 9.35 | 12.90 |
| Revised | 9.40 | 13.15 |

| Original crowd | Revised crowd |
|---|---|
| ![Original 128](img/2026-12-30-zombie-glutton/crowd-before.webp) | ![Revised 128](img/2026-12-30-zombie-glutton/crowd-after.webp) |

### What the browser and the films read

On Kalkune `b88c6f9` the worker converts the textures for the graphics card before handing them to the engine. I ran it on the 72 ordinary textures, 790 mip levels in all. It produced the same bytes from the pack before normal-map compression, the pack with compression and the web files. This held for BPTC, S3TC, ETC2 and the ETC2/ASTC combination. These are four codec settings on one machine. The browser also rendered the front and both sides of all 17 people again with both packs, 102 portraits.

The seven reels and 215 individual films decode at 1024 × 576 and 30 frames per second. All 10,558 decoded frames matched their positions in the corresponding reels. The animation sources have one more key at the end of each clip. In the complete ZIP, `checks/films.json` lists the first frame of each clip in its reel and the SHA-256 digests. `checks/textures.mjs` repeats the texture comparison on the two included versions.

### A second build

I rebuilt the 17 people from their Blender sources in a separate checkout with a separate model cache. All seven contract checks and the complete pack check passed. The second pack used 36,154,604 bytes including gore.

Five rigs reproduced every joint position and rotation exactly. Across all 215 clips and 10,773 frames, the largest difference was 0.3592 mm and 0.035° on the Brute, rounded up. Of the 51 meshes, only the worker at middle detail changed triangle count, from 3,403 to 3,404. The review archive includes the per-rig reports in `checks/rebuilt/` and the measurements in `checks/rebuilt.json`.

### Interaction clips

The four authoring checks rebuild poses from the current body. They passed 8 wall actions, 228 vehicle cases, 5 Brute interactions and 39 assertions on 12 dodges. The vault tucks one leg under the chest. The fingers uncurl as the palm takes the fall. The shins lift before the boots turn over on the roof. The climbing hand catches the raised hatch. The Brute retracts his foot before he steps off the vehicle. `blender/build_cars.py`, `build_walls.py` and `build_heave.py` now return integer exit codes. A false NumPy boolean previously made a clean run exit with an error. Contact thresholds are unchanged.

The old binary files have their own poses. A separate readback decoded all 186 interactions against both sets of packed meshes and compared 8,731 samples at 30 Hz. The largest joint difference was below 0.001 mm. This covers doors as well as walls, vehicles and dodges.

The meshes still intersect some surfaces in those fixed poses. In the worst vault frame the share of the medium mesh more than 6 cm into the wall rose from about 3.7% to 6.3%. For vehicles the worst share more than 4 cm inside rose from 3.9% to 5.0%. These are estimates based on the resting area of each triangle, divided among its three corners. Counting vertices alone gives extra weight to the more detailed fingers and shoes. The source adjustments above take effect on regeneration. This review keeps the shipped binary libraries intact, as required by the issue.

### Palm and knee placement

In `climb.py` the fingers press flat as each palm takes weight. They close on a blow. The hold on a sloping plate in `on_cars.py` keeps the arms closer to the body and turns the fingers outwards. A fist used to reach so far forward that the knee went through the roof. Its reach now follows the length of the arm. The body opens the knees and brings the hips up over the edge of the BTR. `dodge.py` uses the same finger poses.

The old test for the Brute reported a lost grip whenever the blend between reaching and holding passed through 90%. It could also skip a real contact at a release key. `heave.py` now remembers the requested grip before the arm solver runs. `build_heave.py` checks both hands throughout each lift. At 30 Hz all 28 loaded frames on the car and all 85 on the BTR met the target to within 0.01 mm. Moving just the left target 90 mm at the final release frame made the check fail as intended.

The left side uses the original binary movement and the right side uses the revised authoring script. Both use the new bodies. These are Blender comparisons on the same geometry. The game will still use the left-hand movement until the owner accepts new binary clips in a separate change.

![A double strike and a push off the roof](img/2026-12-30-zombie-glutton/roof.webp)

![A vault over sandbags and a climb onto the BTR](img/2026-12-30-zombie-glutton/edge.webp)

The worst frame of `TopFists` went from 5.01% to 0.28% of the middle mesh more than 4 cm inside the vehicle during the authoring work. The same measure for a sideways slide went from 5.51% to 0.24%. These estimates distribute the area of each triangle in its rest pose equally among its three corners. Some contact overlap remains, especially on slopes.

### Reproduce

Run `python3 blender/zombies/check.py` and `python3 blender/zombies/check.py --contract original.json` with the original metadata and unpacked live rigs. Run `python3 blender/build_<group>.py check data/glb` for `walls`, `cars`, `heave` and `dodge`. The two vehicle checks also need the unpacked Moskvich and BTR. The browser review accepts the modes `shots`, `lineup` and `bench` through the queue. The archive has a short local setup guide.
