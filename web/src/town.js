import * as THREE from 'three';
import { asset } from './assets.js';
import { Backoff, HOST, tileFile } from './tiles.js';
import { loadModel } from './gltf.js';
import { TileCollision, TownCollision } from './townCollide.js';
import { withoutCity, withoutSite } from './citySide.js';
import { createCity } from './city.js';
import { t } from './i18n.js';
import { named } from './names.js';
import { groundOf } from './ground.js';

// The territory round the site (AGENTS.md section 2j): the fence polygon of the owner, the roads, railways, water,
// placeholder houses and trees of the map, in tiles of 256 m that stream round the player (townWorker.js decodes
// them off the main thread; at most one tile is integrated in a frame, within a budget of main-thread time), and a
// far layer (town_far.glb, always loaded: a 16 m ground, house boxes with windows that light at night, fence quads,
// tree lines) whose instance of a tile is hidden while the near tile is loaded. The materials come from
// town_parts.glb and are shared by all tiles (the tiles carry no textures).
//
// Collision: townCollide.js (destruction.js `world` joins it, physics.js gets it as a source). The town is not a
// house of houses.js: no holes, no lamps, no doors. The HUD gets the place (`loc`) and the address of the house the
// player looks at (`aim`).

const LOAD_R = 480, UNLOAD_R = 620, MAX_TILES = 40, INFLIGHT = 2, BUDGET_MS = 2.0, PLAN_TICK = 0.25, AHEAD = 1.5;
// the kinds of houses of the photos and of the map -> the texts `type.*`
const TYPES = { hangar: 'hangar', house: 'house', flats: 'flats', industrial: 'industrial', public: 'public', a: 'flats', h: 'house', g: 'garage', s: 'shed', i: 'industrial', p: 'public', r: 'shop', c: 'church' };
const PARTS = ['fence_panel', 'fence_pillar', 'sleeper', 'pole', 'sign', 'barrier'];
const _p = new THREE.Vector3(), _v = new THREE.Vector3(), _f = new THREE.Vector3(), _m = new THREE.Matrix4();
const _size = new THREE.Vector2();
const _hit = { tri: null }, _n = new THREE.Vector3();

// the schedule of the lit windows, shared by the panes of the near houses and the boxes of the far layer
const LIT_GLSL = /* glsl */ `
uniform float k16TownHour, k16TownDay, k16TownNight;
float k16TownHash(vec3 p) { p = fract(p * 0.1031 + vec3(0.1, 0.2, 0.3)); p += dot(p, p.yzx + 33.33); return fract((p.x + p.y) * p.z); }
// 0 or 1: the window (house bid, window wi, storey st) is lit now; h2 = the colour seed of the window
float k16TownLit(float bid, float wi, float st, out float h2) {
  float h = k16TownHash(vec3(bid, wi + 64.0 * st, k16TownDay));
  h2 = k16TownHash(vec3(bid + 7.0, wi + 64.0 * st, k16TownDay));
  float H = k16TownHour, on = 0.0;
  if (H > 16.5 + 1.5 * h2 && H < 22.0 + 2.5 * h) on = step(h, 0.62);
  else if (H >= 22.0 + 2.5 * h || H < 6.0) on = step(h, 0.07);
  else if (H >= 6.0 && H < 7.5 + h2) on = step(h, 0.40);
  return on * k16TownNight;
}
vec3 k16TownGlow(float h2) { return mix(vec3(1.0, 0.82, 0.54), vec3(0.87, 0.91, 1.0), step(0.8, h2)); }
`;

/**
 * @param {object} o
 * @param {THREE.Scene} o.scene
 * @param {THREE.WebGLRenderer} o.renderer
 * @param {THREE.PerspectiveCamera} o.camera
 * @param {object} o.townMeta          web/public/town_meta.json
 * @param {GLTFLoader} o.gltfLoader
 * @param {THREE.Object3D} o.k16Root     the loaded k16.glb: the materials whose textures the town materials share
 * @param {object} o.lights            lights.js: patch
 * @param {object} o.autumn            autumn.js: patch, state
 * @param {Promise<object>} o.parts     town_parts.glb (main.js: the quarter takes textures of it too)
 * @param {object} o.destruction       destruction.js: world.setTown, terrain
 * @param {object} o.physics           physics.js: addSource, refresh
 * @param {object} o.trees             trees.js: addSet, removeSet
 * @param {object} o.pond              pond.js: waterMaterial
 * @param {object} o.occlusion         occlusion.js: hold
 * @param {object} o.grass             grass.js: addTile, removeTile
 * @param {object} o.reeds             reeds.js: addTile, removeTile
 * @param {object} o.falls             falls.js: addTile, removeTile
 * @param {object | null} o.detail     detail.js: the detailed houses
 * @param {object} o.roadLamps         roadLamps.js: the light of the lamps at the measured roads
 * @param {object} o.things            things.js: the fences, gates, posts and signs that fall
 * @param {{ tiles: string[], bodies: number[] }} o.waters   water.json: the tiles with real waters (blender/detail_water.py), the
 *   places in `water` of town_meta.json that they replace
 * @param {() => THREE.Vector3} o.velocity   the velocity of the player (the look-ahead of the loading)
 */
