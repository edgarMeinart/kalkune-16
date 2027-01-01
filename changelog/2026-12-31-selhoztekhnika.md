# Selhoztekhnika at Kalkūnes iela 19

Date: 2026-12-31. Pull request: [#106](https://github.com/edgarMeinart/kalkune-16/pull/106). Issue: [Kalkune #304](https://github.com/edgarMeinart/Kalkune/issues/304). Made for the new game.

## What changes for the player

- The yard of Selhoztekhnika at Kalkūnes iela 19, opposite the houses 16 and 18, stands in the game as it was in September 2011. Before, the place was a meadow with trees behind the gate house.
- The gate of the works stands open. A lane of gravel goes from it into the yard.
- The repair works of white brick, 45 × 86 m: a nave with 3 gates, a bridge crane, a tractor on blocks and a lorry; an office block of 3 storeys with a stair; an engine shop, a battery room, a compressor house, an oil store, a smithy, a fitters' shop, a machine shop with lathes.
- A shell of red brick of 2 storeys that nobody finished: no windows, no doors, the middle without a roof, 2 stairs of concrete.
- 38 columns of concrete of a hall that nobody built, between the works and the street.
- At the north side: 5 garages, a hall for combines with a boiler room, a store with a slate roof. At the east side: a store for parts and tyres, a hall of 2 heights with stepped gables.
- The fence of concrete panels along the street and the side road; 2 of its panels lie in the grass.
- In the yard: lorries, trailers, a combine, a seed drill, ploughs, a ramp for repairs, a fuel tank on 2 walls, 4 lamps.
- The rooms of 4 buildings have lamps and switches; the stair of the office block has one switch at its foot for the lamps of the 3 storeys. The shell has no electricity: its 11 bulbs never come on, and it is dark at night. A blast makes a hole in the walls, the slabs and the roofs.
- The names of the rooms are in English, Latvian and Russian.

## What is real and what is not

- Measured on the laser scan and the orthophoto of 2010-2011: the place, the turn, the outline and the height of each roof; the columns.
- Seen on photos of the roads (2011, and 2022-2023 for the yard): the white wall with 2 bands of windows and brown gates, the shell of red brick, the columns with their brackets, the fence, the gate.
- Invented for the game: all insides (no photo shows them), the stairs, the things in the rooms, the machines in the yard. One repair place tells a story: a tractor on blocks, the order for a part on the bench, the part in its crate in the store.
- Not built: the white building at the side road, the things of 2023 (the fence of sheet, the tent hangars, the steel frame). An inspection pit is a dark rectangle under boards, not a hole: the ground of the site has no hole there.

## How it was checked

- Pictures of the game from the places of 22 photos, before and after.
- A player in the page (the physics of the game) went 61 ways: through the gate of the yard, up the slope of each gate, up the stair of the office block to floor 3, up the 2 stairs of the shell, through the doors of the rooms.
- 12 blasts, each one made a hole: at a wall and at the roof of each of the 5 buildings, at a slab of the office block and at the slab of the shell. The 3 buildings of 1 storey have no slab.
- A car and the BTR with the physics of the game, at full throttle: each one goes through the gate of the yard, through the north gate 13 m and 11 m into the nave, and through a west gate onto the floor, where the tractor stops it.
- Night, 22:00: the lamps of the rooms are on, the 4 lamps of the yard light the ground. The shell is dark.
- The time of a frame on 3 flights (the gate, the yard, the street), median: 3.9, 4.7 and 3.3 ms before; 3.4, 3.6 and 3.2 ms after. The walls hide the land behind them.
- `tools/check_detail.py` of `kalkune-16` on the tile 18 × 8: 0 faults.

## Known limits

- A pile of rubble lies in front of the middle west gate, as in the scan. At half throttle the car stopped on it; full throttle was not tried there. The third west gate was not tried with a vehicle.
- From the yard at night the windows of the office block look dark in the picture, although the lamps inside are on.
- 2 players at one door online: not tried. The tests of the server pass.
- By day a room without a window is dark until a player uses the switch.
- The 3 questions to the owner in the issue have no answer. The work used: the name "Сельхозтехника" (Latvian "Lauktehnika"), the yard of 2011, no dealer and no quest.

## Pictures

Left before, right after, from the places of 3 photos. Screenshots of the game.

![](img/2026-12-31-selhoztekhnika/before-after.webp)

The gate and the yard; the nave and the machine shop; the garages; the shell behind the columns.

![](img/2026-12-31-selhoztekhnika/inside.webp)
