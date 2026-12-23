# Kalkūni optimization, reconstruction and furnishing

## Restart and resume

The first execution started at step 1 after restart in the
`kalkune-16-astra-optimization` worktree on `purpose/astra-optimization`. The client base
at setup was `cb9518b`. For the open items see the execution record below.
If upstream changes affect a scenario, measure that baseline again.

Check that Codex loaded the seven project roles and five `k16-*` skills. A trusted
project is required for the local configuration. Read AGENTS.md §§5.5–5.8 and the
sections for the assigned feature, even if the automatic instructions end earlier.
Keep main checkouts unchanged. Use a matching server worktree from fresh
`origin/main` when regenerating server data or changing the server.

Paths below are relative to the **client worktree**. The owner's `../screenshots/`
and `../../GPA4/` are read-only sources. Keep originals, working comparisons, raw
traces and machine-specific settings outside Git. Save player-facing assets in the
client so a normal build works without those sources.

At setup, `blender` and `gltfpack` were absent from the shell path and
`data/town/dist/` was missing. Locate matching tools and tiles in step 1. Until
the requested tile version loads, label runs as partial and defer streaming claims.

## Execution record

See the [measurements, comparisons and limitations](changelog/2026-12-23-world-performance.md).
The baseline used the setup commit `8583278` with the warm-up reference
corrected on both sides. The seven roles and five skills were available.
The local tile set matched `ca9d5a4d03`. Raw traces and survey files are
in the sibling `astra-evidence` directory, outside Git.

- Survey files include the complete inventory, the original and refined
  poses, and the supplemental candidates for views 25, 26 and 30.
  A road-only match in 26 remains tentative.
- The runtime pass reached the cold time goal in the measured run. The
  p95, transfer and peak RSS goals remain open. The first ground crater
  can still stall rendering.
- The tree and facade work covers six willows, three smaller trees and four
  apartment blocks. The parking geometry and age of road markings, the
  drive-side birch and the obscured sides of trees need more evidence.
  Exterior work and the visual acceptance gate remain open. The
  loggia row of 18 and the street front of 20 scored 7.5/10.
- All 219 flats have a checked CC0 piece. The live room probe reached
  1,189 rooms and found 1,214 clear switch approaches. The offline
  planner still flags the same 19 flats as before. See the review for
  the six narrow balcony thresholds in house 12.
- The verification pass is recorded even where a goal was missed.
  Keep these changes on this branch for review.

The [exterior follow-up](changelog/2026-12-23-exteriors.md) covers the four
priority facades, trees and drives at 16. The owner selected the parking
layout in 7 and 17–18 with the wear in 31. All eight facade views now
score at least 8/10. The full neighbourhood pass in step 5 remains open
for the surrounding fences, garages and utilities.

## Team

The primary Codex session is the mediator. Delegate by role, give each worker an
explicit file list and an acceptance check, and integrate the results. Use fresh,
bounded context and short reports. Run only independent assignments concurrently,
up to seven subagents or the session limit. Serialize shared exports and performance
runs. Only the mediator handles branches, commits and integration.

| Role | Model and effort | Assignment |
|---|---|---|
| advisor | GPT-6.3 Astra Max | Review the baseline, pilot designs, evidence and final acceptance independently |
| renderer | GPT-6.3 Astra High | Three.js frame time, visibility, memory and streaming |
| assets | GPT-6.3 Astra High | Blender exports, compression, materials and individual tree geometry |
| surveyor | GPT-6.3 Astra Medium | Match the photographs to the site, document trees and implement verified exterior details |
| furnisher | GPT-6.1 Terra High | Import selected GPA4 models and fit them in the five houses |
| tester | GPT-6.1 Terra Medium | Playwright CLI, visual comparisons, routes and multiplayer |
| auditor | GPT-6 Luna High | Run the exact inventory and regression checks requested |

Pilot runs favored explicit scripts for counts. Luna Low and Medium miscounted linked
flats. Luna High verified the binary layout of all 746 prepared models. Use the
advisor at decision points and escalate ambiguous evidence to the mediator.

An offline Meshopt trial on 33 prepared GPA4 variants across 12 furniture families
reduced 826,536 bytes to 375,314 bytes including part headers. Decoding reproduced
the input bytes. Compare that approach with the existing GLB path on the same
selection, including transfer, decoding, memory, draw calls and collision costs.

## Implementation order

- [x] **0. Prepare.** Install project roles, skills and read-only checks. Stop for restart.
- [x] **1. Freeze the baseline.** Use [$k16-world-validation](.agents/skills/k16-world-validation/SKILL.md)
  and [$k16-benchmark](.agents/skills/k16-benchmark/SKILL.md). Check Bun, Blender 5.3,
  gltfpack 1.3, source textures and local terrain tiles. Install web dependencies with
  `bun install --frozen-lockfile`. Record town tile availability and failures. Reproduce
  a clean export before attributing changes to an optimization.