export async function setupTown({ scene, renderer, camera, townMeta, gltfLoader, k16Root, lights, autumn, destruction, physics, trees, pond, occlusion, grass, reeds, falls, detail, things, waters: real, roadLamps, velocity, parts }) {
  const M = townMeta;
  const T = M.tiles, SITE = M.site;
  const houseOf = new Map([...M.houses].reverse().map((h) => [h.i, h]));      // the id in the tiles -> the house
  const built = new Set(M.built = T.built.map(([i, j]) => `${i},${j}`));
  const params = new URLSearchParams(location.search);
  const local = ['127.0.0.1', 'localhost'].includes(location.hostname);
  const base = params.get('town') ?? (local ? '/town' : HOST);
  const tileUrl = (i, j) => `${base}/${M.version}/t_${i}_${j}.glb`;
  const inSite = (x, z, pad = 0) => x >= SITE[0] - pad && x <= SITE[2] + pad && z >= SITE[1] - pad && z <= SITE[3] + pad;
  const realTiles = new Set(real.tiles), replaced = new Set(real.bodies);
  const terrain = destruction.terrain, world = destruction.world;

  // ---------------------------------------------------------------- the materials (town_parts.glb)
  const uniforms = { k16TownHour: { value: 12 }, k16TownDay: { value: 0 }, k16TownNight: { value: 0 }, k16WirePx: { value: 0.001 } };
  const partsGltf = await parts;
  const mats = {};
  const partGeo = {};
  const warmQuads = [];
  partsGltf.scene.traverse((o) => {
    if (!o.isMesh) return;
    for (const m of Array.isArray(o.material) ? o.material : [o.material]) mats[m.name] ??= m;
    // a part with several materials is a group named after the node, with one mesh per material
    const part = PARTS.includes(o.name) ? o.name : PARTS.includes(o.parent?.name) ? o.parent.name : null;
    if (part) (partGeo[part] ??= []).push(o);
    if (o.name.startsWith('warm_quad_')) warmQuads.push(o);
  });
  // the textures of k16.glb that town materials share (build_town.py SHARE: the GLB has 4 x 4 px stand-ins)
  const k16Mats = {};
  k16Root.traverse((o) => {
    if (!o.isMesh) return;
    for (const m of Array.isArray(o.material) ? o.material : [o.material]) k16Mats[m.name] ??= m;
  });
  for (const m of Object.values(mats)) {
    const src = k16Mats[m.userData.k16_share];
    if (!src) { if (m.userData.k16_share) console.warn('town: no source material', m.userData.k16_share); continue; }
    for (const k of ['map', 'normalMap', 'roughnessMap', 'metalnessMap']) if (m[k] && src[k]) m[k] = src[k];
    if (src.userData.k16_nr) m.userData.k16_nr = src.userData.k16_nr;
    m.normalScale.copy(src.normalScale);
  }
  const river = pond.waterMaterial();
  mats.k16_pond_water = river;
  // the lake (build_lake.py): its water, the paint of the boards, roofs and posts in the vertex colour
  const lake = mats.k16_lake_water = pond.lakeMaterial();
  // the rivers, streams, ditches and ponds with a real bed: the vertex colour has the depth and the velocity
  const flow = mats.k16_flow_water = pond.flowMaterial();
  for (const n of ['k16_lake_paint', 'k16_lake_roof', 'k16_lake_solid', 'k16_sands_concrete']) if (mats[n]) mats[n].vertexColors = true;
  if (mats.k16_lake_mesh) Object.assign(mats.k16_lake_mesh, { alphaTest: 0, transparent: true, side: THREE.DoubleSide });      // as k16_wt_mesh (main.js)
  const groundNames = ['k16_town_grass', 'k16_town_asphalt', 'k16_town_dirt', 'k16_town_pavement', 'k16_town_ballast', 'k16_lake_sand', 'k16_lake_bed', 'k16_lake_soil', 'k16_lake_gravel',
    'k16_sands_sand', 'k16_sands_turf', 'k16_sands_cliff', 'k16_sands_road'];
  for (const n of groundNames) if (mats[n]) mats[n].vertexColors = true;      // the soft verge of autumn.js (`Col`)
  for (const m of Object.values(mats)) {
    const tint = m.userData.k16_tint;
    if (tint) m.color.setRGB(tint[0], tint[1], tint[2], THREE.LinearSRGBColorSpace);
    for (const t of [m.map, m.normalMap, m.roughnessMap]) if (t) t.anisotropy = Math.min(8, renderer.capabilities.getMaxAnisotropy());
    if (m.transparent && m !== river && m !== flow) m.depthWrite = false;      // the city goes over the river by the depth of its surface (autumn.js cityQuad)
  }
  // the weather on the exterior materials: autumn.patch takes a tree of meshes
  {
    const g = new THREE.Group();
    for (const m of Object.values(mats)) {
      if (m === river || m === lake || m === flow) continue;
      const mesh = new THREE.Mesh(new THREE.BufferGeometry(), m);
      if (m.vertexColors) mesh.geometry.setAttribute('color', new THREE.Float32BufferAttribute([1, 1, 1], 3));
      g.add(mesh);
    }
    autumn.patch(g);
  }
  patchWindows(mats.k16_town_window, uniforms);
  patchWire(mats.k16_lake_wire, uniforms);
  patchFar(mats.k16_town_far, uniforms);
  patchLamp(mats.k16_town_lamp, uniforms);
  patchLamp(detail?.materials.k16_dt_st_lamp, uniforms);      // the lamps of the measured roads (detail_things.py)
  if (mats.k16_treeline) {
    const m = mats.k16_treeline;
    m.alphaTest = 0.5;
    m.transparent = false;
    m.depthWrite = true;
    m.side = THREE.DoubleSide;
  }
  if (mats.k16_town_window) Object.assign(mats.k16_town_window, { transparent: true, depthWrite: false, forceSinglePass: true });      // flat: one pass, three.js looks for the program again at each pass
  for (const m of Object.values(mats)) lights.patch(m, false, true);
  // the craters: the ground, what is painted on it, the weeds
  const digs = new Set();
  for (const m of [...Object.values(mats), ...Object.values(detail?.materials ?? {})]) {
    const weeds = m.name === 'k16_dt_st_shrub';
    if (groundOf(m.name) === undefined && m.name !== 'k16_dt_decal' && !weeds) continue;
    terrain.patchGround(m, weeds ? 1.2 : undefined);
    digs.add(m);
  }

  // ---------------------------------------------------------------- the far layer (town_far.glb)
  const farGltf = await loadModel(gltfLoader, 'town_far.glb');
  const farBatches = new Map();        // material name -> { batch, geoIds }
  const farOf = new Map();             // "i,j" -> [{ batch, id }]
  {
    const groups = new Map();
    farGltf.scene.updateMatrixWorld(true);
    farGltf.scene.traverse((o) => {
      if (!o.isMesh) return;
      let list = groups.get(o.material.name);
      if (!list) groups.set(o.material.name, list = []);
      list.push(o);
    });
    for (const [name, list] of groups) {
      const mat = mats[name] ?? list[0].material;
      let v = 0, ix = 0;
      for (const o of list) {      // the other bank belongs to the city (citySide.js), the wood in front of it goes
        const ix = o.geometry.index;
        if (ix) o.geometry.setIndex(new THREE.BufferAttribute(withoutCity(o.geometry.attributes.position.array, ix.array, { k16_treeline: 'wood', k16_town_fence_far: 'fence' }[name]), 1));
      }
      if (name === 'k16_treeline') {
        for (const o of list) o.geometry.setIndex(new THREE.BufferAttribute(withoutSite(o.geometry.attributes.position.array, o.geometry.index.array, SITE), 1));
        list.splice(0, list.length, ...list.filter((o) => o.geometry.index.count));
      }
      for (const o of list) { v += o.geometry.attributes.position.count; ix += o.geometry.index ? o.geometry.index.count : o.geometry.attributes.position.count; }
      const batch = new THREE.BatchedMesh(list.length, v, ix, mat);
      batch.name = `town_far_${name}`;
      batch.userData.k16static = true;
      batch.castShadow = name !== 'k16_treeline';
      batch.receiveShadow = true;
      batch.frustumCulled = false;
      batch.sortObjects = false;
      for (const o of list) {
        const g = o.geometry;
        if (!g.attributes.normal) g.computeVertexNormals();      // the file has no normals (build_town.py far_layer)
        if (mat.vertexColors && !g.attributes.color) g.setAttribute('color', new THREE.Float32BufferAttribute(new Float32Array(g.attributes.position.count * 3).fill(1), 3));
        const gid = batch.addGeometry(g);
        const id = batch.addInstance(gid);
        batch.setMatrixAt(id, o.matrixWorld);
        // a multi-material object comes as a group named after the node with meshes named mesh_<n>_<i> (gltfpack
        // keeps the node names, not the mesh names)
        const nm = o.name.startsWith('far_') ? o.name : o.parent?.name ?? '';
        const m = /^far_(?:ground|houses|fence|treeline)_(\d+)_(\d+)$/.exec(nm);
        if (!m) console.warn('town: far object without a tile', o.name, nm);
        const tk = m ? `${m[1]},${m[2]}` : '';
        let arr = farOf.get(tk);
        if (!arr) farOf.set(tk, arr = []);
        arr.push({ batch, id });
      }
      batch.computeBoundingSphere();
      scene.add(batch);
      farBatches.set(name, { batch });
    }
  }
  let city = null;                 // the other bank of the river (`startCity`)

  let farHidden = 0;
  function showFar(key, on) {
    for (const { batch, id } of farOf.get(key) ?? []) batch.setVisibleAt(id, on);
    farHidden += on ? -1 : 1;
  }

  // ---------------------------------------------------------------- the workers
  const nWorkers = (navigator.hardwareConcurrency ?? 8) < 6 ? 1 : 2;
  const workers = [];
  const loading = new Map();       // key -> { id, worker, i, j }
  const done = [];                 // results waiting for integration
  let nextId = 0;
  const asked = new Map();         // id -> the answer of a chunk of detail.js
  for (let w = 0; w < nWorkers; w++) {
    const worker = new Worker(new URL('./townWorker.js', import.meta.url), { type: 'module' });
    worker.onmessage = ({ data }) => {
      const chunk = asked.get(data.id);
      if (chunk) { asked.delete(data.id); chunk(data); return; }
      const key = `${data.i},${data.j}`;
      const l = loading.get(key);
      if (!l || l.id !== data.id) return;
      loading.delete(key);
      const fault = data.op === 'error' ? `tile ${key}: ${data.error}` : data.missing;
      if (fault && !down) console.warn(`town: ${fault}. The next tries come after longer and longer waits.`);
      down = Boolean(fault);
      if (data.op === 'error') { if (!l.again) wait(failed, key); return; }
      if (failed.delete(key) || (l.again && !fault)) Backoff.retryNow();       // the host is there again: the others need not wait
      if (fault) wait(simple, key); else simple.delete(key);
      if (!(l.again && fault)) done.push(data);
    };
    workers.push(worker);
  }
  const failed = new Map();        // key -> Backoff: the tile did not arrive (a fault of the network or the host)
  const simple = new Map();        // key -> Backoff: the tile stands without its detailed houses or waters
  let down = false;                // the last answer was a fault: one line in the console for one outage
  const wait = (map, key) => { if (!map.has(key)) map.set(key, new Backoff()); map.get(key).fail(performance.now()); };
  addEventListener('online', Backoff.retryNow);
  const tiles = new Map();         // key -> { i, j, meshes, inst, tc, grid, key }
  const collision = new TownCollision(T);
  world.setTown(collision);
  collision.dug = world.groundParts;
  // no crater under a house (the site has its own rules)
  terrain.addBlocks(M.houses.filter((h) => !h.gone && !inSite(h.c[0], h.c[1])).map((h) => h.p.map((v) => v / 10)));
  detail?.attach({
    collision,
    /** The interior `url` of a house, decoded by a worker; `then` gets its answer. Returns a function that cancels it. */
    fetchChunk(msg, then) {
      const id = ++nextId, worker = workers[id % workers.length];
      asked.set(id, then);
      worker.postMessage({ op: 'chunk', id, ...msg });
      return () => { if (asked.delete(id)) worker.postMessage({ op: 'cancel', id }); };
    },
  });
  physics.addSource((box, out) => collision.rapier(box, out));

  // ---------------------------------------------------------------- planning
  let planTimer = 0;
  const wanted = new Map();        // key -> priority (lower first)
  const rectOf = (i, j) => [T.x0 + T.size * i, T.z0 + T.size * j, T.x0 + T.size * (i + 1), T.z0 + T.size * (j + 1)];
  const rectDist = (r, x, z) => Math.hypot(Math.max(r[0] - x, 0, x - r[2]), Math.max(r[1] - z, 0, z - r[3]));
  function plan() {
    wanted.clear();
    const p = camera.position;
    const v = velocity();
    _v.set(v.x, 0, v.z).multiplyScalar(AHEAD);
    if (_v.length() > 15) _v.setLength(15);
    const qx = p.x + _v.x, qz = p.z + _v.z;
    camera.getWorldDirection(_f);
    const ci = Math.floor((p.x - T.x0) / T.size), cj = Math.floor((p.z - T.z0) / T.size);
    const i0 = Math.floor((qx - LOAD_R - T.x0) / T.size), i1 = Math.floor((qx + LOAD_R - T.x0) / T.size);
    const j0 = Math.floor((qz - LOAD_R - T.z0) / T.size), j1 = Math.floor((qz + LOAD_R - T.z0) / T.size);
    for (let i = Math.max(0, i0); i <= Math.min(T.cols - 1, i1); i++) {
      for (let j = Math.max(0, j0); j <= Math.min(T.rows - 1, j1); j++) {
        const key = `${i},${j}`;
        if (!built.has(key)) continue;
        const r = rectOf(i, j);
        const d = rectDist(r, qx, qz);
        if (d > LOAD_R) continue;
        let prio = d;
        const cx = (r[0] + r[2]) / 2 - p.x, cz = (r[1] + r[3]) / 2 - p.z, cl = Math.hypot(cx, cz) || 1;
        if ((cx * _f.x + cz * _f.z) / cl > 0.5) prio -= 128;
        if (Math.abs(i - ci) <= 1 && Math.abs(j - cj) <= 1) prio = -10000;
        wanted.set(key, prio);
      }
    }
    // cancel the loads that left the wanted set
    for (const [key, l] of loading) {
      if (wanted.has(key)) continue;
      l.worker.postMessage({ op: 'cancel', id: l.id });
      loading.delete(key);
    }
    // start the loads, the highest priority first
    const now = performance.now(), order = [...wanted].filter(([key]) => !tiles.has(key) && (failed.get(key)?.ready(now) ?? true) && !loading.has(key) && !done.some((d) => `${d.i},${d.j}` === key)).sort((a, b) => a[1] - b[1]);
    // nothing else to do: a tile that stands with the simple houses tries again
    if (!order.length && !loading.size) {
      const again = [...simple].filter(([key, b]) => wanted.has(key) && tiles.has(key) && b.ready(now) && !done.some((d) => `${d.i},${d.j}` === key)).sort((a, b) => wanted.get(a[0]) - wanted.get(b[0]))[0];
      if (again) order.push(again);
    }
    let w = 0;
    for (const [key] of order) {
      if (loading.size >= INFLIGHT) break;
      const [i, j] = key.split(',').map(Number);
      const id = ++nextId;
      const worker = workers[w++ % workers.length];
      loading.set(key, { id, worker, i, j, again: tiles.has(key) });
      worker.postMessage({ op: 'load', id, i, j, url: tileUrl(i, j), tile: { x0: T.x0 + T.size * i, z0: T.z0 + T.size * j, size: T.size }, detail: detail?.tile(key) ?? null, water: realTiles.has(key) ? tileFile(`water/w_${i}_${j}.glb`) : null });
    }
  }

  // ---------------------------------------------------------------- integration
  let stall = 0;
  const tileRadius = T.size * Math.SQRT1_2 + 1;
  const spansOf = (rows) => rows.slice(1).map((b, i) => [rows[i][0], rows[i][2], b[0], b[2]]).filter(([ax, az, bx, bz]) => { const L = Math.hypot(bx - ax, bz - az); return L > 30 && L < 36; });      // detail_street.py `wires`
  function integrate(d) {
    const t0 = performance.now();
    const key = `${d.i},${d.j}`;
    const r = rectOf(d.i, d.j);
    const tile = { i: d.i, j: d.j, key, meshes: [], inst: [], tc: null, grid: null, triangles: 0, trees: 0, instances: 0 };
    const group = new THREE.Group();
    group.name = `tile_${key}`;
    group.userData.k16static = true;
    group.matrixAutoUpdate = false;
    for (const m of d.meshes) {
      if (m.name.startsWith('col__')) continue;
      const g = new THREE.BufferGeometry();
      g.setAttribute('position', new THREE.BufferAttribute(m.pos, 3));
      if (m.nor) g.setAttribute('normal', new THREE.BufferAttribute(m.nor, 3));
      if (m.uv) g.setAttribute('uv', new THREE.BufferAttribute(m.uv, 2));
      if (m.uv1) g.setAttribute('uv1', new THREE.BufferAttribute(m.uv1, 2));
      if (m.uv2) g.setAttribute('uv2', new THREE.BufferAttribute(m.uv2, 2));
      if (m.fid) g.setAttribute('_feature_id_0', new THREE.BufferAttribute(m.fid, 1));
      if (m.fid1) g.setAttribute('_feature_id_1', new THREE.BufferAttribute(m.fid1, 1));
      let mat = mats[m.material] ?? detail?.materials[m.material];
      if (m.name.startsWith('water__')) mat = { k16_lake_water: lake, k16_flow_water: flow }[m.material] ?? river;
      if (mat === lake) tile.lake = true;
      if (!mat) { console.warn('town: no material', m.material); continue; }
      if (mat.vertexColors) g.setAttribute('color', m.col ? new THREE.BufferAttribute(m.col, 3) : new THREE.Float32BufferAttribute(new Float32Array(m.pos.length).fill(1), 3));
      g.setIndex(new THREE.BufferAttribute(m.show ?? m.idx, 1));
      // Wires expand in the shader. Transparent draws use the original centre for depth sorting.
      g.boundingBox = m.box && !mat.transparent && !m.name.endsWith('_wires')
        ? new THREE.Box3(new THREE.Vector3().fromArray(m.box), new THREE.Vector3().fromArray(m.box, 3))
        : new THREE.Box3(new THREE.Vector3(r[0], -80, r[1]), new THREE.Vector3(r[2], 120, r[3]));
      g.boundingSphere = g.boundingBox.getBoundingSphere(new THREE.Sphere());     // no pass over the vertices
      const mesh = new THREE.Mesh(g, mat);
      mesh.name = m.name;
      mesh.matrixAutoUpdate = false;
      mesh.castShadow = !m.name.startsWith('glass__') && !m.name.startsWith('water__') && !m.name.startsWith('blind__') && !mat.transparent;
      mesh.receiveShadow = true;
      if (digs.has(mat) && mesh.castShadow) mesh.customDepthMaterial = terrain.groundDepth;
      mesh.userData.k16static = true;
      if (m.name.startsWith('glass__')) { mesh.renderOrder = 1; mesh.castShadow = false; }
      if (m.name.startsWith('water__')) { mesh.renderOrder = 1; }
      if (m.name.endsWith('_veil')) { mesh.renderOrder = 2; mesh.castShadow = false; }      // chain-link
      if (m.name.endsWith('_wires')) mesh.castShadow = false;
      group.add(mesh);
      tile.meshes.push(mesh);
      tile.triangles += m.idx.length / 3;
    }
    const ims = {};
    for (const part of PARTS) {
      const arr = d.inst[part];
      if (!arr || !arr.length || !partGeo[part]) continue;
      const n = arr.length / 16;
      tile.instances += n;
      for (const src of partGeo[part]) {
        const im = new THREE.InstancedMesh(src.geometry, mats[src.material.name] ?? src.material, n);
        im.name = `${part}_${key}`;
        im.instanceMatrix.array.set(arr);
        im.instanceMatrix.needsUpdate = true;
        im.matrixAutoUpdate = false;
        im.castShadow = im.receiveShadow = true;
        im.userData.k16static = true;
        im.frustumCulled = true;
        im.computeBoundingSphere();
        group.add(im);
        tile.inst.push(im);
        (ims[part] ??= []).push(im);
        tile.triangles += n * (src.geometry.index ? src.geometry.index.count / 3 : src.geometry.attributes.position.count / 3);
      }
    }
    scene.add(group);
    tile.group = group;
    const more = detail?.addTile(key, d.detail, group) ?? { inst: {}, ims: {}, srcs: {} };
    // the trees of the tile
    const rows = [];
    for (let k = 0; k < d.trees.length; k += 10) rows.push(Array.from(d.trees.subarray(k, k + 10)));
    tile.trees = rows.length;
    trees.addSet(key, rows);
    reeds.addTile(key, d.extras.reeds);
    falls.addTile(key, d.extras.falls);
    // the ground for the base height, the collision
    tile.grid = { x0: r[0], z0: r[1], cell: T.size / 128, nx: 129, nz: 129, h: d.hf, unit: 'm' };
    terrain.addGrid(tile.grid);
    grass.addTile(key, tile.meshes);
    if (d.water) tile.water = wetTile(d.meshes.filter((m) => m.material === 'k16_flow_water'), d.water.flow);
    tile.tc = new TileCollision(d, { x0: r[0], z0: r[1], size: T.size });
    collision.add(key, tile.tc);
    things.addTile(key, d.things, [{ inst: d.extras.inst, ims, srcs: partGeo }, more], tile.meshes.filter((m) => m.name.startsWith('deco__') && m.material.name === 'k16_dt_st_wire'),
      [...spansOf(d.extras.inst?.pole ?? []), ...(d.detail?.spans ?? [])]);
    roadLamps.addTile(key, d.detail?.inst);
    physics.refresh(_p.set((r[0] + r[2]) / 2, 0, (r[1] + r[3]) / 2), tileRadius + 100);
    showFar(key, false);
    tiles.set(key, tile);
    if (tile.lake) autumn.mirror(true);
    renderer.shadowMap.needsUpdate = true;
    occlusion.hold();
    stall = Math.max(stall, performance.now() - t0);
  }
  /** The things at the measured roads of the site (siteRoads.js): they stay, the site is no tile that goes away. */
  function addSite() {
    const id = ++nextId, x0 = SITE[0], z0 = SITE[1], tile = { x0, z0, size: Math.max(SITE[2] - x0, SITE[3] - z0) };
    asked.set(id, (d) => {
      if (d.op === 'error') { console.warn(`town: the roads of the site: ${d.error}`); return; }
      const group = new THREE.Group(), wires = [];
      group.name = 'site_roads';
      group.userData.k16static = true;
      for (const m of d.meshes) {
        if (m.name.startsWith('col__')) continue;
        const g = new THREE.BufferGeometry(), mat = detail.materials[m.material];
        g.setAttribute('position', new THREE.BufferAttribute(m.pos, 3));
        g.setAttribute('normal', new THREE.BufferAttribute(m.nor, 3));
        g.setAttribute('uv', new THREE.BufferAttribute(m.uv, 2));
        g.setAttribute('color', new THREE.BufferAttribute(m.col, 3));
        g.setIndex(new THREE.BufferAttribute(m.idx, 1));
        const mesh = new THREE.Mesh(g, mat);
        mesh.name = m.name;
        mesh.castShadow = mesh.receiveShadow = true;
        wires.push(mesh);
        group.add(mesh);
      }
      scene.add(group);
      const more = detail.addTile('site', d.detail, group);
      collision.add('site', new TileCollision(d, tile));
      things.addTile('site', d.things, [{ inst: undefined, ims: {}, srcs: {} }, more], wires, d.detail.spans ?? []);
      roadLamps.addTile('site', d.detail.inst);
      physics.refresh(_p.set((SITE[0] + SITE[2]) / 2, 0, (SITE[1] + SITE[3]) / 2), tile.size);
      renderer.shadowMap.needsUpdate = true;
    });
    workers[0].postMessage({ op: 'site', id, url: new URL(asset('site_roads.glb'), location.href).href, tile });
  }
  function unload(tile) {
    things.removeTile(tile.key);
    roadLamps.removeTile(tile.key);
    detail?.removeTile(tile.key);
    scene.remove(tile.group);
    grass.removeTile(tile.key);
    for (const mesh of tile.meshes) mesh.geometry.dispose();
    for (const im of tile.inst) im.dispose();
    trees.removeSet(tile.key);
    reeds.removeTile(tile.key);
    falls.removeTile(tile.key);
    terrain.removeGrid(tile.grid);
    collision.remove(tile.key);
    showFar(tile.key, true);
    tiles.delete(tile.key);
    if (tile.lake) autumn.mirror([...tiles.values()].some((t) => t.lake));
    renderer.shadowMap.needsUpdate = true;
    occlusion.hold();
  }

  // the rings of the water with their boxes (m)
  const waters = M.water.flatMap((w, at) => w.rings.map((ring) => {
    let x0 = Infinity, z0 = Infinity, x1 = -Infinity, z1 = -Infinity;
    for (let k = 0; k < ring.length; k += 2) { x0 = Math.min(x0, ring[k]); x1 = Math.max(x1, ring[k]); z0 = Math.min(z0, ring[k + 1]); z1 = Math.max(z1, ring[k + 1]); }
    return { w, ring, real: replaced.has(at), x0: x0 / 10, z0: z0 / 10, x1: x1 / 10, z1: z1 / 10 };
  }));
  const nearBox = (b, x, z, r) => x >= b.x0 - r && x <= b.x1 + r && z >= b.z0 - r && z <= b.z1 + r;

  return {
    addSite,
    update(dt) {
      const frameStart = performance.now();
      planTimer -= dt;
      if (planTimer <= 0) { planTimer = PLAN_TICK; plan(); }
      // integrate at most one tile a frame, within the budget
      // (the first ones wait for the programs of the detailed houses and streets that they bring)
      if (done.length && (!detail || detail.drawable) && performance.now() - frameStart < BUDGET_MS) {
        const d = done.shift();
        const key = `${d.i},${d.j}`;
        // a second load of a tile replaces it in one frame: the simple houses go, the detailed ones come
        if (wanted.has(key)) { if (tiles.has(key)) unload(tiles.get(key)); integrate(d); }
      }
      // unload: beyond UNLOAD_R, or the farthest when there are too many
      const p = camera.position;
      let farthest = null, fd = -1, n = 0;
      for (const t of tiles.values()) {
        n++;
        const d = rectDist(rectOf(t.i, t.j), p.x, p.z);
        if (d > fd) { fd = d; farthest = t; }
      }
      if (farthest && (fd > UNLOAD_R || n > MAX_TILES) && !wanted.has(farthest.key)) unload(farthest);
      else if (farthest && n > MAX_TILES) unload(farthest);
      // the uniforms of the lit windows and the lamp heads
      const env = autumn.state();
      uniforms.k16TownHour.value = env.hour;
      uniforms.k16TownDay.value = Math.floor(env.abs / 24);
      uniforms.k16TownNight.value = 1 - env.day;
      city?.update(dt, env, autumn.fog, 0.35);
      uniforms.k16WirePx.value = 2 * Math.tan(THREE.MathUtils.degToRad(camera.fov / 2)) / renderer.getDrawingBufferSize(_size).y;
    },
    /** The HUD text of a game point outside the site rectangle, or null inside it. */
    loc(x, z, feet) {
      if (inSite(x, z)) return null;
      const room = detail?.loc(x, z, feet);
      if (room) return `<b>${this.address(room.house)}</b>${room.name ? ` · ${named(room.name)}` : ''}`;
      if (!collision.solidAt(x, z) && !built.has(`${Math.floor((x - T.x0) / T.size)},${Math.floor((z - T.z0) / T.size)}`)) return `<b>${t('place.forest')}</b> · ${t('place.beyondFence')}`;
      const spot = (M.spots ?? []).find((s) => (s.x - x) ** 2 + (s.z - z) ** 2 < s.r * s.r);      // a place with a name of its own (build_sands.py)
      if (spot) return `<b>${named(spot.name)}</b> · ${named(spot.note)}`;
      let place = null, street = null, bestA = 150 * 150, bestS = 120 * 120;
      for (let k = 0; k < M.addrXZ.length; k++) {
        const [ax, az] = M.addrXZ[k];
        const d = (ax - x) ** 2 + (az - z) ** 2;
        if (d < bestA && M.addrPlace[k]) { bestA = d; place = M.addrPlace[k]; }
        if (d < bestS && M.addrStreet[k]) { bestS = d; street = M.addrStreet[k]; }
      }
      if (!place) {
        let best = 600 * 600;
        for (const pl of M.places) {
          const d = (pl.x - x) ** 2 + (pl.z - z) ** 2;
          if (d < best) { best = d; place = pl.name; }
        }
      }
      let html = `<b>${place ?? 'Kalkūnes pagasts'}</b>${street ? ` · ${street}` : ''}`;
      const h = nearHouse(x, z, 12);
      if (h && h.a >= 0) html += ` · ${t('place.nearHouse', { what: M.addr[h.a] })}`;
      if (fenceDist(x, z) < 6) html += ` · ${t('place.atFence')}`;
      const s = stream(x, z, 6), w = s && s.kind !== 'river' ? null : nearWater(x, z, 8);
      if (s) html += ` · ${s.name === 'Laucesa' ? t('place.laucesa') : s.name || t(s.kind === 'stream' ? 'place.stream' : 'place.ditch')}`;
      else if (w) html += ` · ${w.name === 'Daugava' ? t('place.daugava') : /ezers$/.test(w.name ?? '') ? t('place.lake', { name: w.name }) : t('place.water')}`;
      return html;
    },
    /** The address of the placeholder house that the ray meets within 80 m, else null. */
    aim(ray) {
      if (!collision.size) return null;
      _hit.tri = null;
      const d = world.rayDistance(ray, 80, _n, _hit);
      const t = _hit.tri;
      if (!t || d >= 80 || !(t.k16town >= 0)) return null;
      return this.address(t.k16town);
    },
    /** The address text of house `bid` (town_meta houses), or the type when it has none. */
    address(bid) {
      const h = houseOf.get(bid);
      if (!h) return null;
      if (h.a >= 0) return M.addr[h.a];
      const seen = detail?.houses.get(bid)?.def.kind;      // what the photo shows wins against the map
      return t(`type.${TYPES[seen] ?? TYPES[h.t] ?? 'building'}`);
    },
    /** The water of the river and the ponds of the territory over a point at the height `feet` (m). */
    waterDepth,
    stream,
    /** The tile under the point is loaded (collision ready), or the point is on the site. */
    ready(x, z) {
      return inSite(x, z) || collision.solidAt(x, z) || !built.has(`${Math.floor((x - T.x0) / T.size)},${Math.floor((z - T.z0) / T.size)}`);
    },
    /** The warm-up: one instance of each part and one quad of each material 3 m in front of `at`. */
    warmStart(at) {
      const g = new THREE.Group();
      g.name = 'town_warm';
      let n = 0;
      for (const part of PARTS) {
        for (const src of partGeo[part] ?? []) {
          const im = new THREE.InstancedMesh(src.geometry, mats[src.material.name] ?? src.material, 1);
          im.setMatrixAt(0, _m.makeTranslation(at.x + 3, at.feet, at.z + 3 + n * 0.5));
          im.castShadow = im.receiveShadow = true;
          g.add(im);
        }
        n++;
      }
      for (const q of warmQuads) {
        const mesh = new THREE.Mesh(q.geometry, mats[q.material.name] ?? q.material);
        if (mesh.material.vertexColors && !q.geometry.attributes.color) q.geometry.setAttribute('color', new THREE.Float32BufferAttribute(new Float32Array(q.geometry.attributes.position.count * 3).fill(1), 3));
        if (mesh.material.name === 'k16_pond_water') mesh.material = river;
        if (mesh.material.name === 'k16_lake_water') mesh.material = lake;
        mesh.position.set(at.x + 2, at.feet + 0.5, at.z + 3 + n++ * 0.3);
        mesh.castShadow = mesh.receiveShadow = true;
        g.add(mesh);
      }
      scene.add(g);
      g.updateMatrixWorld(true);
      this._warm = g;
    },
    warmEnd() {
      if (this._warm) scene.remove(this._warm);
      this._warm = null;
    },
    state() {
      let triangles = 0, instances = 0, nTrees = 0;
      for (const t of tiles.values()) { triangles += t.triangles; nTrees += t.trees; instances += t.instances; }
      const s = stall;
      stall = 0;
      return {
        loaded: tiles.size, loading: loading.size, wanted: wanted.size, pending: done.length, failed: [...failed.keys()].filter((k) => wanted.has(k)).length, simple: [...simple.keys()].filter((k) => tiles.has(k)).length,
        tiles: [...tiles.values()].map((t) => [t.i, t.j]), triangles, instances, trees: nTrees, stall: +s.toFixed(2), workers: workers.length,
        far: { instances: [...farOf.values()].reduce((a, b) => a + b.length, 0), hidden: farHidden, tiles: farOf.size, keys: [...farOf.keys()].filter((k) => !/^\d+,\d+$/.test(k)).slice(0, 5) }, hour: uniforms.k16TownHour.value, night: uniforms.k16TownNight.value, base,
      };
    },
    get city() { return city; },
    /** Loads the city on the other bank, when the game runs already. Without it (a fault of the download) the game goes on. */
    async startCity() {
      try { city = await createCity({ renderer, gltfLoader, autumn, lit: LIT_GLSL, windows: uniforms }); } catch (e) { console.warn(`city: ${e.message}`); }
    },
    get collision() { return collision; },
    get materials() { return mats; },
  };

  // ---------------------------------------------------------------- helpers of the HUD
  function nearHouse(x, z, r) {
    let best = null, bd = r;
    for (const h of M.houses) {
      if (h.gone) continue;      // later than 2011 (tools/town_meta_2011.py)
      const d = Math.hypot(h.c[0] - x, h.c[1] - z) - h.r;
      if (d > bd) continue;
      const dd = ringDist(h.p, x, z);
      if (dd < bd) { bd = dd; best = h; }
    }
    return best;
  }
  function ringDist(p, x, z) {
    let best = Infinity;
    const n = p.length / 2;
    for (let k = 0; k < n; k++) {
      const ax = p[2 * k] / 10, az = p[2 * k + 1] / 10, bx = p[(2 * k + 2) % p.length] / 10, bz = p[(2 * k + 3) % p.length] / 10;
      best = Math.min(best, segDist(x, z, ax, az, bx, bz));
    }
    return best;
  }
  function segDist(px, pz, ax, az, bx, bz) {
    const dx = bx - ax, dz = bz - az, l2 = dx * dx + dz * dz || 1e-9;
    const t = Math.max(0, Math.min(1, ((px - ax) * dx + (pz - az) * dz) / l2));
    return Math.hypot(px - ax - t * dx, pz - az - t * dz);
  }
  function fenceDist(x, z) {
    let best = Infinity;
    const f = M.fence;
    for (let k = 0; k < f.length; k++) {
      const [ax, az] = f[k], [bx, bz] = f[(k + 1) % f.length];
      best = Math.min(best, segDist(x, z, ax, az, bx, bz));
    }
    return best;
  }
  function nearWater(x, z, r) {
    for (const b of waters) if (nearBox(b, x, z, r) && (ringDist(b.ring, x, z) < r || inRing(b.ring, x, z))) return b.w;
    return null;
  }
  function tileAt(x, z) {
    return tiles.get(`${Math.floor((x - T.x0) / T.size)},${Math.floor((z - T.z0) / T.size)}`);
  }
  // how deep the height `feet` is in a water of the territory (m), 0 outside the water and above it. A tile with real
  // waters knows them from its water triangles, the others from the rings of the map
  function waterDepth(x, z, feet) {
    const wet = tileAt(x, z)?.water;
    let d = wet ? Math.max(0, wet.level(x, z) - feet) : 0;
    for (const b of waters) if (!(wet && b.real) && b.w.level - feet > d && nearBox(b, x, z, 0) && inRing(b.ring, x, z)) d = b.w.level - feet;
    return d;
  }
  /** The nearest running water within `r` m: { d, kind, name, v (m/s), x, y, z }, or null. */
  function stream(x, z, r) {
    let best = null, bd = r;
    for (const t of tiles.values()) {
      if (!t.water || rectDist(rectOf(t.i, t.j), x, z) > bd) continue;
      for (const s of t.water.flow) {
        const p = s.p;
        for (let k = 0; k + 7 < p.length; k += 4) {
          const dx = p[k + 4] - p[k], dz = p[k + 5] - p[k + 1];
          const u = Math.max(0, Math.min(1, ((x - p[k]) * dx + (z - p[k + 1]) * dz) / (dx * dx + dz * dz || 1)));
          const d = Math.hypot(p[k] + u * dx - x, p[k + 1] + u * dz - z);
          if (d >= bd) continue;
          bd = d;
          best = { d, kind: s.kind, name: s.name, v: p[k + 3], x: p[k] + u * dx, y: p[k + 2], z: p[k + 1] + u * dz };
        }
      }
    }
    return best;
  }
  function inRing(p, x, z) {
    let hit = false;
    const n = p.length / 2;
    for (let i = 0, j = n - 1; i < n; j = i++) {
      const ax = p[2 * i] / 10, az = p[2 * i + 1] / 10, bx = p[2 * j] / 10, bz = p[2 * j + 1] / 10;
      if ((az > z) !== (bz > z) && x < ax + (z - az) / (bz - az) * (bx - ax)) hit = !hit;
    }
    return hit;
  }
}

