# Earth beside the roads, lines and signs from the photos, houses with their own gables

Date: 2026-12-25. Pull request: https://github.com/edgarMeinart/kalkune-16/pull/81. The server does not change.

## What changes for the player

- Between the asphalt and the grass there is worn earth, sand or gravel, for each side of each road after the photos of 2011 and the open orthophotos. The edge of the asphalt is broken, dust lies on it, the grass thins out towards the road.
- Dirt and gravel streets look like earth and gravel, dry and in rain. 86 tiles have the surface of 2011: some roads were asphalt in the map and earth on the photos.
- The main roads have their centre and edge lines. Signs, bus stops and lamps that the photos show stand at the roads.
- Houses: gables with their own boards or bricks, a roof for each part, annexes, garages, loggias, a door to the attic with a steel stair. 66 differences from the photos that no correction could say are gone.
- In 24 houses the switch of the bathroom hung on the one of the hall. Each switch works now. Every door has a way from the road again.
- 192 buildings and all roads that came after 2011 stay out of the map; 14 houses that the map had twice stand once.
- The ground map round Kalkūnes 16 has the right height (it was wrong by up to 4.4 m at some places): craters and spawn points fit the ground.

| | |
| --- | --- |
| ![A street of asphalt with worn earth beside it](img/2026-12-25-roads-houses/shoulder-after.webp) | ![A mouth of earth into the asphalt](img/2026-12-25-roads-houses/mouth-after.webp) |

## Checks

- `tools/check_detail.py` on all 319 tiles: 0 faults. Waters: 0 faults.
- The production build with the files of the host: 29 places, 0 doubled faces, no tile that failed; the bot walked from the road into 9 of 9 released houses and through all their rooms.

## Known limits

- No house that nobody compared with its photo is new here: 52 blocks wait for the comparison.
- Where no photo of 2011 exists, the roads follow the laser scan and rules. The word for the edge of a road (earth, gravel, grass) is right at about 80 % of the places that were compared with photos.
- Two signs at the left side of the road and some others without a free place are left out.
