import * as THREE from 'three';
import { setupFurniture } from './furniture.js';
import { createGltfLoader, loadModel } from './gltf.js';
import { CubeOctree } from './octree.js';
import { Capsule } from 'three/addons/math/Capsule.js';
import { setupAutumn, WEATHERS } from './autumn.js';
import { setupLights } from './lights.js';
import { setupGame } from './game.js';
import { setupDestruction, setCell, SITE } from './destruction.js';
import { house20, BOX16 } from './house20.js';
import { createHouses } from './houses.js';
import { setupAudio } from './audio.js';
import { createAmbience } from './ambience.js';
import { createPhysics, GROUP_STATIC } from './physics.js';
import { createFx, surfaceOf } from './fx.js';
import { groundOf, SITE_RECT } from './ground.js';
import { createGlass } from './glass.js';
import { createWindows } from './windows.js';
import { loadActors, fetchActorFiles } from './actors.js';
import { onLang, say, t } from './i18n.js';
import { nameKey, named } from './names.js';
import { setupCurtains } from './curtains.js';
import { arrived, asset, json, loaded } from './assets.js';
import { readCatalog } from './tiles.js';
import { pause } from './pause.js';
import { createShaderQueue } from './shaderQueue.js';
import { setupShadows } from './shadows.js';
import { setupProps } from './props.js';
import { createLods, capLevels, CAPS } from './lod.js';
import { createResolution } from './resolution.js';
import { setupTrees } from './trees.js';
import { createTreeFall } from './treeFall.js';
import { createGrass } from './grass.js';
import { createReeds } from './reeds.js';
import { createFalls } from './falls.js';
import { createVertexLight } from './vertexLight.js';
import { addToCells, walkCells, segDist2, cellKey } from './grid2.js';
import { setupOcclusion } from './occlusion.js';
import { setupBeacon } from './beacon.js';
import { setupPond } from './pond.js';
import { setupTown } from './town.js';
import { setupDetail } from './detail.js';
import { createThings } from './things.js';
import { createRoadLamps } from './roadLamps.js';
import { laySiteRoads } from './siteRoads.js';
import { siteGrid } from './siteGrid.js';
import { createWorldMap } from './worldMap.js';
import { createGarages } from './garages.js';
import { createSigns } from './signs.js';
import { createKvartal, mergeKvartal, shareMaterials } from './kvartal.js';
import { setupVehicles } from './vehicles.js';
import { createInventory } from './inventory.js';
import { SHOPS, createShops } from './shops.js';
import { createShopView } from './shopView.js';
import { createHud } from './hud.js';
import { opts } from './menu.js';
import { menu, gfx, lock, on, LOADING_KEY } from './start.js';
import { label, slot } from './binds.js';
import { WEATHER_ICONS, fill, icon } from './glyphs.js';

// World: three x = along the building (0..64 m, sections A..D), y = up, z = plan depth
// (0 = entrance facade axis, 9.8 = rear facade axis), as exported by blender/build_k16.py.
// House 20 is a copy of house 16 at another place (house20.js): `k20.local` gives the point of house 16.

const GRAVITY = 20;
const RADIUS = 0.3;
const STAND_H = 1.75;
const CROUCH_H = 0.88;
const PRONE_H = 0.62;                 // a sphere, nearly: the capsule keeps a small length
const EYE_DROP = 0.12;
const PRONE_EYE = 0.42;               // the eye of a player who lies, above the feet
const EYE_SPEED = 5;                  // m/s: the eye goes to the height of a new stance
const PRONE_PITCH = [-0.35, 0.6];     // the view of a player who lies (rad)
const PRONE_WATER = 0.25;             // no lying down in deeper water
const COLLIDE_LAYER = 1;
/** The name of a level: `F2` = the 2nd floor, `B1`, `AT`, `entry`, `RF`, `pass`. */
const levelName = (l) => (/^F\d$/.test(l) ? t('level.n', { n: l[1] }) : t(`level.${l}`));

const DEBUG = new URLSearchParams(location.search).has('debug');
const NOCULL = new URLSearchParams(location.search).has('nocull');      // no occlusion culling (to compare)
const NOWATER = new URLSearchParams(location.search).has('nowater');    // the flat waters of the base tiles (to compare)
const NODETAIL = new URLSearchParams(location.search).has('nodetail');  // the placeholder houses everywhere (to compare)
const $ = (id) => document.getElementById(id);
const overlay = $('overlay');
const resumeBtn = $('resume');
const netStatus = $('netstatus');
const status = $('status');
const bar = $('bar');
const locEl = $('loc');
const hud = createHud();
const mini = $('minimap').getContext('2d');
const bigCanvas = $('bigmap'), sheetEl = $('sheet');
const big = bigCanvas.getContext('2d');

// ---------------------------------------------------------------- renderer, scene, light
// the canvas has no MSAA and no depth: only the final pass draws to it (autumn.js)
const renderer = new THREE.WebGLRenderer({ antialias: false, depth: false, stencil: false, powerPreference: 'high-performance' });
renderer.setPixelRatio(Math.min(devicePixelRatio, 1.5));
renderer.setSize(innerWidth, innerHeight);
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFShadowMap;
// The sun and the building do not move: their part of a shadow map is drawn after loading and again only while a door
// moves. The bodies that move are drawn on a copy of it (shadows.js).
renderer.shadowMap.autoUpdate = false;
const shadows = setupShadows(renderer);
renderer.debug.checkShaderErrors = DEBUG;      // the check waits for the driver at each program
// A batch without an instance in the view (all outside it, or hidden by occlusion.js or lights.js) has nothing to draw:
// three.js would still set its program and send all its uniforms, at the price of a full draw call.
const drawBuffer = renderer.renderBufferDirect;
renderer.renderBufferDirect = (cam, sc, geometry, material, object, group) => {
  if (object.isBatchedMesh && object._multiDrawCount === 0) return;
  drawBuffer(cam, sc, geometry, material, object, group);
};
renderer.domElement.className = 'gl';
document.body.prepend(renderer.domElement);
// The driver of the graphics card started again or stopped the page (often: too little memory, a program that takes too
// long). The scene does not come back in place: the page must load again, then with light graphics (start.js).
let lost = false;
renderer.domElement.addEventListener('webglcontextlost', (e) => {
  e.preventDefault();
  lost = true;
  localStorage.setItem(LOADING_KEY, '1');
  if (document.pointerLockElement) document.exitPointerLock();
  inventory?.close(false);
  lock(true);
  resumeBtn.hidden = false;
  say(resumeBtn, 'menu.reload');
  say(status, '');
  say(netStatus, 'load.gpuLost');
  menu.paused = true;
  menu.show('menu');
  overlay.classList.remove('hidden');
  resumeBtn.focus();
});
addEventListener('pagehide', () => { if (!lost) localStorage.removeItem(LOADING_KEY); });
const gltfLoader = createGltfLoader(renderer);

const scene = new THREE.Scene();
scene.matrixWorldAutoUpdate = false;      // one update in frame(), before autumn.render
// The scene and the roots of the houses do not move (`still`). With `matrixAutoUpdate` each of them would make the world
// matrices of all objects below it again in each frame.
scene.matrixAutoUpdate = false;
const camera = new THREE.PerspectiveCamera(72, innerWidth / innerHeight, 0.1, 1200);     // the territory: 1200 m (section 2j)
camera.rotation.order = 'YXZ';
scene.add(camera);      // the first-person arms and weapon are children of the camera
// The first-person arms and weapon: layer FP_LAYER, drawn by their own camera over the world (autumn.js).
const FP_LAYER = 2;
const fpCamera = new THREE.PerspectiveCamera(72, innerWidth / innerHeight, 0.01, 10);
fpCamera.layers.set(FP_LAYER);
camera.add(fpCamera);
const LEAF_LAYER = 28;      // the meshes of the door nodes: rays see them, no camera draws them (batchDoors)
const queue = createShaderQueue({ renderer, scene, camera, unseen: 1 << LEAF_LAYER });

// sky, light, weather and colour grading: late October in Latgale
const autumn = setupAutumn(renderer, scene, camera, fpCamera, FP_LAYER);
const res = createResolution(renderer);      // dynamic resolution of the 3D picture

addEventListener('resize', () => {
  camera.aspect = innerWidth / innerHeight;
  camera.updateProjectionMatrix();
  fpCamera.aspect = camera.aspect;
  fpCamera.updateProjectionMatrix();
  renderer.setSize(innerWidth, innerHeight);
  autumn.resize();
});

// ---------------------------------------------------------------- input
// `keys` and all key codes below are slots (binds.js): the default key of an action, whatever key the player gave it
const keys = {};
let crouchOn = false;   // the option `crouchToggle`: the player stays down until the next press
let mapOpen = false;
let worldMap = null;    // the map of the territory under key M (worldMap.js)
let game = null;        // multiplayer layer, set after the model is loaded
function showMap(on) {
  mapOpen = on;
  sheetEl.hidden = !on;
  if (worldShown) occlusion.hold();      // the 3D picture stood still under the map
  worldShown = false;
  if (!meta || !game) return;
  updateMaps();
  if (worldShown) { game.fire(false); game.aim(false); game.wheelClose(); }
}
// key M shows the world map, not the plan of a house (updateMaps): it takes the mouse, the keys 1 and 2 select its layer
let worldShown = false;
const worldMapOn = () => worldShown && !!game;
addEventListener('keydown', (e) => {
  if (!overlay.classList.contains('hidden')) return;      // the menus: start.js
  const code = slot(e.code);
  if (code === null) return;
  // a key that `releaseKeys` or a stance change let go starts again only with a new press
  if (!e.repeat || keys[code] !== false) keys[code] = true;
  if (code === 'KeyI' && !e.repeat) { inventory?.toggle(); return; }
  if (inventory?.isOpen || shopView?.isOpen) return;
  if (opts.crouchToggle && !e.repeat && !seat && !prone) {
    if (code === 'KeyC' || code === 'ControlLeft' || code === 'ControlRight') crouchOn = !crouchOn;
    else if (code === 'Space' || code === 'ShiftLeft' || code === 'ShiftRight') crouchOn = false;      // a jump or a run stands him up
  }
  if (code === 'KeyE') {
    if (seat) game?.leaveSeat();
    else if (canAct() && !(!e.repeat && game?.quests.press()) && !game?.quests.talking && !game?.defuse() && !openShop()) {
      // a car in front or beside: the seat wheel (before doors, switches and curtains)
      const c = vehicles && game ? carInReach() : -1;
      if (c >= 0) game.openSeats(c);
      else interact();
    }
  }
  if (seat && !e.repeat) seatKey(code);
  if (!e.repeat && mount && MOUNT_ENDS.has(code)) endMount();
  else if (code === 'KeyV' && !e.repeat) startMount();
  if (code === 'Space' && !e.repeat && startVault()) keys.Space = false;      // this press jumps out: no second jump behind the window
  if (!e.repeat && !seat && prone && (code === 'Space' || code === 'KeyC' || code === 'KeyZ')) {
    keys[code] = false;       // this press gets up: no jump, no crouch
    getUp();
  } else if (code === 'KeyZ' && !e.repeat) lieDown();
  if (code === 'KeyB' && !e.repeat) game?.nextMode();
  if (code === 'KeyN' && !e.repeat) game?.toggleDevice();
  if (code === 'KeyG' && !e.repeat) game?.grip(true);
  if (code === 'KeyH' && !e.repeat && !seat) game?.nextNade();
  if (code === 'KeyF') { if (worldMapOn()) worldMap.center(); else game?.detonate(); }
  if (code === 'KeyT') game?.cycleFuse();
  if (code === 'KeyR' && !(seat && seat.s === 0 && !btrSeat())) game?.reload();
  if ((code === 'Digit1' || code === 'Digit2') && worldMapOn() && !game.wheelOpen) {
    worldMap.layer = +code[5];
  } else if (code.startsWith('Digit')) game?.digit(+code[5] - 1);
  if (code === 'KeyM' && !e.repeat) showMap(!mapOpen);
  if (code === 'KeyP') openEnvMenu();
  if (code === 'Space' || e.code === 'Space' || e.code === 'Tab' || e.code.startsWith('Arrow')) e.preventDefault();
});
addEventListener('keyup', (e) => {
  const code = slot(e.code);
  if (code === null) return;
  keys[code] = false;
  if (code === 'KeyG') game?.grip(false);
});
let yaw = 0, pitch = 0;
let mouseDX = 0, mouseDY = 0;     // turn since the last frame: the first-person weapon sways behind it
document.addEventListener('mousemove', (e) => {
  if (document.pointerLockElement !== document.body) return;
  // the open world map and the open weapon wheel take the mouse: the view stands
  if (worldMapOn() && !game.wheelOpen) { worldMap.move(e.movementX, e.movementY); return; }
  if (game?.wheelOpen) { game.wheelMove(e.movementX, e.movementY); return; }
  // slower in the sights (zoom) and in the scope; the two factors of the player
  const f = 0.0022 * (game?.sensitivity ?? 1) * (game?.aiming ? opts.adsSens : opts.sens) / 100;
  const dx = e.movementX * f, dy = e.movementY * f * (opts.invertY ? -1 : 1);
  mouseDX += dx;
  mouseDY += dy;
  if (seat) { seatLook(-dx, -dy); return; }
  turnView(-dx, -dy);
});
document.addEventListener('mousedown', (e) => {
  if (document.pointerLockElement !== document.body) return;
  if (worldMapOn() && !game.wheelOpen) {
    if (e.button === 0) worldMap.press();
    if (e.button === 1) e.preventDefault();
    if (e.button === 2) worldMap.waypoint = null;
    return;
  }
  if (e.button === 0) game?.fire(true);
  if (e.button === 1) { e.preventDefault(); game?.wheelDown(); }
  if (e.button === 2) {
    if (game?.wheelOpen) game.wheelClose();
    else game?.aim(!(opts.aimToggle && game.aimHeld));
  }
});
document.addEventListener('mouseup', (e) => {
  if (e.button === 0) worldMap?.release();
  if (e.button === 0) game?.fire(false);
  if (e.button === 1) game?.wheelUp();
  if (e.button === 2 && !opts.aimToggle) game?.aim(false);
});
document.addEventListener('contextmenu', (e) => e.preventDefault());
document.addEventListener('wheel', (e) => {
  if (document.pointerLockElement !== document.body) return;
  if (worldMapOn()) worldMap.wheel(e.deltaY);
  else game?.cycleWeapon(Math.sign(e.deltaY));
});

// A spectator and a dead player cannot open doors.
const canAct = () => !thrown && !vault && (!game || game.mode === 'menu' || game.alive);

// The model is loaded and the collision tree is built only after the choice in the start panel (start.js).
let enter = null;       // the chosen start; it waits for the model, and for a click if the mouse lock needs a new one
function runEnter() {
  const action = enter;
  enter = null;
  action();
}
function choose(action) {
  enter = action;
  if (game) { runEnter(); return; }
  lock(true);
  say(netStatus, '');
  loadWorld();
}
/** `access` = what `join` sends for the profile (profile.js). */
export function play(name, look, access) {
  choose(() => {
    document.body.requestPointerLock();
    game.join(name, look, access);
  });
}
export function spectate() {
  choose(() => {
    document.body.requestPointerLock();
    game.spectate();
    placePlayer(meta.spawn.x, 6, meta.spawn.z - 6, Math.PI);
  });
}
function onMode(mode, problem = '') {
  if (lost) return;
  const start = mode === 'menu';
  lock(!start);
  resumeBtn.hidden = start;
  say(resumeBtn, 'menu.resume');
  say(netStatus, problem);
  say(status, '');
  menu.paused = !start;
  if (start) { showMap(false); document.exitPointerLock(); }
}
resumeBtn.addEventListener('click', () => {
  if (lost) { location.reload(); return; }
  if (enter) runEnter();
  else document.body.requestPointerLock();
});
$('kitopen').addEventListener('click', () => inventory?.open());
document.addEventListener('pointerlockchange', () => {
  const locked = document.pointerLockElement === document.body;
  if (locked) { inventory?.close(false); shopView?.close(false); }
  // the inventory takes the mouse pointer: no pause panel
  overlay.classList.toggle('hidden', locked || !!inventory?.isOpen || !!shopView?.isOpen);
  if (!locked) {
    game?.wheelClose();
    releaseKeys();
    restoreBtn.hidden = !game?.canRestore;
    showSiegeButton();
    $('kitopen').disabled = !inventory?.canOpen;
    if (!inventory?.isOpen && !shopView?.isOpen) menu.show(envNext ? 'envpage' : 'menu');
    envNext = false;
  }
});

// ---------------------------------------------------------------- restore the map (pause panel)
// The house and the yard as new for all players, at once. Only the player SuperEdgar sees the button; the server checks
// the name too.
const restoreBtn = $('restore');
restoreBtn.addEventListener('click', () => {
  game.restore();
  document.body.requestPointerLock();       // back to the game: the player sees the new house
});

// ---------------------------------------------------------------- the siege (pause panel): any living player calls it for all
const siegeBtn = $('siegebtn');
function showSiegeButton() {
  const can = game?.siegeCan;
  siegeBtn.hidden = !can;
  say(siegeBtn, can === 'stop' ? 'siege.stop' : 'siege.start');
}
siegeBtn.addEventListener('click', () => {
  game.siege(game.siegeCan === 'start');
  document.body.requestPointerLock();
});

// ---------------------------------------------------------------- time and weather menu (pause panel, key P)
// A living player sets the clock and the weather for all players (the server does it). Before the game, and with a
// server that has no clock, the menu changes this page only.
const envBox = $('envpage'), envHour = $('envhour'), envClock = $('envclock'), envNote = $('envnote');
let envNext = false;        // key P: the pause opens on this page
const clockText = (h) => `${String(Math.floor(h)).padStart(2, '0')}:${String(Math.round((h % 1) * 60)).padStart(2, '0')}`;
// The controls show the clock and the weather of this moment.
function syncEnvMenu() {
  const s = autumn.state();
  envHour.value = String(Math.floor(s.hour * 4) / 4);
  envClock.textContent = s.clock;
  showWeatherPick(WEATHERS.findIndex((w) => w.id === s.weather));
  const can = !game || game.canSetEnv;
  for (const el of envBox.querySelectorAll('input, .picks button')) el.disabled = !can;
  say(envNote, can ? '' : 'env.note');
}
// `change` = { hour (of the day, 0..24) } or { weather (index of WEATHERS) }
function chooseEnv(change) {
  if (game?.sendEnv(change)) return;        // the server answers with `env` to all players
  const s = autumn.state();
  // the clock goes forward to this hour, as on the server
  autumn.setEnv({ hour: change.hour === undefined ? undefined : s.goal + (((change.hour - s.goal) % 24) + 24) % 24, weather: change.weather }, false, true);
}
// While the clock runs to the chosen time, the open page runs with it (not under the finger on the slider).
let envDrag = false;
function runEnvMenu() {
  if (envBox.hidden || envDrag || !autumn.state().rushing) return;
  const s = autumn.state();
  envHour.value = String(s.hour);
  envClock.textContent = s.clock;
}
function openEnvMenu() {
  if (document.pointerLockElement !== document.body) return;
  envNext = true;
  document.exitPointerLock();      // the pause comes with the mouse pointer
}
envHour.addEventListener('input', () => { envDrag = true; envClock.textContent = clockText(+envHour.value); });
envHour.addEventListener('change', () => { envDrag = false; chooseEnv({ hour: +envHour.value }); });

// ---------------------------------------------------------------- world
const octree = new CubeOctree();
octree.layers.set(COLLIDE_LAYER);
const doors = [];
const doorMeshes = [];
let meta = null;
let k20 = null;             // the frame of house 20 (house20.js)
let houses = [];            // houses 16, 18, 20 and 14 with their nodes and materials (houses.js)
let ladders = [];
let destruction = null;     // holes, craters, effects (destruction.js)
let world = null;           // collision with holes and craters: capsuleIntersect, sphereIntersect, rayDistance
let c4Models = null;        // charge and detonator (c4.glb)
let lights = null;          // lamps, switches, panels (lights.js)
const audio = setupAudio({ camera, doors });
const walk = audio.walker(true);
let physics = null;         // Rapier world: glass shards, ragdolls (physics.js)
let fx = null;              // bullet holes, dust, sparks, blood (fx.js)
let glass = null;           // breakable panes (glass.js)
let windows = null;         // the window in front of the player: the jump, the sill (windows.js)
let actors = null;          // characters and weapons (actors.js)
let curtains = null;        // curtains at the windows (curtains.js)
let props = null;           // the plants and manholes at the entrances, with levels of detail (props.js)
let lods = null;            // the levels of detail of players, weapons, items, rockets and charges (lod.js)
let occlusion = null;       // the main view does not draw the cells that walls hide (occlusion.js)
let beacon = null;          // the red light on the mast of the water tower (beacon.js)
let trees = null;           // the trees of the site and of the territory (trees.js)
let treeFall = null;        // the trees that lean and fall (treeFall.js)
let vertexLight = null;     // the light of the grass and of the trees (vertexLight.js)
let grass = null;           // the blades of grass round the camera (grass.js)
let pond = null;            // the pond in the yard of house 16 and its willows (pond.js)
let town = null;            // the territory round the site: streamed tiles, the far layer (town.js)
let falls = null;           // the falls of the streams (falls.js)
let reeds = null;           // the reeds round the lake Mičurinieša ezers (reeds.js)
let shops = null;           // the arms dealers (shops.js)
let shopView = null;        // the goods of a dealer (shopView.js)
let vehicles = null;        // the cars: Moskvich-2140 in the yard of each house, the BTRs (vehicles.js)
let btrFile = null;         // btr.glb on its way: the start does not wait for it; `prepareRest` gives it to the BTRs
let kvartal = null;         // the quarter at Jubilejas iela: its buildings, rooms, roofs (kvartal.js)
let garages = null;         // the garages: gates, light of the day, colliders, HUD (garages.js)
let inventory = null;       // the weapons and their modules (inventory.js, key I)
let ambience = null;        // trees, birds, wind, traffic far away, the sounds of the flats (ambience.js)
let roadLamps = null;       // the light of the lamps at the measured roads (roadLamps.js)
let things = null;          // the fences, gates, posts and signs of the territory (things.js)
let detail = null;          // the detailed houses of the territory (detail.js); null = there are none
let townMeta = null;        // web/public/town_meta.json