- [x] **2. Survey.** Use [$k16-site-survey](.agents/skills/k16-site-survey/SKILL.md).
  Rescan every image. Setup found 30 files, 29 unique, identical 1 and 2, and no 27.
  Keep an entry for each file, including duplicates and unresolved views. Save a
  replayable camera and independent landmarks for each match. Treat map labels as
  clues. The orientation and neighbours distinguish 16 from its rotated copy 20.
- [x] **3. Optimize before adding detail.** Use [$k16-asset-pipeline](.agents/skills/k16-asset-pipeline/SKILL.md).
  The initial audit found 9,083,937 bytes of repeated embedded images in 55 GLBs.
  Check which duplicates load together. Test KTX2 sharing, load scheduling, shader warm-up, geometry
  reuse, occlusion, shadow updates, worker decoding, tile integration and eviction.
  Profile each candidate separately. Keep changes that improve measured costs at
  equivalent quality. Retain Three.js, Meshopt, KTX2, the 1,200 m view and current
  graphics options. Preserve near collision and damage even when visuals are culled.
- [x] **4. Reconstruct the trees around 16.** Follow the individual tree requirements
  below. Compare a rear willow and a pond willow first. Show the owner the park
  views before committing park changes, as required by AGENTS.md §2, item 52.
- [ ] **5. Reconstruct the neighbourhood.** Pilot a matched facade per house, then
  extend verified details to the surrounding roads and landmarks. Match 14's stair
  towers and loggias, 18's stepped wings and brick piers, and the balcony screens,
  supports, slab edges and canopies of 16 and 20. Refine panel joints, brickwork,
  weathering, curbs, markings, road surfaces, fences, garages and utilities. Preserve
  brick end walls on 14 and the established period. Draw original textures.
- [x] **6. Furnish.** Use [$k16-furnishing](.agents/skills/k16-furnishing/SKILL.md).
  Test mirrored H12 flats, tight rooms in 14 and 18 and matching flats in 16 and 20.
  Review a visual and collision pilot before extending to every home. Keep the
  Soviet-era character, fixtures and carpets. Import actual compatible GPA4 pieces
  into each flat. Use shared prototypes and deterministic house-specific placement.
  Keep the catalog and placement data client-local and preserve the wire format.
- [x] **7. Verify and integrate.** Repeat the baseline suite on the optimized game
  and again with all new details. Review failures with the advisor. Keep a log of
  evidence, regressions, discarded experiments and unresolved references. Update
  the changelog with measured results and matched in-game captures. Keep the
  completed work on the topic branch for review.

## Individual trees at Kalkūnes 16

Start at the willow behind section C, then cover the B and D willows, pond banks,
entrances, drives, lawns and woodland edge. These are existing build parameters.
Laser peaks inform height and crown position. They do not locate the base of a leaning trunk.

| Tree | Game X, Z (m) | Modeled height | Scan height |
|---|---|---:|---:|
| house_c | 44.5, 38.5 | 15.5 m | 17.2 m |
| house_b | 40.5, 29.5 | 13.0 m | 13.2 m |
| house_d | 50.5, 29.5 | 12.0 m | 11.9 m |

Give each recognizable tree a stable ID. Record the observed trunk base, stem count,
diameter, lean, first fork, primary limb paths, taper, bark, crown outline, gaps and
droop. Mark hidden branches as inferred. Model evidenced trunks and forks explicitly.
Seed secondary growth by ID, preserve asymmetric silhouettes and use late-October
foliage. Keep the pond and rear willow groups separate, remove duplicate procedural
trees and preserve the dense park. Derive lower-detail forms from the same trees.
Check silhouettes from the street, lawn, entrances and upper floors, including wind,
shadows, scopes, trunk collisions, craters, ambient sound and transitions at distance.

## Acceptance

- Keep GIS transforms, floor plans, measured structures, openings and panel-series
  proportions fixed. Preserve interaction IDs, client/server agreement and destruction.
  Compare geometry and matched views. Require zero new gaps, floating parts,
  flickering faces or blocked paths. Score priority facades locally using the rubric
  in `tools/street/review.py` as text only. Target at least 8/10. Check each surveyed
  tree separately against matched views for base, forks, limb silhouette and crown
  gaps. Record discrepancies and unseen sides by ID.
- Verify exported GPA4 placements in **219/219 flats** across 12 (12), 14 (42),
  16 (60), 18 (45) and 20 (60). Compare house and flat IDs with the world inventory.
  Check all affected doors, single-door rooms, switches, balconies and all 180 armor
  candidates with player collision. Record missing pieces by room. Verify two-client
  join, synchronization, destruction and reconnect.
- Target 20% lower p95 frame time on the baseline bottleneck, 25% lower cold
  time to control, 25% fewer startup transfer bytes and 20% lower peak memory.
  Investigate any regression over 5% on other routes. Use three 600-frame samples
  per route with fixed quality and hardware. Report misses and measurement limits.
  Offline compression results alone cannot establish gameplay gains.
