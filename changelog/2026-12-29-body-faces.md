# The bodies with the faces of the menu

Date: 2026-12-29. Issue: [Kalkune #164](https://github.com/edgarMeinart/Kalkune/issues/164).

`blender/build_faces.py` makes seven young men (looks 0 to 4, 10 and 12) and three women (looks 5 to 7) for the new game. Each one has the head, the hair, the glasses and the clothes of the portrait in the menu. Look 4 has a stocky body. This page does not load the new files, so nothing changes for a player of this version.

- The input is the published body files of `web/public`. The bones, the clips and the meshes that are there do not change.
- The results are `chars_m.glb`, `chars_f.glb` and `chars_meta.json` in `data/glb/faces/out/`, which is not in git. Kalkune has them in its model release.
- `blender/faces/likeness.py` finds the shape of a head from places in the portrait and writes `heads.json`.
- Only the stages `base` and `views` need Blender. The others need Python with numpy, scipy and Pillow. The ten people take about 1 min.
- The portraits come from the repository Kalkune beside this one. No photo is used.

The pictures, the cost and the limits are in the [changelog of Kalkune](https://github.com/edgarMeinart/Kalkune/blob/main/changelog/2026-12-29-body-faces.md).

Files: `blender/build_faces.py`, `blender/faces/`, `blender/elders/merge.py` (`join` is a function of its own), `blender/build_chars.py` (a comment), `AGENTS.md`.