// ---------------------------------------------------------------- the options of the menus (start.js)
const zoom = () => (autumn.scope.active ? autumn.scope.zoom : 1);      // a magnifying sight: the levels of detail follow distance / zoom
let cullTimer = 0;
function applyGraphics() {
  autumn.setGraphics(gfx);
  actors?.setShadows(gfx.shadows);
  game?.setShadows(gfx.shadows);
  if (lods) lods.enabled = gfx.lod;
  if (props) props.lod = gfx.lod;
  actors?.setHairCoverage(gfx.aa);
  if (trees) { trees.aa = gfx.aa; trees.ao = gfx.ao; trees.volume = gfx.trees3d; }
  if (grass) { grass.enabled = gfx.grass; grass.ao = gfx.ao; }
  if (reeds) reeds.enabled = gfx.grass;
  if (pond) pond.aa = gfx.aa;
  res.max = gfx.scale / 100;
  res.enabled = gfx.dynres;
  cullTimer = 0;      // the small parts of the far houses: at once
}
function applyOpts() {
  audio.volume = opts.volume / 100;
  if (!opts.crouchToggle) crouchOn = false;
}
on.gfx = applyGraphics;
on.opts = applyOpts;
on.page = (id) => { if (id === 'envpage') syncEnvMenu(); };
on.forget = () => game.forget();
on.signed = () => game?.signed;
// the sheet of the map is drawn again with its texts
onLang(() => { lastClock = ''; if (meta && game) { updateHud(); updateMaps(); } });
const HOURS = [['dawn', 'env.dawn', 7.25], ['clear', 'env.morning', 9], ['clear', 'env.day', 13], ['dusk', 'env.dusk', 16.5], ['moon', 'env.evening', 18.5], ['moon', 'env.night', 23]];
menu.picks($('envhours'), HOURS.map(([pic, key, hour]) => ({ icon: pic, key, on: () => {
  envHour.value = String(hour);
  envClock.textContent = clockText(hour);
  chooseEnv({ hour });
} })));
const weatherPicks = menu.picks($('envweather'), WEATHERS.map((w, weather) => ({ icon: WEATHER_ICONS[w.id], key: `weather.${w.id}`, on: () => { chooseEnv({ weather }); showWeatherPick(weather); } })));
function showWeatherPick(i) { weatherPicks.forEach((b, k) => b.classList.toggle('on', k === i)); }
applyOpts();
applyGraphics();

function progress(p, key, params) {
  bar.style.width = `${Math.round(p * 100)}%`;
  say(status, key, params);
}

// The bar: the downloads (to DOWNLOADED), then the build of the world (`BUILD_STEPS` calls of `built`).
const DOWNLOADED = 0.6, BUILT = 0.7, BUILD_STEPS = 13;
let steps = 0;
function showLoading() {
  const part = loaded();
  progress(DOWNLOADED * part + (BUILT - DOWNLOADED) * Math.min(1, steps / BUILD_STEPS), ...(part < 1 ? ['load.model', { n: Math.floor(100 * part) }] : ['load.world']));
}
/** After a long part of `load`: the page answers and shows the progress. */
function built() {
  steps++;
  showLoading();
  return pause();
}
async function load() {
  steps = 0;
  showLoading();
  const timer = setInterval(showLoading, 200);
  try {
    await buildWorld();
  } finally {
    clearInterval(timer);
  }
}

async function buildWorld() {
  audio.load();           // the game does not wait for the sounds
  await arrived();
  const actorFiles = fetchActorFiles(gltfLoader);      // the characters and weapons download in parallel
  const townMetaReq = json('town_meta.json');
  const watersReq = NOWATER ? { tiles: [], bodies: [] } : readCatalog('water.json', { tiles: [], bodies: [] });
  const catalogReq = NODETAIL ? { tiles: {} } : readCatalog('detail.json', { tiles: {} });
  const kvReq = json('kvartal.json'), kvModel = loadModel(gltfLoader, 'kvartal.glb'), townParts = loadModel(gltfLoader, 'town_parts.glb');
  meta = await json('k16_meta.json');
  // the quarter is the last house: its doors, panes, lamps and switches have the numbers after all others
  const kvGltf = await kvModel;
  mergeKvartal(meta, await kvReq, kvGltf.scene);
  kvartal = createKvartal(meta.kv);
  meta.kv.places = kvartal.parts;
  k20 = house20(meta.k20);
  // The ladders to the hatches of all houses (`ladders` of the meta, in the frame of their house: the game frame for
  // houses 16, 18, 14 and 22; the entries of house 16 also make the ladders of house 20) and the ladder of the water
  // tower in the shaft of pylon 0 (rungs on the inner wall of the shaft, -x of its frame: the climber looks to -x and
  // steps off forward through the doorway to the platform). `cx`, `cz` = the middle of the opening (game point),
  // `yaw` = the game yaw of a climber who faces the rungs.
  wt = house20(meta.wt);
  const ladderIn = (l, house, extra) => {
    const [cx, cz] = house ? house.world((l.X0 + l.X1) / 2, (l.Y0 + l.Y1) / 2) : [(l.X0 + l.X1) / 2, (l.Y0 + l.Y1) / 2];
    const dy = house ? house.y : 0;
    return { ...l, ...extra, Z0: l.Z0 + dy, Z1: l.Z1 + dy, house, cx, cz, yaw: (extra?.look ?? l.look) + (house ? house.yaw : 0) };
  };
  ladders = meta.ladders.flatMap((l) => (l.h ? [ladderIn(l, null)] : [ladderIn(l, null), ladderIn(l, k20)]));
  ladders.push(ladderIn(meta.wt.ladder, wt, { look: Math.PI / 2, tower: true }));
  for (const l of meta.kv.ladders) ladders.push(ladderIn(l, kvartal.parts[l.part].frame, { tower: true }));
  // houses 18, 20 and 14: no rain and no wet surfaces under their roofs, the sound of a room inside their walls
  const boundsOf = (rects) => [Math.min(...rects.map((b) => b[0])), Math.min(...rects.map((b) => b[1])), Math.max(...rects.map((b) => b[2])), Math.max(...rects.map((b) => b[3]))];
  rects18 = [...meta.k18.boxes, ...meta.k18.loggias];
  bounds18 = boundsOf(rects18);
  bounds14 = boundsOf(meta.k14.boxes);
  // house 14: the roof of the body, the higher roofs of its 3 stair towers
  const [body14, ...towers14] = meta.k14.boxes;
  // the water tower: the shaft of the ladder and the booth, as rectangles of the game frame round them
  const gameBox = ([x0, z0, x1, z1]) => boundsOf([[x0, z0], [x1, z0], [x1, z1], [x0, z1]].map(([x, z]) => { const [gx, gz] = wt.world(x, z); return [gx, gz, gx, gz]; }));
  // house 22: the roofs of the wings and of their stair towers, the lower roof of the link
  const k22 = meta.k22;
  autumn.setDry([{ rects: rects18, roof: meta.k18.roof }, { rects: [body14], roof: meta.k14.roof }, { rects: towers14, roof: meta.k14.top },
    { rects: [gameBox(meta.wt.shaft)], roof: wt.y + meta.wt.deck + 2 }, { rects: [gameBox(meta.wt.blocks.T2)], roof: wt.y + 3.3 },
    { rects: [k22.wings.A, k22.wings.B, ...k22.boxes.slice(3)], roof: k22.roof }, { rects: [k22.wings.J], roof: k22.link_roof }], k20);
  autumn.setRows([...meta.gar.rows.map((q) => ({ q, top: Math.max(...meta.gar.gates.filter((g) => inPoly(q, (g.q[0][0] + g.q[2][0]) / 2, (g.q[0][1] + g.q[2][1]) / 2)).flatMap((g) => g.y)) })), ...kvartal.rows]);
  audio.shelter(meta.k18, k20, meta.k14, k22);
  audio.roofs(kvartal.inside);
  lights ??= setupLights({ renderer, scene, camera, meta, fpLayer: FP_LAYER, autumn, shadows });
  const c4 = loadModel(gltfLoader, 'c4.glb');
  const furniture = Promise.all([loadModel(gltfLoader, 'furniture.glb'), fetch(asset('furniture.json')).then(r => r.json())]);
  const fixtures = loadModel(gltfLoader, 'lights.glb');
  const carModel = loadModel(gltfLoader, 'car.glb');
  const carSpots = fetch(asset('cars.json')).then((r) => r.json()), btrMeta = fetch(asset('btr_meta.json')).then((r) => r.json());
  const gltf = await loadModel(gltfLoader, 'k16.glb');
  const c4Scene = (await c4).scene;
  c4Models = { charge: c4Scene.getObjectByName('c4'), detonator: c4Scene.getObjectByName('detonator') };
  const c4Geos = [];
  c4Models.charge.traverse((o) => { if (o.isMesh) c4Geos.push(o.geometry); });
  const c4Lods = Promise.all(c4Geos.map((g) => capLevels(g, CAPS.hard)));
  const maxAniso = renderer.capabilities.getMaxAnisotropy();
  shareMaterials(kvGltf.scene, [gltf.scene, (await townParts).scene]);
  for (const node of [...kvGltf.scene.children]) gltf.scene.add(node);
  houses = createHouses(meta, gltf.scene);
  await built();
  const [shapes, layout] = await furniture;
  setupFurniture(gltf.scene, houses, shapes.scene, layout.placements);
  await built();
  const catalog = await catalogReq;
  const partsFile = Object.keys(catalog.tiles).length ? loadModel(gltfLoader, 'detail_parts.glb') : null;
  const siteRoads = catalog.site ? await laySiteRoads({ root: gltf.scene, gltfLoader, parts: partsFile, aniso: Math.min(8, maxAniso) }) : null;
  if (siteRoads) meta.trees.list = meta.trees.list.filter(([, x, , z]) => !siteRoads.clear?.some((r) => x > r[0] && x < r[2] && z > r[1] && z < r[3]));
  gltf.scene.updateMatrixWorld(true);
  const cells = [];                        // the static cells, for batchCells
  const propNodes = [];                    // the Poly Haven models, for props.js
  for (const node of [...gltf.scene.children]) {
    const name = node.name;
    const house = houses.find((h) => h.owns(name));
    node.userData.k16static = true;        // shadows.js: a part of the building; `shadowMap.needsUpdate` when it moves
    const base = name.split('__')[0];      // static cells are exported as solid__B_F2, deco__A_site, ...
    const helper = base === 'col';         // invisible collision helpers: col (house 16), col__K18, col__K20, col__K14
    const collide = base === 'solid' || helper;
    // the tag of the collision triangles (destruction.js): the index of the house, + SITE for the yard (the ground of
    // the site and the `_site` cells of each house: never cut; the garages Q1..Q8 are `_site` cells that holes cut)
    const tag = (house ? house.id : 0) + (!house || (/_site$/.test(name) && !/__Q[1-8]_/.test(name)) ? SITE : 0);
    // breakable panes (pane__<i>, also inside door nodes) collide through glass.js and cast no shadow. They receive
    // shadows: else a lamp behind a wall makes a highlight on the glass.
    node.traverse((o) => {
      if (!o.isMesh) return;
      if (collide) {
        o.layers.enable(COLLIDE_LAYER);
        o.userData.k16h = tag;
      }
      if (house) o.material = house.material(o.material);
      const mat = o.material;
      for (const t of [mat.map, mat.normalMap, mat.roughnessMap]) if (t) t.anisotropy = Math.min(8, maxAniso);
      const tint = mat.userData.k16_tint;      // build_k16.py TINT: the shared texture in the colour of this material
      if (tint) mat.color.setRGB(tint[0], tint[1], tint[2], THREE.LinearSRGBColorSpace);
      // The chain-link mesh of the fence of the water tower (alpha MASK in k16.glb): blended, so that its mipmaps fade
      // to a thin veil far away (a test at 0.5 drops all wires beyond 15 m). Its shadow would be the full panel: none.
      // Bullets, rockets and the aim go through it (`seeThrough`: world.rayDistance skips it); players collide with it.
      const veil = mat.name === 'k16_wt_mesh';
      if (veil && !mat.transparent) {
        mat.alphaTest = 0;
        mat.transparent = true;
        mat.userData.seeThrough = true;
      }
      if (mat.transparent) { mat.depthWrite = false; o.renderOrder = 2; }
      const pane = base === 'pane' || paneIndex(o) >= 0;
      o.castShadow = !pane && !helper && !veil && !o.userData.flat;
      o.receiveShadow = true;
    });
    if (helper) node.visible = false;
    // a node of house 20 goes below the group of its house: there it has the place of the node of house 16
    if (house && house.group !== gltf.scene) house.group.attach(node);
    if (/^(solid|deco)__/.test(name)) cells.push(node);
    if (name.startsWith('prop_')) propNodes.push(node);
    if (name.startsWith('door_')) addDoor(node);
  }
  doors.sort((a, b) => a.house - b.house || a.node.userData.n - b.node.userData.n);      // n: the export order of Blender (build_k16.py main)
  gridDoors();
  await built();
  townMeta = await townMetaReq;
  const T = townMeta.tiles;
  gltf.scene.add(createSigns(gltf.scene.children.filter((o) => /^solid__K0_-?\d+_-?\d+$/.test(o.name)),
    (x, z) => `${Math.floor((x - T.x0) / T.size)},${Math.floor((z - T.z0) / T.size)}` in catalog.tiles));
  autumn.patch(gltf.scene);
  // the water and the willow leaves of the pond: after the weather patch, before the light of the lamps
  pond = setupPond({ root: gltf.scene, meta, autumn });
  pond.aa = gfx.aa;
  audio.water(waterOver);
  // the light of the lamps: after the weather patch (it does not keep earlier patches)
  lights.patchTree(gltf.scene, true);
  lights.patchTree(c4Scene);
  await built();
  scene.add(gltf.scene);
  await buildOctree(gltf.scene);
  await built();
  physics = await createPhysics(octree);
  destruction = setupDestruction({ renderer, scene, camera, root: gltf.scene, octree, meta, houses, audio, physics, light: lights, ambient: autumn.light });
  world = destruction.world;
  // before batchCells: the nodes of the ground are in the scene
  destruction.terrain.addGrid(siteGrid(function* ground() {
    for (const node of gltf.scene.children) if (/^solid__K0_-?\d+_-?\d+$/.test(node.name)) {
      const list = [];
      node.traverse((o) => { if (o.isMesh) list.push({ pos: o.geometry.attributes.position.array, idx: o.geometry.index.array }); });
      yield* list;
    }
  }(), townMeta.site), true);
  physics.setFilter(world.staticParts, world.soilParts);
  autumn.setGround(destruction.terrain.surfaceY);
  garages = createGarages({ meta, doors, lights, physics, group: GROUP_STATIC, camera, turn: turnDoor, audio, holes: destruction.house(6), ground: destruction.terrain.surfaceY,
    // a leaf that flew off lies at another place now
    lies: (d) => addToCells(doorGrid, d.at.x, d.at.z, d.reach, DOOR_CELL, d), place: placeDoor });
  audio.garages((p) => garages.inside(p) || !!detail?.houseAt(p.x, p.y, p.z));
  lights.addFixtures((await fixtures).scene);
  audio.scan(gltf.scene, destruction);
  // before batchCells: it takes the nodes of the ground out of the scene
  vertexLight = createVertexLight({ scene, autumn, lights });
  grass = createGrass({ renderer, scene, camera, root: gltf.scene, houses, meta, terrain: destruction.terrain, autumn, light: vertexLight });
  grass.enabled = gfx.grass;
  grass.ao = gfx.ao;
  await built();
  batchCells(cells);
  await built();
  // door leaves: cut by holes like decoration (every face). A door has the cell of its hinge in the frame of its house
  // (the node is a child of the group of the house).
  for (const door of doors) {
    const house = destruction.house(door.house), hinge = door.node.position;
    const code = 1000 + house.cellAt(hinge.x, hinge.y, hinge.z);
    door.cell = code - 1000;
    door.node.traverse((o) => {
      if (!o.isMesh) return;
      // a gate of the garages is whole or it flew off (garages.js): holes do not cut it
      setCell(o, houses[door.house].plan === 'G' ? -1 : code);
      destruction.patch(o.material);
      o.customDepthMaterial = house.depthMaterial;
      o.customDistanceMaterial = house.distanceMaterial;
    });
  }
  batchDoors();
  beacon = setupBeacon({ scene, camera, meta, house: houses[4], world });
  props = await setupProps({ nodes: propNodes, houses, camera, renderer, cellBase: (h) => destruction.house(h).plan.cells, zoom });
  props.lod = gfx.lod;
  batches.push(...props.batches);
  await built();
  trees = await setupTrees({ scene, meta, camera, renderer, terrain: destruction.terrain, gltfLoader, light: vertexLight, scope: autumn.scope });
  await built();
  grass.addHouses(townMeta.houses.filter((h) => !h.gone));
  worldMap = createWorldMap({ meta, k20, wt, kvartal, shops: mapShops() });
  sheetEl.append(worldMap.ui);
  $('hud').prepend(worldMap.marker);
  fx = createFx({ scene, octree, world, light: lights, ambient: autumn.light });
  lights.attach({ world, destruction, audio, fx });
  glass = createGlass({ scene, meta, root: gltf.scene, doors, physics, fx, destruction, world, light: lights, place: placeDoor });
  windows = createWindows({ glass, detail: () => detail, world, radius: RADIUS, height: CROUCH_H });
  batches.push(...glass.batches);
  await built();
  curtains = setupCurtains({ renderer, meta, houses, destruction, world, lights, glass, audio });
  batches.push(...curtains.batches);
  await built();
  occlusion = setupOcclusion({ renderer, camera, houses, destruction, lights, batches: batches.filter((b) => b.userData.cells) });
  // the territory round the site: after the collision, the lights, the trees and the pond (its materials take their patches)
  reeds = createReeds({ renderer, scene, camera, autumn, lights });
  reeds.enabled = gfx.grass;
  falls = createFalls({ scene, camera, light: autumn.light });
  things = createThings({ scene, renderer, physics, world, audio, fx, camera, grass });
  treeFall = createTreeFall({ scene, camera, renderer, trees, physics, world, terrain: destruction.terrain, fx, audio, lights });
  roadLamps = createRoadLamps({ camera, lights, autumn, things });
  if (Object.keys(catalog.tiles).length) {
    detail = await setupDetail({ scene, renderer, camera, partsFile, catalog, townHouses: townMeta.houses, fixtures: (await fixtures).scene, lights, destruction, physics, autumn, audio, fx, occlusion, things });
  }
  town = await setupTown({ scene, renderer, camera, townMeta, gltfLoader, k16Root: gltf.scene, lights, autumn, destruction, physics, trees, pond, occlusion, grass, reeds, falls, detail, things, waters: await watersReq, roadLamps, velocity: () => velocity, parts: townParts });
  if (siteRoads) town.addSite();
  ambience = createAmbience({ audio, camera, lights, doors, curtains, trees, townMeta, stream: town.stream, pond: meta.pond, root: gltf.scene });
  lods = createLods({ camera, zoom });
  lods.enabled = gfx.lod;
  // the cars: offline each car is simulated here; `welcome.cars` of the server replaces them (game.js)
  vehicles = await setupVehicles({ scene, physics, world, fx, audio, lights, lods, autumn, town, pond, trees, occlusion, destruction, camera,
    gltf: await carModel, btrMeta: await btrMeta, spots: await carSpots });
  btrFile = loadModel(gltfLoader, 'btr.glb');
  btrFile.catch(() => {});      // `prepareRest` reports a fault
  vehicles.boxed = garages.hides;
  things.setCars(vehicles);
  treeFall.setCars(vehicles);
  await built();
  actors = await loadActors({ scene, camera, physics, fx, fpLayer: FP_LAYER, scope: autumn.scope, light: lights, lods, files: actorFiles });
  shops = createShops({ scene, camera, world, actors, lights, autumn, lods, renderer, ready: (x, z) => !town || town.ready(x, z) });
  actors.setHairCoverage(gfx.aa);
  renderer.shadowMap.needsUpdate = true;
  still(gltf.scene);
  await c4Lods;
}

// The model, the groups of its houses and all batches below them have their place for good.
function still(root) {
  const stop = (o) => { o.updateMatrix(); o.matrixAutoUpdate = false; };
  stop(root);
  for (const h of houses) stop(h.group);
  root.traverse((o) => { if (o.isBatchedMesh) stop(o); });
}

// Index of a breakable pane object (pane__<i>, or the mesh inside it), else -1.
function paneIndex(o) {
  const m = /^pane__(\d+)$/.exec(o.name) ?? /^pane__(\d+)$/.exec(o.parent?.name ?? '');
  return m ? +m[1] : -1;
}

