# The flight over the centre of the map: 37 places and ways to 70 lonely houses

Date: 2027-01-01. Pull request: [#128](https://github.com/edgarMeinart/kalkune-16/pull/128). Made for the new game.

The owner asked for a flight over the map as with a drone: take pictures, find what is wrong or empty, repair it, and add things that fit the time after the outbreak. This is the zone Centre, the tiles i = 14 to 16 (x −768 to 0). 51 pictures from 45 m over the ground in rows of 190 m, then pictures of each place from the air and from the eye of a player.

## What the flight showed

| Found | Cause | Now |
| --- | --- | --- |
| Houses outside of the town stand on an unbroken lawn: no track, no yard, no way to the door | The survey has no plot for them, and only a plot gets a way | 79 tracks and paths (5.2 km) go from the roads over the land to these houses. They go round fields, waters and other yards, and join each other (`ground` in the data) |
| A thing in a meadow is not seen: it stands in 50 cm of grass | The client grows grass on all lawn | Trodden ground, mud or straw lies under each thing (`ground`), as a part of the surface of the field |
| The fields between z 800 and 1500 are empty for 500 m | No scene fits a field of this size | An aeroplane, a radio post, a herd camp, rows of bales, 4 windbreaks with about 130 trees and bushes |
| The farm at x −100, z 1115 is a group of walls | No plot | A farm: water tower, grain conveyor, fuel store, living wagon, hay racks, a yard with mud, sheds, wood |
| The ponds have no place to come to the water | No scene | 3 piers, a bath house, a changing cabin |

## The places

All of it is invented. Each place gives cover, a way or a place to search.

| Tile | Place (x, z) | Scene |
| --- | --- | --- |
| 15,5 | −412, −960 | The people of the town closed the road from the north: trunks with sharpened stakes, a fire in a barrel, a shelter of logs under turf that one can go into |
| 15,4 | −322, −1078 | SOS in bed linen on the meadow. The help came too late: a box with its parachute, 15 m away, burst |
| 16,5 | −185, −1015 | A stork nest at the brook, hay racks |
| 16,7 | −93, −430 | Suitcases and a sledge at the bus stop of Ķieģeļu iela |
| 16,7 | −250, −432 | The army gave out water in the yard of the flats: a rubber tank, a tap rail, the canisters of the queue; a tennis table of concrete, a swing |
| 16,7 | −228, −448 | A newspaper kiosk, broken open; one can go in at the back |
| 16,7 | −242, −277 | The bathing place at the upper pond: changing cabin, pier, the pole of the midsummer fire |
| 14,8 | −650, −150 | The closed hamlet: a well, a greenhouse, washing that nobody took in, a tape over the track |
| 14,9 | −600, 152 | The common grave behind red and white tape |
| 15,9 | −383, 22 | A roadside cross, and a table of pumpkins that nobody bought |
| 15,9 | −242, −36 | A foot bridge between the ponds |
| 14,10 | −524, 440 | A bath house of logs at a pond, with a pier and a well sweep; one can go in |
| 15,11 | −318, 742 | A stork nest and a well sweep at a lonely house |
| 15,12 | −300, 872 | A radio amateur still calls from the field: a mast, a set, a living wagon |
| 16,13 | −100, 1115 | The farm |
| 15,13 | −372, 1158 | A crop duster came down in the fallow. Its cabin is open |
| 14,13 | −640, 1140 | The herd camp |
| 16,14 | −176, 1352 | Rows of bales |
| 15,15 | −385, 1768 | The kitchen of the army at the crossroads, tables, a shelter |
| 15,16 | −338, 1822 | The cross at the crossroads |
| 15,16 | −470, 1850 | Hay racks |
| 14,16 | −606, 1812 | Fishing at the field pond |
| 15,18 | −450, 2408 | The bee yard |
| 15,14 | −330, 1412 | A farm that burnt down: the stove and the chimney stand, one corner of black logs |
| 14,12 | −612, 846 | A hay barn on posts, somebody slept in it |
| 14,17 | −650, 2238 | The firing line of the guard at the main road: a bank of earth, sandbags, a step |
| 15,10 | −348, 378 | The place where the people learned to shoot: targets, a bench, tins on a rail |
| 15,6 | −297, −672 | The gate of a street in Nīderkūni, one leaf open |
| 15,6; 14,6; 16,12 | −368, −824; −700, −555; −63, 872 | Watch posts on four posts |
| 15,5; 14,6; 16,11 | −343, −772; −643, −641; −114, 690 | Households that somebody threw out of a house in an hour |
| 15,5; 16,11 | −389, −880; −159, 558 | Things that people could not carry any more |
| 14,6; 15,8 | −598, −723; −388, −118 | One who did not get home, under a curtain |
| 16,11 | −164, 560 | The bus stop of the village street |

## Before and after

Left before, right after, from the same points. Screenshots of the game.

![](img/2027-01-01-drone-centre/land.webp)

The crop duster; the farm; the burnt farm; the hay barn.

![](img/2027-01-01-drone-centre/people.webp)

SOS on the meadow with the parachute; the common grave; the cross at the fork; the kiosk.

![](img/2027-01-01-drone-centre/houses.webp)

The stork nest at the lonely house; the herd camp; the bath house; the kitchen of the army.

All pictures after are from the published page with the released tiles, except the crop duster: it is from an earlier state of the tiles.

The streets of Nīderkūni and the village street, drawn in Blender with blocks for the houses and stand-in materials (no picture of the game, the graphics driver of the test computer hung):

![](img/2027-01-01-drone-centre/streets.webp)

## Files

- `blender/detail_drone_centre.py`, `blender/drone_an2.py`: 38 new things. All are geometry of the tile: `detail_parts.glb` does not change.
- `data/detail/drone/centre.json`: what stands where, the trodden ground, the ways, the trees.
- `blender/detail_drone.py`, `blender/detail_field.py`, `blender/detail_street.py`: the key `ground`.

Changed tiles: `14,6;14,7;14,8;14,9;14,10;14,12;14,13;14,15;14,16;14,17;14,18;15,4;15,5;15,6;15,7;15,8;15,9;15,10;15,11;15,12;15,13;15,14;15,15;15,16;15,17;15,18;16,5;16,7;16,8;16,10;16,11;16,12;16,13;16,14;16,15;16,18;17,12;17,13`. They went out with the tiles of all zones ([#126](https://github.com/edgarMeinart/kalkune-16/pull/126)).

## Checks

- `tools/check_detail.py`: 0 faults in each changed tile (GitHub: the run over all 319 tiles, then 12 of the 15 tiles of the last changes; 14,6, 15,6 and 15,8 on the test computer with `--only street`).
- Each new thing: no two faces in one plane (3 mm), no face without an area.
- Looked at: the published page after the release at 25 points, drawn by software on a computer of GitHub. At 6 of them the tiles were not complete, so the picture shows the sky or only roofs.
- Not tried: a walk with the physics of the game through the new places, and the frame time.

## Limits

- The new things do not fall and do not break. Only the parts of `detail_parts.glb` in the scenes do.
- The ways go over the land of the map. No photo shows them.
- The ploughed fields are nearly black from the air. Their picture is a material of the client, not of the tiles.
- Of the last places (streets, village street) only the dropped things were seen in the game. New trees of the scan hide the two watch posts at the eye of a player. The ladders of the watch posts are not for climbing.
