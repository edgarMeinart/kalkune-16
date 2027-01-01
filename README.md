# Kalkūnes iela 16 — first person

> [!WARNING]
> **Šī versija vairs netiek atbalstīta.** Spēle pārceļas uz jauno versiju: <https://github.com/edgarMeinart/Kalkune>
>
> **This version is no longer supported.** The game moves to the new version: <https://github.com/edgarMeinart/Kalkune>
>
> **Эта версия больше не поддерживается.** Всё переносится на новую: <https://github.com/edgarMeinart/Kalkune>
>
> ### [Pāriet · Go · Перейти →](https://edgarmeinart.github.io/Kalkune/)

Browser game: a multiplayer first-person shooter in the apartment houses at Kalkūnes iela 16, 18 and 20 (Kalkūni,
Latvia). House 16 comes from `Kalkuni16_plans.pdf` (4 sections, 60 flats, basement, 5 floors, attic); house 18 comes
from the owner's package `data/k18/`; house 20 has the project of house 16. Walls and balconies break, blasts dig
craters; the site has a clock, weather, lamps and curtains that all players share.

## Play

Online: only the new version, <https://edgarmeinart.github.io/Kalkune/>. This version runs on a developer machine:

```sh
cd web
bun install
bunx vite            # http://localhost:5173
```

WASD move, mouse look, Shift run, Space jump, C/Ctrl crouch, Z lie down and get up, Q and X (held) look round a corner to the left and to the right, E door, hatch, curtain, light switch, stair panel or meter,
M map of the whole territory (1 relief, 2 crowds of players, mouse wheel zoom ×1–×8), in a house the plan of its floor. W/S on a ladder: look at the rungs and hold W to climb, W at the top steps off. Each stair hall of each house
has a vertical ladder from its top landing through hatches up to the roof; E opens and closes a hatch lid (all players
see the same lids).
The game speaks English, Latvian and Russian: the first page asks for the language. A name with a code word is a profile: it
keeps the look, the guns, the money and what the people of the yard know of the player. Without a code word he is a guest.

The great siege: the button in the pause calls the dead to where the player stands: 10 waves, 10 kinds, 3 bosses.
A timer runs before each wave and ends with their howl. The players share their lives and cannot hurt each other. Some hide,
play dead or dig themselves out. N switches the lamp on the chest.

Six people stand in the yard. F talks to them, 1 to 3 answer, Enter opens a line for own words. They give jobs; the server also
starts events for all (J takes part). A language model writes them, the server checks and plays them (README of the server).

On the way a bank of fog can close the road: breath, figures, a howl from one side and an answer from the other, then the dead.
Turn back in time or fight. A horde comes where the players are, by day too: noise, bad places and a long stay call it, never
the clock. All over the map people call for help on the radio and shoot red rockets: fight beside them, hold F to lift the
wounded, take them along (F). The saved ones stand in the yard and shoot in the next horde. Other jobs send the player far
away: to a granddaughter who does not answer the phone, for medicine, with a loaded car.

P opens the page of the time and the weather of the pause: a slider and 6 buttons (dawn, morning, day, sunset, evening, night)
for the time of day, and a button for each of the 7 kinds of weather. A living player sets them for all players.
The time then runs to the chosen hour in a few seconds, and the weather changes as quickly.
The player with the profile `SuperEdgar` has the button `Restore the map` in the pause: it rebuilds the 3
houses and the yard for all players at once (no holes, craters, broken glass and lamps; new armor items).
Weapons: a player carries 2 main weapons, a pistol, the RPG-7 and C4 (keys 1–5). I opens the inventory: 13 guns and
their modules (sights, suppressor, compensator, grips, bipod, laser, light, extended magazine, rounds, paint), all free,
to change at any time; the page keeps the kit and 3 stored kits. B changes the fire mode, N switches the laser or the
light. A gun with a bipod (РПК-74М, «Печенег», M249, or the module) opens it when the player lies still: much less recoil
and spread. At a window Space jumps out (whole glass breaks), and V puts the gun on the sill: on its bipod if it has one,
else on the frame; a step takes it up again. After a death the camera goes up from the body and flies to the respawn.
The mouse wheel selects the next or the previous weapon. The middle mouse
button opens the weapon wheel (`web/src/wheel.js`, as in GTA V): one sector for each weapon with its icon, its number
key and the rounds in its magazine (or `перезарядка…`). Hold the button, point at a sector and release it; or click
once, then the left or the middle button selects the sector under the pointer, the right button or Esc closes the
wheel. While the wheel is open, the mouse moves its pointer, not the view, and the weapon does not fire.
R reloads. An empty magazine reloads by itself; a weapon change stops a reload (the magazine keeps its rounds).
T C4 fuse (radio or timer 5–30 s), F radio detonator, E on a charge defuses it.
Right mouse button aims down the sights (a PSO-1, an ACOG and a night sight show a picture in the picture); in the sights Shift holds the breath (up to 4 s).
Cars: E at a Moskvich-2140 opens the seat wheel (5 seats with icons; 1–5 or a click selects); E again gets out. The
driver: W throttle, S brake (at a stop: reverse), Space brake, left Shift handbrake, A/D steering, L headlamps, H horn. V changes the view:
from the eye, from behind the car, a drone that circles it. Q (front right and rear side seats) leans out of the
window; the RPG-7 fires only out of the window, the driver does not shoot, C4 cannot be planted from a car.

## Menus and HUD

The start page is the door of a flat: the name goes on its plate, the look is chosen behind the peephole, Enter starts. The
list on the wall has `Играть`, `Наблюдать`, `Управление`, `Настройки`; the pause also has `Снаряжение` and `Время и погода`.
`Управление` shows each key with the picture of its action, on foot, in a car, with C4 and in the water, and the combinations.
Click a key twice to give its action another key (two actions change places); crouch and sights can be `нажать` in place of
`держать`. All menus work with the arrows, Enter and Esc. The choices are in `localStorage` (`k16.keys`, `k16.opts`).

The HUD has pictures in place of text (`web/src/hud.js`): the figure shows the stance, the health (its level and the number)
and the vest; the gun shows its rounds one by one, the fire mode, the bipod and the light; the car shows its seats, tyres,
engine, lamps and handbrake. Rings are times: the held breath, the air under water, the explosion of a car, the return after
a death. A red arc points to the shooter. The name of the place, the clock, the weather and the number of players are only on
the sheet of the map (M). The counter of the frames and the ping is an option (`Экран`).

## The cars