// The collision octree, as Octree.fromGraphNode, with the surface class of each triangle (bullet effects, sounds of bullets and steps).
async function buildOctree(root) {
  root.updateWorldMatrix(true, true);
  const meshes = [];
  root.traverse((obj) => { if (obj.isMesh && octree.layers.test(obj.layers)) meshes.push(obj); });
  let since = performance.now();
  for (const obj of meshes) {
    // the positions through the index: no non-indexed copy of all attributes
    const pos = obj.geometry.getAttribute('position'), index = obj.geometry.index;
    const verts = index ? new Array(pos.count) : null;      // the triangles of an indexed mesh share their corners
    const corner = (k) => {
      if (!verts) return new THREE.Vector3().fromBufferAttribute(pos, k).applyMatrix4(obj.matrixWorld);
      const v = index.getX(k);
      return verts[v] ??= new THREE.Vector3().fromBufferAttribute(pos, v).applyMatrix4(obj.matrixWorld);
    };
    const surface = surfaceOf(obj.material.name), ground = groundOf(obj.material.name);
    const k16h = obj.userData.k16h ?? SITE, see = !!obj.material.userData.seeThrough;
    const n = index ? index.count : pos.count;
    for (let i = 0; i < n; i += 3) {
      if (i % 768 === 0 && performance.now() - since > 8) {
        await pause();
        since = performance.now();
      }
      const tri = new THREE.Triangle(corner(i), corner(i + 1), corner(i + 2));
      tri.surface = surface;
      tri.k16h = k16h;
      if (ground !== undefined) tri.k16g = ground;
      if (see) tri.seeThrough = true;
      octree.addTriangle(tri);
    }
  }
  await octree.buildAsync();
}

// Frustum culling of the static building. The build exports it in cells of one section and one level
// (blender/build_k16.py, split_cells). Here all cells with one material become one BatchedMesh: each cell keeps its
// own bounds in the batch, the renderer skips the cells outside the view of each camera (also the shadow camera),
// and the visible cells of one material are drawn in one call. Collision uses the octree built before this step.
// Each house has its own materials (houses.js), thus its own batches: a batch is a child of the group of its house.
function batchCells(cells) {
  scene.updateMatrixWorld(true);
  const groups = new Map(), parents = new Map();
  for (const node of cells) {
    const code = destruction.cellCode(node.name), owner = houses.find((h) => h.owns(node.name));
    const parent = node.parent;
    node.traverse((o) => {
      if (!o.isMesh) return;
      // the cell of each vertex: whether holes cut it (destruction.js)
      destruction.house(owner?.id ?? 0).tagCells(o, code);
      o.userData.cell = code < 0 ? -1 : code % 1000;      // occlusion.js: its occluder; the ground and the yard have none
      if (/__Q9_/.test(node.name)) o.userData.cell = 8;    // the yard of the garages: never cut, but one occluder
      const block = /__V(\d\d)_L(\d)$/.exec(node.name);       // the quarter: the cell for the culling
      if (block) o.userData.cell = 2 * +block[1] + +block[2];
      if (!groups.has(o.material)) groups.set(o.material, []);
      groups.get(o.material).push(o);
      parents.set(o.material, parent);
    });
    node.removeFromParent();
  }
  for (const [material, meshes] of groups) {
    let vertices = 0, indices = 0;
    for (const m of meshes) {
      vertices += m.geometry.attributes.position.count;
      indices += m.geometry.index.count;
    }
    const batch = new THREE.BatchedMesh(meshes.length, vertices, indices, material);
    const parent = parents.get(material);
    _toParent.copy(parent.matrixWorld).invert();
    const cells = new Int16Array(meshes.length);
    for (const m of meshes) {
      const id = batch.addInstance(batch.addGeometry(m.geometry));
      batch.setMatrixAt(id, _partMatrix.multiplyMatrices(_toParent, m.matrixWorld));
      cells[id] = m.userData.cell;
      if (SMALL.test(material.name)) {
        m.geometry.computeBoundingBox();
        smallParts.push({ batch, id, rest: _partMatrix.clone(), box: m.geometry.boundingBox.clone().applyMatrix4(_partMatrix), hidden: false,
          far: /^k16_(furn_|gar_|kv_small)/.test(material.name) ? FURN_FAR : SMALL_FAR });
      }
    }
    // A house can be far away on its first frame. Cache the full bounds before
    // distance culling replaces its small parts' transforms with ZERO. Otherwise
    // a zero-radius sphere can keep the whole batch invisible after returning.
    if (SMALL.test(material.name)) batch.computeBoundingSphere();
    batch.userData.cells = cells;
    batch.castShadow = meshes[0].castShadow;
    batch.receiveShadow = meshes[0].receiveShadow;
    batch.renderOrder = meshes[0].renderOrder;
    batch.userData.k16static = true;
    const h = material.userData.house ?? 0;
    destruction.patch(material);
    const house = destruction.house(h);
    batch.customDepthMaterial = house.depthMaterial;
    batch.customDistanceMaterial = house.distanceMaterial;      // the shadows of the lamps (cube maps)
    batches.push(batch);
    parent.add(batch);
  }
}
const _toParent = new THREE.Matrix4(), _partMatrix = new THREE.Matrix4();
// The small parts of a house that is far away are not drawn (owner choice): the flowers of the balconies (cells of
// these materials) and the handles of the doors, beyond SMALL_FAR metres. A hidden part has a matrix with the scale
// 0: the visibility flags of a batch belong to occlusion.js. The option `lod` of the graphics menu switches it.
// The furniture (`furn_`) is hidden beyond FURN_FAR metres.
const SMALL = /^k16_(leaf|petal|sash|furn_|kv_small|gar_(jar|shelf|rubber|tool))/, SMALL_FAR = 60, FURN_FAR = 35, ZERO = new THREE.Matrix4().makeScale(0, 0, 0);
const smallParts = [];      // { batch, id, rest (its matrix), box (in the frame of the house), hidden, far (its distance) }
const _eyeIn = new Map();   // group of a house -> the camera in its frame (one inverse for each group)
const isFar = (d, was, far = SMALL_FAR) => d > (was ? far * 0.87 : far);      // a part returns at 87% of the distance

// The door leaves are drawn in batches too: one `BatchedMesh` for each material of each house, not one draw call for
// each part of each of the 1237 doors. The node of a door stays in the scene with its meshes: the aim ray, the
// bullets, the glass of the leaf and the bullet holes use it. Its meshes are on the layer LEAF_LAYER only: no camera
// draws them, the rays of main.js and game.js see them. (A node can be a mesh itself, with the glass as its child:
// `visible` of the mesh is `visible` of the door.) `placeDoor` puts the parts of a door in the
// batches at the turn of its node. A batch is a child of the group of its house. The glass of a leaf is a part too:
// glass.js sets `gone` of the part when it breaks.
function batchDoors() {
  const groups = new Map();       // house, material and vertex data -> the parts
  const inv = new THREE.Matrix4();
  for (const door of doors) {
    door.parts = [];
    door.far = false;       // far from the camera: its handles are not drawn
    door.node.updateWorldMatrix(true, true);
    inv.copy(door.node.matrixWorld).invert();
    door.node.traverse((o) => {
      if (!o.isMesh) return;
      const key = `${door.house}|${o.material.uuid}|${Object.keys(o.geometry.attributes).sort()}`;
      if (!groups.has(key)) groups.set(key, { house: door.house, parent: door.node.parent, material: o.material, parts: [] });
      // a facade leaf or a gate swings out of the box of its cell: occlusion.js never hides it
      // a hatch lid opens out of its cell (up into the attic or above the roof)
      const cell = door.kind === 'entrance' || door.kind === 'basement' || door.kind === 'refuse' || door.kind === 'balcony' || door.kind === 'gate' || door.kind === 'garage' || door.hatch ? -1 : door.cell;
      const part = { mesh: o, rel: new THREE.Matrix4().multiplyMatrices(inv, o.matrixWorld), batch: null, id: -1, cell, small: /^k16_(drip|door_brass)$/.test(o.material.name), gone: false };
      groups.get(key).parts.push(part);
      door.parts.push(part);
    });
  }
  for (const { house, parent, material, parts } of groups.values()) {
    let vertices = 0, indices = 0;
    for (const { mesh } of parts) {
      vertices += mesh.geometry.attributes.position.count;
      indices += mesh.geometry.index.count;
    }
    const batch = new THREE.BatchedMesh(parts.length, vertices, indices, material);
    batch.name = `doors__${houses[house].key}_${material.name}`;
    const cells = batch.userData.cells = new Int16Array(parts.length);
    for (const part of parts) {
      part.batch = batch;
      part.id = batch.addInstance(batch.addGeometry(part.mesh.geometry));
      cells[part.id] = part.cell;
    }
    const first = parts[0].mesh;
    batch.castShadow = first.castShadow;
    batch.receiveShadow = first.receiveShadow;
    batch.renderOrder = first.renderOrder;
    for (const part of parts) part.mesh.layers.set(LEAF_LAYER);
    batch.sortObjects = material.transparent;      // the glass: from back to front; small solid parts: in any order
    batch.userData.k16static = true;
    batch.customDepthMaterial = first.customDepthMaterial;
    batch.customDistanceMaterial = first.customDistanceMaterial;
    batches.push(batch);
    parent.add(batch);
  }
  for (const door of doors) placeDoor(door);
}
// The parts of a door in their batches: at the place and the turn of the node of the door in the group of its house.
const _doorMatrix = new THREE.Matrix4();
function placeDoor(door) {
  const n = door.node;
  _doorMatrix.compose(n.position, n.quaternion, n.scale);
  for (const p of door.parts) p.batch.setMatrixAt(p.id, p.gone || (p.small && door.far) ? ZERO : _partMatrix.multiplyMatrices(_doorMatrix, p.rel));
}
// the batches of the building, the doors, the plants, the panes and the curtains (occlusion.js)
const batches = [];

function addDoor(node) {
  const box = new THREE.Box3();
  node.updateWorldMatrix(true, true);
  const inv = new THREE.Matrix4().copy(node.matrixWorld).invert();
  node.traverse((o) => {
    if (!o.isMesh) return;
    o.geometry.computeBoundingBox();
    const b = o.geometry.boundingBox.clone().applyMatrix4(new THREE.Matrix4().multiplyMatrices(inv, o.matrixWorld));
    box.union(b);
  });
  // `yaw` = the turn of the closed leaf about the vertical axis in its group (0, if the build did not turn the leaf).
  // `at` = the game point of the hinge: `node.position` is this point only in houses 16, 18 and 14.
  // A hatch lid (kind 'hatch') turns about the local x axis of its node (`rotation.x`, after the yaw); `pitch` = its
  // closed turn.
  node.rotation.reorder('YXZ');
  // the door nodes are static (scene.matrixWorldAutoUpdate = false): animateDoors and onRebuild update their matrix
  node.traverse((o) => { o.updateMatrix(); o.matrixAutoUpdate = false; });
  // `house` = the index of the house (houses.js). The doors are in the order of the houses (`load`): the index of a
  // door in `doors` is its number for the server.
  const door = { node, box, house: houses.findIndex((h) => h.owns(node.name)), target: 0, angle: 0, yaw: node.rotation.y, pitch: node.rotation.x, at: node.getWorldPosition(new THREE.Vector3()), openAngle: node.userData.open ?? Math.PI / 2, kind: node.userData.kind ?? 'door', fixed: !!node.userData.fixed,
    // the up-and-over gate of a garage (kind 'lift') turns and collides as a lid
    hatch: node.userData.kind === 'hatch' || node.userData.kind === 'lift', meshes: [], reach: 0, stamp: 0 };
  if (door.hatch) hatchDoors.push(door);
  // the middle of the closed leaf and the normal of its face (game frame): ambience.js finds the flat behind a door
  const size = box.getSize(new THREE.Vector3());
  door.mid = box.getCenter(new THREE.Vector3()).applyMatrix4(node.matrixWorld);
  door.normal = new THREE.Vector3(size.x < size.z ? 1 : 0, 0, size.x < size.z ? 0 : 1).transformDirection(node.matrixWorld);
  // the radius of the swing of the leaf round its hinge
  for (const x of [box.min.x, box.max.x]) for (const y of [box.min.y, box.max.y]) for (const z of [box.min.z, box.max.z])
    door.reach = Math.max(door.reach, _cornerW.set(x, y, z).applyMatrix4(node.matrixWorld).distanceTo(door.at));
  door.reach += 0.05;
  node.traverse((o) => {
    if (!o.isMesh) return;
    o.userData.door = door;
    const pane = paneIndex(o);
    if (pane >= 0) o.userData.pane = pane;      // glass of the leaf: shots break it (glass.js) instead of stopping
    doorMeshes.push(o);
    door.meshes.push(o);
  });
  doors.push(door);
}
const _cornerW = new THREE.Vector3();
// The doors near a segment: a grid of 4 m cells of the hinge spheres (a leaf swings round its hinge).
const DOOR_CELL = 4, doorGrid = new Map(), _nearMeshes = [];
let doorStamp = 0, _qo = null, _qd = null, _qlen = 0;
function gridDoors() {
  for (const d of doors) addToCells(doorGrid, d.at.x, d.at.z, d.reach, DOOR_CELL, d);
}
function takeDoor(d) {
  if (d.stamp === doorStamp) return;
  d.stamp = doorStamp;
  if (segDist2(d.at, _qo, _qd, _qlen) > d.reach * d.reach) return;
  for (const m of d.meshes) _nearMeshes.push(m);
}
function visitDoorCell(ix, iz) {
  const list = doorGrid.get(cellKey(ix, iz));
  if (list) for (const d of list) takeDoor(d);
}
/** The door meshes that the segment o + d·t, t in [0, len], can hit (a reused array). */
function doorsOn(o, d, len) {
  _nearMeshes.length = 0;
  doorStamp++;
  _qo = o; _qd = d; _qlen = len;
  walkCells(o.x, o.z, o.x + d.x * len, o.z + d.z * len, DOOR_CELL, visitDoorCell);
  things?.doorsOn(o, d, len, _nearMeshes);
  return detail ? detail.doorsOn(o, d, len, _nearMeshes) : _nearMeshes;
}

// ---------------------------------------------------------------- player
const player = new Capsule(new THREE.Vector3(), new THREE.Vector3(), RADIUS);
const velocity = new THREE.Vector3();
let onFloor = false, onLadder = false, crouched = false, height = STAND_H;
let prone = false, proneT = 0;            // lies; 0 = upright .. 1 = down
let eyeH = STAND_H - EYE_DROP;            // the eye above the feet: it follows the stance at EYE_SPEED
let airTime = 0;                          // s off the floor
const eyeOf = () => (mount ? mount.eye : prone ? PRONE_EYE : height - EYE_DROP);
const clampPitch = (p) => THREE.MathUtils.clamp(p, THREE.MathUtils.lerp(-1.5, PRONE_PITCH[0], proneT), THREE.MathUtils.lerp(1.5, PRONE_PITCH[1], proneT));

function turnView(dYaw, dPitch) {
  yaw += dYaw;
  pitch = clampPitch(pitch + dPitch);
  if (mount) aimMount();
}

function placePlayer(x, feetY, z, yawRad) {
  vault = mount = null;
  player.start.set(x, feetY + RADIUS + 0.02, z);
  player.end.set(x, feetY + height - RADIUS + 0.02, z);
  velocity.set(0, 0, 0);
  yaw = yawRad;
}

// House `h` is new: no holes (the map was restored).
function onRebuild(h) {
  occlusion.reset();
  lights.rebuild(h);
  curtains.rebuild(h);
  fx.clear();           // a new house: no bullet holes
  vehicles.tracks.clear();
  if (houses[h].plan === 'G') garages.mend();
  for (const d of doors) {
    if (d.house !== h) continue;
    d.target = d.angle = 0;
    turnDoor(d);
  }
  if (game.mode !== 'play' || !game.alive) return;
  const px = player.start.x, pz = player.start.z, feet = player.start.y - RADIUS;
  if (feet < destruction.terrain.surfaceY(px, pz) - 0.04 && !destruction.houseAt(px, pz, 0.3)) {
    // in a crater that is gone: the yard is level again there, the player stands on it
    placePlayer(px, destruction.terrain.surfaceY(px, pz), pz, yaw);
  }
}

function setHeight(h) {
  height = h;
  player.end.copy(player.start).y += h - 2 * RADIUS;
}

// Key Z: down on the floor (not on a ladder, in a car, in deep water).
function lieDown() {
  if (prone || seat || !onFloor || onLadder || !game || game.mode === 'spec' || !canAct()) return;
  if (waterOver(player.start.x, player.start.z, player.start.y - RADIUS) >= PRONE_WATER) return;
  prone = true;
  crouched = false;
  setHeight(PRONE_H);
}
// Up from the floor: to the height that is free. `quiet` = no text when there is no room. True = he does not lie.
function getUp(quiet = false) {
  if (!prone) return true;
  const stand = standFree();
  if (!stand && !standFree(CROUCH_H)) {
    if (!quiet) game?.toast([icon('stand', 'ban')], t('hud.noRoom'));
    return false;
  }
  prone = false;
  crouched = !stand;
  setHeight(stand ? STAND_H : CROUCH_H);
  return true;
}
// A spawn, a death, a seat: upright at once.
function endProne() {
  vault = mount = null;
  crouchOn = false;
  if (!prone) return;
  prone = false;
  proneT = 0;
  crouched = false;
  setHeight(STAND_H);
}

// ---------------------------------------------------------------- the windows (windows.js)
// Space at a window: over the sill and through the opening; whole glass breaks when the body meets it. The way is a
// fixed curve without collision (a sash is narrower than the player); windows.js proved that both ends are free.
let vault = null;                     // { t, x, y, z (the feet at the start), win, up (s), broke, speed }
const VAULT_THROUGH = 0.2;            // s from the glass to the place behind it
const VAULT_NEAR = 0.35;              // m from the glass to the axis of the player when his shoulder meets it
const VAULT_SPEED = 3, VAULT_RUN = 4.5, VAULT_LIFT = 1.2;      // m/s behind the window
// Key V at a window: the gun lies on the sill, on its bipod if it has one. The player stands at the sill, bends down to
// the gun and can turn only so far as it turns there. A key of the movement or V takes the gun up again.
let mount = null;                     // { win, eye (m above the feet), yaw (the way out), t }
const MOUNT_ENDS = new Set(['KeyW', 'KeyA', 'KeyS', 'KeyD', 'Space', 'KeyC', 'ControlLeft', 'ControlRight', 'KeyZ', 'KeyV']);
const MOUNT_EYE = 0.4;                // m: the eye over the sill
const MOUNT_YAW = 0.87, MOUNT_PITCH = [-0.8, 0.45];     // rad
const MOUNT_STEP = 0.5;               // s: the step to the sill
const MOUNT_LEAN = 0.15, LEAN_MAX = 0.6;      // m: the eye before the glass; the eye before the feet at most
const lean = new THREE.Vector3(), _lean = new THREE.Vector3();
let atWindow = null;                  // the window in front of the player, each frame