/** The waters of a tile: `level(x, z)` = the height of the surface over a point (-Infinity: dry), from the water triangles. */
function wetTile(meshes, flow) {
  const CELL = 4, cells = new Map();
  meshes.forEach((m) => {
    for (let t = 0; t < m.idx.length; t += 3) {
      const [a, b, c] = [m.idx[t] * 3, m.idx[t + 1] * 3, m.idx[t + 2] * 3], p = m.pos;
      for (let i = Math.floor(Math.min(p[a], p[b], p[c]) / CELL); i <= Math.floor(Math.max(p[a], p[b], p[c]) / CELL); i++) {
        for (let k = Math.floor(Math.min(p[a + 2], p[b + 2], p[c + 2]) / CELL); k <= Math.floor(Math.max(p[a + 2], p[b + 2], p[c + 2]) / CELL); k++) {
          const key = i * 65536 + k;
          let l = cells.get(key);
          if (!l) cells.set(key, l = []);
          l.push(p, a, b, c);
        }
      }
    }
  });
  return {
    flow,
    level(x, z) {
      const l = cells.get(Math.floor(x / CELL) * 65536 + Math.floor(z / CELL));
      if (!l) return -Infinity;
      for (let q = 0; q < l.length; q += 4) {
        const p = l[q], a = l[q + 1], b = l[q + 2], c = l[q + 3];
        const d = (p[b + 2] - p[c + 2]) * (p[a] - p[c]) + (p[c] - p[b]) * (p[a + 2] - p[c + 2]);
        if (Math.abs(d) < 1e-9) continue;
        const u = ((p[b + 2] - p[c + 2]) * (x - p[c]) + (p[c] - p[b]) * (z - p[c + 2])) / d;
        const v = ((p[c + 2] - p[a + 2]) * (x - p[c]) + (p[a] - p[c]) * (z - p[c + 2])) / d;
        if (u > -1e-6 && v > -1e-6 && u + v < 1.000001) return u * p[a + 1] + v * p[b + 1] + (1 - u - v) * p[c + 1];
      }
      return -Infinity;
    },
  };
}

