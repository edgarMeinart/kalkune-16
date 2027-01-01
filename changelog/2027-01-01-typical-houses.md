# 2027-01-01: The blocks of flats of Lower Kalkūni

Order of the owner: some houses of Lower Kalkūni have the project of Kalkūnes iela 16, so the blocks of flats there become the typical project.

## What changes

Eight blocks of flats at Ķieģeļu iela have the flats, the stairs and the basement of the house 16. A player goes in from the street: the right door leads up, the left door leads down to the stores. Each landing has three flats with 3, 1 and 2 rooms. The rooms have lamps with switches, curtains, doors and furniture. The walls break.

| House | What the photos of September 2011 show | What stands in the game |
| --- | --- | --- |
| Ķieģeļu iela 18 | The same house as Kalkūnes iela 16: panels of brown-grey gravel, light joints, yellow panels between the windows, balconies at the two ends and in the middle, light end walls with one column of windows | The project, 4 sections, 5 storeys |
| Ķieģeļu iela 19 | The same project, a later form: grey gravel with pink bands beside the stairs, concrete pyramids beside the stair windows, two stacks of balconies for each section, red walls round the doors, a canopy on two brown posts | The project, 6 sections, 5 storeys |
| Ķieģeļu iela 17 | Yellow-grey brick, a strip of glass over each door, no balconies to the street, a blank end wall | Its own walls, the plan of the project, 3 sections, 5 storeys |
| Ķieģeļu iela 12 | Red brick with grey concrete bands, two brick piers beside the glass of each stair hall, a white brick end wall | The same way, 4 sections, 4 storeys |
| Ķieģeļu iela 10 | Light brick, a slate roof, glass over the doors | The same way, 3 sections, 3 storeys |
| Ķieģeļu iela 8 | Light brick with red brick panels between the windows, a slate roof | The same way, 2 sections, 3 storeys |
| Ķieģeļu iela 16 | Yellow brick, one door, windows in the end walls, two chimneys | The same way, 1 section with wider flats, 3 storeys |
| Ķieģeļu iela 6 | Light brick with red panels, one red door, blank end walls | The same way, 1 section with wider flats, 3 storeys |

The houses Ķieģeļu iela 4, 5 and 8A and the school are not of this project: they stay.

## Invented

No photo shows these parts: the insides and the basements of all eight, the rear walls of the houses 12 and 17, the balconies at the two ends of the house 19. The photos of the brick houses show one door with two leaves. The game has the two doors of the project there.

## Pictures

The places and the directions are those of the street pictures of 2011. "Before" are pictures of the builder (Blender), "after" are pictures of the game in the browser at 13:00 with clouds.

| | Before | After |
| --- | --- | --- |
| Ķieģeļu iela 19 | ![](img/2027-01-01-typical-houses/before-4446_1.webp) | ![](img/2027-01-01-typical-houses/after-4446_1.webp) |
| Ķieģeļu iela 18 | ![](img/2027-01-01-typical-houses/before-4415_w4.webp) | ![](img/2027-01-01-typical-houses/after-4415_w4.webp) |

![Ķieģeļu iela 17](img/2027-01-01-typical-houses/after-4484_w3.webp)
![Ķieģeļu iela 12](img/2027-01-01-typical-houses/after-5507_0.webp)
![Ķieģeļu iela 8](img/2027-01-01-typical-houses/after-5910_0.webp)
![The doors of Ķieģeļu iela 19](img/2027-01-01-typical-houses/porch.webp)
![The stairs](img/2027-01-01-typical-houses/in_half.webp)
![A flat](img/2027-01-01-typical-houses/in_flat.webp)
![The basement](img/2027-01-01-typical-houses/in_cellar.webp)

After these pictures the stair halls got more light by day, the house 18 a warmer colour, and the house 8 its red brick panels.

## Checks

- The bot of `tools/walk.mjs` (the player of the game with the real physics) went from the road to the door, up the stairs to the highest storey and into the flats, by one entrance of each house: 55 of 55 rooms in the houses 18, 19 and 17, 44 of 44 in 12, 33 of 33 in 6, 8, 10 and 16. A hole of a rocket came and went.
- The bot went down to the basements of the houses 6, 10 and 18. In the house 6 the new lawn beside the roads first lay across the stairs of the basement. The builder now cuts the ground of the roads at each basement. The way was proved with the lawn taken out of the made tile.
- `tools/check_detail.py` on GitHub (run 53160645835): 0 faults in the tiles 19,8, 18,7 and 19,7, one gap in 17,7 (house 6). The gap, the lawn, the light, the colour and the red panels were changed after this run: the tiles must be built and checked again.
- The house checks of the builder (Blender) after these changes: 0 faults in the houses 6, 8 and 12.

## Known limits

- There is no way to the roof.
- The bot did not go down to the basements of the houses 8, 12, 16, 17 and 19.
- The tiles go out with the next release of the tiles. Then the list of the doors of the server (`tools/doors.mjs`) must be made again.

## Files

`blender/detail_typical.py` (new), `blender/build_detail.py`, `blender/detail_plans.py`, `blender/detail_street.py`, `tools/street/schema.py`, eight specs in `data/detail/spec/`. The tiles 17,7 · 18,7 · 19,7 · 19,8 must be built again.