const onFoot = () => !seat && !prone && !vault && !swims && onFloor && !onLadder && canAct() && game?.mode !== 'spec';
const findWindow = () => (windows && onFoot() ? windows.find(_feet.set(player.start.x, player.start.y - RADIUS, player.start.z), yaw) : null);
function startVault() {
  const win = findWindow();
  if (!win?.land) return false;
  mount = null;
  const y = player.start.y - RADIUS;
  vault = { t: 0, x: player.start.x, y, z: player.start.z, win, up: 0.2 + 0.1 * Math.max(0, win.sill - y), broke: false, speed: keys.ShiftLeft || keys.ShiftRight ? VAULT_RUN : VAULT_SPEED };
  velocity.set(0, 0, 0);
  crouched = true;
  setHeight(CROUCH_H);
  audio.play('jump');
  audio.play('cloth');
  game.act('Vault');
  return true;
}
function moveVault(dt) {
  const { win, up } = vault, near = windows.at(win, -Math.min(win.dist, VAULT_NEAR), win.lat, windows.LIFT, _p);
  vault.t += dt;
  onFloor = false;
  if (vault.t < up) {
    const k = vault.t / up, e = k * k * (3 - 2 * k), rise = 1 - (1 - k) * (1 - k);
    setFeet(THREE.MathUtils.lerp(vault.x, near.x, e), THREE.MathUtils.lerp(vault.y, near.y, rise), THREE.MathUtils.lerp(vault.z, near.z, e));
    return;
  }
  if (!vault.broke) {
    vault.broke = true;
    game.smash(win, windows.at(win, 0, win.lat, 0.55, new THREE.Vector3()), win.out);
  }
  const k = Math.min(1, (vault.t - up) / VAULT_THROUGH), { land } = win;
  setFeet(THREE.MathUtils.lerp(near.x, land.x, k), land.feet, THREE.MathUtils.lerp(near.z, land.z, k));
  if (k < 1) return;
  velocity.copy(win.out).multiplyScalar(vault.speed).y = VAULT_LIFT;
  vault = null;          // `controls` stands him up where there is room
}
function setFeet(x, y, z) {
  player.start.set(x, y + RADIUS, z);
  player.end.copy(player.start).y += height - 2 * RADIUS;
}
function startMount() {
  const win = game?.sillGun ? findWindow() : null;
  if (!win?.rest) return false;
  crouchOn = false;
  if (crouched && standFree()) { crouched = false; setHeight(STAND_H); }
  mount = { win, eye: win.sill - (player.start.y - RADIUS) + MOUNT_EYE, yaw: Math.atan2(-win.out.x, -win.out.z), t: 0 };
  aimMount();
  audio.play('cloth');
  // the barrel goes out through the glass
  game.smash(win, windows.at(win, 0, win.lat, 0.25, new THREE.Vector3()), win.out);
  return true;
}
function endMount() { mount = null; }
function aimMount() {
  const d = yaw - mount.yaw, off = d - 2 * Math.PI * Math.round(d / (2 * Math.PI));
  yaw = mount.yaw + THREE.MathUtils.clamp(off, -MOUNT_YAW, MOUNT_YAW);
  pitch = THREE.MathUtils.clamp(pitch, ...MOUNT_PITCH);
}
// The step to the sill in place of `controls`; then the player stands.
function holdMount(dt) {
  mount.t += dt;
  const { win } = mount;
  windows.at(win, -VAULT_NEAR, win.lat, 0, _p);
  _d.set(_p.x - player.start.x, 0, _p.z - player.start.z);
  const far = _d.length();
  if (mount.t < MOUNT_STEP) velocity.x = _d.x * 8, velocity.z = _d.z * 8;
  else velocity.x = velocity.z = 0;
  airTime = onFloor ? 0 : airTime + dt;
  if (airTime > 0.2 || far > 1.5 || !game.sillGun || windows.gone(win)) endMount();
}
// The eye leans to the gun, and back when it is up again.
function moveLean(dt) {
  if (mount) {
    windows.at(mount.win, -MOUNT_LEAN, mount.win.lat, 0, _lean).sub(player.start).y = 0;
    _lean.clampLength(0, LEAN_MAX);
  } else _lean.set(0, 0, 0);
  lean.lerp(_lean, 1 - Math.exp(-12 * dt));
}
// ---------------------------------------------------------------- the look round a corner (Q left, X right, held)
// The body stays behind the wall, only the head and the gun go aside: the eye moves to the side and the view rolls. The
// head stops at what is beside it (a wall, a door, a pane, a car, a trunk).
const PEEK_SIDE = 0.45, PEEK_DROP = 0.07, PEEK_ROLL = 0.21;      // m, m, rad at the full lean
const PEEK_HEAD = 0.16, PEEK_STEPS = 6;
let peek = 0;                         // -1 = left .. 1 = right
const _head = new Capsule(new THREE.Vector3(), new THREE.Vector3(), PEEK_HEAD);
function headFree(part) {
  const s = part * PEEK_SIDE;
  _head.start.set(player.start.x + Math.cos(yaw) * s, player.start.y - RADIUS + eyeH - PEEK_DROP * Math.abs(part), player.start.z - Math.sin(yaw) * s);
  _head.end.copy(_head.start).y += 0.02;
  if (world.capsuleIntersect(_head) || glass.collide(_head) || trees.collide(_head) || vehicles.collide(_head, -1)) return false;
  return !leafAt(doors, _head.start, PEEK_HEAD) && !(detail && leafAt(detail.doors, _head.start, PEEK_HEAD));
}
function leafAt(list, at, r) {
  for (const door of list) {
    if (!door.node.visible || door.broken || Math.abs(door.at.x - at.x) > 3 || Math.abs(door.at.z - at.z) > 3 || Math.abs(door.at.y - at.y) > 3) continue;
    _p.copy(at).applyMatrix4(_doorInv.copy(door.node.matrixWorld).invert());
    if (_q.copy(_p).clamp(door.box.min, door.box.max).distanceToSquared(_p) < r * r && world.sdf(at.x, at.y, at.z) >= -0.1) return true;
  }
  return false;
}
const canPeek = () => !seat && !prone && !vault && !mount && !thrown && !swims && !onLadder && airTime < 0.2 && canAct() && game?.mode !== 'spec'
  && !((keys.ShiftLeft || keys.ShiftRight) && !game?.aiming && Math.hypot(velocity.x, velocity.z) > 2);
function movePeek(dt) {
  const want = canPeek() ? (keys.KeyX ? 1 : 0) - (keys.KeyQ ? 1 : 0) : 0;
  if (!want && Math.abs(peek) < 1e-3) { peek = 0; return; }
  peek += (want - peek) * (1 - Math.exp(-13 * dt));
  // as far as there is room, also when the player walks along a wall with the head aside
  const way = Math.sign(peek), n = Math.ceil(Math.abs(peek) * PEEK_STEPS);
  for (let i = 1; i <= n; i++) {
    const part = Math.min(Math.abs(peek), i / PEEK_STEPS);
    if (headFree(way * part)) continue;
    peek = way * (i - 1) / PEEK_STEPS;
    break;
  }
}
function showActs() {
  atWindow = findWindow();
  const list = [];
  if (atWindow && !game.aiming) {
    if (atWindow.land) list.push(['Space', 'window', '', t('hud.vault')]);
    const gun = game.sillGun;
    if (mount) list.push(['KeyV', gun ?? 'rest', 'ban', t('hud.sillOff')]);
    else if (atWindow.rest && gun) list.push(['KeyV', gun, '', t(gun === 'bipod' ? 'hud.sillBipod' : 'hud.sillRest')]);
  }
  hud.acts(list);
}
/** All keys up: the inventory opens. */
function releaseKeys() {
  for (const k of Object.keys(keys)) keys[k] = false;
}
function moveEye(dt) {
  const to = eyeOf(), d = EYE_SPEED * dt;
  eyeH = Math.abs(to - eyeH) <= d ? to : eyeH + Math.sign(to - eyeH) * d;
  proneT = Math.max(0, Math.min(1, proneT + (prone ? dt : -dt) / 0.25));
  if (proneT > 0 && !seat) pitch = clampPitch(pitch);
}

function standFree(h = STAND_H) {
  // full radius plus a margin above the head, lifted off the floor so floor contact does not count
  _stand.start.copy(player.start);
  _stand.end.copy(player.start);
  _stand.start.y += 0.05;
  _stand.end.y += h - 2 * RADIUS + 0.08;
  return !world.capsuleIntersect(_stand) && !lidIn(_stand);
}
const _stand = new Capsule(new THREE.Vector3(), new THREE.Vector3(), RADIUS);
// A hatch lid in the capsule `c` (5 spheres along it): a crouched climber under a closed lid stays crouched.
const hatchDoors = [], FIFTHS = [0, 0.25, 0.5, 0.75, 1];
function lidIn(c) {
  for (const door of hatchDoors) {
    if (!door.node.visible || door.broken || Math.abs(door.at.x - c.start.x) > 3 || Math.abs(door.at.z - c.start.z) > 3 || Math.abs(door.at.y - c.start.y) > 3) continue;
    _doorInv.copy(door.node.matrixWorld).invert();
    for (const t of FIFTHS) {
      _p.lerpVectors(c.start, c.end, t).applyMatrix4(_doorInv);
      if (_q.copy(_p).clamp(door.box.min, door.box.max).distanceToSquared(_p) < RADIUS * RADIUS) return true;
    }
  }
  return false;
}

// A player who stands on a vehicle goes with it: `deck` = its number (−1 = none), `_deckInv` = its last place.
let deck = -1, deckOf = -1, deckAt = 0;
const DECK_MS = 250;      // the springs of the hull let the feet go for a moment
const _deckInv = new THREE.Matrix4(), _deckM = new THREE.Matrix4();
function rideDeck() {
  if (performance.now() - deckAt > DECK_MS) deck = -1;
  const C = deck >= 0 && !seat ? vehicles.cars[deck] : null;
  if (!C) { deckOf = -1; return; }
  if (deckOf === deck) {
    _p.copy(player.start).applyMatrix4(_deckM.multiplyMatrices(C.group.matrixWorld, _deckInv)).sub(player.start);
    if (_p.lengthSq() < 4) {
      player.translate(_p);
      yaw += Math.atan2(_deckM.elements[8], _deckM.elements[10]);
    }
  }
  deckOf = deck;
  _deckInv.copy(C.group.matrixWorld).invert();
}
function collide() {
  onFloor = false;
  respond(world.capsuleIntersect(player));
  respond(glass.collide(player));       // whole window panes
  respond(lights.collide(player));      // the open leaves of the stair panels
  respond(trees.collide(player));       // the trunks of the trees
  respond(shops.collide(player));       // the counters and the crates of the dealers
  const car = vehicles.collide(player, thrown && thrown.age < 1 ? thrown.c : -1);    // the bodies of the cars
  if (car && car.normal.y > 0.35) { deck = car.c; deckAt = performance.now(); }
  respond(car);
  collideDoors();
}
// `lid`: the contact is a hatch lid. A closed lid stops the climber below it; it does not crouch him (standFree does
// not see the lid: he would stand up again in the next step).
function respond(r, lid = false) {
  if (!r) return;
  if (r.normal.y > 0.35) {
    onFloor = true;
    if (velocity.y < 0) velocity.y = 0;
  } else velocity.addScaledVector(r.normal, -r.normal.dot(velocity));
  if (r.normal.y < -0.5 && onLadder && !crouched && !lid) { crouched = true; setHeight(CROUCH_H); }
  player.translate(r.normal.multiplyScalar(r.depth));
}

const _p = new THREE.Vector3(), _q = new THREE.Vector3(), _d = new THREE.Vector3(), _quat = new THREE.Quaternion();
const THIRDS = [0, 0.5, 1], _doorInv = new THREE.Matrix4(), _dPos = new THREE.Vector3(), _dScale = new THREE.Vector3();
const _lid = { normal: new THREE.Vector3(), depth: 0 };
// A door leaf pushes the player sideways only. A hatch lid pushes in each direction: the closed lid stops the climber
// below it and carries a player who stands on it.
function collideDoors() {
  collideLeaves(doors);
  if (detail) collideLeaves(detail.doors);
  collideLeaves(things.doors);
}
function collideLeaves(list) {
  for (const door of list) {
    const n = door.node;
    if (!n.visible || door.broken) continue;
    if (Math.abs(door.at.x - player.start.x) > 3 || Math.abs(door.at.z - player.start.z) > 3 || Math.abs(door.at.y - player.start.y) > 3) continue;
    _doorInv.copy(n.matrixWorld).invert();
    n.matrixWorld.decompose(_dPos, _quat, _dScale);
    for (const t of THIRDS) {
      _p.lerpVectors(player.start, player.end, t);
      _p.applyMatrix4(_doorInv);
      _q.copy(_p).clamp(door.box.min, door.box.max);
      _d.subVectors(_p, _q);
      if (!door.hatch && Math.abs(_d.y) > 0.01) continue;
      const dist = _d.length();
      if (dist >= RADIUS || dist === 0) continue;
      n.localToWorld(_q);
      if (world.sdf(_q.x, _q.y, _q.z) < -0.1) continue;     // this part of the leaf is blown away
      if (door.hatch) {
        _lid.normal.copy(_d).divideScalar(dist).applyQuaternion(_quat);
        _lid.depth = RADIUS - dist;
        respond(_lid, true);
        continue;
      }
      _d.multiplyScalar((RADIUS - dist) / dist).applyQuaternion(_quat);
      _d.y = 0;
      player.translate(_d);
    }
  }
}

// Ladder zones (`ladders`): the opening of a hatch with the rungs on one edge, in the frame of their house. A player
// near the top who holds S takes the ladder 0.6 m round its opening too: a curb stands round a roof hatch.
let ladder = null;
const TOP_BAND = 0.85;      // the top of a ladder: from Z1 - TOP_BAND (the floor at the exit is in it)
function ladderZone(px = player.start.x, feet = player.start.y - RADIUS, pz = player.start.z, wide = keys.KeyS) {
  for (const l of ladders) {
    let x = px, z = pz;
    if (l.house) {
      const dx = x - l.house.x, dz = z - l.house.z;
      x = dx * l.house.cos - dz * l.house.sin;
      z = dx * l.house.sin + dz * l.house.cos;
    }
    const m = wide && feet > l.Z1 - TOP_BAND ? 0.6 : 0;
    if (x > l.X0 - 0.1 - m && x < l.X1 + 0.1 + m && z > l.Y0 - 0.15 - m && z < l.Y1 + 0.1 + m && feet > l.Z0 - 0.2 && feet < l.Z1) return l;
  }
  return null;
}

/** The ladder that another player with the feet at `p` climbs, or null: over its foot, under the floor at its top. */
function ladderAt(p) {
  const l = ladderZone(p.x, p.y, p.z, false);
  return l && p.y > l.Z0 + 0.15 && p.y < l.Z1 - 0.5 ? l : null;
}

// Deep water: the player swims where it is deeper than SWIM_IN over his feet (until SWIM_OUT). Without a key he rises and
// floats with the head out (FLOAT m of water over the feet).
const SWIM_IN = 1.35, SWIM_OUT = 1.2, FLOAT = 1.42, SWIM_ACCEL = 5, SWIM_FAST = 7, SWIM_DAMP = 3;
// The air under water in s, and how much faster it comes back (AIR_S, AIR_BACK of the server: it does the damage)
const AIR_S = 20, AIR_BACK = 4;
let swims = false, under = false, air = AIR_S, bubbleT = 0, dived = 0;      // dived: s under water without a breath
const waterEl = $('water');
const waterOver = (x, z, y) => Math.max(pond.depth(x, z, y), town ? town.waterDepth(x, z, y) : 0);
function swim(dt, depth) {
  if (prone && !getUp(true)) return;
  if (crouched && standFree()) { crouched = false; setHeight(STAND_H); }
  const over = depth - FLOAT, wish = _wish.set(0, 0, 0);
  // at the surface a level look swims along it; a look down dives
  const dive = over < 0.1 && pitch > -0.35 ? 0 : pitch;
  if (keys.KeyW) wish.addScaledVector(fwd, Math.cos(dive)).y += Math.sin(dive);
  if (keys.KeyS) wish.addScaledVector(fwd, -Math.cos(dive)).y -= Math.sin(dive);
  if (keys.KeyA) wish.sub(side);
  if (keys.KeyD) wish.add(side);
  if (keys.Space) wish.y += 1;
  if (keys.KeyC || keys.ControlLeft || keys.ControlRight) wish.y -= 1;
  if (over < 0.1) wish.y = Math.min(wish.y, 0);      // no jump out of the water
  const vertical = Math.abs(wish.y) > 0.1;
  if (wish.lengthSq()) velocity.addScaledVector(wish.normalize(), (keys.ShiftLeft || keys.ShiftRight ? SWIM_FAST : SWIM_ACCEL) * dt);
  if (over < 0) velocity.y += over * 9 * dt;
  else if (!vertical) velocity.y += Math.min(over * 4, 1.5) * dt;
}
function breathe(dt) {
  const alive = !!game && game.mode === 'play' && game.alive, was = under;
  if (seat) under = vehicles.headUnder(seat.c, seat.s, seat.lean);
  else under = game?.mode !== 'spec' && waterOver(player.start.x, player.start.z, player.start.y - RADIUS + eyeH) > 0;
  // the breath: the air that goes out under water, the gasp of a player who comes up without much of it. A head that
  // bobs at the surface makes no sound.
  bubbleT -= dt;
  if (under) {
    if (bubbleT <= 0) {
      if (alive) audio.play('bubbles', null, dived ? 0.7 : 1);
      bubbleT = 3 + 3 * Math.random();
    }
    dived += dt;
  } else {
    if (was && alive && dived > 1.5) {
      if (!seat) audio.play('swim', null, 0.8);
      if (air < 13) audio.play('gasp', null, air < 6 ? 1 : 0.6);
    }
    dived = 0;
  }
  air = !alive && game?.mode === 'play' ? AIR_S : THREE.MathUtils.clamp(air + (under ? -dt : AIR_BACK * dt), 0, AIR_S);
  const wet = waterOver(camera.position.x, camera.position.z, camera.position.y) > 0 && (under || !seat || seat.view !== 'fp');
  waterEl.classList.toggle('on', wet);
  audio.submerge(wet);
  hud.air(air < AIR_S ? air / AIR_S : null);
}

const fwd = new THREE.Vector3(), side = new THREE.Vector3(), _wish = new THREE.Vector3();
function controls(dt) {
  fwd.set(-Math.sin(yaw), 0, -Math.cos(yaw));
  side.set(fwd.z, 0, -fwd.x).negate();
  // no sprint with the weapon at the eye (Shift then holds the breath); slower in the sights
  const sprint = (keys.ShiftLeft || keys.ShiftRight) && !game?.aiming && !prone;
  const feet = player.start.y - RADIUS;
  const depth = waterOver(player.start.x, player.start.z, feet);
  swims = !onLadder && depth > (swims ? SWIM_OUT : SWIM_IN);
  if (swims) { swim(dt, depth); return; }
  // slower in the water of the pond
  const accel = (onFloor || onLadder ? 1 : 0.25) * (prone ? 4.5 : crouched ? 9 : sprint ? 30 : 17) * (1 - 0.4 * Math.abs(peek)) * (game?.moveFactor ?? 1) * pond.slow(player.start.x, feet, player.start.z);
  // at the top W steps off forward: onto the floor above, over the curb of a roof hatch
  const atTop = onLadder && feet > ladder.Z1 - 0.45;
  const wish = _wish.set(0, 0, 0);
  // on the ladder W/S climb; at the top W steps off forward
  if (keys.KeyW && (!onLadder || atTop)) wish.add(fwd);
  if (keys.KeyS && !onLadder) wish.sub(fwd);
  if (keys.KeyA) wish.sub(side);
  if (keys.KeyD) wish.add(side);
  if (wish.lengthSq()) velocity.addScaledVector(wish.normalize(), accel * dt);
  if (onLadder) {
    // At the top, beside the opening (on the roof at the curb): S lifts the player to the height of the step-off and
    // the hold brings him over the opening; there he climbs down.
    const off = ladder.Z1 - 0.45;
    const aside = feet > ladder.Z1 - TOP_BAND && Math.hypot(ladder.cx - player.start.x, ladder.cz - player.start.z) > 0.2;
    const climb = (keys.KeyW && !atTop ? 1 : 0) - (keys.KeyS && !aside ? 1 : 0);
    velocity.y = aside && !keys.KeyW ? Math.max(0, (off + 0.02 - feet) * 8) : climb * 1.8;
    if (!atTop || !keys.KeyW) {
      // hold the climber in the hatch opening
      velocity.x += (ladder.cx - player.start.x) * 8 * dt;
      velocity.z += (ladder.cz - player.start.z) * 8 * dt;
    }
  } else if (onFloor && keys.Space && !prone) {
    velocity.y = 5.2;
    onFloor = false;
  }
  // off the floor or on a ladder nobody lies
  airTime = onFloor ? 0 : airTime + dt;
  if (prone && (onLadder || airTime > 0.3)) getUp(true);
  if (prone) return;
  const wantCrouch = opts.crouchToggle ? crouchOn : keys.KeyC || keys.ControlLeft || keys.ControlRight;
  if (wantCrouch && !crouched) { crouched = true; setHeight(CROUCH_H); }
  if (!wantCrouch && crouched && standFree()) { crouched = false; setHeight(STAND_H); }
}

function step(dt) {
  // outside the site, the tile under the player is still loading (town.js): nothing moves until it is there
  if (town && !town.ready(player.start.x, player.start.z)) { velocity.set(0, 0, 0); return; }
  if (swims) onFloor = false;
  const wasOnFloor = onFloor;
  ladder = ladderZone();
  // standing at the foot of the ladder: climb only when pushing W toward the rungs
  const facing = !!ladder && Math.cos(yaw - ladder.yaw) > 0.3;
  onLadder = !!ladder && (player.start.y - RADIUS > ladder.Z0 + 0.15 || (keys.KeyW && facing));
  let damping = Math.exp(-6 * dt) - 1;
  if (swims) damping = Math.exp(-SWIM_DAMP * dt) - 1;
  else if (!onFloor && !onLadder) {
    velocity.y -= GRAVITY * dt;
    damping *= 0.1;
  }
  const vy = velocity.y;
  velocity.addScaledVector(velocity, damping);
  if (!onLadder && !onFloor && !swims) velocity.y = vy;
  player.translate(_p.copy(velocity).multiplyScalar(dt));
  collide();
  // keep contact when walking down flights
  if (wasOnFloor && !onFloor && !onLadder && velocity.y <= 0) {
    const save = player.start.y;
    player.translate(_p.set(0, -0.32, 0));
    const r = world.capsuleIntersect(player);
    if (r && r.normal.y > 0.35) {
      // straight up only: a sideways push here would drag the player back at step edges
      player.translate(_p.set(0, Math.min(0.32, r.depth / r.normal.y), 0));
      onFloor = true;
      velocity.y = 0;
    } else player.translate(_p.set(0, save - player.start.y, 0));
  }
  if (player.start.y < -60) placePlayer(meta.spawn.x, meta.spawn.y, meta.spawn.z, Math.PI);      // the Daugava is near -27
}

// Spectator: free flight through the walls.
const FLY_MIN = new THREE.Vector3(-4000, -40, -2000), FLY_MAX = new THREE.Vector3(2800, 300, 2900);     // the territory (section 2j)
function fly(dt) {
  const cp = Math.cos(pitch);
  fwd.set(-Math.sin(yaw) * cp, Math.sin(pitch), -Math.cos(yaw) * cp);
  side.set(Math.cos(yaw), 0, -Math.sin(yaw));
  _d.set(0, (keys.Space ? 1 : 0) - (keys.KeyC || keys.ControlLeft || keys.ControlRight ? 1 : 0), 0);
  _d.addScaledVector(fwd, (keys.KeyW ? 1 : 0) - (keys.KeyS ? 1 : 0));
  _d.addScaledVector(side, (keys.KeyD ? 1 : 0) - (keys.KeyA ? 1 : 0));
  _d.multiplyScalar((keys.ShiftLeft || keys.ShiftRight ? 20 : 8) * dt);
  _p.copy(player.start).add(_d).clamp(FLY_MIN, FLY_MAX).sub(player.start);
  player.translate(_p);
  velocity.set(0, 0, 0);
}

