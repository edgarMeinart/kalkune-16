# tools/street

This folder makes the data of the detail layer from reference photos. The output is JSON in `data/detail/`.
The photos, the renders and the ledger stay in `<workspace>/.street/`, outside git. No pixel of a photo goes into a texture.

Short form of the runner in the commands below:

```sh
U="uv run --no-project --with anthropic --with pillow --with jsonschema --with shapely --with numpy python tools/street"
```

| Step | Command | Output |
| --- | --- | --- |
| 1. Blocks | `$U/route.py` | `data/detail/blocks.json`: zones in the order of the owner; house blocks, then field blocks. `status`, `pr`, `cost` survive a new run. |
| 2. Views | `$U/route.py --views z1-h01` | `.street/plan/z1-h01.json` |
| 3. Photos | `capture.js` in omp's eval (see the head of the file) | `.street/photos/`, `index.json` |
| 4. Survey | `$U/survey.py z1-h01` | `data/detail/spec/<bid>.json`, `data/detail/street/<i>_<j>.json` |
| 4a. Old specs | `$U/survey.py z1-h01 --defaults` | no request: a spec of an earlier form gets `parts`, `bare`, `gable` and the ridge of the laser scan. Only for blocks that are not live: without these fields a house keeps its look |
| 5. Fields | `$U/survey.py z1-f01 [--field N]` | `fields` of `data/detail/street/<i>_<j>.json` |
| 5a. Plots | `$U/plots.py` (needs `--with pyshp`) | `data/detail/plots.json`: plots and shared borders of the open cadastre. Once for the territory. |
| 5b. Greenery | `$U/greenery.py [--tiles i,j]` (needs `--with scipy`) | `data/detail/greenery/<i>_<j>.json`: trees, bushes, hedges of the laser scan. Once. |
| 5c. Yards | `$U/yards.py z5-h07 [--missing] [--show DIR]` | `data/detail/yards/<plot>.json` |
| 5d. Type plans | `$U/archive.py z5-h07`, `--types` | `data/detail/plans/<type>.json`: real floor plans by house type, found by a web search; `build_detail.py` stretches one to each house and keeps the template when none fits |
| 5e. Waters | `$U/water.py` (needs `--with scipy`) | `data/detail/water.json`: course, width, level, culverts of each river, stream, ditch and pond from the laser scan. Once. |
| R1. Road map | `$U/roads.py [--tiles i,j]` (needs `--with scipy`) | `data/detail/roads/<i>_<j>.json` (schema `ROADS`): areas without overlaps, edges, marks, things, quality. The layers of the scan and of the pictures are made once in `.street/roads/` (3 GB). |
| R1b. Roads at a wrong place | `$U/road_suspects.py` (needs `--with scipy`) | a list of roads that no picture and no scan shows where the map has them. Look at each, then write the true line, `[]` (no road, also: no road in 2011) or a width in `data/detail/road_axes.json`; `past` there names the places where the edges are read in the photo of 2010-2011, because the road was rebuilt later; then R1 again. `town.json` stays as it is. Houses, railways and ditches cut the areas by themselves; `free_under` and `no_building` in `data/detail/roads_hand.json` name the buildings that do not. |
| R2. Road blocks and views | `$U/road_views.py --blocks`, `--count`, `--views z1-r01` | `data/detail/road_blocks.json`; `.street/plan/z1-r01.json` for `capture.js` |
| R3. Road reading | `$U/survey_roads.py z1-r01 [--scope gaps] [--missing]`, `--estimate`, `--dump DIR`, `--mock FILE` | `data/detail/roads_photo/<i>_<j>.json`; then R1 again. Sonnet reads (it sees the signs that the scan has not; Haiku does not). A doubtful word changes nothing, the scan has a voice in what a thing is, and photos of 2014 or later count only where no older one exists and paint no line. |
| R4. Road review | `$U/review_roads.py z1-r01 --cameras`, `tools/views.mjs` of the port (`Kalkune`), `$U/review_roads.py z1-r01 --shots DIR` | corrected `roads_photo`; then R1 again where `changed`. Only photos up to 2013 count, only views that show a road of the block are asked, a place with an `open` defect is never `good`, and `COVER` says how many places were compared at all |
| R5. Accuracy | `$U/road_accuracy.py [--sheets DIR]` | the table of `data/detail/road_checks.json` (read by hand) against the map |
| 6. Plans | `$U/hero.py z1-h01` | `layout` in the spec of flats, public houses and works |
| 7. Objects | `$U/prop.py bus_stop z1-h01 "…"` | `blender/detail_props/<name>.py` |
| 7a. Repair | `$U/mechanic.py BLOCK --tile i,j --faults FILE --usd 4` | a change of the generator that takes the faults of the checks away, or nothing |
| 8. Review | `$U/review.py z1-h01 --cameras`, `build_detail.py … --render DIR`, `$U/review.py z1-h01 --renders DIR` | corrected specs, `needs_review`. `K16_REVIEW=claude-haiku-5-5+gpt-6-luna`: two cheap models check each other (`codex.py`) |

Checks: `$U/schema.py` (all JSON files), `$U/test_roads.py [i,j ...]` (the road files are one map), `$U/prop.py --check FILE`, `uv run --no-project --with anthropic --with pillow --with jsonschema --with shapely --with numpy python -m unittest discover -s tools/street`.

The views of step 2 go round each house: at most 5 points on the roads near it, 32 degrees apart, with a free line of sight. The project `../street-harness` runs all the steps (AGENTS.md 2s).

## Rules

- The describer asks a cheap model first (`K16_DESCRIBE`), and `second_look` sends the doubtful houses to the better one.
- The orthophoto 2016-2018 (0.25 m, sheets of 300 MB) and the scan files (180 MB each) are open data of LĢIA; they stay in `.street/ortho/` and `.street/las/`.

- Each request goes through `api.py`. It stops before the request with `BudgetExceeded` at $330 in total or $12 for one block. `K16_API_LIMIT` lowers the total for one run. `$U/api.py` prints the sums.
- The key is `ANTHROPIC_KEY` in `<workspace>/.env`. Do not print it.
- Capture only the planned views, one tab, at least 3 seconds between two loads. If Google shows a captcha or closes the access, stop. Then `survey.py <block> --rules` makes the specs from the map, the scan and the neighbours (`inferred: true`).
- Use the shared Chromium of the eval `browser` namespace (`app: "chromium"`). It draws with software GL: when a game page runs in it too, the page loads and screenshots time out. Then close that page, open a new tab and call `capture` again; it goes on where it stopped. Google gives no Street View of its own (HTTP 500 and "No Street View imagery available here") to a separate Chromium that says `HeadlessChrome`; do not disguise one.
- The date of the photos is September 2011 where Google has it, else the oldest one. The model describes the state of 2011.
- The laser scan wins against the photo when the height differs by more than 25 %.
- `fov` in the plan and in `index.json` is the vertical angle.
- The aerial picture of a field is the orthophoto 2010-2011 of LĢIA (open data, 0.5 m), sheets of 75 MB, stored in `.street/ortho/`.
