# Camera studies of the 28 zombies

The [preview client](https://github.com/artworklv/Kalkune/tree/feat/zombie-specialists/samples/zombies) contains the animated AVIF files, one per appearance. Open `index.html` on disk to browse them. The viewer needs no game server. The same folder, the two fonts and their licence are in `zombies-avif.zip` on the [review draft for #274](https://github.com/edgarMeinart/kalkune-16/releases). With repository write access use `gh release download zombie-realism-review-274 -R edgarMeinart/kalkune-16 -p zombies-avif.zip`.

Blender imports each high-detail skinned mesh and its actions from the raw GLB. The actor moves through a loading bay, with a damp concrete floor, factory windows and fallen leaves. In the first five seconds, the camera makes a full turn around the walking, running or crawling figure. After that, a closer view shows an attack or a call. Three jumpers and three fast attackers also have a tracking shot. See `CAST` in [gallery.py](../blender/zombies/gallery.py) for the action names and viewing angles.

The measurements in [the main report](report.md) and [the specialist report](specialists.md) use the original time of each clip. A camera study can slow an action down to show it. The [shot list](https://github.com/artworklv/Kalkune/blob/feat/zombie-specialists/samples/zombies/cameras.json) records the speed and contact frame for each shot. The jump and charge shots add the travel usually handled by the game. The droplets, sparks and fog here use the 3D stage in Blender. In the browser the game uses its own effects. For a side-by-side comparison at game resolution see the [client changelog](https://github.com/artworklv/Kalkune/blob/feat/zombie-specialists/changelog/2026-12-30-zombie-specialists.md).

The final render uses Cycles with OptiX, motion blur, 64 samples per pixel and a 1080 × 1350 frame. The orbit takes five seconds. Additional views show an attack, an airborne pose, a charge or the face. The 64 shots across the cast contain 6,318 frames at 30 frames per second.

## Checks on the exported files

The 28 animations occupy 99,950,189 bytes. All 6,318 decoded frames were distinct. To check compression, FFmpeg converted the lossless renders to the same 4:2:0 BT.709 format as the films. Across those frames the mean VMAF was 99.89 and the mean SSIM was 0.9884. These figures measure the encoding only.

I extracted the gallery into a clean directory, disconnected the browsers from the network and opened the local page in Chromium and Firefox. Both browsers displayed movement for all 28 actors and loaded all 28 sheets. The [viewer test](https://github.com/artworklv/Kalkune/blob/feat/zombie-specialists/tools/zombie_gallery.mjs) also checks the shot boundaries, file hashes and reduced motion setting.

## Rebuild a film

Run these commands at the root of the specialist authoring branch. The versions used here were Blender 5.3.1, ImageMagick 7.1, FFmpeg and ffprobe 7.0, libavif 1.4.2 with AOM, and Python 3. Use a `heavy` lease for Blender on the shared machine. Use outputs from the two Blender builds, or unzip the review files under a temporary directory.

```sh
WORK=$(mktemp -d)
unzip -q zombie-set-274.zip 'raw/*' -d "$WORK"
unzip -q specialists-raw.zip -d "$WORK/raw/specialists"
unzip -q specialists-pack.zip specialists.json -d "$WORK/raw/specialists/pack"
blender -b --python-exit-code 1 -P blender/zombies/gallery.py -- \
  "$WORK/frames" frog --raw "$WORK/raw"
python3 tools/encode_zombie_gallery.py "$WORK/frames" "$WORK/films" frog
avifdec --info "$WORK/films/frog.avif"
```

With a source build, omit `--raw` and use the GLBs under `data/glb`. For a quick proof add `--contact --width 504 --samples 8` and use a separate output directory. It renders six poses of each shot and the action contact. The encoder requires every frame.

Add `--audit` to the Blender command for a geometry check without rendering. For each frame the script evaluates the skinned mesh and camera at the start, centre and end of the shutter. It checks the whole silhouette on the wide shots and the head on a close shot. No vertex may go below the floor.

I repeated this check using all 18 raw rigs extracted from the review archives. The 28 camera manifests matched the original run byte for byte. Across 18,954 shutter samples the minimum clearance was 0.536 mm. The greatest horizontal or vertical distance of a checked point from the centre was 86.79% of the distance to the edge of the frame.

A partial render writes each finished frame with a rename. `--resume` compares the raw model digest, Blender version, render settings, shot list and drawing scripts with `camera.json`. Use a fresh directory after a change.

## Rebuild the full set

Pass a list of names in place of `frog`, or leave out the name for all 28. Each actor has a directory of numbered frames and a `camera.json`. Frame numbers start at zero. Use `--resume` in Blender to fill gaps with the same settings. Start a fresh directory whenever the source art or scene changes.

```sh
python3 tools/encode_zombie_gallery.py "$WORK/frames" "$WORK/films"
python3 tools/encode_zombie_gallery.py "$WORK/frames" "$WORK/films" --check
python3 tools/zombie_plates.py "$WORK/frames" "$WORK/films"
```

The encoder uses AOM at quality 68 and speed 2. It checks the dimensions, codec, colour metadata, duration, decoded frame count, timing of each frame and loop count using ffprobe and avifdec. The animation repeats indefinitely. Some readers also expose the cover as a separate video stream. The four-view plates and portrait sheet use the inspected frames in [gallery-frames.json](gallery-frames.json). Each portrait has a frame number, a centre in relative image coordinates and a crop width as a fraction of the full width. The order follows the viewer’s 7 × 4 portrait sheet. Keep the HTML, CSS and JavaScript from the preview client next to the files when replacing them.