// ---------------------------------------------------------------- doors
const ray = new THREE.Raycaster();
ray.layers.enable(LEAF_LAYER);
ray.far = 2.4;
let aimed = null, aimedSwitch = null, aimedPanel = null, aimedCurtain = null;
// The car in reach of key E: on the view ray within 2.6 m, or its box within 2.2 m of the feet; −1 = none.
function carInReach() {
  ray.setFromCamera({ x: 0, y: 0 }, camera);
  const c = vehicles.aim(ray.ray, 2.6);
  return c >= 0 ? c : vehicles.near(_feet.set(player.start.x, player.start.y - RADIUS, player.start.z), 2.2);
}
/** Key E at the counter of a dealer: his goods. */
function openShop() {
  const S = seat ? null : shops?.at(_feet.set(player.start.x, player.start.y - RADIUS, player.start.z));
  return !!S && facesShop(S) && shopView.open(S);
}
const facesShop = (S) => (S.counter.x - camera.position.x) * -Math.sin(yaw) + (S.counter.z - camera.position.z) * -Math.cos(yaw) > -0.4;
function updateAim() {
  const S = shops.at(_feet.set(player.start.x, player.start.y - RADIUS, player.start.z));
  if (S && facesShop(S)) {
    aimed = aimedSwitch = aimedPanel = aimedCurtain = null;
    hud.hint('KeyE', () => [icon('shop')], t('shop.hint', { name: named(S.name) }));
    return;
  }
  ray.setFromCamera({ x: 0, y: 0 }, camera);
  // a door in a hole is gone; one behind a wall is out of reach
  const hit = ray.intersectObjects(doorsOn(ray.ray.origin, ray.ray.direction, ray.far), false)
    .find((h) => h.object.userData.door.node.visible && !h.object.userData.door.broken && world.sdf(h.point.x, h.point.y, h.point.z) > 0.05);
  _ray.set(ray.ray.origin, ray.ray.direction);
  const wall = world.rayDistance(_ray, ray.far);
  aimed = hit && hit.distance <= wall + 0.05 ? hit.object.userData.door : null;
  // a wall switch or a stair panel wins when it is nearer than the door
  const sw = lights.aimSwitch(ray.ray) ?? detail?.aimSwitch(ray.ray);
  aimedSwitch = sw && sw.dist <= wall + 0.1 && (!aimed || sw.dist < hit.distance) ? sw : null;
  const pn = aimedSwitch ? null : lights.aimPanel(ray.ray);
  aimedPanel = pn && pn.dist <= wall + 0.1 && (!aimed || pn.dist < hit.distance) ? pn : null;
  // a curtain wins when it is nearer than the door, the switch or the panel
  aimedCurtain = curtains.aim(ray.ray, Math.min(ray.far, wall + 0.05, aimedSwitch?.dist ?? aimedPanel?.dist ?? (aimed ? hit.distance : Infinity)));
  // the pictogram shows what the key does: an open door = it opens
  if (aimedCurtain) {
    aimed = aimedSwitch = aimedPanel = null;
    hud.hint('KeyE', () => [icon('curtain')], aimedCurtain.hint);
  } else if (aimedSwitch) {
    aimed = null;
    const { on } = aimedSwitch;
    hud.hint('KeyE', () => [icon('lamp', on ? 'ban' : '')], t(on ? 'light.off' : 'light.on'));
  } else if (aimedPanel) {
    aimed = null;
    const p = aimedPanel, where = p.apt ? t('meter.apt', { n: p.apt }) : t('meter.landing'), flat = p.apt ? [String(p.apt)] : [];
    if (p.meter < 0) hud.hint('KeyE', () => [icon('panel')], t(p.open ? 'panel.close' : 'panel.open'));
    else if (p.broken) hud.hint('', () => [icon('panel', 'bad ban'), ...flat], t('meter.broken', { where }));
    else { const { off } = p; hud.hint('KeyE', () => [icon('lamp', off ? '' : 'ban'), ...flat], t(off ? 'meter.on' : 'meter.off', { where })); }
  } else if (aimed?.house?.def && !detail.usable(aimed)) {      // the rooms behind it are not there yet
    hud.hint('', () => [icon('wait')], t('hud.loading'));
  } else if (aimed) {
    const what = t(`door.${{ entrance: 'entrance', basement: 'basement', refuse: 'refuse', apt_door: 'apt', balcony: 'balcony', gate: 'gate', house_gate: 'leaf', fence_gate: 'gate', wicket: 'wicket', garage: 'garage', lift: 'garage', hatch: 'hatch' }[aimed.kind] ?? 'door'}`);
    const pic = { gate: 'gate', house_gate: 'gate', fence_gate: 'gate', wicket: 'gate', garage: 'gate', lift: 'gate', hatch: 'hatch' }[aimed.kind] ?? (aimed.target ? 'closed' : 'door');
    hud.hint('KeyE', () => [icon(pic)], t(aimed.target ? 'door.close' : 'door.open', { what }));
  } else {
    // a car under the crosshair
    const c = vehicles.aim(ray.ray, 2.6);
    const st = c >= 0 ? vehicles.cars[c].st : -1;
    const boom = st === 0 ? vehicles.hud(c).boom : null;
    if (boom !== null) hud.hint('', () => [icon('car', 'over'), icon('boom', 'bad'), String(Math.ceil(boom))], t('car.overBoom', { n: Math.ceil(boom) }));
    else if (st === 0) { const { kind } = vehicles.cars[c]; hud.hint('KeyE', () => [icon(kind ? 'btr' : 'car')], t(kind ? 'btr.enter' : 'car.enter')); }
    else if (st === 1) hud.hint('', () => [icon(vehicles.cars[c].kind ? 'btr' : 'car'), icon('fire2', 'bad')], t('car.burning'));
    else if (st === 2) hud.hint('', () => [icon(vehicles.cars[c].kind ? 'btr' : 'car', 'ban')], t('car.burnt'));
    else hud.hint(null);
  }
}

// ---------------------------------------------------------------- the seat in a car
// `seat` = { c, s, view, lean } of the own player, or null. The capsule sits at the seat (crouched, for the chest of
// the server); the mouse turns the head against the car (seatYaw, seatPitch) or the camera of the outer views.
let seat = null, lastView = 'fp';
let seatYaw = 0, seatPitch = 0, camYaw = 0, droneTheta = 0, droneH = 9;
const VIEWS = ['fp', 'tp', 'drone'];
const LEAN_SIDE = { 1: -Math.PI / 2, 2: Math.PI / 2, 4: -Math.PI / 2 };
const _sp = new THREE.Vector3(), _sq = new THREE.Quaternion(), _carQ = new THREE.Quaternion(), _e = new THREE.Euler(0, 0, 0, 'YXZ');
// The own view on the way into the seat and out of it: the eye goes by the door, below the edge of the roof; no weapon in
// the hands until it is there.
let board = null;                     // { t, side, p, q (the start in the frame of the car) }
let alight = null;                    // { t, from (world), off (from the eye now to it) }
const BOARD = 0.8, ALIGHT = 0.5;      // s
const _b0 = new THREE.Vector3(), _bq = new THREE.Quaternion();
function startBoard(c, s) {
  const C = vehicles.cars[c], side = s === 1 || s === 4 ? 1 : -1;
  alight = board = null;
  _bq.copy(C.quat).invert();
  const p = camera.position.clone().sub(C.pos).applyQuaternion(_bq);
  if (C.kind) {      // through the hatch over the crew, or the door in the side
    if (lastView === 'fp' && p.length() < 7) board = { t: 0, side, p, q: _bq.clone().multiply(camera.quaternion), door: vehicles.doorPoint(c, s, new THREE.Vector3()), time: 1.15 };
    return;
  }
  if (lastView === 'fp' && p.x * side > 0.7 && p.length() < 4) board = { t: 0, side, p, q: _bq.clone().multiply(camera.quaternion) };
}
function moveBoard(dt, C) {
  board.t += dt;
  const k = Math.min(1, board.t / (board.time ?? BOARD)), e = k * k * (3 - 2 * k), a = (1 - e) * (1 - e), b = 2 * e * (1 - e);
  const eye = _b0.copy(camera.position).sub(C.pos).applyQuaternion(_bq.copy(C.quat).invert());
  const door = board.door ?? _d.set(1.05 * board.side, eye.y, eye.z + 0.1);
  camera.position.copy(eye).multiplyScalar(e * e).addScaledVector(door, b).addScaledVector(board.p, a).applyQuaternion(C.quat).add(C.pos);
  camera.quaternion.slerpQuaternions(_bq.copy(C.quat).multiply(board.q), camera.quaternion, e);
  if (k < 1) return;
  board = null;
  game.refreshWeapon();
}
function moveAlight(dt) {
  alight.off ??= alight.from.clone().sub(camera.position);
  alight.t += dt;
  const k = Math.min(1, alight.t / ALIGHT), e = k * k * (3 - 2 * k), up = THREE.MathUtils.smoothstep(k, 0.35, 1);
  camera.position.x += alight.off.x * (1 - e);
  camera.position.z += alight.off.z * (1 - e);
  camera.position.y += alight.off.y * (1 - up);
  if (k < 1 && alight.off.lengthSq() < 6) return;
  alight = null;
  game.refreshWeapon();
}
function enterSeat(c, s) {
  if (!seat) startBoard(c, s);
  const inside = !!seat && seat.c === c;
  seat = { c, s, view: lastView, lean: false };
  lean.set(0, 0, 0);
  swims = false;
  thrown = null;
  seatYaw = seatPitch = 0;
  camYaw = vehicles.yaw(c);
  if (btrSeat()) enterCrew(inside);
  droneTheta = camYaw;
  endProne();
  crouched = true;
  setHeight(CROUCH_H);
  placeSeated();
  game.refreshWeapon();
}
// `keep` = the player died in the seat: the respawn places him
function exitSeat(c, s, keep = false) {
  if (!seat) return;
  if (btrSeat()) { yaw = crewYaw; pitch = crewPitch; }
  if (seat.lean) vehicles.lowerWindow(c, vehicles.seatPane(s), false);
  board = null;
  alight = !keep && seat.view === 'fp' ? { t: 0, from: camera.position.clone(), off: null } : null;
  seat = null;
  if (!keep) {
    const p = vehicles.exitPoint(c, s);
    const carVel = vehicles.cars[c].vel;
    placePlayer(p.x, p.feet, p.z, yaw);
    velocity.copy(carVel);
  }
  crouched = false;
  setHeight(STAND_H);
  if (!standFree()) { crouched = true; setHeight(CROUCH_H); }
  pitch = THREE.MathUtils.clamp(pitch, -1.5, 1.5);
  game.refreshWeapon();
}
// Thrown out of a crashing car: `thrown` = { c, age, rest } of the own player, or null. The body flies and slides
// without control (`step` only); it gets up 1 s after it came to the ground.
let thrown = null, downE = 0;
const THROWN_REST = 1, THROWN_MAX = 6;
function throwOut(c, s, at) {
  if (!seat) return;
  if (seat.lean) vehicles.lowerWindow(c, vehicles.seatPane(s), false);
  seat = board = null;
  crouched = true;
  setHeight(CROUCH_H);
  placePlayer(at.x, at.feet, at.z, yaw);
  velocity.copy(at.v);
  onFloor = false;
  pitch = THREE.MathUtils.clamp(pitch, -1.5, 1.5);
  thrown = { c, age: 0, rest: 0 };
  game.refreshWeapon();
}
function moveThrown(dt) {
  const sub = 5;
  for (let i = 0; i < sub; i++) step(dt / sub);
  thrown.age += dt;
  if (onFloor) thrown.rest += dt;
  // then `controls` stands him up where there is room
  if (thrown.rest > THROWN_REST || thrown.age > THROWN_MAX) thrown = null;
}
// ---- a seat in the BTR (kind 1 of vehicles.js). `seat.view` as in a car, but the camera has 4 modes: `cabin` (the eye in
// the seat, the look against the hull), `sight` (the sight of the guns: the seat of the gunner, or the right mouse button
// of the player who works the guns), `tp` (behind the hull) and `drone`. In `sight` and `tp` the look is free of the
// hull (`crewYaw`, `crewPitch`: world angles), and the turret comes after it.
const btrSeat = () => !!seat && vehicles.cars[seat.c].kind === 1;
const works = () => btrSeat() && vehicles.operator(seat.c) === seat.s;
let crewMode = null, crewYaw = 0, crewPitch = 0, headBack = false, sightFov = 0, pivotY = 0;
const _way = { yaw: 0, pitch: 0 }, _look = new THREE.Vector3(), _pivot = new THREE.Vector3();
const SIGHT_ZOOM = [1.3, 4];             // the 1PZ-2: wide and near
const CHASE = 10.5, CHASE_UP = 3.3;      // m: the camera behind the hull, the point over it that it looks past
function modeOfCrew() {
  if (seat.view === 'drone') return 'drone';
  if (works() && !board && (game.aimHeld || (seat.s === 2 && seat.view === 'fp' && !headBack))) return 'sight';
  return seat.view === 'tp' ? 'tp' : 'cabin';
}
/** The look goes along the turret, or as the seat stands; from another seat (`inside`) the camera behind the hull stays. */
function enterCrew(inside) {
  crewMode = null;
  headBack = false;
  if (inside && seat.view !== 'fp') return;
  const C = vehicles.cars[seat.c];
  crewYaw = vehicles.yaw(seat.c) + (seat.s === 2 ? C.turret.yaw : vehicles.facing(seat.c, seat.s));
  crewPitch = seat.s === 2 ? C.turret.pitch : 0;
}
// Which way the camera looks changes its frame with the mode; the picture must not turn.
function crewFrame() {
  const mode = modeOfCrew();
  if (mode === crewMode) return mode;
  if (mode === 'cabin') {
    seatYaw = crewYaw - vehicles.yaw(seat.c);
    seatPitch = THREE.MathUtils.clamp(crewPitch, -1.2, 1.1);
  } else if (mode === 'sight') {
    // from behind the hull into the sight: the same target stays in the middle
    if (crewMode === 'tp') { crewYaw = _way.yaw; crewPitch = _way.pitch; }
    crewPitch = THREE.MathUtils.clamp(crewPitch, -0.35, 1.05);
  }
  if (mode === 'tp' && crewMode !== 'sight') crewPitch = Math.min(crewPitch, -0.06);
  if (mode === 'tp') pivotY = vehicles.cars[seat.c].pos.y;
  crewMode = mode;
  return mode;
}
function crewLook(dYaw, dPitch) {
  if (crewMode === 'cabin') {
    seatYaw += dYaw;
    seatYaw -= 2 * Math.PI * Math.round(seatYaw / (2 * Math.PI));
    seatPitch = THREE.MathUtils.clamp(seatPitch + dPitch, -1.2, 1.1);
  } else {
    crewYaw += dYaw;
    crewYaw -= 2 * Math.PI * Math.round(crewYaw / (2 * Math.PI));
    crewPitch = THREE.MathUtils.clamp(crewPitch + dPitch, crewMode === 'sight' ? -0.35 : -0.9, 1.05);
  }
}
function crewCamera(dt) {
  const C = vehicles.cars[seat.c], mode = crewFrame();
  if (mode === 'drone') {
    droneTheta += 0.2 * dt;
    _tgt.copy(C.pos).y += 1.2;
    camera.position.set(C.pos.x + 22 * Math.sin(droneTheta), C.pos.y + 6 + droneH, C.pos.z + 22 * Math.cos(droneTheta));
    camera.lookAt(_tgt);
  } else if (mode === 'cabin') {
    vehicles.eye(seat.c, seat.s, false, camera.position);
    camera.position.add(destruction.shake(_shake));
    camera.quaternion.copy(C.quat).multiply(_sq.setFromEuler(_e.set(seatPitch, seatYaw, 0, 'YXZ')));
    if (board) moveBoard(dt, C);
  } else {
    camera.rotation.set(crewPitch, crewYaw, 0);
    camera.getWorldDirection(_look);
    if (mode === 'sight') vehicles.sightPoint(seat.c, camera.position).add(destruction.shake(_shake).multiplyScalar(0.3)).add(_shake.copy(game.vguns.shake()).multiplyScalar(0.4));
    else {
      // the springs of the hull do not shake the picture
      pivotY += (C.pos.y - pivotY) * (1 - Math.exp(-9 * dt));
      _pivot.set(C.pos.x, pivotY + CHASE_UP, C.pos.z);
      _ray.set(_pivot, _d.copy(_look).negate());
      const free = Math.max(1.2, world.rayDistance(_ray, CHASE + 0.4) - 0.4);
      camera.position.copy(_pivot).addScaledVector(_look, -Math.min(CHASE, free)).add(destruction.shake(_shake)).add(game.vguns.shake());
    }
  }
  if (mode !== 'cabin') { if (mode === 'drone') { yaw = crewYaw; pitch = crewPitch; return; } }
  else {
    camera.getWorldDirection(_look);
    crewYaw = Math.atan2(-_look.x, -_look.z);
    crewPitch = Math.asin(THREE.MathUtils.clamp(_look.y, -1, 1));
  }
  // the guns go to what the line of sight meets behind the own hull
  if (works() && !board) {
    _pivot.copy(camera.position);
    if (mode === 'tp') _pivot.addScaledVector(_look, camera.position.distanceTo(_ray.origin));
    game.vguns.aim(C, _pivot, _look, _way);
  } else { _way.yaw = crewYaw; _way.pitch = crewPitch; }
}
/** The field of view of the sight (degrees), or null = no sight. */
function crewFov(dt, hip) {
  const on = btrSeat() && crewMode === 'sight', near = on && game.aimHeld;
  const to = on ? 2 * THREE.MathUtils.radToDeg(Math.atan(Math.tan(THREE.MathUtils.degToRad(hip / 2)) / SIGHT_ZOOM[near ? 1 : 0])) : hip;
  if (!sightFov || !btrSeat()) sightFov = hip;
  sightFov += (to - sightFov) * (1 - Math.exp(-14 * dt));
  if (Math.abs(sightFov - to) < 0.05) sightFov = to;
  return sightFov === hip ? null : sightFov;
}
const sightZoom = () => (btrSeat() && crewMode === 'sight' ? (game.aimHeld ? 2 : 1) : 0);

