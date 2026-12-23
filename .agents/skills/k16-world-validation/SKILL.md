---
name: k16-world-validation
description: Verify Kalkūni house identities, armor points, paths, destruction, tree collisions and multiplayer consistency after client or asset changes.
---

# World validation

## Freeze what must stay fixed

Run this from the client worktree on the clean baseline. Keep the report outside the repository. Use the same server revision throughout the comparison.

```sh
check=.agents/skills/k16-world-validation/scripts/check_world.py
points=../kalkune-16-server/data/points.json
evidence=$(mktemp -d)
python3 "$check" --points "$points" > "$evidence/world.json"
# After each candidate build
python3 "$check" --points "$points" --baseline "$evidence/world.json"
```

Expect 219 flats and 180 armor points. The report checks house order, server ranges, room IDs and selected metadata. Geometry, door identities, visual fidelity and playability still require independent checks. Inspect each changed field before accepting a new baseline. Compare the original plans, site transforms, facade openings and ordered GLB door names and extras. Keep H12 within KV and house 20 in its own coordinate frame.

## Exercise the built world

- Run `python3 tools/test_detail_plans.py` from the client root and `bun run build` in `web/`. Use §7 of AGENTS.md and a local `/?debug` page. Confirm the intended town tiles actually loaded with `k16.town.state()`.
- Compare the M map to the plans. Walk through each changed door, open it from inside and exit without displacement. Test the player capsule from every entrance to room interiors, switches, balcony doors and item points. The generator's door-to-door check skips single-door rooms. Recheck narrow H12 passages on a shifted grid per §5.2i.
- Walk and drive beside moved trunks, test scope and shadow views, dig a crater and rebuild. Verify lighting, curtains, bullet hits, wall holes and collision after a blast in each distinct building type. Damage in 16 must leave 20 intact. Exercise streaming boundaries in both directions.
- In a separate server worktree, regenerate data with `python3 tools/points.py ../kalkune-16-astra-optimization/web/public/k16_meta.json`, inspect its diff and run `cargo test --locked`. Compare against that worktree's points as well. Keep both protocol constants aligned if a wire change becomes necessary.
- Use two local clients against the local server. Confirm join, synchronized doors, destruction, collision and reconnect. Offline debug actions alone cannot establish multiplayer behavior. Report actual coverage, failed views and missing prerequisites to the mediator.
