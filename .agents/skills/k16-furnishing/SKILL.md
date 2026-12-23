---
name: k16-furnishing
description: Import prepared GPA4 furniture into Kalkūnes apartments and verify house-specific placement, collision, appearance and damage in all five buildings.
---

# Apartment furnishing

## Inspect the source

Run `python3 .agents/skills/k16-furnishing/scripts/catalog.py` from the client root. The optional argument replaces the default `../../GPA4` source. The check reads `public/models/catalog.json` and verifies file digests, part lengths and index bounds. Keep GPA4 read-only. Check provenance and redistribution rights before including a model. Retain the slot, option, ASIN, source digest, finish and conversion settings for each selected piece.

Read GPA4's `tools/prepare-room-models.mjs` and `src/room-models.js`. Each part stores signed 16-bit positions scaled by `size/65534`, signed 8-bit normals divided by 127, RGBA bytes divided by 170 for RGB and 255 for alpha, one padding byte for odd vertex counts, then unsigned 16-bit indices. RGB can exceed 1. Apply optional axis rotation and slot yaw in degrees. Check metre scale, handedness, normals, winding, finishes and opacity against representative models.

## Fit the actual plans

- Adapt `rooms16`, `rooms_grid` and `furnish` in `blender/build_furniture.py`. Preserve fixed appliances, carpets and period character. Fit to measured wall spans, door swings and usable fronts. Keep 0.85 m clear at doors and 0.60 m for bathrooms and toilets. Skip unsuitable pieces and record why. Never move walls or openings to fit furniture.
- Reconcile existing mirrored H12 furnishings in `blender/build_yards.py` under KV. In `blender/build_k16.py` both decoration and collision exist before `build_site.copy_house` links 20 to 16. Separate furniture from that copy and generate both visuals and colliders by `(house, apt, room)`. Avoid inherited duplicates.
- Share prototype geometry and materials. Seed choices by stable identity. Keep collision resident past the 35 m furniture cutoff. Preserve `k16cell` and `k16h` behavior so damage removes the right pieces in just one house.

## Prove coverage

Compare exported models and collision records with the expected house and flat IDs from `$k16-world-validation`. Require actual GPA4 placements in all 219 homes. A metadata count alone cannot show this. Check paths with the 0.30 m body radius on a 0.10 m grid, then check in play including one-door rooms, narrow passages, switches and armor positions. Inspect representative interiors and verify independent damage in 16 and 20.