function seatKey(code) {
  const C = vehicles.cars[seat.c];
  if (C.kind) {
    if (code === 'KeyX') game.nextVgun();
    if (code === 'KeyQ' && seat.s === 2) headBack = !headBack;
    if (code === 'KeyV') {
      seat.view = lastView = VIEWS[(VIEWS.indexOf(seat.view) + 1) % VIEWS.length];
      game.refreshWeapon();
    }
    if (code === 'KeyL' && seat.s === 0) vehicles.setLights(seat.c, !C.lights);
    return;
  }
  if (code === 'KeyV') {
    seat.view = lastView = VIEWS[(VIEWS.indexOf(seat.view) + 1) % VIEWS.length];
    if (seat.view !== 'fp') { seatPitch = THREE.MathUtils.clamp(seatPitch, -0.3, 0.9); camYaw = vehicles.yaw(seat.c) + seatYaw; }
    game.refreshWeapon();
  }
  if (code === 'KeyQ' && LEAN_SIDE[seat.s] !== undefined) {
    seat.lean = !seat.lean;
    vehicles.lowerWindow(seat.c, vehicles.seatPane(seat.s), seat.lean);
    if (seat.lean) seatYaw = THREE.MathUtils.clamp(seatYaw, LEAN_SIDE[seat.s] - 1.75, LEAN_SIDE[seat.s] + 1.75);
  }
  if (code === 'KeyL' && seat.s === 0) vehicles.setLights(seat.c, !C.lights);
}
function seatLook(dYaw, dPitch) {
  if (!seat) return;
  if (seat.view === 'drone') {
    droneTheta += dYaw;
    droneH = THREE.MathUtils.clamp(droneH - dPitch * 6, 4, 20);
    return;
  }
  if (btrSeat()) { crewLook(dYaw, dPitch); return; }
  seatYaw += dYaw;
  if (seat.view === 'tp') {
    seatPitch = THREE.MathUtils.clamp(seatPitch + dPitch, -0.3, 0.9);
    return;
  }
  if (seat.lean) {
    const side = LEAN_SIDE[seat.s];
    seatYaw = THREE.MathUtils.clamp(seatYaw, side - 1.75, side + 1.75);
    seatPitch = THREE.MathUtils.clamp(seatPitch + dPitch, -1.0, 1.2);
  } else {
    seatYaw -= 2 * Math.PI * Math.round(seatYaw / (2 * Math.PI));
    seatPitch = THREE.MathUtils.clamp(seatPitch + dPitch, -0.9, 0.6);
  }
}
// The capsule at the seat, the world yaw and pitch of the head, the velocity of the car.
function placeSeated() {
  const C = vehicles.cars[seat.c];
  vehicles.seatPose(seat.c, seat.s, seat.lean, _sp, _sq);
  const feet = _sp.y - 0.45;
  player.start.set(_sp.x, feet + RADIUS + 0.02, _sp.z);
  player.end.copy(player.start).y += height - 2 * RADIUS;
  velocity.copy(C.vel);
  if (C.kind) {
    // what the server and the other pages turn the turret to: the way of the guns, not of the camera
    yaw = _way.yaw;
    pitch = THREE.MathUtils.clamp(_way.pitch, -1.5, 1.5);
    return;
  }
  yaw = vehicles.yaw(seat.c) + seatYaw;
  pitch = seatPitch;
}
const _seatState = { c: 0, s: 0, view: 'fp', lean: false };
function seatState() {
  if (!seat) return null;
  Object.assign(_seatState, seat);
  return _seatState;
}
// The camera in a car: the eye of the seat, behind the car, or a drone that circles it.
const _tgt = new THREE.Vector3();
function seatCamera(dt) {
  const C = vehicles.cars[seat.c];
  if (C.kind) { crewCamera(dt); return; }
  if (seat.view === 'fp') {
    vehicles.eye(seat.c, seat.s, seat.lean, camera.position);
    camera.position.add(destruction.shake(_shake));
    _carQ.copy(C.quat);
    camera.quaternion.copy(_carQ).multiply(_sq.setFromEuler(_e.set(seatPitch, seatYaw, 0, 'YXZ')));
    if (board) moveBoard(dt, C);
    return;
  }
  board = null;
  _tgt.copy(C.pos).y += 1.0;
  if (seat.view === 'tp') {
    const want = vehicles.yaw(seat.c) + seatYaw;
    const turn = want - camYaw;
    camYaw += (turn - 2 * Math.PI * Math.round(turn / (2 * Math.PI))) * (1 - Math.exp(-4 * dt));
    _d.set(0, 1.4 + 3 * Math.sin(seatPitch), 6.5).applyAxisAngle(UP_AXIS, camYaw);
    const len = _d.length();
    _ray.set(_tgt, _d.divideScalar(len));
    const free = Math.max(0.5, world.rayDistance(_ray, len) - 0.3);
    camera.position.copy(_tgt).addScaledVector(_d, Math.min(len, free));
  } else {
    droneTheta += 0.25 * dt;
    camera.position.set(C.pos.x + 14 * Math.sin(droneTheta), C.pos.y + droneH, C.pos.z + 14 * Math.cos(droneTheta));
  }
  camera.lookAt(_tgt);
}
const UP_AXIS = new THREE.Vector3(0, 1, 0);
// A door opens away from the player, so the swinging leaf never sweeps through them. A door with a fixed swing
// opens into its room, as built, unless the player stands inside its sweep there (e.g. in a small toilet).
function interact() {
  if (aimedCurtain || aimedSwitch || aimedPanel || (aimed && (aimed.town === undefined || detail.usable(aimed)))) game?.act('Use');
  if (aimedCurtain) {
    game?.onCurtain(aimedCurtain.i, curtains.toggle(aimedCurtain.i));
    return;
  }
  if (aimedSwitch?.town) {
    game?.onTownSwitch(aimedSwitch.i, detail.toggle(aimedSwitch.i));
    return;
  }
  if (aimedSwitch) {
    game?.onSwitch(aimedSwitch.i, lights.toggle(aimedSwitch.i));
    return;
  }
  if (aimedPanel) {
    const { panel, meter, broken } = aimedPanel;
    if (meter < 0) game?.onPanel(panel, lights.usePanel(panel));
    else if (!broken) game?.onMeter(meter, lights.useMeter(meter));
    return;
  }
  if (!aimed || (aimed.town !== undefined && !detail.usable(aimed))) return;
  if (aimed.thing) { things.use(aimed); return; }
  const gate = garages.toggle(aimed);       // the leaves of a garage move together
  if (gate) {
    for (const [i, v] of gate) game?.onDoor(i, v);
    return;
  }
  if (aimed.target) {
    aimed.target = 0;
    sendDoor(aimed);
    return;
  }
  if (aimed.hatch) {        // a hatch lid opens upward only
    aimed.target = aimed.openAngle;
    game?.onDoor(doors.indexOf(aimed), aimed.target);
    return;
  }
  const p = aimed.node.worldToLocal(camera.position.clone());
  // leaf direction from the hinge (local x/z); a turn by +90° about y sends it to (dz, -dx)
  const dx = (aimed.box.min.x + aimed.box.max.x) / 2;
  const dz = (aimed.box.min.z + aimed.box.max.z) / 2;
  const toward = dz * p.x - dx * p.z;
  const away = Math.abs(aimed.openAngle) * (toward > 0 ? -1 : 1);
  const inSweep = Math.hypot(p.x, p.z) < 2 * Math.hypot(dx, dz) + RADIUS + 0.1;
  aimed.target = aimed.fixed && (Math.sign(aimed.openAngle) === Math.sign(away) || !inSweep) ? aimed.openAngle : away;
  sendDoor(aimed);
}
// The own player turned the door `d`: a door of the site has its index as number, one of the territory `town`.
function sendDoor(d) {
  if (d.town === undefined) { game?.onDoor(doors.indexOf(d), d.target); return; }
  detail.useDoor(d);
  game?.onTownDoor(d.town, d.target);
}
function animateDoors(dt) {
  turnDoors(doors, dt);
  if (detail) turnDoors(detail.doors, dt);
  turnDoors(things.doors, dt);
}
function turnDoors(list, dt) {
  for (const d of list) {
    if (d.angle === d.target) continue;
    const was = d.angle;
    const s = Math.sign(d.target - d.angle) * dt * 2.6;
    d.angle = Math.abs(d.target - d.angle) <= Math.abs(s) ? d.target : d.angle + s;
    turnDoor(d);
    if (d.thing) things.turned(d, was);
    else if (d.town !== undefined) detail.turned(d, was);
    renderer.shadowMap.needsUpdate = true;
    if (d.at.distanceToSquared(camera.position) < 900) occlusion.hold();      // the door shows what was behind it
  }
}
// The leaf at the angle `angle`: a door about the vertical axis, a hatch lid about the local x axis of its node.
function turnDoor(d) {
  if (d.hatch) d.node.rotation.x = d.pitch + d.angle;
  else d.node.rotation.y = d.yaw + d.angle;
  d.node.updateMatrix();
  placeDoor(d);
  garages?.moved(d);
}

// ---------------------------------------------------------------- location HUD and plans
function levelAt(feet) {
  if (feet < -1.2) return 'B1';
  if (feet < -0.3) return 'entry';
  if (feet > 14.9) return 'RF';        // on the roof (its top is 15.3..15.45)
  if (feet > 13.85) return 'AT';
  return 'F' + Math.min(5, Math.max(1, Math.floor((feet + 0.6) / 2.8) + 1));
}

function roomAt(level, x, z, levels = meta.levels) {
  const lv = levels[level];
  if (!lv) return null;
  let best = null;
  for (const r of lv.rooms) {
    if (x >= r.X0 && x <= r.X1 && z >= r.Y0 && z <= r.Y1) {
      if (!best || (r.X1 - r.X0) * (r.Y1 - r.Y0) < (best.X1 - best.X0) * (best.Y1 - best.Y0)) best = r;
    }
  }
  return best;
}

// House 18 (`k18` of k16_meta.json). A rectangle is [x0, z0, x1, z1].
const inRect = ([x0, z0, x1, z1], x, z, pad = 0) => x > x0 - pad && x < x1 + pad && z > z0 - pad && z < z1 + pad;
const rectDist = (x0, z0, x1, z1, x, z) => Math.hypot(Math.max(x0 - x, 0, x - x1), Math.max(z0 - z, 0, z - z1));
/** A game point inside a ring [[x, z], ...] (even-odd): the park behind house 16 (`park.poly` of k16_meta.json). */
function inPoly(ring, x, z) {
  let hit = false;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const [ax, az] = ring[i], [bx, bz] = ring[j];
    if ((az > z) !== (bz > z) && x < ax + (z - az) / (bz - az) * (bx - ax)) hit = !hit;
  }
  return hit;
}
let rects18 = null, bounds18 = null;     // all rectangles of house 18 (inside and loggias) and their bounds
function levelAt18(feet) {
  const f = meta.k18.floors;
  if (feet < f.B1 + 1.09) return 'B1';
  if (feet < f.F1 - 0.4) return 'entry';
  if (feet > meta.k18.roof - 0.3) return 'RF';
  return feet < f.F2 - 0.6 ? 'F1' : feet < f.F3 - 0.6 ? 'F2' : 'F3';
}
const PLAN18 = { B1: 'B1', entry: 'F1', F1: 'F1', F2: 'F2', F3: 'F3', RF: 'F3' };     // the plan drawn for each level

const spot = (key, params) => t(`place.${key}`, params);
/** The name of a room for the location text: a landing is a part of the stairwell. */
const roomName = (r) => (nameKey(r.name) === 'name.landing' ? spot('stairs') : named(r.name));
/** The flat `id`: ` · apt. <b>id</b> (3-room)`; `no` = its number in the register. */
const flatText = (id, rooms, no = null) => ` · ${spot('apt')} <b>${id}</b>${no === null ? '' : ` ${spot('aptNo', { n: no })}`} ${spot('rooms', { n: rooms })}`;

// The location text in house 18, on its loggias and on its roof; null at each other place.
function locK18(x, z, feet) {
  const k = meta.k18;
  if (feet >= k.top) return null;
  const level = levelAt18(feet);
  const inside = k.boxes.some((b) => inRect(b, x, z));
  const loggia = !inside && feet > k.floors.F1 - 0.5 && k.loggias.some((b) => inRect(b, x, z));
  if (!inside && !loggia) return null;
  let r = null;
  if (level === 'RF') r = null;
  else if (inside) r = roomAt(PLAN18[level], x, z, k.levels);
  else {
    // a loggia is outside the walls: it belongs to the flat of the nearest room
    let near = 2;
    for (const c of k.levels[PLAN18[level]].rooms) {
      const d = c.apt ? rectDist(c.X0, c.Y0, c.X1, c.Y1, x, z) : Infinity;
      if (d < near) { near = d; r = c; }
    }
  }
  let block = r?.sec, far = Infinity;
  if (!block) {
    for (const [id, [x0, z0, x1, z1]] of Object.entries(k.blocks)) {
      const d = rectDist(x0, z0, x1, z1, x, z);
      if (d < far) { far = d; block = id; }
    }
  }
  let html = `<b>${spot('house', { n: 18 })} · ${spot('entrance', { s: block })}</b> · ${levelName(level)}`;
  if (r?.apt) html += flatText(r.apt, k.apartments[r.apt].rooms);
  if (level === 'RF') return html;
  if (loggia) html += ` · ${spot('loggia')}`;
  else if (r) html += ` · ${roomName(r)}`;
  return html;
}

// House 14 (`k14` of k16_meta.json). Its frame is the game frame, as that of house 18.
let bounds14 = null;                     // the bounds of its outer walls
// The stair halls have a floor at the street door, 5 risers below the 1st floor. The corridor of the 1st floor goes
// 3 risers down to the yard door: that part is the 1st floor. Each other place below the 1st floor is the basement,
// also the flight that goes down to it.
function levelAt14(x, z, feet) {
  const k = meta.k14, f = k.floors;
  if (feet > k.roof - 0.3) return 'RF';
  if (feet > f.AT - 0.6) return 'AT';
  if (feet < f.F1 - 0.6) return feet > k.ground - 0.4 && k.stairs.some((b) => inRect(b, x, z, 0.3)) ? 'entry' : 'B1';
  return ['F5', 'F4', 'F3', 'F2'].find((l) => feet >= f[l] - 0.6) ?? 'F1';
}
const PLAN14 = { B1: 'B1', entry: 'F1', F1: 'F1', F2: 'F2', F3: 'F3', F4: 'F4', F5: 'F5', AT: 'F5', RF: 'F5' };     // the plan drawn for each level
// The yard of house 14: from the west and south edges of the site to 12 m behind the house and to the drive of
// house 16.
const YARD14 = [-48, -92, 12, -12];

// The location text in house 14, on its roof and in its yard; null at each other place. A flat has its ID, the flat
// number of the register and its number of rooms.
function locK14(x, z, feet) {
  const k = meta.k14;
  const [z12, z23] = k.cells.rows;
  const sec = Object.keys(k.blocks)[(z >= z12) + (z >= z23)];
  if (feet > k.top + 0.3 || !k.boxes.some((b) => inRect(b, x, z))) {
    if (!inRect(YARD14, x, z)) return null;
    let html = `<b>${spot('yard')}</b> · ${k.name}, Kalkūni`;
    if (x < k.boxes[0][0] && inRect(bounds14, 0, z)) html += ` · ${spot('atEntrance', { s: sec })}`;
    return html;
  }
  if (feet > k.ground - 0.4 && feet < k.floors.F1 + 1 && k.niches.some((b) => inRect(b, x, z))) return `<b>${k.name} · ${spot('entrance', { s: sec })}</b> · ${spot('yardDoor')}`;
  const level = levelAt14(x, z, feet);
  let html = `<b>${k.name} · ${spot('entrance', { s: sec })}</b> · ${levelName(level)}`;
  if (level !== 'B1' && k.loggias.some((b) => inRect(b, x, z))) return `${html} · ${spot('loggia')}`;
  const r = level === 'RF' || level === 'AT' ? null : roomAt(PLAN14[level], x, z, k.levels);
  // the part of a stair hall in its tower is not a room of the plan
  if (!r) return level !== 'RF' && level !== 'AT' && k.stairs.some((b) => inRect(b, x, z, 0.3)) ? `${html} · ${spot('stairs')}` : html;
  if (r.apt) html += flatText(r.apt, k.apartments[r.apt].rooms, k.apartments[r.apt].no);
  return `${html} · ${roomName(r)}`;
}

// House 22 (`k22` of k16_meta.json), the unfinished shell: its frame is the game frame. The text in the house, on its
// roofs and in its yard (YARD22); null at each other place.
const YARD22 = [-105, -12, -30, 80];       // west of the yards of houses 14 and 16
function locK22(x, z, feet) {
  const k = meta.k22, f = k.floors;
  if (!inRect(YARD22, x, z)) return null;
  if (feet > k.top + 0.3 || !k.boxes.some((b) => inRect(b, x, z))) return `<b>${spot('yard')}</b> · ${k.name}, Kalkūni · ${spot('shell')}`;
  const wing = inRect(k.wings.J, x, z) ? 'J' : inRect(k.wings.B, x, z, 1.3) && z < k.wings.J[1] ? 'B' : 'A';
  const roof = wing === 'J' ? k.link_roof : k.roof;
  // the 1st floor of the link is the passage at the ground
  const level = feet > roof - 0.3 ? 'RF' : feet > f.AT - 0.6 ? 'AT' : feet < k.ground - 0.4 ? 'B1'
    : ['F5', 'F4', 'F3', 'F2'].find((l) => feet >= f[l] - 0.6) ?? (wing === 'J' ? 'pass' : feet < f.F1 - 0.4 ? 'B1' : 'F1');
  const html = `<b>${k.name} · ${wing === 'J' ? spot('link') : spot('wing', { s: wing })}</b> · ${levelName(level)}`;
  return level !== 'RF' && level !== 'pass' && k.stairs.some((b) => inRect(b, x, z, 0.1)) ? `${html} · ${spot('stairs')}` : html;
}

// The water tower of Randene (`wt` of k16_meta.json): its frame is turned (houses.js); `wt` = that frame. The text in
// the fenced yard and within 30 m of the tower; null at each other place.
let wt = null;
function locWT(x, z, feet) {
  const k = meta.wt, [lx, lz] = wt.local(x, z), h = feet - wt.y;
  const [fx0, fz0, fx1, fz1] = k.fence;
  const yard = x > fx0 && x < fx1 && z > fz0 && z < fz1;
  if (!yard && Math.hypot(lx, lz) > 30) return null;
  const html = `<b>${k.name}</b>`;
  if (inRect(k.shaft, lx, lz, 0.1) && h < k.deck + 2.2) return `${html} · ${spot('shaft')}${h > 1 ? ` · ${spot('height', { n: Math.round(h) })}` : ''}`;
  if (h > k.deck - 0.4) return `${html} · ${spot('deck')} · ${spot('height', { n: Math.round(h) })}`;
  if (inRect(k.blocks.T2, lx, lz) && h > 0.2) return `${html} · ${spot('hut')}`;
  return `${html} · ${spot(yard ? 'inFence' : 'atFence')}`;
}

// The location text in a house of the project of house 16 and in its yard. (x, z) = the point in the frame of this
// house; `house` = the name of the house before the entrance ('' for house 16); `street` = its address.
function locK16(x, z, feet, house, street) {
  if (!inRect(BOX16, x, z)) {
    let html = `<b>${spot('yard')}</b> · ${street}, Kalkūni`;
    if (z < 0 && x > 0 && x < 64) html += ` · ${spot('atEntrance', { s: 'ABCD'[Math.floor(x / 16)] })}`;
    if (z < 0 && feet > 1) html += ` · ${spot('balcony')}`;
    if (z > 9.8 && feet > 1) html += ` · ${spot('balconyRear')}`;
    return html;
  }
  const level = levelAt(feet);
  const sec = 'ABCD'[Math.min(3, Math.floor(x / 16))];
  let html = `<b>${house ? `${house} · ${spot('entrance', { s: sec })}` : spot('entranceOf', { s: sec })}</b> · ${levelName(level)}`;
  const r = roomAt(level === 'entry' ? 'F1' : level, x, z);
  if (r && level !== 'AT' && level !== 'RF') {
    if (r.apt) html += flatText(r.apt, meta.apartments[r.apt].rooms);
    html += ` · ${roomName(r)}`;
  }
  return html;
}
// The yard of house 20 in the frame of this house: the house, its drive, its parking place and the track.
const YARD20 = [-40, -34, 70, 22];

const clockEl = $('clock');
let lastLoc = '', lastClock = '';
function updateHud() {
  // the game clock and the weather (autumn.js)
  const env = autumn.state();
  if (env.clock !== lastClock || clockEl.dataset.w !== env.weather) {
    lastClock = env.clock;
    clockEl.dataset.w = env.weather;
    fill(clockEl, [env.clock, icon(WEATHER_ICONS[env.weather])], t(`weather.${env.weather}`));
  }
  const x = player.start.x, z = player.start.z, feet = player.start.y - RADIUS;
  // house 18, house 14, house 20 and the yards near them have their own text
  const [x20, z20] = k20.local(x, z);
  let html = garages.loc(x, z, feet) ?? kvartal.loc(x, z, feet) ?? locWT(x, z, feet) ?? locK22(x, z, feet) ?? locK18(x, z, feet) ?? locK14(x, z, feet);
  if (html === null && inRect(YARD20, x20, z20)) html = locK16(x20, z20, feet - k20.y, spot('house', { n: 20 }), k20.name);
  // west of house 14 and of the yard of house 16: the fields of Randene and the track to the water tower
  // the territory outside the site rectangle (town.js): the settlement, the street, the house, the fence, the water
  if (html === null) html = town.loc(x, z, feet);
  if (html === null && x < -48) html = '<b>Randene</b> · Kalkūnes pagasts';
  html ??= x > 70 ? `<b>${spot('yard')}</b> · ${meta.k18.name}, Kalkūni` : pond.where(x, z, feet)
    ?? (inPoly(meta.park.poly, x, z) ? `<b>${spot('yard')}</b> · Kalkūnes iela 16, Kalkūni · ${spot('park')}` : null)
    ?? locK16(x, z, feet, '', 'Kalkūnes iela 16');
  if (onLadder) html += ` · ${spot(ladder?.tower ? 'ladder' : 'hatchLadder')}`;
  // the placeholder house the player looks at (within 80 m)
  aimedHouse = canAct() && !detail?.houseAt(x, feet + 1, z) ? town.aim(_aimRay.set(camera.position, camera.getWorldDirection(_aimDir))) : null;
  if (aimedHouse) html += ` · ${spot('ahead', { what: aimedHouse })}`;
  if (html !== lastLoc) { locEl.innerHTML = html; lastLoc = html; }
}
let aimedHouse = null;
const _aimRay = new THREE.Ray(), _aimDir = new THREE.Vector3();

// One level of a house: the room colours, the walls and (`light`) the room names. `turn` = the angle (rad) of the plan
// on the screen (drawPlan): the names stay upright.
const planImages = new WeakMap();      // level of meta -> its plan without names, drawn once (minimap)
function levelImage(lv, scale) {
  let c = planImages.get(lv);
  if (c?.scale === scale) return c;
  let x0 = Infinity, z0 = Infinity, x1 = -Infinity, z1 = -Infinity, pad = 1;
  for (const f of lv.fills) { x0 = Math.min(x0, f.X0); z0 = Math.min(z0, f.Y0); x1 = Math.max(x1, f.X1); z1 = Math.max(z1, f.Y1); }
  for (const [ax, az, bx, bz, t] of lv.walls) {
    x0 = Math.min(x0, ax, bx); z0 = Math.min(z0, az, bz); x1 = Math.max(x1, ax, bx); z1 = Math.max(z1, az, bz);
    pad = Math.max(pad, t * scale);
  }
  const canvas = document.createElement('canvas');
  canvas.width = Math.max(1, Math.ceil((x1 - x0) * scale + 2 * pad + 2));
  canvas.height = Math.max(1, Math.ceil((z1 - z0) * scale + 2 * pad + 2));
  const g = canvas.getContext('2d');
  const ox = x0 * scale - pad - 1, oz = z0 * scale - pad - 1;
  g.translate(-ox, -oz);
  drawLevel(g, lv, scale, false, 0);      // without names: `turn` does not count
  c = { canvas, x: ox, z: oz, scale };
  planImages.set(lv, c);
  return c;
}
// draws a level: live with names (`light`, the big map), else the cached image (minimap)
function drawLevelFast(ctx, lv, scale, light, turn) {
  if (light) { drawLevel(ctx, lv, scale, light, turn); return; }
  const im = levelImage(lv, scale);
  ctx.drawImage(im.canvas, im.x, im.z);
}
function drawLevel(ctx, lv, scale, light, turn) {
  const side = Math.abs(Math.sin(turn)) > 0.7;     // the plan lies on its side: a name goes across the room
  for (const f of lv.fills) {
    ctx.fillStyle = f.color;
    ctx.globalAlpha = light ? 1 : 0.75;
    ctx.fillRect(f.X0 * scale, f.Y0 * scale, (f.X1 - f.X0) * scale, (f.Y1 - f.Y0) * scale);
  }
  ctx.globalAlpha = 1;
  ctx.strokeStyle = '#16303f';
  ctx.lineCap = 'butt';
  for (const [x0, y0, x1, y1, t] of lv.walls) {
    ctx.lineWidth = Math.max(1, t * scale);
    ctx.beginPath();
    ctx.moveTo(x0 * scale, y0 * scale);
    ctx.lineTo(x1 * scale, y1 * scale);
    ctx.stroke();
  }
  if (light) {
    ctx.fillStyle = '#16303f';
    ctx.font = `${Math.max(9, scale * 0.42)}px system-ui`;
    ctx.textAlign = 'center';
    const numbered = new Set();
    for (const r of lv.rooms) {
      if (r.part) continue;       // one more rectangle of a room that has its name already (house 18)
      const w = (side ? r.Y1 - r.Y0 : r.X1 - r.X0) * scale;
      const label = nameKey(r.name) === 'name.toilet' ? 'WC' : named(r.name);
      if (w < ctx.measureText(label).width * 0.8) continue;   // too narrow for its name (corridor legs)
      ctx.save();
      ctx.translate((r.X0 + r.X1) / 2 * scale, (r.Y0 + r.Y1) / 2 * scale);
      ctx.rotate(-turn);
      ctx.fillText(label, 0, 0);
      if (r.apt && !numbered.has(r.apt) && /^\S+( 1)?$/.test(r.name) && nameKey(r.name) === 'name.room') {
        numbered.add(r.apt);
        ctx.fillText(r.apt, 0, 0.6 * scale);
      }
      ctx.restore();
    }
  }
}