A beige Moskvich-2140 SL (AZLK sedan, 1981–87) stands in the yard of houses 16, 18, 20, 14 and 22 (`web/public/cars.json`),
8 more in other colours stand in the garages (see "The garages").
`web/src/vehicles.js` drives it with a Rapier raycast vehicle: rear drive, the real mass and wheelbase; `web/src/drive.js`
has the torque curve of the UZAM-412, the real ratios of the 4-speed gearbox with an automatic shift, and the steering.
0→100 km/h in about 16 s with 3 shifts, then the 4th gear stays; about 140 km/h top speed; 37 m to a stop from 100 km/h
(dry asphalt; 63 m on grass), 24 m from 60 km/h with the handbrake only, which also lets the tail slide in a turn; a
turning circle of about 11 m at 10 km/h. The steering lock falls with the speed: a swerve at 130 km/h does not roll the car. A tyre can be flat (it pulls to its side: about 3 m in 100 m at 45 km/h), each of the 8 panes breaks (the windshield only cracks),
the body takes the damage of bullets (an engine hit × 1.5, a tank hit can set it on fire), rockets, C4 and crashes: at
0 HP it burns for 10 s and explodes, at −300 HP at once; the wreck is new at its home place after 120 s. A bullet goes
through up to 4 panels of a body (slower; the player behind takes 0.7 × the damage for each panel). A car that runs
over a player from 15 km/h does damage by the speed and pushes the player (`knock`); a dead player falls as a ragdoll.
The client that drives a car (or the first one near a resting car: `cauth` of the server) simulates it and sends its
state (binary type 6); the others draw it on the time line of the players (type 7). Protocol 9: the server README.

Crashes: a car hits walls, other cars and the trunks of the trees. From 22 km/h the body bends where it was hit
(`web/src/dent.js`: the same dent on each page, also in the colliders; the first 8 stay), from 36 km/h the glass of the
struck side breaks. From 60 km/h all occupants fly out: through the windshield, or in a side impact through the two
doors of the other side, which come off. The damage goes with the speed (about 62 at 70 km/h, death from about 93 km/h);
a survivor lies for about 1 s and gets up. The car that was hit follows the same rules. A crash can set the car on fire,
but it never explodes in the same moment.
Water: in the pond, a river or a lake the engine stalls (30 cm of water at the engine) and the water brakes the car; it
stays there until the map is restored, and starts again only after 3 s on dry ground.
Marks: tyres leave rubber when a car brakes hard, slides, uses the handbrake or spins its wheels at the start, prints in
soft ground, and earth on the road after it (`web/src/tracks.js`). They fade after 3 minutes.
Overturned: a car on its side or its roof explodes 10 s after it went over (the HUD counts down), if it does not stand
on its wheels again before. Each car explosion kills its occupants and everybody within 5 m of it.
The model: the Sketchfab model "AZLH-2140 SL Moskvich" (zhe_kan, CC BY 4.0,
`web/public/LICENSE_car.txt`) with its own shape and paint. `blender/build_car.py` makes a light mesh of it (21,000
triangles of 265,000), bakes the relief and the letters of the source into its textures, and splits it into parts.
The steering wheel and the dash are made after the factory photo of the 2140 SL (`blender/vehicles/moskvich_dash.py`);
`web/src/dash.js` draws the instruments: speedometer, tachometer, lamps, the clock with the time of the game.

## Shooting

Bullets fly with gravity and air drag (`web/src/ballistics.js`: muzzle speed, drag, zero distance of the sights:
pistol 25 m, rifles 100 m) and stop after their range or 1.5 s. The shooter's client traces each step of its own
bullets and reports the end (`fire` → `land`); the server checks the flight and does the damage. The spread depends
on hip or sights, stance, movement and the burst; each shot kicks the view up, most of the kick returns by itself.
In the sights the weapon sways with the breath. The SVD scope is a picture in the picture (`web/src/scope.js`,
6° field, PSO-1-like reticle).

A bullet that meets a surface at a low angle glances off (`RICOCHET` in `web/src/ballistics.js`). Each surface has its
largest angle: metal 30°, tile 22°, asphalt 20°, plaster 18°, brick 16°, wood 8°; the chance falls from 1 at 0° to 0 at
this angle. The bullet goes on flatter and to the side and tumbles (3 times the drag); each ricochet halves its damage.
A bullet has at most 2 ricochets. Glass, players and a bullet slower than 80 m/s do not deflect. A ricochet leaves a scrape, and
sparks on metal and often on stone.

The rocket flies as a PG-7V: it leaves the tube at 115 m/s, its motor starts at 11 m and burns for 0.4 s up to 294 m/s,
then the air slows it; it destroys itself after 4.5 s (about 900 m). Its path is a straight line. A wall at 50 m is
0.33 s away. A rocket that meets a surface at less than 8° glances off without a blast (up to 18° with a falling
chance), keeps 70 % of its speed and tumbles; at most 2 glances. Glass always fires the fuze.

## Graphics options

The page `Настройки`, `Графика` has the options as circuit breakers, 3 presets and a meter of the frame time (saved in `localStorage` `k16.gfx`; on by
default but the anti-aliasing, FXAA, the bloom, the light shafts and the puddle reflections): anti-aliasing of the edges
(4 × MSAA of the world, the arms and the scope picture), fast anti-aliasing (FXAA in the final pass), the 3D resolution
(50–100 % of the canvas) and the dynamic resolution (it lowers the 3D resolution down to 60 % when the GPU needs more
than about 15 ms for a frame), ambient occlusion (GTAO), dynamic shadows of players, items and rockets (the sun shadow
map is drawn each frame), the normal maps of the interior finishes, bloom, light shafts toward the sun, reflections in
the puddles, the blur of the view edge in the sights, and the levels of detail of the far objects. The bloom is off by
default because in Firefox on Windows it showed a black square now and then; the final pass now replaces a NaN colour
with black. A saved choice stays as it is.

## What a frame draws

The static parts of each house are in batches: the renderer skips the cells outside the view. More rules lower the
cost of a frame.

- Occlusion culling (`web/src/occlusion.js`): the main view does not draw the cells, door leaves, curtains, plants and
  lamps that walls, the ground or another house hide. A box round each cell (one section × one level) and round each
  house is drawn in a WebGL query after the opaque world; a box without a visible sample is hidden. A box that was not
  fully in the view stays hidden only while the camera shows no part of it that the query did not see: nothing is
  missing at the edge of the picture after a turn. The shadow maps and the picture in the scope draw all. Nothing is
  hidden for 0.3 s after a jump of the camera, after a new wall hole, and while a door or a drape moves near the
  camera. The answer of a query is 1 or 2 frames old: a cell that comes out from behind a near wall edge can show 1
  frame late. `?nocull` in the URL switches the culling off.
- The plants and the manhole covers at the entrances (`web/src/props.js`) have 3 levels of detail: the mesh of the file
  with an error limit of 0.1 % of its size, 30 % of its triangles from 10 m and about 10 % from 25 m. They were 63 % of
  the static triangles of a house.
- The players, the weapons, the items, the rockets and the C4 charges have 3 levels of detail too (`web/src/lod.js`,
  made at the loading: the files do not change). A player near the camera is the model of the file without the skin
  under the clothes (36–51 thousand triangles → 25–39 thousand); from 8 m it has 3–6 thousand triangles, from 25 m
  2–4 thousand. The weapon in the own hands is the model of the file. The flowers of the balconies and the door handles
  of a house farther than 60 m are not drawn. The option `Упрощение дальних объектов` of the graphics menu switches
  these rules; `?rawmesh` in the URL uses the models of the files.
