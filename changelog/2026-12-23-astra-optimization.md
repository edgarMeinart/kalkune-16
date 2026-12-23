# Prepare the Kalkūni optimization and furnishing work

[Pull request #61](https://github.com/edgarMeinart/kalkune-16/pull/61)

[`PLAN.md`](../PLAN.md) sets out the baseline, performance trials, exterior survey,
individual trees around Kalkūnes 16 and furniture for five houses. The plan protects
the GIS positions and existing building designs. The game and assets are unchanged.

[`.codex/config.toml`](../.codex/config.toml) sets the concurrency limit. Seven
[project roles](../.codex/agents/) divide the work. Five [skills](../.agents/skills/)
include local checks for packed assets, screenshots, GPA4 models, world data and
browser frame intervals.

## Checks

- An isolated, trusted Codex profile discovered all seven roles and five skills.
  All five passed the skill validator.
- The world check identified 219 client apartments and matched 180 armor points
  and interaction ranges to the server. It rejected test changes to a house
  transform, room IDs, item order and door ranges.
- The GLB inventory found 55 files totaling 227,763,092 bytes. Their 458 embedded
  KTX2 images included 9,083,937 bytes of repeated data.
- The GPA4 check verified 746 binaries for 1,218 options across 366 slots. The
  local survey found 30 image files with 29 distinct contents.
- Playwright CLI captured three sets of 600 intervals on a test page. The sampler
  rejected hidden frames and resolution drift and restored the previous settings.
- `python3 -B tools/test_detail_plans.py` passed for 500 synthetic and 2,859 town
  buildings. `bun run build` passed with a warning about large chunks.

## Limits

Project configuration requires a trusted checkout. The tests used local inputs.
Game performance, tree likeness and exported furniture coverage remain to be
measured after restart. See the [asset storage issue](https://github.com/edgarMeinart/kalkune-16/issues/44)
for the current model publishing constraints.

No screenshots: the change is not visible.