// Draws the levels `plans` with the game point (cx, cz) at the middle of the canvas; `z` = the feet level of the plan
// (game.drawOnPlan). A plan is [level, house]: `house` = the frame of house 20 for a level of house 16 that is drawn
// at house 20, else null. `turn` = the angle of the game frame on the screen: -90° as sheet АР-3 of house 18 (screen
// x = game z, screen y = -game x), the turn of house 20 for the plan of house 20 with its entrance facade at the top.
// All that is drawn after the turn uses plan coordinates (x * scale, z * scale), so the players, the items and the
// arrow turn with it.
function drawPlan(ctx, plans, z, cx, cz, scale, w, h, light, turn = 0) {
  ctx.save();
  ctx.clearRect(0, 0, w, h);
  ctx.translate(w / 2, h / 2);
  ctx.rotate(turn);
  ctx.translate(-cx * scale, -cz * scale);
  for (const [lv, house] of plans) {
    if (!house) {
      drawLevelFast(ctx, lv, scale, light, turn);
      continue;
    }
    ctx.save();
    ctx.translate(house.x * scale, house.z * scale);
    ctx.rotate(-house.yaw);
    drawLevelFast(ctx, lv, scale, light, turn - house.yaw);
    ctx.restore();
  }
  if (!inRect(SITE_RECT, cx, cz, 30)) drawTown(ctx, cx, cz, scale, w, h);
  if (!plans.some(([, house]) => house) && inRect(GARAGES, cx, cz)) {      // the boxes of the garages
    ctx.lineWidth = Math.max(1, 0.25 * scale);
    ctx.strokeStyle = '#9a9a9a';
    for (const { q } of meta.gar.gates) {
      ctx.beginPath();
      ctx.moveTo(q[1][0] * scale, q[1][1] * scale);      // open at the front
      for (const k of [2, 3, 0]) ctx.lineTo(q[k][0] * scale, q[k][1] * scale);
      ctx.stroke();
    }
  }
  game?.drawOnPlan(ctx, z, scale);
  // player
  const px = player.start.x * scale, pz = player.start.z * scale;
  ctx.translate(px, pz);
  ctx.rotate(-yaw);
  if (!light) ctx.scale(1.6, 1.6);      // the minimap
  ctx.fillStyle = '#e0452b';
  ctx.beginPath();
  ctx.moveTo(0, -9);
  ctx.lineTo(6, 7);
  ctx.lineTo(-6, 7);
  ctx.closePath();
  if (!light) { ctx.strokeStyle = '#fff'; ctx.lineWidth = 2.5; ctx.stroke(); }
  ctx.fill();
  ctx.restore();
}

// The territory round a plan of the quarter (town_meta.json): roads, railways, water, the rings of the placeholder houses
// and the fence, in the view box round (cx, cz). The ctx is in game metres × scale, +z down (drawPlan).
const GARAGES = [-120, -240, 50, -70];      // the garages and 20 m round them
let townDraw = null;
function drawTown(ctx, cx, cz, scale, w, h) {
  const M = townMeta;
  if (!townDraw) {
    const box = (p) => { let x0 = Infinity, z0 = Infinity, x1 = -Infinity, z1 = -Infinity; for (let i = 0; i < p.length; i += 2) { x0 = Math.min(x0, p[i]); x1 = Math.max(x1, p[i]); z0 = Math.min(z0, p[i + 1]); z1 = Math.max(z1, p[i + 1]); } return [x0 / 10, z0 / 10, x1 / 10, z1 / 10]; };
    townDraw = {
      roads: M.roads.map((r) => ({ r, b: box(r.pts) })),
      rails: M.rails.map((r) => ({ r, b: box(r.pts) })),
      water: M.water.flatMap((wt) => wt.rings.map((ring) => ({ ring, b: box(ring) }))),
    };
  }
  const rx = (w / 2) / scale + 20, rz = (h / 2) / scale + 20;      // the half size of the view in metres (a square view, plus a margin)
  const R = Math.max(rx, rz);
  const vis = (b) => !(b[2] < cx - R || b[0] > cx + R || b[3] < cz - R || b[1] > cz + R);
  const path = (p, close) => {
    ctx.beginPath();
    for (let i = 0; i < p.length; i += 2) ctx[i ? 'lineTo' : 'moveTo'](p[i] / 10 * scale, p[i + 1] / 10 * scale);
    if (close) ctx.closePath();
  };
  ctx.lineJoin = ctx.lineCap = 'round';
  for (const { ring, b } of townDraw.water) {
    if (!vis(b)) continue;
    path(ring, true);
    ctx.fillStyle = '#3b5566';
    ctx.fill();
  }
  for (const { r, b } of townDraw.roads) {
    if (!vis(b)) continue;
    path(r.pts, false);
    ctx.strokeStyle = '#555';
    ctx.lineWidth = Math.max(r.cls === 'main' || r.cls === 'street' ? 5 : 2, r.w * scale);
    ctx.stroke();
  }
  for (const { r, b } of townDraw.rails) {
    if (!vis(b)) continue;
    path(r.pts, false);
    ctx.strokeStyle = '#2b2b2b';
    ctx.lineWidth = Math.max(1, 1.5 * scale);
    ctx.setLineDash([2 * scale, 2 * scale]);
    ctx.stroke();
    ctx.setLineDash([]);
  }
  ctx.fillStyle = '#9a9a9a';
  for (const hs of M.houses) {
    if (hs.gone) continue;      // later than 2011 (tools/town_meta_2011.py)
    if (Math.abs(hs.c[0] - cx) > R + hs.r || Math.abs(hs.c[1] - cz) > R + hs.r) continue;
    path(hs.p, true);
    ctx.fill();
  }
  // the fence
  ctx.beginPath();
  M.fence.forEach(([fx, fz], i) => ctx[i ? 'lineTo' : 'moveTo'](fx * scale, fz * scale));
  ctx.closePath();
  ctx.strokeStyle = '#c0392b';
  ctx.lineWidth = 2;
  ctx.stroke();
}

/** The house whose plan key M shows at this place ('18', '14', '20', '16'), loggias and balconies included; null outside and on a roof. */
function houseAt(x, z, feet) {
  const k18 = meta.k18, k14 = meta.k14;
  if (levelAt18(feet) !== 'RF' && (k18.boxes.some((b) => inRect(b, x, z)) || (feet > k18.floors.F1 - 0.5 && k18.loggias.some((b) => inRect(b, x, z))))) return '18';
  if (levelAt14(x, z, feet) !== 'RF' && k14.boxes.some((b) => inRect(b, x, z))) return '14';
  const in16 = (hx, hz, f) => levelAt(f) !== 'RF' && inRect(BOX16, hx, hz, f > -0.3 ? 1.6 : 0);      // 1.6: the balconies
  if (in16(...k20.local(x, z), feet - k20.y)) return '20';
  return in16(x, z, feet) ? '16' : null;
}

// Key M in a building of the quarter: the plan of its storey in its own axes.
function drawKvartal({ part, i, level }) {
  const h = 440, [x0, z0, x1, z1] = part.extent, turn = part.frame.yaw;
  planSize(h);
  const s = Math.min((bigCanvas.width - 40) / (x1 - x0), (h - 70) / (z1 - z0), 40);
  const [cx, cz] = part.frame.world((x0 + x1) / 2, (z0 + z1) / 2);
  drawPlan(big, [[level, part.frame]], level.z + part.y, cx, cz, s, bigCanvas.width, h, true, turn);
  big.fillStyle = '#16303f';
  big.textAlign = 'left';
  big.font = 'bold 15px system-ui';
  big.fillText(`${named(part.title)}${part.levels.length > 1 ? ` · ${t('level.n', { n: i + 1 })}` : ''}`, 20, 20);
}

const PLAN_W = 1200;      // px: the canvas of a plan
function planSize(h) {
  if (bigCanvas.width !== PLAN_W || bigCanvas.height !== h) { bigCanvas.width = PLAN_W; bigCanvas.height = h; }
}

const mapShops = () => SHOPS;
/** The vehicles for the maps: no wreck, and none with another player in it (a map never shows a single player). */
const mapMarks = () => vehicles.cars.filter((C) => C.st !== 2 && !C.seats.some((id) => id && id !== vehicles.me))
  .map((C) => ({ kind: C.kind ? 'btr' : 'car', x: C.pos.x, z: C.pos.z, yaw: 2 * Math.atan2(C.quat.y, C.quat.w) })).concat(game?.signals() ?? []);
const crowd = [];      // the living players for the world map (game.crowd)
const MINI = 432, MINI_PLAN = 240;      // px of the minimap: the ground outside, the plan of a house
const MINI_M = 60, MINI_CAR_M = 130;    // m from the middle of the minimap to its rim: on foot, in a car
let miniZ = null, miniHalf = MINI_M, miniTurn = false;      // the height for the marks of the ground outside; null = a plan stands there
const mapRatio = () => Math.min(2, devicePixelRatio || 1);
function sizeMini(px) { if (mini.canvas.width !== px) mini.canvas.width = mini.canvas.height = px; }
/** Each frame: the world map over the window, or each second frame the ground of the minimap. */
function drawMaps() {
  const me = { x: player.start.x, z: player.start.z, yaw }, ratio = mapRatio();
  worldMap.guide(camera, innerWidth, innerHeight, !mapOpen && (DEBUG || game.mode !== 'menu'));
  if (worldShown) {
    const w = Math.round(innerWidth * ratio), h = Math.round(innerHeight * ratio);
    if (bigCanvas.width !== w || bigCanvas.height !== h) { bigCanvas.width = w; bigCanvas.height = h; }
    worldMap.draw(big, innerWidth, innerHeight, me, game.crowd(crowd), mapMarks());
  } else if (miniZ !== null && opts.minimap && (miniTurn = !miniTurn)) {
    sizeMini(MINI);
    miniHalf += ((seat ? MINI_CAR_M : MINI_M) - miniHalf) * 0.06;
    worldMap.mini(mini, MINI, me, miniHalf, mapMarks(), ratio, (g, scale) => game.drawOnPlan(g, miniZ, scale));
  }
}
function updateMaps() {
  const x = player.start.x, z = player.start.z, feet = player.start.y - RADIUS;
  // in house 18, 14 or 20 or within 3 m of it: its level for the players and the items, and its plan under key M
  const at18 = rects18.some((b) => inRect(b, x, z, 3));
  const at14 = inRect(bounds14, x, z, 3);
  const [x20, z20] = k20.local(x, z);
  const at20 = inRect(BOX16, x20, z20, 3);
  const level = levelAt(at20 ? feet - k20.y : feet), level18 = levelAt18(feet), level14 = levelAt14(x, z, feet);
  const lv = meta.levels[level === 'entry' ? 'F1' : level === 'RF' ? 'AT' : level], lv18 = meta.k18.levels[PLAN18[level18]], lv14 = meta.k14.levels[PLAN14[level14]];
  const inside = houseAt(x, z, feet), own = kvartal.level(x, z, feet), indoors = !!(inside || own);
  // in a house the minimap shows the rooms 11 m to each side, outside the ground of the world map (drawMaps)
  const plans = [];
  const kv = kvartal.level(x, z, feet, 3);
  if (indoors) {
    if (inRect(BOX16, x, z, 12)) plans.push([lv, null]);
    if (inRect(bounds18, x, z, 12)) plans.push([lv18, null]);
    if (inRect(bounds14, x, z, 12)) plans.push([lv14, null]);
    if (inRect(BOX16, x20, z20, 12)) plans.push([lv, k20]);
    const kvNear = kv ?? kvartal.level(x, z, feet, 12);
    if (kvNear) plans.push([kvNear.level, kvNear.part.frame]);
  }
  const planZ = kv ? kv.level.z + kv.part.y : at18 ? lv18.z : at14 ? lv14.z : at20 ? lv.z + k20.y : lv.z;
  miniZ = indoors ? null : planZ;
  if (indoors) {
    sizeMini(MINI_PLAN);
    drawPlan(mini, plans, planZ, x, z, 11, MINI_PLAN, MINI_PLAN, false);
  }
  worldShown = mapOpen && !indoors;
  sheetEl.classList.toggle('world', worldShown);
  if (!mapOpen || !indoors) return;
  const house = inside;
  if (own) drawKvartal(own);
  else {
    const in18 = house === '18', in14 = house === '14', in20 = house === '20';
    const h = in18 ? 520 : in14 ? 440 : 260;
    planSize(h);
    let caption, note = '';
    if (in18 || in14) {
      // House 18 alone, turned as sheet АР-3: the street doors of B1..B4 at the bottom, the wing B5 top left.
      // House 14 alone, with the same turn: the street doors at the bottom, S1 on the left, as from the street.
      const [x0, z0, x1, z1] = in18 ? bounds18 : bounds14, own = in18 ? lv18 : lv14;
      const s = Math.min((bigCanvas.width - 40) / (z1 - z0), (h - 70) / (x1 - x0));
      drawPlan(big, [[own, null]], own.z, (x0 + x1) / 2, (z0 + z1) / 2, s, bigCanvas.width, h, true, -Math.PI / 2);
      if (in18) {
        caption = t('map.turned', { where: `${spot('house', { n: 18 })} · ${levelName(level18)}` });
        note = t('map.note18');
      } else {
        caption = t('map.turned', { where: `${spot('house', { n: 14 })} · ${levelName(level14)}` });
        note = t('map.note14');
      }
    } else {
      // house 16, or house 20 alone in its own frame: the same plan
      const s = (bigCanvas.width - 40) / 64;
      const [cx, cz] = in20 ? k20.world(32, 4.9) : [32, 4.9];
      drawPlan(big, [[lv, in20 ? k20 : null]], in20 ? lv.z + k20.y : lv.z, cx, cz, s, bigCanvas.width, h, true, in20 ? k20.yaw : 0);
      caption = t('map.top', { where: `${in20 ? `${spot('house', { n: 20 })} · ` : ''}${levelName(level)}` });
    }
    big.fillStyle = '#16303f';
    big.font = 'bold 15px system-ui';
    big.textAlign = 'left';
    big.fillText(caption, 20, 20);
    if (note) {
      big.font = '13px system-ui';
      big.fillText(note, 20, 38);
    }
  }
}

// ---------------------------------------------------------------- loop
let last = performance.now();
let hudTimer = 0;
// FPS (frames counted over 0.5 s of real time) and the round trip to the server, bottom right
const perfEl = $('perf');
let perfFrames = 0, perfStart = performance.now();
function updatePerf(now) {
  perfFrames++;
  if (now - perfStart < 500) return;
  const fps = Math.round(perfFrames * 1000 / (now - perfStart));
  perfFrames = 0;
  perfStart = now;
  const ping = game?.ping;
  if (opts.perf) perfEl.textContent = `FPS ${fps} · PING ${ping == null ? '—' : t('perf.ms', { n: Math.round(ping) })} · 3D ${Math.round(autumn.scale * 100)}%`;
  const gpu = res.state().gpuMs;
  menu.meter(game ? fps : null, game ? (gpu > 0 ? gpu : 1000 / fps) : null);
}
const _ray = new THREE.Ray(), _shake = new THREE.Vector3();
const DOWN_EYE = 0.5;       // m: the eye of a thrown player is this much lower
function syncCamera(dt = 0) {
  if (game?.deathView()) { board = alight = null; return; }
  if (seat) { seatCamera(dt); return; }
  moveEye(dt);
  moveLean(dt);
  movePeek(dt);
  camera.position.copy(player.start).add(lean);
  camera.position.x += Math.cos(yaw) * PEEK_SIDE * peek;
  camera.position.z -= Math.sin(yaw) * PEEK_SIDE * peek;
  camera.position.y += eyeH - RADIUS - PEEK_DROP * Math.abs(peek);
  camera.position.add(destruction.shake(_shake));
  // visual only: the punch of a hit (yaw/pitch stay as aimed)
  const off = game?.viewOffset();
  if (off) {
    // a thrown player lies on the side; he gets up in 0.6 s
    downE = THREE.MathUtils.clamp(downE + (thrown && game.alive ? dt / 0.2 : -dt / 0.6), 0, 1);
    const down = downE * downE * (3 - 2 * downE);
    camera.position.y -= Math.min(DOWN_EYE * down, Math.max(0, eyeH - 0.3));
    camera.rotation.set(pitch + off.pitch, yaw + off.yaw, down - PEEK_ROLL * peek);
  } else camera.rotation.set(pitch, yaw, -PEEK_ROLL * peek);
  if (alight) moveAlight(dt);
}
function frame(now = performance.now()) {
  const dt = Math.min(0.05, (now - last) / 1000);
  last = now;
  updatePerf(now);
  if (lost) return;
  // The loading panel is DOM. Drawing each partially assembled scene compiles
  // programs for temporary material and light combinations before warmUp().
  // While the shader queue runs before the start, a frame would wait for its programs.
  if ((loading && !game) || warming) {
    requestAnimationFrame(frame);
    return;
  }
  advance(dt, now);
  if (worldShown) place(dt);      // the world map covers the window: no 3D picture under it
  else {
    res.begin();
    place(dt);
    autumn.render();
    res.end();
  }
  requestAnimationFrame(frame);
}
// All steps of a frame before the draw.
function advance(dt, now) {
  if (meta && game) {
    const active = document.pointerLockElement === document.body || DEBUG;
    destruction.update(dt);
    if (garages.update(dt)) {      // a gate flies
      renderer.shadowMap.needsUpdate = true;
      occlusion.hold();
    }
    if (thrown) moveThrown(dt);      // also in the pause and after the death
    else if (vault) moveVault(dt);
    else if (active) {
      if ((prone || mount) && game.mode === 'play' && !game.alive) endProne();
      const sub = 5;
      if (game.mode === 'spec') fly(dt);
      else if (seat) driveControls(true);
      else if (game.mode !== 'play' || game.alive) {
        for (let i = 0; i < sub; i++) {
          if (mount) holdMount(dt / sub);
          else controls(dt / sub);
          step(dt / sub);
        }
        walk(_feet.set(player.start.x, player.start.y - RADIUS, player.start.z), dt, crouched || prone, onFloor, onLadder);
      }
    }
    // the steps below run also in the pause: doors, players and shots come from the network
    animateDoors(dt);
    curtains.update(dt);
    // a drape that moves shows what was behind it, as a door
    for (const c of curtains.moving) if (c.cast && c.pos.distanceToSquared(camera.position) < 900) occlusion.hold();
    props.update(dt);
    trees.update(dt);
    treeFall.update(dt);
    town.update(dt);
    detail?.update(dt);
    things.update(dt);
    roadLamps.update(dt);
    reeds.update(dt);
    falls.update(dt);
    pond.update(dt);
    if (seat && !active) driveControls(false);
    physics.step(dt);
    // the cars after the physics: their drawn poses; the own seat moves with its car
    vehicles.update(dt, game.serverTime(now / 1000));
    if (seat) placeSeated();
    rideDeck();
    glass.update(dt);
    fx.update(dt);
    syncCamera(dt);
    breathe(dt);
    audio.update();
    autumn.update(dt);
    runEnvMenu();
    const env = autumn.state();
    audio.weather(env.rain, env.wet);
    ambience.update(dt, env);
    beacon.update(dt, env.day);
    if (active && canAct() && !seat) { updateAim(); showActs(); }
    else {
      atWindow = null;
      hud.acts([]);
      aimed = aimedSwitch = aimedCurtain = null;
      hud.hint(null);
    }
    inventory.update(dt);
    shops.update(dt);
    shopView.update();
    game.update(dt, now / 1000, active);
    lods.update(dt);
    lights.update(dt, game.casters(), yaw + pitch);
    const chargeHint = active ? game.chargeHint() ?? game.quests.hint() : null;
    if (chargeHint) hud.hint('KeyE', chargeHint.parts, chargeHint.text);
    hud.showHint();
    hudTimer -= dt;
    if (hudTimer <= 0) { updateHud(); updateMaps(); hudTimer = 0.1; }
    drawMaps();
    cullTimer -= dt;
    if (cullTimer <= 0) {
      // The node of a door far away is not visible: its glass is not drawn (the leaf is in a batch), and a bullet
      // does not stop at it. Facade doors stay.
      for (const d of doors) {
        d.node.visible = d.kind === 'entrance' || d.kind === 'basement' || d.kind === 'refuse' || d.kind === 'balcony' || d.kind === 'gate' || d.kind === 'garage' || d.kind === 'lift' || d.at.distanceToSquared(camera.position) < 45 * 45;
      }
      // the small parts of the far houses
      const k = gfx.lod ? 1 / zoom() : 0;      // 0 = all parts are drawn
      for (const d of doors) {
        const far = isFar(d.at.distanceTo(camera.position) * k, d.far);
        if (far !== d.far) { d.far = far; placeDoor(d); }
      }
      _eyeIn.clear();
      for (const s of smallParts) {
        const parent = s.batch.parent;
        let e = _eyeIn.get(parent);
        if (!e) _eyeIn.set(parent, e = parent.worldToLocal(camera.position.clone()));
        const far = isFar(s.box.distanceToPoint(e) * k, s.hidden, s.far);
        if (far !== s.hidden) { s.hidden = far; s.batch.setMatrixAt(s.id, far ? ZERO : s.rest); }
      }
      cullTimer = 0.5;
    }
    // last: the camera, the wall holes and the field of view of this frame are final (game.update)
    occlusion.update(dt);
  }
  if (!meta || !game) autumn.update(0);     // the clock of the sky runs also before the model is loaded
  const s = res.update(dt, now, (document.pointerLockElement === document.body || DEBUG) && !!game);
  if (s !== autumn.scale) autumn.setScale(s);
  autumn.setAim(game ? game.ads : 0, game ? game.scoped : false);
  scene.updateMatrixWorld();       // once: scope, world, arms and shadow passes use these matrices (scene.matrixWorldAutoUpdate = false)
}
// The plants and the water for the final camera of this frame; the map of the grass counts in the GPU time.
function place(dt) {
  if (!vertexLight || !game) return;
  vertexLight.update(dt);
  grass.update(vehicles.cars);
  trees.place();
  pond.levels(camera, gfx.lod ? zoom() : Infinity, renderer);
}