- The light of the lamps on the building materials is one shader loop, and only the world and the arms are drawn with
  MSAA (the ambient occlusion is made at half size): on an Apple M1 Pro at 2400 × 1350 the yard of house 16 went from
  20 to 45 FPS, a room and a landing from 21 to 55 FPS.

Draw calls / triangles of a frame (all passes, `k16.perf()`), before → after, with the 4 houses, at 13:00, with the
camera at rest: yard of house 16 at entrance B 409 / 942 000 → 338 / 508 000; a landing of house 16 290 / 486 000 →
218 / 117 000; in front of house 14 (the 3 other houses are behind it) 570 / 1 259 000 → 451 / 317 000; west of house
16 with houses 18 and 20 behind it 523 / 1 112 000 → 567 / 517 000 (the boxes cost draw calls there). While the camera
turns, fewer cells can be hidden.

## Loading

The large files (106 MB) download while the player is in the menu, except with the data saver of the browser. The world is
built after the choice. The textures are pixelated near the eye (`CAPS` in `web/sharedTextures.js`).

The page then compiles the shader programs of what the player sees at the start, in small portions (`warmUp` in
`web/src/main.js`, `web/src/shaderQueue.js`), so that the tab answers all the time. The other programs follow while the
game runs (`prepareRest`): in the first 2 to 3 minutes a blast shows its fire and debris at once, and its hole some
seconds later. If the player goes to another tab, the loading waits for the player to come back. A fault in the warm-up
does not stop the loading.

If the graphics card fails, the page says so and offers a reload. After a loading that did not end, the next visit
starts with light graphics; the stored options stay.

## Multiplayer

On entry the page asks for a name (`Играть`) and a look (`Внешность`: 5 men and 3 women in different clothes), or starts
the spectator mode (`Только наблюдать`). The world is
built only after this choice (`?debug` builds it at once). Up to 100 players share
the site. A player starts at a random point of the yard round house 16 with 100 HP and the 5 weapons of the
kit (at the first start АК-74М, СВД, ПМ, РПГ-7, C4) with full magazines; the reserve has no end. All numbers of the guns and
the modules are in `web/src/arsenal.json`; `tools/points.py` of the server copies it.
Armor vests lie in random flats of house 16; walk over one to take it. Left mouse button fires.
A dead player loses the armor and returns after 5 s with all weapons. The plan (M) and the minimap show the items of the floor.
A spectator flies through the walls (WASD, Space up, C down, Shift fast), is not visible and cannot shoot or open doors.

The server is the private repo `kalkune-16-server` (Rust, WebSocket), at `wss://k16.70-34-221-126.sslip.io/ws`.
`bunx vite` connects to `ws://127.0.0.1:8787/ws`; `?server=<ws url>` selects another server.
The server holds HP, armor, ammo, items, doors, the clock and the weather, the wall holes and craters, the broken glass,
lamps and meters, the switches, the panels and the curtains. A client finds the hits of its own bullets in its model.
`web/src/net.js` is the link, `web/src/game.js` holds the players, weapons, items and the combat HUD.
The page and the server have a protocol number (`PROTO` in `net.js`): a page that is older than the server gets the
message to load it again. The server sends the players that moved 30 times in a second; the page shows the other
players 100 ms behind the newest data, between two poses of the server (`web/src/remote.js`), so that they move
smoothly also on a link with jitter.

## Weapons, characters, hits and glass

The numbers of the 14 weapons and of the modules are one table, `web/src/arsenal.json` (`arsenal.js` merges them). The
module models are made by `blender/build_attachments.py`; `web/src/attachments.js` puts them on a gun,
`web/src/devices.js` draws the lasers and lights, `web/src/inventory.js` is the inventory.

The weapons are Sketchfab models (CC BY, `web/public/LICENSE_weapons.txt`) of the Makarov PM, the AK-74M, the SVD (with
the PSO-1 scope) and the RPG-7 (PG-7V grenade), at real size, with one baked texture set each and a moving magazine and
bolt (`blender/weapons/`, `blender/build_props.py`); the armor is an olive plate carrier. The players are MPFB2 humans
(MakeHuman, CC0) in 12 looks (4 of them old people, `blender/build_elders.py`), animated by retargeted mocap (Quaternius Universal Animation Library, CC0): idle, walk, jog,
sprint, crouch, jump, an aim pose per weapon, the upper body follows the look pitch (`blender/build_chars.py`,
`web/src/actors.js`). Swimming, ladders, the jump through a window, lying down and getting up, steps aside, turns, the gun
carried in a sprint a hand that opens a door, the way into a car seat and a reload on the floor come from `tools/build_anims.mjs`. The first-person clips of the Sketchfab weapon packs (idle, shot, reload, reload of an empty
magazine, draw) are put on the arms of each character with inverse kinematics: the own arms play them in first person,
and the other players play the same clips (the server tells them about a reload). The own arms and weapon are drawn in
first person with bob, sway and recoil.

A bullet leaves a hole that matches the surface (plaster, brick, wood, metal, tile, asphalt) with dust, chips or sparks
(`web/src/fx.js`). A hit on a player paints a wound into the clothes or the skin, sprays blood (also on the wall behind),
and the body flinches; a hit on the vest leaves a scuff. A killed player falls as a ragdoll (Rapier physics) and drops
the weapon. A shot breaks window and door glass from the impact point: radial cracks, shards that fall and bounce, jagged
remains in the frame (`web/src/glass.js`). The server keeps the broken panes and mends them after 5 minutes.

A shot gives light (`FLASHES` in `web/src/lights.js`). The muzzle flash of each weapon lights the room or the yard round
the shooter for a few frames. The launch of the RPG-7 lights more and leaves the smoke of the backblast behind the tube;
the motor of the rocket lights the ground and the walls along its flight; a blast lights the facade and the yard, C4
the most. These short lights have no shadows. A light stays in the rooms that it is in (the grid of the lamps), and a
blast lights also the room behind the wall that it hits. By day the short lights show less.

The PG-7V grenade is a shaped charge (HEAT), so its blast is not a ball of fire: a short white flash, a thin jet of
white-hot metal that goes on through the new hole to the far wall of the room (at most 4.6 m) with a cone of sparks,
more sparks back from the wall, a flat ring of dark smoke round the hit and a puff back along the flight. C4 keeps the
ball of fire.

## Destruction

The four houses (16, 18, 20 and 14) break in the same way: each house has its own holes. A house does not collapse.
House 18 has no balconies that break off: the slabs of its loggias break as floors. House 14
has loggias in its yard facade: their slabs break as floors.