// ---------------------------------------------------------------- the shader patches

/** The panes of the placeholder houses: lit at night by the schedule (`_feature_id_0` = house, `_feature_id_1` = window). */
function patchWindows(m, uniforms) {
  if (!m) return;
  const prev = m.onBeforeCompile;
  m.onBeforeCompile = (shader, r) => {
    prev.call(m, shader, r);
    Object.assign(shader.uniforms, uniforms);
    shader.vertexShader = 'attribute float _feature_id_0;\nattribute float _feature_id_1;\nvarying vec2 vK16TownId;\nvarying vec2 vK16TownUv;\n' + shader.vertexShader
      .replace('#include <begin_vertex>', '#include <begin_vertex>\nvK16TownId = vec2(_feature_id_0, _feature_id_1);\nvK16TownUv = uv;');
    shader.fragmentShader = LIT_GLSL + 'varying vec2 vK16TownId;\nvarying vec2 vK16TownUv;\n' + shader.fragmentShader
      .replace('#include <color_fragment>', /* glsl */ `#include <color_fragment>
      {
        float k16h2;
        float k16lit = k16TownLit(vK16TownId.x, mod(vK16TownId.y, 64.0), floor(vK16TownId.y / 64.0), k16h2);
        if (k16lit > 0.0) {
          diffuseColor.a = 0.92;
          diffuseColor.rgb = mix(diffuseColor.rgb, k16TownGlow(k16h2), 0.6);
        }
        vK16TownLit = k16lit * (0.55 + 0.45 * smoothstep(0.3, 0.75, vK16TownUv.y));
        vK16TownH2 = k16h2;
      }`)
      .replace('#include <emissivemap_fragment>', /* glsl */ `#include <emissivemap_fragment>
      totalEmissiveRadiance += k16TownGlow(vK16TownH2) * 2.5 * vK16TownLit;`)
      .replace('void main() {', 'float vK16TownLit = 0.0; float vK16TownH2 = 0.0;\nvoid main() {');
  };
  const prevKey = m.customProgramCacheKey();
  m.customProgramCacheKey = () => `${prevKey}|k16-town-window`;
  m.needsUpdate = true;
}

