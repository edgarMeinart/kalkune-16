---
name: k16-asset-pipeline
description: Audit Kalkūnes GLB and KTX2 sizes and duplicates, repack selected Blender exports, or model individual surveyed trees around house 16 with matching near and distant views.
---

# Kalkūnes assets

Work from the client worktree. Check `AGENTS.md` decisions 76 and 91, §§5.2, 5.5–5.8 and the relevant model section.

## Measure and repack

- Run `python3 .agents/skills/k16-asset-pipeline/scripts/glb_audit.py` before and after. An optional directory replaces `web/public`. JSON covers nested GLBs, including detail chunks. Image bytes count each distinct BIN range once per file. KTX2 bytes are included in image bytes, themselves included in GLB bytes. SHA-256 groups identify identical payloads by `path#index:name`. Duplicate bytes count copies beyond the first. Whole-file groups overlap image groups. Verify actual transfer, decode and GPU costs separately.
- Start from the matching source revision, pinned inputs (`tools/assets.lock.json`), seeds and Blender 5.3. Check local-only inputs before export. Keep `data/glb/` private to the worktree. Reproduce the unchanged baseline first and investigate unexplained drift.
- Pack only freshly exported names, e.g. `tools/pack_glb.sh k16.glb` with gltfpack 1.3. Omitting the names repacks every file. Verify the name is handled and the output was produced. Preserve `-kn -km -ke -kv -noq`, meshopt EXT, and per-asset KTX2 settings. Never quantize buildings. Detail and town have separate packers with broader side effects. For a changed treeline rebuild `blender/build_town.py -- --parts` and run only the `town_parts.glb` packing command from `tools/pack_town.sh` with its flags.
- Compare packed versions by named node, transform, extras (especially door `n`), primitive/material assignment, decoded geometry, UVs, normals and custom attributes. Check alpha, samplers, colour space, tints and packed roughness. Investigate unintended differences even if counts match. Review generated metadata and changed paths. For model, terrain or weapon changes run `python3 tools/points.py <client-worktree>/web/public/k16_meta.json` in the server worktree.

## Model a surveyed tree at 16

1. Use the site survey's stable tree ID, matched views, ground point, fork heights, trunk lean, crown gaps and uncertainty. Convert game (x,y,z) to Blender (x,−z,y). Trace connected tapered stem and primary limb paths in local metres. Preserve asymmetric forks and negative space. Seed finer branches and late-October twig clusters by ID. Keep inferred detail distinguishable from measured features.
2. **Mesh willows** in `blender/build_pond.py` include pond trees and rear `house_b/c/d` (§§2i, 2k). Feed explicit paths into `willow` tubes and attach pendulous twigs and hanging cards. Keep separate `solid__K0_pond`/`solid__K0_park` and `pond_leaves`/`pond_leaves_house` groups for collision, culling, wind and ambience. Preserve shore, clearance and park density. Replace conflicting generated placements in `build_site.place_trees` or `build_park.trees` without duplicating scan tops or disturbing paths and spawn bands.
3. **Instanced trees** use `Tree.branch` and `Tree.card` in `blender/build_trees.py`. Check that `fit` and `tubes` retain the surveyed silhouette at both bark levels. Bake eight colour/normal impostor views from that same model. Keep existing kind indices, sizes and collision radii stable. The 16-kind atlas is full. Plan additional capacity in both builder and `web/src/trees.js` before appending variants. Keep card pose, `CURVE`, UVs and distance logic aligned. Ranked geometry lives in `trees.bin` with offsets in `trees.json`. The GLB carries textures.
4. Preview with `TREES_ONLY=willow TREES_PREVIEW=/tmp/willow.png blender -b --factory-startup -P blender/build_trees.py`. For changed instanced models rerun without preview variables and pack `trees.glb` before rebuilding affected site data. Mesh willows export through `build_k16.py`.
5. Restart Vite for asset hashes. Replay matched offline `/?debug` views. Check trunk contact, collisions, shadows, wind, pond and park. For instanced trees compare thinning at 10–18 m and transition at 40–48 m with `k16.trees.volume = false` as the impostor reference. Restore volume and compare `k16.trees.state()` and frame times. Show park changes to the owner before commit.