A rocket blast makes a hole of 1.5 m radius in the walls, a C4 blast one of 4.5 m (`web/src/destruction.js`). The holes
cut walls, sills, windows and doors. Floor slabs, ceilings, balcony slabs and the roof are harder: a hole cuts them
0.35 m inside its sphere (a rocket on the floor makes a hole of about 1.15 m radius; a rocket at chest height does not
cut the floor). The stair halls stay. The player, bullets, rockets and debris pass through the holes; a player on a cut
floor falls to the storey below. A ring of broken brick or concrete shows the wall and slab thickness at the edge, bent
rebar sticks out of walls of 14 cm and more and out of the slabs; soot darkens the surfaces near the hole. A balcony
breaks off when the holes take 35 % of its slab or half of its support at the wall: it tips over and falls as a rigid
body (Rapier), and takes the balconies below with it when it lands on them; its bars stay in the facade. The first hard
impact (the ground, a balcony below, the pieces of another balcony) breaks it: the slab in 3–4 parts with bars at the
breaks, the support in 2, each screen cracked in 2, the frames. The pieces collide with the world and with each other and
stop after at most 9 s (then they are meshes only). A player who joins later sees the pieces in heaps under the facade.
A balcony that falls, and its pieces, keep the holes, the broken edges and the rebar that they had at the break.

A blast near the ground digs a crater (`web/src/terrain.js`): a bowl with a raised rim, thrown soil round it, clods
and brown dust. A blast at the bottom of a crater makes it deeper (down to 6 m; at the house down to the footing of the
basement walls, 2.65 m). A hole in a basement wall shows the earth behind it, and the blast blows out a pit there. The
crater walls show the layers: humus (0–0.3 m), brown loam (to 1.2 m), wet sand (to 2.5 m), red-brown moraine loam with
stones below; in asphalt, setts, slabs and concrete the broken cover on
its bed of sand and crushed stone. The kind of the ground sets the size of the crater, the colour of the dust and the
pieces that fly and stay (`web/src/ground.js`). Players, bullets, rockets, debris and the
rigid bodies move in the craters. Craters are possible in the whole territory, but not under a house. A wall, a slab or
a roof that a blast does not break through gets a pit of its material. The server
keeps the list of craters (`welcome.craters`); `Восстановить карту` makes the yard level again.

C4 (slot 5): the left mouse button plants a charge on the wall, floor or ceiling in front of the player (up to 2 m).
T selects the fuse for the next charges: radio or a timer of 5, 10, 20 or 30 s. The timer charge shows the countdown on its
display. F fires all own radio charges. A blast sets off other charges within 3 m. E on a charge defuses it.
The charge is the CC0 model "C4 Explosive" (3dmodelscc0, "Free CC0 Guns & Explosives Pack", `data/c4/`);
`tools/make_c4.py` (Python of Blender) models the radio detonator and writes `web/public/c4.glb`.

## The city on the other bank

From the bank of the Daugava the player sees Daugavpils: 6000 houses with their real outline, height and roof, the
heating plant with its chimney, the TV tower, the churches of Baznīcu kalns, Vienības tilts and the railway bridge. At
night the windows, the street lamps and the red lights shine and the river reflects them. Nobody can go there. Data:
OpenStreetMap (ODbL), laser scan and orthophoto of LĢIA (CC BY 4.0). `AGENTS.md`, section 2v, has the decisions.

## The second house: Kalkūnes iela 18

House 18 stands beyond section D of house 16, at a right angle to it, as OpenStreetMap shows the two houses. It has 3 floors
and 5 entrances: the blocks B1–B4 in a row (each 2.4 m behind the one before) and the wing B5. Each entrance has two
street doors: the left door opens on the stairs down to the basement, the right door on the stairs up. On each landing the
flat on the left has 3 rooms, the flat straight ahead 1 room and the flat on the right 2 rooms (45 flats). The loggias are
on the side away from the entrances; the basement store rooms have the numbers of the inventory (1–62).
The walls and doors come from the sheets AR-2, AR-3 and AR-4 of the owner's package (`data/k18/`):
`tools/extract_k18.py` writes `data/k18/plan.json`, `blender/build_k18.py` builds the house inside `build_k16.py`.
House 18 has wall holes and craters as house 16; it has no items. `AGENTS.md`, section 2b, has the decisions.

## The third house: Kalkūnes iela 20, and the roads

House 20 has the project of house 16: 5 floors, 4 entrances, the same flats. It stands south-west of house 18, turned by
41° to house 16; its entrance facade looks north-east to its parking place. The place and the angle come from the
satellite image (the 4 entrance canopies) and agree with the footprint of OpenStreetMap.
`blender/build_site.py` makes house 20 as linked copies of the objects of house 16, so `k16.glb` has each mesh once.
House 20 has wall holes, balconies that break off and craters as house 16; it has no items.

The same file builds the ground of the site with the roads: the drive in front of house 16 on to the junction and to
Kalkūnes iela, the road between houses 16 and 18, the path past the end of house 18, the parking place and the drive in
front of house 20, the track from its north-west end, and the road from the parking place to the junction.
`AGENTS.md`, section 2c, has the decisions.

## The fourth house: Kalkūnes iela 14

House 14 stands in front of the west end of house 16, at a right angle to it, at the place that the laser scan gives
for the house with this address. It has 5 floors, a basement, a cold attic and 3 sections (S1–S3). The entrance facade
looks to the road in front of the house. Each section has a brick stair tower in front of the entrance facade, as on
the street photos: its left part has the ribbed door of the refuse chamber, its right part stands 1 m further back and
has the street door (at the level of the ground, 5 risers up to the 1st floor) and the windows of the mid landings. Each
section has a through entrance: the yard door D2 is at the back of a brick niche of 1.30 m in the yard facade (3 risers
down from the corridor of the 1st floor, 3 steps down from the niche to the yard). The corridor goes from the landing of the 1st floor to the yard door, past the refuse
room, the store and the flight down to the basement. From the street, flat `L` of a landing is on the left hand and
flat `R` on the right hand. The 1st floor has 2 flats of 3 rooms in each section; the floors 2–5 have 3 flats of 2
rooms (the middle flat looks to the yard): 42 flats, with the flat numbers of the register in the HUD. The yard facade
has 6 loggias on each floor at the section edges (1 + 2 + 2 + 1); the rear room of each side flat has the loggia door.
21 of the 30 loggias are glazed, and their screens have the sheets of the photos. The end walls are brick.
The walls, doors and windows are those of the owner's plans `Kalkunes14_Plans.pdf` (edition 02 of 21.12.2026):
`tools/extract_k14.py` reads the lines of the floor plans (sheets 03–07 and 10) into `data/k14/plan.json`, and
`blender/build_k14.py` builds the house from them inside `build_k16.py`, with the tools of `build_k18.py`. One door of
each side flat is 0.29 m from its place on the plan, where the plan puts it across the end of a wall. House 14 has
lamps, curtains, wall holes and craters as the other houses; it has no items.

The road in front of house 14 is the drive of house 16, which goes on to the west and turns north along the entrances
(OpenStreetMap), with an asphalt pad from each street door to the road, without a step. At the north end of the house
it meets the road to Kalkūnes iela, the road to the garages, the road to the west and the drive to house 12; a path
goes behind the house, with an asphalt pad from each yard door to it. `AGENTS.md`, section 2f, has the decisions.

## The water tower of Randene

