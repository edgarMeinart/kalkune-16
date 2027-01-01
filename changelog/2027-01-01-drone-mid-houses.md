# The farms in the fields can be entered, the rows of garages are garages

The second wave of the flight over the zone Mid (the first one: [the 21 scenes](2027-01-01-drone-mid.md)).

## What the flight showed

| Found | Cause | Now |
| --- | --- | --- |
| Long rows of garages and wood sheds look like houses of two storeys with windows | The cadastre calls them dwelling houses, and no detailed house is near | `row_of_sheds`: a building at least 4 times as long as wide, at most 7.5 m wide, is a row of sheds with leaves |
| Small sheds at the edge of the town are boxes | `outbuildings` took only what stands within 30 m of a detailed house | `lone_sheds`: each shed and garage inside the fence gets its detailed shape when its tile is built (666 in the whole territory, 90 of them in this zone) |
| 26 houses that stand alone in the fields are closed boxes | They are in no block: no photo shows them | They have a spec by rule (`inferred: true`, no photo): rooms, doors, furniture, lamps |
| No yard, no path at these houses | The same | `scene_farm`: a well, wood, a dog's house, beds, one sign of the last days, and a path to the road when it is near |

Two more scenes:

- Garages at −953, 1118 (tile 13,13): lanes of oil and earth, an engine on three poles, benches, seats of cars round a drum.
- A barter place at −1149, −403 (tile 12,7), behind the bus stop: three stalls with jars, clothes, tools.

## Before and after

PICTURES

## Files

`blender/build_detail.py`, `blender/detail_drone_mid.py`, `data/detail/drone/mid.json`, 26 files in `data/detail/spec/`, `tools/test_drone_mid.py`.

Changed tiles: `11,1; 11,14; 12,7; 12,9; 12,10; 12,11; 12,12; 12,14; 12,15; 12,16; 13,6; 13,8; 13,9; 13,10; 13,11; 13,12; 13,13; 13,14; 13,15; 13,16`

## Checks

- `tools/check_detail.py` on GitHub for 24 tiles of the zone: 23 with 0 faults. The one fault (two splinters in a house number, tile 11,14) is repaired in `_text`.
- The check `no way from the road to the door` needed a road in the tile. Tiles of fields have none: now people come over the open land.
- `tools/test_drone_mid.py`: 24 scenes, 0 faults.

## Limits

- The plans and the look of the 26 houses are invented. When a photo of one of them is found, its spec is replaced.
- The other tiles of the territory get their detailed sheds when they are built the next time.