/** The house boxes of the far layer: the windows by rule from the uv (metres along the facade, metres up). */
function patchFar(m, uniforms) {
  if (!m) return;
  const prev = m.onBeforeCompile;
  m.onBeforeCompile = (shader, r) => {
    prev.call(m, shader, r);
    Object.assign(shader.uniforms, uniforms);
    shader.vertexShader = 'attribute float _feature_id_0;\nattribute vec2 uv1;\nattribute vec2 uv2;\nvarying vec4 vK16TownF;\nvarying vec2 vK16TownUv;\nvarying float vK16TownBid;\n' + shader.vertexShader
      .replace('#include <begin_vertex>', '#include <begin_vertex>\nvK16TownF = vec4(uv1, uv2);\nvK16TownUv = uv;\nvK16TownBid = _feature_id_0;');
    shader.fragmentShader = LIT_GLSL + 'varying vec4 vK16TownF;\nvarying vec2 vK16TownUv;\nvarying float vK16TownBid;\nfloat k16FarLit = 0.0; float k16FarH2 = 0.0;\n' + shader.fragmentShader
      .replace('#include <color_fragment>', /* glsl */ `#include <color_fragment>
      {
        float facade = vK16TownF.x, pitch = vK16TownF.y, storeyH = vK16TownF.z, levels = vK16TownF.w;
        if (pitch > 0.1 && storeyH > 0.1) {
          float bays = max(1.0, floor(facade / pitch + 0.5));
          float bw = facade / bays;
          float wi = floor(vK16TownUv.x / bw);
          float u = fract(vK16TownUv.x / bw);
          float st = floor((vK16TownUv.y - 0.3) / storeyH);
          float v = vK16TownUv.y - 0.3 - st * storeyH;
          if (st >= 0.0 && st < levels && u > 0.35 && u < 0.65 && v > 0.9 && v < 2.3) {
            float h2;
            float lit = k16TownLit(vK16TownBid, wi, st, h2);
            diffuseColor.rgb = lit > 0.0 ? k16TownGlow(h2) * 0.7 : vec3(0.227, 0.259, 0.275);
            k16FarLit = lit;
            k16FarH2 = h2;
          }
        }
      }`)
      .replace('#include <emissivemap_fragment>', /* glsl */ `#include <emissivemap_fragment>
      totalEmissiveRadiance += k16TownGlow(k16FarH2) * 2.0 * k16FarLit;`);
  };
  const prevKey = m.customProgramCacheKey();
  m.customProgramCacheKey = () => `${prevKey}|k16-town-far`;
  m.needsUpdate = true;
}

