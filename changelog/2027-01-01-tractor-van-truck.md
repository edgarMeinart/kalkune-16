# The tractor MTZ-80, the VAZ-2106, the van UAZ-452 and the truck GAZ-53A

[Pull request #117](https://github.com/edgarMeinart/kalkune-16/pull/117)

Four new vehicles for the game [`Kalkune`](https://github.com/edgarMeinart/Kalkune), made from numbers in Blender: no model of another author is in them.

| File | Real machine | Size (m) | Triangles | Seats |
| --- | --- | --- | --- | --- |
| `veh_mtz80.glb` | MTZ-80 with the large cab, about 1985 | 3.86 × 1.97 × 2.47 | 33 300 | 2 |
| `veh_vaz2106.glb` | VAZ-2106, about 1983 | 4.21 × 1.62 × 1.44 | 31 900 | 5 |
| `veh_uaz452.glb` | UAZ-452 with side windows, about 1984 | 4.41 × 1.95 × 2.09 | 43 500 | 6 |
| `veh_gaz53.glb` | GAZ-53A with a wooden platform, about 1983 | 6.60 × 2.38 × 2.21 | 46 000 | 6 |

Each one has doors as nodes of their own, a cabin with a dash, seats, levers and pedals, two needles that turn, glass, lamps, and a closed shell for the bullets.
The levels of detail come from the game (`ImporterMesh`), as for the Moskvich.

## How they are made

- `blender/vehicles/fleet_kit.py` is the kit: solids and cuts, panes with their rubber, dials, worn materials, one atlas, the checks, the pictures and the export. The top of the file has the list of the nodes.
- `blender/vehicles/mtz80.py`, `vaz2106.py`, `uaz452.py`, `gaz53.py` have the numbers of one vehicle each. `vaz2106.py` takes the cabin and the underbody of `vaz2107.py`.
- `blender -b -P blender/build_fleet.py -- <names>` makes the files and the pictures; `look` after the names makes only pictures.
- All paint is stored in one beige. The shader of the game (`painted`, `coat`) puts the colour of each vehicle there. Rust, mud, wood and leather stay as they are.
- `.github/workflows/vehicles.yml` does the same on GitHub, one runner for each vehicle (branch `vehicles/<name>` with `vehicles.txt`).

## Checks

- The checks of the kit pass for all four: all nodes are there, the shell for the bullets is closed and has at most 2900 triangles, no pane is behind it.
- Pictures from 4 sides, from above, from the driver's seat and of the cabin, looked at:


![mtz80](img/2027-01-01-tractor-van-truck/mtz80.webp)

![uaz452](img/2027-01-01-tractor-van-truck/uaz452.webp)

![gaz53](img/2027-01-01-tractor-van-truck/gaz53.webp)

![vaz2106](img/2027-01-01-tractor-van-truck/vaz2106.webp)

In the game (Kalkune `full/fleet`, two players, all four drive):

![game](img/2027-01-01-tractor-van-truck/game.webp)

## Known limits

- The tractor has a tachometer and a speedometer side by side; the real one has both in one instrument.
- The triangles are more than those of the Moskvich (21 000); the levels of detail take them away from a distance.
- Parts that stand in one another have faces in one plane inside the sheet, where nobody sees them.