// The keys of the driver: throttle W, brake (and reverse) S, brake Space, steering A/D, handbrake left Shift, horn H.
function driveControls(on) {
  if (seat.s !== 0) return;
  const k = (code) => (on && keys[code] ? 1 : 0);
  vehicles.setControls(seat.c, { throttle: game.ambush.chokes ? 0 : k('KeyW'), brake: k('KeyS'), foot: k('Space'), steer: k('KeyA') - k('KeyD'), handbrake: k('ShiftLeft') });
  vehicles.setHorn(seat.c, !!k('KeyH'));
}

const _feet = new THREE.Vector3(), _view = { yaw: 0, pitch: 0, crouched: false, prone: false, mounted: false };
const _motion = { speed: 0, onFloor: true, crouched: false, prone: false, mounted: false, breath: false, dx: 0, dy: 0 };
let loading = null;
// The start needs the programs of what the player sees at the spawn: `warmUp` compiles them in small portions
// (shaderQueue.js), then a few frames draw the full turn and the carried weapons with the canvas hidden. The other
// programs (holes, broken glass, all guns, the houses with the interiors) follow while the game runs (`prepareRest`). A
// hidden tab draws no frames: the warm-up waits for the player to come back. Only the scripted checks of ?debug, also
// in a hidden tab, take a step after WARM_STEP s without a frame.
const WARM_TURN = 12;                      // frames of the full turn
const WARM_MAX = 10, WARM_STEP = 0.2;      // s: all frames at most; one frame
let warming = false;
async function warmUp() {
  const canvas = renderer.domElement;
  canvas.style.visibility = 'hidden';
  try {
    await warmEffects();
  } finally {
    warming = false;
    trees.warmEnd();
    town.warmEnd();
    reeds.warmEnd();
    falls.warmEnd();
    placePlayer(meta.spawn.x, meta.spawn.y, meta.spawn.z, Math.PI);
    pitch = 0;
    canvas.style.visibility = '';
    progress(1, 'load.done');
    game.warmEnd();
    // off in the warm-up: a box whose program is not ready would answer "no sample"
    occlusion.enabled = !NOCULL;
  }
}
async function warmEffects() {
  const { x, y, z } = meta.spawn, at = { x, feet: y, z };
  placePlayer(x, y, z, Math.PI);
  game.warmStart(at);
  trees.warm(at);
  town.warmStart(at);
  reeds.warm(at);
  falls.warm(at);
  game.warmFrame();
  // the steps of a frame without its draw: the plants, the lamps and the levels of detail have their place
  advance(1 / 60, performance.now());
  place(1 / 60);
  const list = [...queue.samples(scene, false), ...actors.samples()], casters = queue.shadows(list), n = list.length + casters.length;
  const show = (done) => progress(BUILT + (1 - BUILT) * done / n, 'load.shaders', { n: Math.floor(100 * done / n) });
  show(0);
  await queue.run(list, { size: 4, onProgress: (p) => show(p * list.length) });
  await queue.run(casters, { size: 4, shadow: true, onProgress: (p) => show(list.length + p * casters.length) });
  warming = false;
  const from = performance.now();
  for (let i = 0; (i < WARM_TURN || !game.warmDone) && performance.now() - from < 1000 * WARM_MAX; i++) {
    yaw = Math.PI + i * 2 * Math.PI / WARM_TURN;
    renderer.shadowMap.needsUpdate = true;
    game.warmFrame();
    await new Promise((done) => {
      requestAnimationFrame(done);
      if (DEBUG) setTimeout(done, WARM_STEP * 1000);
    });
  }
}

// The programs that the start does not need, one at a time while the game runs. A house takes its holes only when its
// programs are ready (destruction.js `markReady`).
const REST = { size: 1, gap: 250 };        // ms of rest after each program: the frames of the game go on
const SOON = { size: 1, gap: 0 };          // a hole waits
let restDone = false;
const withShadows = (list) => [...list, ...queue.shadows(list)];
const compileRest = (s, options, wrap = null) => queue.run([s], { ...options, wrap, shadow: !!s.k16aim });
// House `H` takes the holes that wait, and the garages lose the gates that were in them.
function takeHoles(H) {
  const holes = destruction.markReady(H.id);
  if (H.plan.key !== 'G') return;
  if (holes.some((h) => h.still)) garages.wreck();
  for (const h of holes) if (!h.still) garages.wreck(h.p, h.r);
}
// After a fault in `prepareRest`: nothing waits for its programs any more. A first use can stop the game for a moment.
function releaseRest() {
  if (detail) detail.drawable = detail.cutReady = true;
  for (const H of destruction.houses) {
    if (H.ready) continue;
    try {
      takeHoles(H);
    } catch (e) {
      console.error('holes', H.id, e);
    }
  }
  restDone = true;
}
// The grenades and the tent of the dealers (gear.glb): after the start, so that the first download stays short.
async function loadGear() {
  const [gltf, m] = await Promise.all([loadModel(gltfLoader, 'gear.glb'), fetch(asset('gear_meta.json')).then((r) => r.json())]);
  autumn.patch(gltf.scene);
  lights.patchTree(gltf.scene);
  gltf.scene.updateMatrixWorld(true);
  const node = (n) => gltf.scene.getObjectByName(n);
  return {
    root: gltf.scene,
    use() {
      shops.setModel(node('shop'), m);
      game.setGear({ f1: node('gr_f1'), rgd5: node('gr_rgd5'), rdg2: node('gr_rdg2') });
    },
  };
}
async function prepareRest() {
  await destruction.terrain.loadTextures();
  // in this order: the houses and the streets of the first tiles, the broken glass and the hidden things
  const parts = detail?.warmStart(), shards = new THREE.Group();
  shards.add(...glass.shardSamples());
  const jobs = [], gear = await loadGear().catch((e) => { console.error('gear', e); return null; });
  const btr = await btrFile.then(vehicles.dressBtr).catch((e) => { console.error('btr', e); return null; });
  if (btr) jobs.push({ list: withShadows(queue.samples(btr.root, true)), options: SOON, end: btr.use });
  if (gear) jobs.push({ list: withShadows(queue.samples(gear.root, true)), options: SOON, end: gear.use });
  if (detail) jobs.push({ list: withShadows(queue.samples(parts, true)), options: SOON, end: () => { detail.drawable = true; } });
  jobs.push({ list: withShadows([...queue.samples(shards, true), ...queue.samples(scene, true)]), options: REST, end: () => {} });

  // the houses with the hole cut: one that a hole waits for goes before all other work, then the nearest
  const all = [...queue.samples(scene, true, true), ...queue.samples(shards, true, true)];
  const left = new Map();      // house -> its samples; the ones of the shadow passes at the end
  for (const H of destruction.houses) {
    const cut = new Set(H.cutMats), list = [...all.filter((s) => cut.has(s.material)), ...H.fallSamples()];
    if (H.id === 0) list.push(destruction.terrain.surface);      // each crater waits for house 16
    left.set(H, withShadows(list));
    await pause();
  }
  const eye = new THREE.Vector3();
  const distance = (H) => H.toLocal(eye.copy(camera.position)) && Math.hypot(Math.max(H.plan.bounds[0] - eye.x, 0, eye.x - H.plan.bounds[2]), Math.max(H.plan.bounds[1] - eye.z, 0, eye.z - H.plan.bounds[3]));
  let H = null;
  while ((left.size || jobs.length) && !lost) {
    if (!H || !destruction.wanted(H)) H = [...left.keys()].find(destruction.wanted) ?? H;
    const soon = !!H && destruction.wanted(H), [job] = jobs;
    if (!soon && job) {
      const s = job.list.shift();
      if (s) await compileRest(s, job.options);
      else {
        job.end();
        jobs.shift();
      }
      continue;
    }
    H ??= [...left.keys()].reduce((a, b) => (distance(b) < distance(a) ? b : a));
    const s = left.get(H).shift();
    if (s) await compileRest(s, soon ? SOON : REST, (compile) => H.withCut(s.material, compile));
    if (left.get(H).length) continue;
    left.delete(H);
    takeHoles(H);
    H = null;
  }

  if (detail) {
    for (const s of queue.samples(parts, true, true)) await compileRest(s, REST, detail.withCut);
    detail.cutReady = true;
  }
  for (const s of withShadows(queue.samples(await game.shaderSamples(), true))) await compileRest(s, REST);
  restDone = true;
}

function loadWorld() {
  if (loading) return;
  localStorage.setItem(LOADING_KEY, '1');      // start.js: a loading that did not end
  loading = load().then(startWorld).catch((e) => {
    console.error(e);
    if (lost) return;
    localStorage.removeItem(LOADING_KEY);
    say(status, 'load.failed', { why: e.message });
    loading = null;       // the start panel returns: the next choice loads again
    enter = null;
    lock(false);
  });
}
async function startWorld() {
  placePlayer(meta.spawn.x, meta.spawn.y, meta.spawn.z, Math.PI);
  warming = true;
  game = setupGame({
    scene, camera, world, destruction, c4Models, doors, doorsOn, audio, onMode, onRebuild, meta, hud,
    place: (...at) => {
      thrown = null;
      endProne();
      placePlayer(...at);
      eyeH = eyeOf();      // the flight of the death ends in these eyes
      lean.set(0, 0, 0);
      pitch = 0;
    },
    actors, fx, glass, physics, loader: gltfLoader, trees, zoom, fpLayer: FP_LAYER, leafLayer: LEAF_LAYER, fpCamera, autumn, lights, curtains, velocity, lods,
    vehicles, garages, detail, things, treeFall, shops, enterSeat, exitSeat, seatState,
    shopView: () => shopView,
    boarding: () => !!(board || alight),
    // the crew of a BTR: the way of the guns (world yaw, pitch), the way of the camera, the field of view of the sight
    gunWay: () => _way,
    lookYaw: () => (btrSeat() ? crewYaw : yaw),
    sightFov: crewFov, sightZoom,
    windowAt: (feet, at) => windows?.find(feet, at) ?? null,
    throwOut, thrown: () => !!(thrown || vault), land: () => { thrown = null; },
    waterOver, keyDown: (code) => !!keys[code],
    // the start of an own shot: the eye of the seat in a car (also in the views from outside), else the camera
    shotOrigin: (out) => (seat ? vehicles.eye(seat.c, seat.s, seat.lean, out) : out.copy(camera.position)),
    // a car ran over the own player: the push of the server
    knock: (v) => {
      endMount();
      velocity.add(v);
      onFloor = false;
    },
    // recoil turns the view (rad)
    turn: (dYaw, dPitch) => {
      if (seat) { seatLook(dYaw, dPitch); return; }
      turnView(dYaw, dPitch);
    },
    // the own movement and the mouse turn of this frame: bob and sway of the first-person weapon
    motion: () => {
      _motion.speed = mount ? 0 : Math.hypot(velocity.x, velocity.z);
      _motion.mounted = !!mount;
      _motion.onFloor = onFloor;
      _motion.crouched = crouched;
      _motion.prone = prone;
      _motion.breath = !!(keys.ShiftLeft || keys.ShiftRight);
      _motion.dx = mouseDX;
      _motion.dy = mouseDY;
      mouseDX = mouseDY = 0;
      return _motion;
    },
    feet: () => _feet.set(player.start.x, player.start.y - RADIUS, player.start.z),
    ladderAt,
    view: () => {
      _view.yaw = yaw;
      _view.pitch = pitch;
      _view.crouched = crouched;
      _view.prone = prone;
      _view.ladder = onLadder && player.start.y - RADIUS > ladder.Z0 + 0.15 && player.start.y - RADIUS < ladder.Z1 - 0.5 ? ladder : null;
      _view.mounted = !!mount;
      _view.sill = mount ? mount.eye - MOUNT_EYE : undefined;
      _view.peek = peek;
      _view.swims = swims && !seat;
      _view.under = under;
      return _view;
    },
  });
  // a panel with the mouse pointer over the live picture
  const panelOpen = () => {
    releaseKeys();
    if (document.pointerLockElement) document.exitPointerLock();
    else if (!DEBUG) overlay.classList.add('hidden');
  };
  // back to the game; without the mouse lock (the browser can refuse it, or Esc) the pause panel shows
  const panelClosed = async (resume) => {
      if (document.pointerLockElement === document.body) return;
      if (resume) {
        try { await document.body.requestPointerLock(); } catch { /* the pause panel below */ }
      }
      if (document.pointerLockElement !== document.body && !DEBUG) {
        overlay.classList.remove('hidden');
        menu.show('menu');
      }
    };
  inventory = createInventory({
    game, actors, lights, audio, camera, fpLayer: FP_LAYER,
    canOpen: () => !seat && !game.wheelOpen && !shopView.isOpen && (game.mode === 'play' ? game.alive : DEBUG && game.mode === 'menu'),
    // the player stands while the inventory is open; it shows the mouse pointer
    onOpen: panelOpen,
    onClose: panelClosed,
  });
  shopView = createShopView({ game, audio, canOpen: () => !seat && !inventory.isOpen && canAct(), onOpen: panelOpen, onClose: panelClosed });
  applyGraphics();
  // the game runs without the warm-up (with the stops of the first uses): a fault in it must not stop the loading
  await warmUp().catch((e) => console.error('warm-up', e));
  if (lost) return;
  localStorage.removeItem(LOADING_KEY);
  prepareRest().catch((e) => {
    console.error('shaders', e);
    if (!lost) releaseRest();
  });
  town.startCity();
  if (DEBUG) {
    overlay.classList.add('hidden');
    // scripted play for automated checks: k16.place(x, feetY, z, yaw), k16.keys.KeyW = true, k16.state()
    window.k16 = {
      keys, doors, octree, world, destruction, player, THREE, velocity, collide, collideDoors, step, controls, renderer, scene, camera,
      fx, glass, physics, houses, curtains, kvartal, shadows, props, occlusion, lod: lods, beacon, res, trees, treeFall, grass, pond, town, townMeta, detail, things, doorsOn, doorMeshes, ambience, worldMap, garages,
      place: placePlayer,
      look: (y, p = 0) => { yaw = y; pitch = p; },
      vehicles: Object.assign(vehicles, {
        /** Seat `s` of car `c` (the seat wheel: online through the server, offline at once). */
        sit: (c, s) => game.sitIn(c, s),
        leave: () => game.leaveSeat(),
        view: (name) => { if (seat && VIEWS.includes(name)) { seat.view = lastView = name; game.refreshWeapon(); } },
        lean: (on) => { if (seat && !!on !== seat.lean) seatKey('KeyQ'); },
        /** The head in the seat: yaw against the car (rad, + = left), pitch. */
        look: (y, p = 0) => { seatYaw = y; seatPitch = p; if (btrSeat()) { crewYaw = vehicles.yaw(seat.c) + y; crewPitch = p; } },
        /** The mode of the camera of a BTR seat: `cabin`, `sight`, `tp`, `drone`. */
        mode: () => crewMode,
        /**
         * `seconds` of driving the own car (seat 0) with the controls `ctl` in steps of 1/60 s (also in a hidden
         * tab): [{ t, kmh, gear, x, y, z }] each 0.5 s.
         */
        run(seconds, ctl = {}) {
          if (!seat) return null;
          const out = [];
          const n = Math.round(seconds * 60);
          for (let i = 0; i <= n; i++) {
            vehicles.setControls(seat.c, { throttle: 0, brake: 0, foot: 0, steer: 0, handbrake: 0, ...ctl });
            if (i % 30 === 0) {
              const h = vehicles.hud(seat.c), p = vehicles.cars[seat.c].pos;
              out.push({ t: i / 60, kmh: +h.kmh.toFixed(1), gear: h.gear, x: +p.x.toFixed(2), y: +p.y.toFixed(2), z: +p.z.toFixed(2) });
            }
            if (i === n) break;
            town.update(1 / 60);
            physics.step(1 / 60);
            vehicles.update(1 / 60, Infinity);
            placeSeated();
            syncCamera(1 / 60);
          }
          vehicles.setControls(seat.c, { throttle: 0, brake: 0, foot: 0, steer: 0, handbrake: 0 });
          return out;
        },
      }),
      interact: () => { updateAim(); interact(); },
      map: showMap,
      // the programs; `pending` = 0 when the work in the background is done; `ready` = the houses that take holes
      shaders: () => ({ programs: renderer.info.programs.length, pending: queue.pending + (restDone ? 0 : 1), ready: destruction.houses.map((h) => h.ready) }),
      env: autumn,
      lights,
      audio,
      // multiplayer: nothing connects before join() or spectate(); tick() runs the game layer in a hidden tab
      game,
      join: (name, look = 0, access) => game.join(name, look, access),
      actors,
      test: game.test,
      spectate: () => game.spectate(),
      // the camera matrix is otherwise updated only when a frame is drawn: aim (interact, fire) uses it at once
      // the inventory: open(), close(), state(), set(gun, slot, module id), carry(slot, gun)
      inv: inventory, shops, shopView,
      prone: (on) => (on ? (lieDown(), prone) : getUp()),
      // the window in front of the player (windows.js); the jump through it; the gun on its sill
      windows,
      vault: startVault,
      mount: (on) => (on ? startMount() : (endMount(), true)),
      tick: (dt = 0.066) => { syncCamera(dt); camera.updateMatrixWorld(); game.update(dt, performance.now() / 1000, true); },
      state: () => ({ x: player.start.x, feet: player.start.y - RADIUS, z: player.start.z, yaw, pitch, v: velocity.toArray().map((v) => +v.toFixed(2)), onFloor, onLadder, crouched, prone, peek: +peek.toFixed(3), window: atWindow && { town: atWindow.town, i: atWindow.i, rest: atWindow.rest, land: atWindow.land }, vaulting: !!vault, mounted: !!mount, eye: camera.position.toArray(), swims, under, air: +air.toFixed(1), loc: locEl.textContent, house: aimedHouse, key: label('KeyE'), aimed: aimedCurtain ? 'curtain' : aimedSwitch ? 'switch' : aimedPanel ? (aimedPanel.meter < 0 ? 'panel' : `meter ${aimedPanel.meter}`) : aimed?.kind ?? null, hint: hud.hintText }),
      // calls and triangles of whole frames (all passes), and the frame time: medians of `n` frames. Keep the tab active.
      perf: async (n = 30) => {
        const info = renderer.info, calls = [], tris = [], ms = [];
        info.autoReset = false;
        for (let i = 0, t = performance.now(); i < n; i++) {
          info.reset();
          await new Promise(requestAnimationFrame);
          const now = performance.now();
          calls.push(info.render.calls); tris.push(info.render.triangles); ms.push(now - t);
          t = now;
        }
        info.autoReset = true;
        const mid = (a) => a.sort((x, y) => x - y)[a.length >> 1];
        return { calls: mid(calls), triangles: mid(tris), ms: +mid(ms).toFixed(2) };
      },
    };
  }
  camera.position.copy(player.end);
  camera.rotation.set(0, yaw, 0);
  updateHud();
  updateMaps();
  if (!enter) return;
  // a long load makes the click on the start panel too old for the mouse lock: then one more click starts the game
  if (navigator.userActivation?.isActive) runEnter();
  else {
    say(resumeBtn, 'menu.begin');
    resumeBtn.hidden = false;
    resumeBtn.focus();
  }
}
if (DEBUG) loadWorld();   // scripted checks use window.k16 without the start panel
frame();