The water tower "Ūdenstornis" (Artēziskā aka 3, Randene; VZD 44600040591003, 1987, 225 m³) stands 190 m west of
house 16, at the place of the cadastral polygon of the owner's package (`data/randene/`): its 3 points are the axes of
the 3 concrete pylons. The laser scan gives its ground and its heights (concrete 31 m, mast 40.7 m). On the inner side
of each pylon stand 3 red, rusty tanks on each other (the owner's photos and sketch: a cone, a belt, a cone), under a
concrete hood and a platform at 28.2 m. Pylon 0 is hollow: a steel door at the ground
and a vertical ladder with a cage up to a doorway onto the platform. On the platform stands the mast of the owner's
photo: a red and white lattice, 3 panel antennas, dishes, guy wires and a red obstruction light that is on at night.
At its foot: the equipment booth of the owner's photo (light grey steel, arched roof, louvres, on concrete blocks),
an ice bridge from the pylon to the booth, and a rusty chain-link fence on steel posts with a gate of 2 leaves (E opens
a leaf). A dirt track goes from the road in front of house 14 along the tracks of OpenStreetMap to the gate.
The tower breaks as the houses (holes; the fence stays).
`blender/build_randene.py` builds it inside `build_k16.py`; AGENTS.md, section 2g, has the details.

## The unfinished house: Kalkūnes iela 22

Kalkūnes iela 22 is the shell of an unfinished 5-storey house in the form of an L, 40 m west of house 16 (demolished in
2025). The owner's package (`data/k22/`) reconstructs it from photos: wing A with 2 brick stair towers to the court,
wing B with loggias to the court, a lower link J with a passage at the ground between them. Its openings are empty, the
openings and the street doors of the 1st floor are boarded up; inside are brick walls, bare slabs, 4 stair halls, a
basement and 14 open service channels. The laser scan and OpenStreetMap give its place: the wings are as long as the
scan shows them, and the link stands where the scan has it, between the end of B and the court face of A (it has the
passage, the walkway A–J–B at 1st-floor level and the photographed openings of the package). The way in is the passage:
doors open from it into both wings. Dirt paths go from the track to the water tower to the street doors of B, into the
court to the towers of A, and through the passage. The house breaks as the others (holes, craters).
`blender/build_k22.py` and `blender/k22_geometry.py` (the generator of the package) build it inside `build_k16.py`;
AGENTS.md, section 2h, has the details.

## The garages

North of house 14 stand 13 rows of brick garages (117 boxes) with a car ramp and a pipe fence along the road, from the
laser scan, Street View and the satellite image. E opens and closes a gate. Inside are shelves, a bench, tyres, one of 6
kinds of lamps and its switch beside the gate. A car can drive in and up the ramp. While no player and no spectator
looks, the server opens and closes boxes and moves 8 parked cars from box to box; from 16:40 to 07:20 the light of a box
that stands open is on. The garages break: a rocket or C4 makes holes in the walls and the roofs, and a gate that the hole
reaches flies off its hinges; the floors stay. `blender/build_garages.py` builds them inside `build_k16.py`; `web/src/garages.js` runs the gates;
AGENTS.md, section 2n, has the details.

## The yards

Between the houses and along Kalkūnes iela stand the buildings of the yards as in September 2011 (Street View, laser scan):
the farmstead Kalkūnes iela 10 (a house, a long barn, a wooden barn, a shed, a greenhouse, a garden), the 3-storey house 12
with 12 flats, house 17, the joinery at 19 with its gate house, and the substation 14A; between them a playground,
parking places, fences, beehives, flower beds in tyres and containers. All 10 buildings are open inside, have lamps with
switches, and break: walls, floors and roofs. The insides are invented. `blender/build_yards.py` builds them into
`kvartal.glb`; AGENTS.md, section 2r, has the details.

## The pond

In front of the drive of house 16, at the owner's point (55.846247, 26.485586), is a small pond in a basin of the
laser scan, as on the owner's photo (`blender/ref/pond/photo.png`): murky water with duckweed and floating leaves,
a dry floor of fallen leaves beside it, grassy banks. Willows stand round it: 2 big white willows of 18–20 m (one with
4 stems on the bank at the path), a smaller one that leans over the dry floor, and willow bushes on the far bank. A
stump and a log lie at the edge of the water; a brush pile, a bench and a pole with a wire stand by the path. The
textures are Poly Haven photos (`bark_willow`, `brown_mud_leaves_01`, the model `dry_branches_medium_01`); the willow
leaves are drawn by the build. A player can wade into the water (slower, wet steps); the wind and the rain move the
water and the leaves. `blender/build_pond.py` builds it inside `build_k16.py`; `web/src/pond.js` draws the water;
AGENTS.md, section 2i, has the details.

## Curtains

Each window of a room and of a kitchen in the four houses has curtains, as in Soviet flats of the 1970s and 1980s
(`web/src/curtains.js`; the places come from `curtains` of `k16_meta.json`, the fabrics from
`blender/build_curtains.py`). A room has a cornice above the window, a white or cream tulle (cotton lace with flowers,
leaves or an ornament) next to the glass and 2 heavy drapes on the room side: mustard, gold jacquard, olive with small
flowers, dark red with a gold ornament, beige with dots, brown stripes, brown with leaves. A kitchen has 2 short white
cotton curtains with a lace edge on a string over the lower half of the window: blue check, red dots or small flowers.
Bathrooms, toilets, stair halls and basements have none. A flat has one drape, one tulle and one kitchen fabric; the
flats beside, above and below it have other fabrics.

Walk up to a curtain in its room, aim at it and press E (a curtain cannot be used from the street or from a balcony):
the drapes go to the 2 sides or close, the tulle goes to one side or closes, the kitchen curtains open or close.
An open curtain stays a narrow bundle at the side of the window: aim at the
bundle to close it. By day the tulle is closed, the drapes are open and the kitchen curtains are closed; about 15% of
the windows differ. All players see the same curtains (the server keeps them). Closed drapes keep the sun out of the
room. The tulle lets the light through: a lit room shows in the street at night. A balcony door of houses 16 and 20
stays free of curtains. In house 18 the curtains of a room go across the loggia door too: move the tulle aside (it
goes to the side away from the door), then open the door. Bullets and players go through a curtain. A wall hole cuts
it; when a house falls, its curtains fall with it, and the new house has them as on a new day.

## The ground

The ground of the site has the heights of the airborne laser scan of Latvia (LĢIA, 2013–2019, CC BY 4.0).
`tools/extract_ground.py` downloads the two tiles under the site, takes the ground points and writes a grid of 1 m in
the game frame (`data/ground.json`, `data/ground.bin`). Each house stands at the height of the scan at the pads in front
of its porches: the 1st floor of house 16 is at 114.49 m (LAS-2000.5), house 20 is 0.98 m higher, house 18 0.52 m
higher than its sheets with house 16. Round each house the ground is level with its street doors; 8 m further it is the
ground of the scan. The yard falls about 1.5 m from house 16 to the east and rises 0.3–0.5 m behind it.
`AGENTS.md`, section 2d, has the decisions.

## The territory

The game world is the polygon of the owner round Kalkūni, Randene, Laucese and Grīva (a suburb of Daugavpils): 15.3 km²
inside a concrete panel fence (panels with 4 rows of truncated pyramids on pillars), with the real relief of the laser
scan, the roads, railways, level crossings, the Daugava and the ponds of OpenStreetMap, and every building of the
cadastre and of OpenStreetMap as a placeholder house: simple Poly Haven textures, windows that light at night, a door,
a roof, 2 rooms behind the glass. The houses are closed and do not break; the water cannot be entered; outside the
fence there is forest. The site of the 5 houses, the water tower and the pond stays as it is.

The territory streams in tiles of 256 m round the player (`web/src/town.js`, `townWorker.js`): the host `vult` serves
them (`https://k16.70-34-221-126.sslip.io/town/<version>/`), the dev server serves `data/town/dist/`. A far layer
(`town_far.glb`: house boxes with lit windows, the fence, tree lines, a 16 m ground) is always loaded. The sheet of the map (M)
shows the settlement and the street, and the address of the house the player looks at (`перед вами Blaumaņa iela 19,
Daugavpils`). The maps draw the roads, rails, water, houses and the fence. The camera sees 1200 m. Protocol 5: the
positions go to the server as int32 cm. `AGENTS.md`, section 2j, has the decisions; section 5.2g the rebuild.

The lake Mičurinieša ezers in the south of the territory has more detail: its shore, reeds and trees come from the laser
scan, the fences from the parcels of the cadastre, the jetties and the beach from satellite images. The water is clear at
the shore and mirrors the banks; a player can walk on the 12 jetties. `AGENTS.md`, section 2o, has the decisions;
`tools/extract_lake.py` and `blender/build_lake.py` build it into the tiles.

The sands (Пески) lie at the railway in the south-east: the embankment and the concrete piers of a road bridge that was
never finished, with rusty reinforcement, and a sand pit in the end of the embankment. The relief and the piers come
from the laser scan, the details from Google Street View. `AGENTS.md`, section 2q; `tools/extract_sands.py` and
`blender/build_sands.py` build them into the tiles.

Rebuild (section 5.2g of `AGENTS.md`): `tools/extract_town.py` (the map data, `data/town/town.json`),
`tools/extract_town_ground.py` with the Python of Blender (54 LAS tiles, the ground grid, the heights of the
buildings), `tools/classify_town.py` (the types; `--batches` and `--merge` round the subagents),
`blender/build_town.py -- --tiles 0-7` (4 ranges in parallel) and `-- --far --parts`, `tools/pack_town.sh`,
then `tools/publish_town.sh` (the owner: ssh to the host).

The tiles of the detailed streets and of the waters are not in git. `tools/tiles.py pull` gets them into `web/public/`,
`tools/tiles.py push` sends new ones to the host before a release; `web/tiles.json` names them (`AGENTS.md`, section 2x).

## The detailed streets

The streets round the site get real houses, one block after the other: modelled after Google Street View (photos of
September 2011 where there are any), with rooms, furniture, doors, lamps with switches, windows that break and walls
that a rocket opens. All players see the same doors, lights and holes. The roads have their real surface: patched
asphalt, gravel with loose stone, dirt with ruts and puddles. The fields are drawn from aerial photos, each with a scene
of its own. `data/detail/blocks.json` lists the blocks and which of them are done. The photos are only a reference: they
are not in this repository and no part of them is in a texture. The plans and the furniture of the houses are invented.
The sheds and garages in the yards of these houses, and the houses that no photo shows, are made by rule from the map and
the laser scan and stay closed. Kalkūni, Nīderkūni, Lower Kalkūni and Randene are done; of the fields, those of Kalkūni.
`?nodetail` in the URL shows the simple houses. How to build a block: `AGENTS.md`, sections 2s and 5.2k.

A car knocks down the fences, the lamp posts and the signs of the streets, if it is fast enough for them: a picket fence
gives way at once, a concrete lamp post stops a car below 60 km/h, a concrete wall needs an explosion. Bullets wear a
wooden or a steel fence until it falls. A lamp that falls goes dark and takes its wires with it. The gates and the
wickets open with the key F. All players see the same, also those who come later, until the map is restored.
`AGENTS.md`, section 2v, has the decisions.

## Rebuild the model

1. `python3 tools/extract_plan.py` — reads the vector plans (sheets 02–08), the entrance facade (sheet 10) and the 6 texture pairs (sheet 12) from the PDF into `data/plan.json` and `data/tex/`. Needs poppler (`pdftocairo`, `pdftotext`, `pdfimages`).
   `python3 tools/extract_ground.py` — the ground of the site from the laser scan (`data/ground.json`, `data/ground.bin`;
   the tiles go to `data/lidar/`, 360 MB, not in git). The output is in git: run it only to change the grid.
2. `python3 tools/fetch_assets.py` — downloads the photo textures and the models of the entrance and the site from Poly Haven (CC0) into `data/polyhaven/`, and the soil layers of the craters into `web/public/soil/`.
   The Sketchfab weapon models (`blender/weapons/sources.json`) go to `data/sketchfab/` (not in git); this needs a
   Sketchfab API token: `SKETCHFAB_TOKEN=<token> python3 tools/fetch_assets.py`.
3. In Blender 5.3 with the Blender MCP add-on, run `blender/build_k16.py`
   (`exec(open(p).read(), {'__file__': p, '__name__': '__main__'})`), or headless: `blender -b -P blender/build_k16.py`.
   It writes the raw `data/glb/k16.glb` (not in git) and `web/public/k16_meta.json`. `blender/Kalkuni16.blend` is the
   saved scene. It needs the tree atlas: run
   `/Applications/Blender.app/Contents/MacOS/Blender -b --factory-startup -P blender/build_trees.py` first (it writes
   `web/public/trees/`; then `tools/pack_glb.sh trees.glb`). It furnishes the flats of houses 16, 18 and 14 (`blender/build_furniture.py`).
   After a change of the ground, of the walls, of the heights of a house, or of the number or the order of doors, panes,
   lamps, switches, panels or curtains, write the server data again, in the server repository:
   `python3 tools/points.py ../kalkune-16/web/public/k16_meta.json` (it writes `data/points.json` and
   `data/ground.json`). Then run the server tests and deploy the server and the client at the same time.
   For a fast check of house 14 alone (15 s): `blender -b -P blender/build_k14.py -- /tmp/k14_check`. After a new
   edition of the owner's plans of house 14 (`data/k14/Kalkunes14_Plans.pdf`, not in git), write
   `data/k14/plan.json` again with `tools/extract_k14.py` (it needs PyMuPDF: see the head of the file).
   For a fast check of the water tower alone (15 s): `blender -b -P blender/build_randene.py -- /tmp/wt_check`.
   For a fast check of house 22 alone (15 s): `blender -b -P blender/build_k22.py -- /tmp/k22_check` (needs the texture
   files of the owner's package in `data/k22/textures/`).
   For a fast check of the pond with the ground (70 s): `blender -b -P blender/build_pond.py -- /tmp/pond_check`.
4. `/Applications/Blender.app/Contents/MacOS/Blender -b --factory-startup --python tools/make_c4.py` — writes
   `data/glb/c4.glb` (the C4 charge and the radio detonator).
5. `/Applications/Blender.app/Contents/MacOS/Blender -b -P blender/build_props.py` — writes `data/glb/weapons.glb` and `arsenal.glb`
   (the 9 newer guns) from `blender/weapons/` (the contract: `blender/weapons/README.md`) and the decal atlases `web/public/fx/`. The
   first-person clip data `blender/weapons/w_<w>_fp.json` is in git; `blender/weapons/w_<w>_fp.py` writes it again
   from the Sketchfab pack.
   `/Applications/Blender.app/Contents/MacOS/Blender -b -P blender/build_attachments.py` — writes
   `data/glb/attachments.glb` (the modules; previews `blender/previews/attach_*.png`).
   `/Applications/Blender.app/Contents/MacOS/Blender -b -P blender/build_lights.py` — writes `data/glb/lights.glb` (the
   lamps, the wall switch and the electrical panel) and the previews `blender/previews/lights_*.png`.
   `/Applications/Blender.app/Contents/MacOS/Blender -b --factory-startup -P blender/build_curtains.py` — draws the
   fabrics of the curtains into `web/public/curtains/` (13 textures, 1.4 MB; no downloaded images).
6. `tools/setup_mpfb.sh` (once: MPFB2 and the MakeHuman assets into the project Blender profile `.blender-user/`), then
   `BLENDER_USER_RESOURCES=$PWD/.blender-user /Applications/Blender.app/Contents/MacOS/Blender -b -P blender/build_chars.py` —
   writes `data/glb/chars_m.glb`, `chars_f.glb`, `web/public/chars_meta.json` and `web/public/weapon_anims.json` (the
   magazine and bolt tracks of the clips). It reads the grips from `data/glb/weapons.glb` and the first-person clips
   from `blender/weapons/w_<w>_fp.json`.
   `/Applications/Blender.app/Contents/MacOS/Blender -b -P blender/build_car.py` — writes `data/glb/car.glb` (the
   Moskvich-2140 from the Sketchfab model of `blender/vehicles/sources.json`) and the previews
   `blender/previews/car_*.png`; `CAR_FAST=1` bakes at 512 px.
   `blender -b -P blender/build_fleet.py -- mtz80,vaz2106,uaz452,gaz53,vaz2107,vaz2121,gaz24,raf2203,audi80,golf2` — writes `data/glb/veh_<name>.glb`, vehicles that are
   made from numbers (`blender/vehicles/<name>.py` with the kit `fleet_kit.py`), and the previews; `look` after the names
   makes only the pictures.
7. `tools/pack_glb.sh` — packs each GLB of `data/glb/` into `web/public/` (KTX2 textures, meshopt buffers). It needs
   gltfpack 1.3 (the macOS binary of https://github.com/zeux/meshoptimizer/releases; on `PATH`, in
   `~/.local/bin/`, or `GLTFPACK=<path>`). Run it after each Blender build of steps 3–6.

## Sounds

`web/src/audio.js` plays the sound effects of `web/public/sfx/` (mono Ogg Vorbis; CC0, CC BY and CC BY-NC).
A sound of another player comes from its place. The page loads the sounds together with the model.

- The way of a sound: it arrives later with the distance (343 m/s), the air takes its high tones, a wall between it
  and the ears muffles it, and the room or the yard of the ears adds its echo (a far sound is mostly echo).
- Weapons: the shot of each weapon from 3 recordings that blend by the distance to the shooter (near, mid, far; PM:
  Walther PPQ and Bersa .380, AK-74M: AK-47 and SKS, SVD: Mosin Nagant), heard up to 700–1200 m; the magazine and the
  action of each weapon at the moments of the reload clip (also of other players); the falling case (soft on grass),
  the click of an empty weapon, the launch, the flight (with Doppler) and the blast of a rocket (near and far
  recordings), a new weapon in the hand, a taken item.
- Hearing: a loud shot of another player near the ears and a near blast dull the hearing for some seconds; a near blast
  makes the ears ring. The own shots and the blasts of the own rockets do not.
- C4: the charge on the wall, the beep of its timer, the button of the detonator, a defused charge, the blast, the
  storeys of the house that fall on each other.
- Bullets: the hit on a body, on a vest, on a wall, on wood, on glass and on metal (from the material of the model),
  falling plaster, a ricochet (the whine flies away along the new path).
- Bullets that pass near: the crack of a supersonic bullet (within 12 m) and the whiz (within 4 m). The whiz moves
  along the path of the bullet past the ears, so it comes from the right side, the left side, the front or the back.
- Rockets: a rocket that glances off a surface gives a clang and a scrape.
- Players: steps on concrete, wood, grass, wet ground and the ladder (from the floor finish; faster and louder in a run,
  quiet in a crouch), a jump, a landing, a crouch, pain, death.
- House: doors, wall switches, curtains, a pane that breaks and its shards, the glass and the sparks of a broken lamp or
  meter, and the rain (louder in heavy rain, quiet and dull in the house, silent in dry weather).
- Ambience (`web/src/ambience.js`): the wind in the 3 densest groups of trees round the player (also the willows of the
  pond) and birds in them by day (hooded crows, jackdaws, magpies, tits, sparrows), a tawny owl at night; the wind of
  the weather (stronger high up, on a roof or the water tower); crows and dogs far away; the hum of the main roads and
  streets of the territory and single cars that pass on them (much traffic in the rush hours, little at night). The
  sounds of the open air are dull and quiet in a house.
- Flats: a flat where somebody is at home (its lamps by the night schedule, or by day) has a TV, music, a vacuum cleaner
  or a washing machine, and talk, laughter, dishes, steps, coughs, a toilet, a baby, a dog, children or a quarrel. In
  the stair hall they come from behind the flat doors: dull through the door, duller from the floor above or below.
  When a flat door opens, the flat falls silent for 90 s. In the evening the lit windows of the yard sound too.

`python3 tools/fetch_sounds.py` makes the files again from Kenney, OpenGameArt and Freesound. Needs `ffmpeg`. The game
is non-commercial: the files are CC0, CC BY or CC BY-NC (`AGENTS.md`, decision 15); `web/public/sfx/LICENSE.txt` gives
the licence, the author and the source of each file. The files `glass_crunch` and `punch` have no use yet: the game
has no steps on broken glass and no blow.

## Time of day, weather and light

Late October in Latgale (`web/src/autumn.js`). The game has a clock: one game minute is 5 real seconds, a day is 2
hours. The sun follows the path of latitude 55.9° (it rises about 07:15 and sets about 16:45), then the moon and the
stars come. The weather is one of clear, cloudy, overcast, drizzle, rain, fog and wet snow; it changes every 2–5 minutes
and blends in 20 s: clouds, sun, haze, rain or snow, wet facades with streaks and rising damp, puddles with rain rings.
The lawn is yellowed, with fallen leaves; AgX tone mapping and a muted colour grade. The server holds the clock and
the weather (`env`), so all players see the same; without a server the page starts at 14:30 with drizzle. The sheet of
the map (M) shows the clock, the weather and the player count.

Lamps (`web/src/lights.js`, models `blender/build_lights.py` from the owner's photos in the local folder `blender/ref/lights/`): each room
has a Soviet lamp with warm light — a brass chandelier with 5 tulip shades and crystal drops, two fluorescent ceiling
lamps (amber with wooden ends; flat with a prismatic diffuser), a bare bulb in a black carbolite socket, a "tablet"
plafond, a silk lampshade with a fringe — and a wall switch at the door (E). Each stair landing has an electrical panel
with 4 meters and breakers behind 2 leaves, and a bulb above it (houses 16 and 20: on the left of the door straight
ahead, as in the owner's photo); each canopy has a lamp, and 2 street lamps stand across
the drive. At night the lamps of the flats go on and off by a schedule that is the same for all players (rooms in the
evening, kitchens in the evening and in the morning, about 1 flat in 4 dark); the stair halls and the yard are lit from
16:40 to 07:20; the basement only by its switch at the stairs. A switch that a player used wins until the schedule changes
that lamp. A bullet breaks a lamp; a lamp that shone gives sparks, small blue arcs and a flicker of light. A rocket or C4
blast breaks the lamps of the rooms that its hole reaches and the lamps in sight of it. The server mends a lamp after
5 minutes (the lamps of a C4 blast stay broken until the house is rebuilt).
Stair panels: E opens and closes the leaves. With the leaves open, E on a meter switches off (or on) the power of one
flat of that floor: seen from the landing, the upper left meter feeds the east flat (3 rooms), the upper right the west
flat (2 rooms), the lower left the middle flat, the lower right the landing bulb. A bullet (also through closed leaves) or
a blast breaks a meter: its glass falls out, it sparks and arcs for about 1.5 s, and its flat stays dark until the server
mends the meter after 5 minutes.
The light of a lamp stays in its room (a grid of 5 cm cells tells each surface which 2 lamps shine on it). The 3 lit
lamps nearest to the camera on its floor are also real point lights: the walls, the doors, the players and the bodies
cast shadows from them, and the own player has a shadow too. The lamps of the yard and the glass of each lit lamp show
at each distance: a light does not go on when a player comes near.
The 3 houses have lamps. House 20 has the lamps, switches, panels and street lamps of house 16 at its own place, with
its own evenings (the schedule is different for each house). House 18 has a lamp in each room of each flat and a switch
at the door of the room, on the latch side (the switch of a bathroom or a toilet is outside, in the hall); a bulb and
a panel on each landing (seen from the landing, the upper left meter feeds flat L with 3 rooms, the upper right flat R
with 2 rooms, the lower left the middle flat, the lower right the landing bulb); a bulb at the foot of the basement
stairs and in the store rooms that lead to other store rooms, all on one switch at the foot of the stairs; a lamp under
each of its 5 canopies. `blender/build_k18.py` (`place_lights`) finds these places from the walls and doors of the
sheets. The grid of house 18 has cells of 10 cm.
House 14 has lamps by the same rules (`blender/build_k14.py`, `place_lights`): a lamp and a switch in each room of each
flat, a bulb and a panel on each landing, a lamp in the corridor from the landing of the 1st floor to the yard door,
bulbs in the basement on one switch at the foot of the stairs, a lamp under each of its 3 canopies.

## House 16: flats and entrances

Sections A and B come from the detail plans; C and D are their mirrors (sheet notes "C и D зеркальны B и A").
The PDF takes the room split from the standard project (sheet 01). The model follows the real building instead
(`LAYOUTS` in `blender/build_k16.py`): in every entrance, facing the door straight ahead on the landing, the right flat
has 2 rooms, the flat straight ahead 1, the left flat 3. The 2-room and 1-room flats follow the owner's plans "2А" and "1"
(`WEST_FLATS`). The 2-room flat fills the bay west of the stairs: from the landing door a hall runs along the bearing wall,
with a door to room 1 (entrance facade) and a door to room 2 (behind room 1, up to the rear facade) side by side; the bathroom is
opposite, and a short leg past it leads to the kitchen on the entrance facade. The 1-room flat is behind the stairs: hall
at the door, bathroom and kitchen (rear facade) one behind the other on the east, the room with the rear balcony on the
west, its door on the leg to the kitchen. The 3-room flat follows the owner's sketch (`THREE_ROOM`): it fills
the bay east of the stairs, full depth. From the landing door a corridor runs straight on along the bearing wall to room 3;
on the left at once are the toilet and the shower (two doors), then a short leg to the kitchen on the entrance facade;
room 3 is on the entrance side next to the kitchen; at the far end of the corridor, on the right, a door leads to room 1
at the rear, and room 2 is entered through room 1. Each entrance has two street doors under the canopy, the same way
round in all four entrances: seen from the street, the right door opens on the flight up to the 1st floor, the left door on
the flight down to the basement; a partition separates them.
Facade, plinth, inter-window inserts, balcony screens and stair windows use the PDF textures
(colour map as is, height map converted to a normal map). Interior finishes are procedural.
The windows follow the owner's photos: white wooden double windows (3 sashes from 1.4 m width, else 2); the window
beside each balcony door has 2 sashes. About half of the balconies have terracotta boxes of petunias on the rail.

The entrances follow the owner's photo of an entrance: the two street doors are beige board doors in a panel of
orange brick, the stair door with a wide casing, a house-number plate and a mat; the thin canopy has moss on top and a
galvanized edge on two galvanized pipe posts. In front of the porch a pad runs to the curb of the drive, with a manhole
on the right and a bench of three red-brown boards on concrete blocks on the left; on the right a light well with a
grating lies at the basement window, with weeds along the facade, and a bush stands on the left. The 1st-floor windows
next to the canopy have no inserts; the lowest stair window has one on each side. These parts and the lawn and drive use
Poly Haven photo textures and models (`PHOTO_TEX`, `entrance_yard` in `blender/build_k16.py`).

## Check and deploy

```sh
cd web && bunx vite build
```

`?debug` in the URL loads the model at once, does not connect to a server and gives the debug API `window.k16`
(`k16.place`, `k16.interact`, `k16.state`, `k16.game`, `k16.destruction`, `k16.lights`, `k16.curtains`, `k16.env`).
`await k16.perf()` gives the draw calls, the triangles and the time of a frame; `k16.occlusion.enabled = false` and
`k16.props.lod = false` switch the occlusion culling and the levels of detail of the plants off, to compare;
`k16.lod.state()` gives the levels of the players and the items.

A push to `main` publishes the page `moved/index.html`, which sends the players to the new version, on GitHub Pages
(`.github/workflows/pages.yml`, `tools/build_moved.sh`). The game of `web/` is not published any more. The server has its own
deploy workflow in its repository. A change of the client–server messages needs the two deployments at the same time.

`AGENTS.md` (the requirements of the owner, the build decisions, the known problems and the full debug API) is a local
file: it is not in this repository.
