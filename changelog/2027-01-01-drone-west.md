# A flight over the west: the prison, the river, the new marshalling yard

Pull request: [#118](https://github.com/edgarMeinart/kalkune-16/pull/118)

Owner request of 2027-01-01: fly over the map, take pictures, repair, and add places with a story. This page is the zone West (the tiles with `i` at most 10).

## What the flight showed

Pictures from 38 m, 150 m apart, and from the eyes of a player. The list, by its value for the player:

| Place (x, z) | What was wrong | Cause | What is there now |
| --- | --- | --- | --- |
| −3480, −1280 | The prison of Grīva had no wall: its barracks stood on a lawn | the map has only the houses | two walls of concrete panels with the raked strip between them, 5 towers, a breach that a player can go through, the crowd at the gate |
| −2000, −320 | 840 m of lawn where the orthophoto of 2010 shows the building site of a marshalling yard | OpenStreetMap has one track there | the gravel of the yard, stacks of sleepers as cover, the camp of the builders |
| −1688, −1473 | a lawn in front of the school | the outline of the square in the yard file crossed itself | the asphalt square, and on it the evacuation point whose buses never came |
| −1940, 750 and −2340, 800 | the workshops of Muitas stood in tall grass | the map has no yards of works | the worn yards, two barricades, drums, a pump in pieces |
| −2992, −1392 | 500 m of meadow without cover | nothing was there | a field hospital of 4 tents, the kitchen, the water drum, its graves |
| −3195, −1608 | the road under the railway bridge was free | nothing was there | the post of the army that closed the bridge, and what the people left in front of it |
| −2886, −1627 | an empty bay | nothing was there | the landing of the boatmen |
| −2971, −1584 | an empty fork of the two main roads | nothing was there | the barricade of the residents: bedsteads, a door, a cupboard |
| −2243, 243 | the road to Lithuania was free | nothing was there | a wall of railway sleepers, the graves of those who held it |
| −2743, −706 | nothing at the line for 1.5 km | nothing was there | a hand car on the track and a camp on the sand heap that the orthophoto shows |
| −2081, −1521 | the empty common of Grīva | nothing was there | the barter market |
| −2264, −1571; −3152, −1170; −2178, 720 | banks without a use | nothing was there | the bathing place with a landing, the fisherman at the pond, the washing place of the village |
| −1958, −976; −2001, −939; −2742, −1061 | meadows without the vegetable plots of the orthophoto | the survey took them for meadow | the plots with their huts, a watch on a ladder |
| −2262, 22 | a copse without a use | nothing was there | the dugout of the deserters |
| −1700, 450 | the orchard of the kolkhoz had 7 trees in a square of 256 m | see below: the scan has 403 | the orchard, with the crates of the last pickers |
| −2561, −428 | an empty loading place at the line | nothing was there | the piles of logs and the wagon of somebody who sold the forest |
| −1637, −1521 | tyres on a lawn | nothing was there | the playground with its rocket |

## A ground can change

`lay` in `blender/detail_drone_west.py` turns grass into asphalt, gravel, sand or soil inside an outline. The triangles of the base tile go and come back cut along the outline, on the same planes. So nothing lies on anything, and no grass grows through the asphalt. `grounds` of `data/detail/drone/west.json` has the outlines. `tools/test_drone_ground.py` proves that there is no gap, no overlap and no step.

## Repairs for the whole map

- **The real trees of the open land.** `data/detail/greenery` has each tree and bush of the laser scan, 89 000 trees in 242 tiles. The generator used only those in a plot and beside a road. In the meadows, the fallows, the orchards and on the banks it left them out and put some invented bushes there. `Yards.open_land` in `blender/detail_yard.py` now takes them all; a forest, a crop, a track, the water, the sands and the lake stay as they were. Each tile gets its trees when it is built again.
- The laths of a greenhouse are one bent bar. Before, two bars ended in each other with faces almost in one plane, and the long ones flickered. This part is in `detail_parts.glb`: `build_detail.py -- --parts` and `tools/pack_detail.sh`.

## Files

`blender/detail_drone_west.py` (41 parts, the prison, the grounds), `data/detail/drone/west.json` (36 scenes), `data/detail/yards/05000133502.json` (the square of the school), `data/detail/spec/4491.json` (the roof of the barracks is zinc), `blender/detail_yard_props.py`, `tools/test_drone_ground.py`.

Changed tiles: `2,3; 2,4; 3,2; 3,3; 3,4; 4,2; 4,3; 4,4; 5,2; 5,3; 6,4; 6,5; 6,6; 6,7; 6,8; 7,4; 7,5; 7,7; 7,8; 7,11; 7,12; 8,2; 8,3; 8,7; 8,9; 8,10; 8,11; 8,12; 9,5; 9,7; 9,8; 9,11; 9,12; 10,3; 10,7; 10,8; 10,10; 10,11; 10,12`. The pull request has no `web/tiles.json` and no `web/public/detail.json`.

## Checks

- `tools/check_detail.py`, all parts, for each of the 39 changed tiles on GitHub: 35 tiles with 0 faults. The tiles 6,7; 8,7; 9,7; 9,8 had 9 faults: a barrel, a campfire or a bench on a track, and one sleeper with its face in the gravel. These are repaired; the check of the repaired tiles is part of the union of all zones.
- `tools/test_drone_ground.py`: OK. No two faces of a new part lie in one plane.
- Greenhouse: the joints of its laths were measured for two surfaces in one pixel: 210 before, 0 now.

## Pictures

Before on the left, after on the right: the same point and the same weather in the web build. The colour of the meadow is Kalkune #323. The pictures are from a build before the last two repairs: the gravel of the yard is darker now, and the open land has more trees.

The prison of Grīva from the air:

![The prison of Grīva from the air: before, after](img/2027-01-01-drone-west/prison_air.webp)

The breach in its walls:

![The breach in its walls: before, after](img/2027-01-01-drone-west/prison_breach.webp)

The raked strip between the walls:

![The raked strip between the walls: before, after](img/2027-01-01-drone-west/prison_strip.webp)

The post at the railway bridge:

![The post at the railway bridge: before, after](img/2027-01-01-drone-west/bridge_post.webp)

The landing of the boatmen:

![The landing of the boatmen: before, after](img/2027-01-01-drone-west/boatmen.webp)

The barricade at the fork:

![The barricade at the fork: before, after](img/2027-01-01-drone-west/fork.webp)

The fisherman at the pond:

![The fisherman at the pond: before, after](img/2027-01-01-drone-west/pond.webp)

The field hospital:

![The field hospital: before, after](img/2027-01-01-drone-west/hospital.webp)

Its graves:

![Its graves: before, after](img/2027-01-01-drone-west/hospital_graves.webp)

The camp at the line:

![The camp at the line: before, after](img/2027-01-01-drone-west/line_camp.webp)

The camp of the builders of the yard:

![The camp of the builders of the yard: before, after](img/2027-01-01-drone-west/yard_camp.webp)

The marshalling yard from the air:

![The marshalling yard from the air: before, after](img/2027-01-01-drone-west/yard_air.webp)

## Known limits

- The watch towers have a ladder that a player cannot climb.
- All scenes are inventions. The walls of the prison, the strip, the square of the school, the yards and the plots are after the orthophoto of LĢIA of 2010–2011 (open data). The form of the panels and the towers is not from a photo of this prison.
- The parking places for vehicles are in the work of the agent for the vehicles, not here.