/** The wires (build_lake.py `wire`): a ribbon is at least one pixel wide; its normals point from the axis to the edge. */
function patchWire(m, uniforms) {
  if (!m) return;
  m.side = THREE.DoubleSide;
  m.onBeforeCompile = (shader) => {
    shader.uniforms.k16WirePx = uniforms.k16WirePx;
    shader.vertexShader = 'uniform float k16WirePx;\n' + shader.vertexShader
      .replace('#include <beginnormal_vertex>', 'vec3 objectNormal = vec3(0.0, 1.0, 0.0);')
      .replace('#include <begin_vertex>', `#include <begin_vertex>
        transformed += normal * max(0.0, 0.6 * k16WirePx * distance(cameraPosition, (modelMatrix * vec4(position, 1.0)).xyz) - 0.008);`);
  };
  m.customProgramCacheKey = () => 'k16-lake-wire';
}

/** The lamp heads of the poles: lit from 16:40 to 07:20 at night. */
function patchLamp(m, uniforms) {
  if (!m) return;
  const prev = m.onBeforeCompile;
  m.onBeforeCompile = (shader, r) => {
    prev.call(m, shader, r);
    Object.assign(shader.uniforms, uniforms);
    shader.fragmentShader = 'uniform float k16TownHour, k16TownNight;\n' + shader.fragmentShader
      .replace('#include <emissivemap_fragment>', /* glsl */ `#include <emissivemap_fragment>
      {
        float H = mod(k16TownHour, 24.0);
        float on = (H >= 16.6667 || H < 7.3333) ? 1.0 : 0.0;
        totalEmissiveRadiance += vec3(1.0, 0.945, 0.8) * 3.0 * on * k16TownNight;
      }`);
  };
  const prevKey = m.customProgramCacheKey();
  m.customProgramCacheKey = () => `${prevKey}|k16-town-lamp`;
  m.needsUpdate = true;
}
