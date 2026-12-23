---
name: k16-site-survey
description: Match supplied Kalkūnes Street View screenshots to local GIS and replayable game views. Use for exterior and individual tree surveys around houses 14, 16, 18 and 20.
---

# Site survey

Read client AGENTS.md §§2, 3 and 7 and the relevant house sections. Keep reference images, crops, overlays and inventories local outside Git. Leave originals untouched. Never upload references, feed them to `tools/street/review.py` or copy them into textures. From the client root run `python3 .agents/skills/k16-site-survey/scripts/inventory.py` to scan `../screenshots`, or supply another directory. JSON lists byte duplicates, repeated numeric stems and inclusive gap ranges between observed numbers. Preserve IDs. File order proves neither route nor date.

## Register each view

- Record filename, capture date if shown, viewport excluding UI, visible labels and occlusions. Match two or more fixed anchors such as building corners, porch spacing and road bends against `data/k18/osm_site.json`, footprints and relief. Use `tools/geo.py` and `Frame().wgs_to_game(lat, lon)` for game x,z in metres. Check a third landmark or another view and report alignment error. Leave ambiguous locations unresolved.
- In offline `/?debug`, replay `k16.place(x, feet, z, yaw)` then `k16.look(yaw, pitch)`. Gravity moves the player. Save arguments in metres and radians, settled `k16.camera.position`, quaternion, vertical FOV, viewport, lighting and revision. Yaw zero faces −z. The 1.63 m standing eye differs from the estimated 2.5 m panorama eye. Use a controlled camera for photo overlays or record the discrepancy. Allow for the documented roughly 8 m positioning error on the drive at 16. Mark estimated poses and untested replays.
- For each named feature record image IDs and pixel locations, direct observations, GIS or model evidence, inference, discrepancy and suggested action separately. Rate identity and dimensions independently. High confidence needs corroboration, medium a clear single view, low a partial or conflicting match. Give reasons and bounds. Hidden features remain unknown.

## Prioritize trees around 16

Track each trunk across views by base, parallax and distinctive forks. Record stem count, lean, first fork height, branch angles and taper, drooping twigs, bark, crown spread, gaps and asymmetry against storeys. Separate species guesses from visible form. Compare with `blender/build_pond.py` WILLOWS (pond right, left, middle and rear house_b, house_c, house_d), entrance trees A–D including possible rowan, and `data/park.json` canopy heights. Scan peaks and generated fill do not establish trunk positions. Preserve individual silhouettes, late October, mesh willows, economical distant trees and the dense tall park with dirt paths, no lamps or benches.

## Check exteriors

- **16 and 20** share the design. Distinguish their orientations. Check paired basement/stair doors, mossy canopies, pipe posts, benches, light wells, white sashes, balcony screens and flower boxes.
- **14** follows edition 02 and owner photo precedence with brick ends. Check three through entrances, refuse doors, recessed street doors, yard niches and loggias.
- **18** retains pre-insulation facades. Check five paired entrances, bent wing, brick piers, aggregate bands and loggias.
- Include only confirmed surroundings such as pond banks, curbs, paths, poles and garage fences. Reconcile existing objects before suggesting additions. Respect the 2011 yards and Soviet-era street character. Flag later alterations and owner exceptions explicitly.
