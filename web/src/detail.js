import * as THREE from 'three';
import { Backoff, tileFile } from './tiles.js';
import { loadModel } from './gltf.js';
import { LAMP_KINDS } from './lights.js';
import { partOf } from './thingKinds.js';
import { TileCollision } from './townCollide.js';

// The detailed houses of the territory (AGENTS.md section 2s): houses modelled after Street View, with rooms, lamps,
// doors and holes, in place of the placeholder houses of a tile.
//
// Files: detail/d_<i>_<j>.glb = the facades, the windows and the street of a tile (townWorker.js merges it into the
// tile); detail/n_<house>_<chunk>.glb = one interior, loaded near the camera; detail_parts.glb = the materials with their
// textures, the door leaves and the props. detail.json tells which houses there are and how many rooms and panes each
// has: from it each room and each pane of the territory gets its number, the same as long as the page lives.
//
// The id of a house is its `id` in data/town/town.json: the feature id of the tiles and `i` in `houses` of
// town_meta.json. A house that is not there any more (a model of its own took its place) is left out.
//
// Numbers of the server (game/town.rs): house id x 1024 + part; the part is the index in `rooms` (its lamp and its
// switch), `panes` or `doors` of the house. The server keeps what players changed; the maps below have it also for the
// houses that are not loaded.
//
// Light: each room has one lamp. Two texels for each room (`rooms`) hold it: (place, power), (reflected light, sky).
// The materials of the inside take the light of the room of their surface from there, so it does not go through walls.
// The window backing of a house whose interior is not loaded glows from the same texels: outside and inside agree.
// lights.js makes real lights with shadows from the nearest lamps (`external`); the texel light fades out for them.

export const KEEP_BIT = 1 << 19;       // in `_feature_id_1`: the holes never cut this surface (townWorker.js)
const PART_BITS = 10;
const ROOM_W = 512, ROOM_H = 256;      // two texels for each room: 65536 rooms
const PANE_W = 512, PANE_H = 512;
const LOAD_R = 45, UNLOAD_R = 65, INFLIGHT = 2, CHUNK = 32;
const DOOR_FAR = 60;
const HOLE_MAX = 32, HOLE_FAR = 150;
const SLAB_CUT = 0.35;                 // a floor is cut only this far inside the sphere, as in destruction.js
const EDGE = 0.08;                     // the ragged edge of a hole, m
const REAL_REACH = 14;                 // as lights.js
const BOUNCE = 0.35;
const LEAF_LAYER = 28;                 // main.js: only rays see the leaves
const CEIL = 2.5;
const SKY_MIN = 0.16;                  // a hall without a window is dark by day, but the player still finds its doors
const SWITCH_R = 0.12, SWITCH_FAR = 1.6;
const LAMP_FAR = 40;

const hash = (...v) => {
  let h = 2166136261;
  for (const x of v) {
    h = Math.imul(h ^ (x | 0), 16777619);
    h ^= h >>> 13;
  }
  h = Math.imul(h ^ (h >>> 16), 2246822507);
  return ((h ^ (h >>> 13)) >>> 0) / 4294967296;
};

const CUT_GLSL = /* glsl */ `
uniform vec4 k16DtHoles[${HOLE_MAX}];
uniform int k16DtHoleN;
varying vec3 vK16DtPos;
varying float vK16DtNy;
flat varying float vK16DtId;
float k16DtH(vec3 p) { p = fract(p * 0.1031); p += dot(p, p.zyx + 31.32); return fract((p.x + p.y) * p.z); }
float k16DtN(vec3 p) {
  vec3 i = floor(p), f = fract(p);
  f = f * f * (3.0 - 2.0 * f);
  return mix(mix(mix(k16DtH(i), k16DtH(i + vec3(1,0,0)), f.x), mix(k16DtH(i + vec3(0,1,0)), k16DtH(i + vec3(1,1,0)), f.x), f.y),
    mix(mix(k16DtH(i + vec3(0,0,1)), k16DtH(i + vec3(1,0,1)), f.x), mix(k16DtH(i + vec3(0,1,1)), k16DtH(i + vec3(1,1,1)), f.x), f.y), f.z);
}
float k16DtSdf(vec3 p) {
  float d = 10.0;
  for (int i = 0; i < ${HOLE_MAX}; i++) {
    if (i >= k16DtHoleN) break;
    d = min(d, distance(p, k16DtHoles[i].xyz) - k16DtHoles[i].w);
  }
  return d;
}
`;

/** What detail_parts.glb cannot say of its material `m`. */
export function tuneMaterial(m, aniso) {
  const tint = m.userData.k16_tint;
  if (tint) m.color.setRGB(tint[0], tint[1], tint[2], THREE.LinearSRGBColorSpace);
  for (const t of [m.map, m.normalMap, m.roughnessMap]) if (t) t.anisotropy = aniso;
  m.vertexColors = true;
  if (m.name === 'k16_dt_decal') Object.assign(m, { transparent: true, depthWrite: false, forceSinglePass: true, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2 });
  if (m.name === 'k16_dt_rd_dirt') m.normalScale.set(0.45, 0.45);      // trodden earth: the wet light made waves of the gravel in the picture
  if (/^k16_dt_rd_(dirt|gravel|mud)$/.test(m.name)) Object.assign(m, { roughnessMap: null, roughness: 1 });      // dry sand has no blue shine of the sky far away
  if (m.name === 'k16_dt_rd_puddle') m.color.setRGB(4.6, 3.6, 2.6, THREE.LinearSRGBColorSpace);      // muddy water: the picture is that of a black hole
  if (m.name === 'k16_dt_glass') Object.assign(m, { transparent: true, depthWrite: false, side: THREE.DoubleSide });
  if (m.name === 'k16_dt_st_film') Object.assign(m, { transparent: true, depthWrite: false, forceSinglePass: true, side: THREE.DoubleSide });
  if (m.name === 'k16_dt_st_mesh') {
    Object.assign(m, { alphaTest: 0.4, transparent: false, side: THREE.DoubleSide });
    m.userData.seeThrough = true;      // a shot goes through the wire mesh of a gate (game.js)
  }
  return m;
}

/**
 * @param {object} o
 * @param {THREE.Scene} o.scene
 * @param {THREE.WebGLRenderer} o.renderer
 * @param {THREE.PerspectiveCamera} o.camera
 * @param {Promise<object>} o.partsFile   detail_parts.glb
 * @param {object} o.catalog         web/public/detail.json
 * @param {object[]} o.townHouses    `houses` of town_meta.json
 * @param {THREE.Object3D} o.fixtures   the scene of lights.glb
 * @param {object} o.lights          lights.js: patch, setExternal
 * @param {object} o.destruction     destruction.js: world.setDetail, debris
 * @param {object} o.physics, o.autumn, o.audio, o.fx, o.occlusion
 * @param {object} o.things          things.js: leaf (the geometry of a leaf of a gate)
 */
export async function setupDetail({ scene, renderer, camera, partsFile, catalog, townHouses, fixtures, lights, destruction, physics, autumn, audio, fx, occlusion, things }) {
  // ---------------------------------------------------------------- the numbers of the rooms and the panes
  const placeholder = new Map(townHouses.map((h) => [h.i, h]));
  const bases = new Map();         // house -> [first room, first pane]
  {
    let r = 0, p = 0;
    for (const [id, [nr, np]] of Object.entries(catalog.houses)) {
      if (!placeholder.has(Number(id))) { console.warn(`detail: house ${id} is not in the tiles any more`); continue; }
      bases.set(Number(id), [r, p]);
      r += nr;
      p += np;
    }
    if (r > ROOM_W * ROOM_H / 2 || p > PANE_W * PANE_H) throw new Error(`detail.json: ${r} rooms, ${p} panes: the state textures are too small`);
  }
  const circles = [...bases.keys()].map((id) => { const { c, r } = placeholder.get(id); return { x: c[0], z: c[1], r }; });

  const roomData = new Float32Array(ROOM_W * ROOM_H * 4);
  for (let i = 7; i < roomData.length; i += 8) roomData[i] = 0.2;
  const roomTex = new THREE.DataTexture(roomData, ROOM_W, ROOM_H, THREE.RGBAFormat, THREE.FloatType);
  const paneData = new Uint8Array(PANE_W * PANE_H);
  const paneTex = new THREE.DataTexture(paneData, PANE_W, PANE_H, THREE.RedFormat, THREE.UnsignedByteType);
  for (const t of [roomTex, paneTex]) {
    t.minFilter = t.magFilter = THREE.NearestFilter;
    t.needsUpdate = true;
  }
  const holeU = Array.from({ length: HOLE_MAX }, () => new THREE.Vector4(0, -1000, 0, 0));
  const uniforms = { k16DtRooms: { value: roomTex }, k16DtPanes: { value: paneTex }, k16DtHoles: { value: holeU }, k16DtHoleN: { value: 0 } };

  // ---------------------------------------------------------------- what players changed (also in houses not loaded)
  const doorState = new Map(), swState = new Map(), brokenPanes = new Set(), brokenLamps = new Set();
  let holes = [];                  // [x, y, z, r], the oldest first, as the server has them
  let active = [];                 // the holes that reach a detailed house
  let holeGen = 0;
  const reaches = ([x, , z, r]) => circles.some((c) => Math.hypot(c.x - x, c.z - z) < c.r + r);
  const keyOf = (house, part) => (house << PART_BITS) + part;

  // ---------------------------------------------------------------- the materials (detail_parts.glb)
  const parts = await partsFile;
  const mats = {}, leaves = {}, props = {}, quads = [];
  parts.scene.updateMatrixWorld(true);
  parts.scene.traverse((o) => {
    if (!o.isMesh) return;
    mats[o.material.name] ??= o.material;
    // a part with several materials: groups in groups below the node with its name (the packer nests them two deep)
    let node = o;
    while (node && !/^(leaf|inst|matquad)_/.test(node.name)) node = node.parent;
    const name = node?.name ?? '';
    if (name.startsWith('leaf_')) (leaves[name.slice(5)] ??= []).push(o);
    else if (name.startsWith('inst_')) (props[name.slice(5)] ??= []).push(o);
    else quads.push(o);
  });
  const cutMats = [];
  {
    const g = new THREE.Group(), aniso = Math.min(8, renderer.capabilities.getMaxAnisotropy());
    for (const m of Object.values(mats)) {
      tuneMaterial(m, aniso);
      const mesh = new THREE.Mesh(new THREE.BufferGeometry(), m);
      g.add(mesh);
    }
    autumn.patch(g);
    for (const m of Object.values(mats)) {
      lights.patch(m, false, true);
      if (/^k16_dt_(ex|in)_|^k16_dt_(glass|blind)$/.test(m.name)) patch(m);
    }
  }

  function patch(m) {
    const glass = m.name === 'k16_dt_glass', blind = m.name === 'k16_dt_blind', inside = blind || m.name.startsWith('k16_dt_in_');
    const cut = !blind;
    const prev = m.onBeforeCompile, key = `${m.customProgramCacheKey()}|k16dt${glass ? 'g' : blind ? 'b' : inside ? 'i' : 'e'}`;
    m.onBeforeCompile = (shader, r) => {
      prev.call(m, shader, r);
      Object.assign(shader.uniforms, uniforms);
      shader.vertexShader = `attribute float _feature_id_1;
        varying vec3 vK16DtPos;
        varying float vK16DtNy;
        flat varying float vK16DtId;
        ${blind ? 'uniform highp sampler2D k16DtRooms;' : ''}
        ${glass ? 'varying vec2 vK16DtUv;' : ''}
        ` + shader.vertexShader.replace('#include <project_vertex>', /* glsl */ `#include <project_vertex>
        {
          vec4 k16w = vec4(transformed, 1.0);
          #ifdef USE_INSTANCING
          k16w = instanceMatrix * k16w;
          #endif
          vK16DtPos = (modelMatrix * k16w).xyz;
          vK16DtNy = abs(normal.y);
          vK16DtId = _feature_id_1;
          ${glass ? 'vK16DtUv = uv;' : ''}
          ${blind ? `int k16r = int(_feature_id_1 + 0.5) & ${KEEP_BIT - 1};
          if (texelFetch(k16DtRooms, ivec2((k16r & ${ROOM_W / 2 - 1}) * 2 + 1, k16r / ${ROOM_W / 2}), 0).a < 0.0) gl_Position = vec4(2.0, 2.0, 2.0, 1.0);` : ''}
        }`);
      let f = shader.fragmentShader;
      f = CUT_GLSL + (inside ? 'uniform highp sampler2D k16DtRooms;\n' : '') + (glass ? 'uniform highp sampler2D k16DtPanes;\nvarying vec2 vK16DtUv;\n' : '') + f;
      f = f.replace('#include <clipping_planes_fragment>', /* glsl */ `#include <clipping_planes_fragment>
        float k16DtD = 10.0;
        #ifdef K16DT_CUT
        if (vK16DtId < ${KEEP_BIT}.0) {
          k16DtD = k16DtSdf(vK16DtPos) + (vK16DtNy > 0.7 ? ${SLAB_CUT} : 0.0);
          if (k16DtD < 0.4) {
            k16DtD += ${EDGE * 2} * (k16DtN(vK16DtPos * 9.0) - 0.5);
            if (k16DtD < 0.0) discard;
          }
        }
        #endif
        ${glass ? `{
          int k16p = int(vK16DtId + 0.5) & ${KEEP_BIT - 1};
          if (texelFetch(k16DtPanes, ivec2(k16p & ${PANE_W - 1}, k16p / ${PANE_W}), 0).r > 0.5) {
            // splinters stay in the frame
            vec2 e = min(vK16DtUv, 1.0 - vK16DtUv);
            float along = e.x < e.y ? vK16DtUv.y : vK16DtUv.x;
            float n = abs(fract(along * 5.0 + k16DtH(vec3(float(k16p), 3.0, e.x < e.y ? 1.0 : 2.0))) - 0.5) * k16DtH(vec3(float(k16p), floor(along * 5.0), 7.0));
            if (min(e.x, e.y) > 0.02 + 0.3 * n) discard;
          }
        }` : ''}`);
      if (cut && !glass) {
        f = f.replace('#include <roughnessmap_fragment>', /* glsl */ `#include <roughnessmap_fragment>
        #ifdef K16DT_CUT
        if (k16DtD < 0.5) {
          if (!gl_FrontFacing) {
            // the broken core of the wall
            float n = k16DtN(vK16DtPos * 6.0), c = k16DtN(vK16DtPos * 31.0);
            diffuseColor.rgb = mix(vec3(0.20, 0.075, 0.045), vec3(0.24, 0.215, 0.185), smoothstep(0.45, 0.6, n)) * (0.6 + 0.6 * c);
            roughnessFactor = 1.0;
          } else diffuseColor.rgb *= mix(0.25, 1.0, smoothstep(0.0, 0.4, k16DtD));
        }
        #endif`);
      }
      if (inside) {
        // The lamp of the room and its reflection as light without a highlight; RE_Direct has its one call in lights.js.
        f = f.replace('#include <lights_fragment_maps>', /* glsl */ `{
          int k16r = int(vK16DtId + 0.5) & ${KEEP_BIT - 1};
          ivec2 k16t = ivec2((k16r & ${ROOM_W / 2 - 1}) * 2, k16r / ${ROOM_W / 2});
          vec4 k16a = texelFetch(k16DtRooms, k16t, 0), k16b = texelFetch(k16DtRooms, k16t + ivec2(1, 0), 0);
          float k16sky = abs(k16b.a);
          k16SkyF *= k16sky;
          #if defined( RE_IndirectDiffuse )
          irradiance *= k16sky;
          float k16top = max(k16b.r, max(k16b.g, k16b.b));
          if (k16top > 0.0) {
            vec3 k16l = (viewMatrix * vec4(k16a.xyz, 1.0)).xyz - geometryPosition;
            float k16d = length(k16l);
            float k16nl = max(dot(geometryNormal, k16l / max(k16d, 1e-4)), 0.0);
            vec3 k16e = k16b.rgb / k16top * (k16a.w * k16nl * getDistanceAttenuation(k16d, 9.0, 2.0));
            float k16m = max(k16e.r, max(k16e.g, k16e.b));
            if (k16m > 1.9) k16e *= (1.9 + 1.9 * (1.0 - exp((1.9 - k16m) / 1.9))) / k16m;      // as the cap in lights.js
            irradiance += k16b.rgb + k16e;
          }
          #endif
        }
        #include <lights_fragment_maps>`);
      }
      if (blind) {
        f = f.replace('#include <emissivemap_fragment>', /* glsl */ `#include <emissivemap_fragment>
        {
          int k16r = int(vK16DtId + 0.5) & ${KEEP_BIT - 1};
          vec3 k16b = texelFetch(k16DtRooms, ivec2((k16r & ${ROOM_W / 2 - 1}) * 2 + 1, k16r / ${ROOM_W / 2}), 0).rgb;
          totalEmissiveRadiance += diffuseColor.rgb * k16b / max(max(k16b.r, max(k16b.g, k16b.b)), 1e-4) * step(1e-4, k16b.r) * 1.3;
        }`);
      }
      shader.fragmentShader = f;
    };
    m.customProgramCacheKey = () => key;
    m.needsUpdate = true;
    if (cut) cutMats.push({ m, side: m.side });
  }
  // The materials test the holes only while a hole is near: a `discard` turns the early depth test off.
  // `cutReady` = the programs with the holes are compiled (main.js `prepareRest`): before that a hole does not show.
  let cutting = false, cutReady = false;
  function setCutting(on) {
    if (on === cutting) return;
    cutting = on;
    for (const { m, side } of cutMats) {
      m.defines = { ...m.defines };
      if (on) m.defines.K16DT_CUT = ''; else delete m.defines.K16DT_CUT;
      m.side = on ? THREE.DoubleSide : side;
      m.needsUpdate = true;
    }
  }

  // ---------------------------------------------------------------- lamps and switches: the models of lights.glb
  const group = new THREE.Group();
  group.name = 'detail';
  group.userData.k16static = true;
  scene.add(group);
  const instanced = [], samples = [];      // `samples`: [geometry, material] of each pool
  /** An instanced mesh with a growing number of instances: `set(list)`, `list` = [[matrix, colour, room]]. */
  function pool(geometry, material, { room = false, cast = true } = {}) {
    let mesh = null, cap = 0;
    const own = geometry.clone();
    if (!own.attributes.color && material.vertexColors) own.setAttribute('color', new THREE.Float32BufferAttribute(new Float32Array(own.attributes.position.count * 3).fill(1), 3));
    if (room) own.setAttribute('_feature_id_1', new THREE.InstancedBufferAttribute(new Float32Array(1), 1));
    samples.push([own, material]);
    return {
      set(list) {
        if (list.length > cap) {
          cap = Math.max(16, list.length * 2);
          if (mesh) { group.remove(mesh); mesh.dispose(); }
          mesh = new THREE.InstancedMesh(own, material, cap);
          mesh.instanceColor = new THREE.InstancedBufferAttribute(new Float32Array(cap * 3).fill(1), 3);
          if (room) own.setAttribute('_feature_id_1', new THREE.InstancedBufferAttribute(new Float32Array(cap), 1));
          mesh.castShadow = cast;
          mesh.receiveShadow = true;
          mesh.frustumCulled = false;
          mesh.renderOrder = material.transparent ? 2 : 0;
          instanced.push(mesh);
          group.add(mesh);
        }
        if (!mesh) return;
        list.forEach(([matrix, colour, r], i) => {
          mesh.setMatrixAt(i, matrix);
          if (colour) mesh.instanceColor.setXYZ(i, ...colour);
          if (room) own.attributes._feature_id_1.setX(i, r);
        });
        mesh.count = list.length;
        mesh.visible = list.length > 0;
        mesh.instanceMatrix.needsUpdate = mesh.instanceColor.needsUpdate = true;
        if (room) own.attributes._feature_id_1.needsUpdate = true;
      },
    };
  }
  fixtures.updateMatrixWorld(true);
  const models = new Map();        // lamp kind or 'switch' -> [{ part, rel, pool }]
  for (const kind of [...Object.keys(LAMP_KINDS).filter((k) => k !== 'street'), 'switch']) {
    const root = fixtures.getObjectByName(`l_${LAMP_KINDS[kind]?.model ?? kind}`), list = [];
    if (!root) continue;      // a lamp of the quarter: its model is in kvartal.glb
    const inv = new THREE.Matrix4().copy(root.matrixWorld).invert();
    root.traverse((o) => {
      if (!o.isMesh) return;
      const part = /_(body|glow|glass|key)(_\d+)?$/.exec(o.name)?.[1] ?? /_(body|glow|glass|key)$/.exec(o.parent.name)?.[1];
      const rel = new THREE.Matrix4().multiplyMatrices(inv, o.matrixWorld);
      const add = (name, material) => {
        if (material.transparent) material.depthWrite = false;
        lights.patch(material, true, true);
        list.push({ part: name, rel, pool: pool(o.geometry, material, { cast: false }) });
      };
      if (part !== 'glow') { const m = o.material.clone(); m.envMapIntensity = 0.35; add(part, m); return; }
      const on = o.material.clone(), off = o.material.clone();
      on.emissiveIntensity = LAMP_KINDS[kind].glow;
      off.emissive.set(0x000000);
      off.emissiveMap = null;
      add('glowOn', on);
      add('glowOff', off);
    });
    models.set(kind, list);
  }
  const KEY_TILT = THREE.MathUtils.degToRad(7), _tilt = new THREE.Matrix4();
  let fixturesDirty = false;
  function drawFixtures() {
    fixturesDirty = false;
    const cam = camera.position;
    for (const [kind, list] of models) {
      const rows = list.map(() => []);
      for (const h of houses.values()) {
        for (const room of h.rooms) {
          if (!room.shown) continue;
          if (kind === 'switch' ? !room.swRest : room.k !== kind || !room.lamp) continue;
          const at = kind === 'switch' ? room.swPos : room.at;
          if (at.distanceToSquared(cam) > LAMP_FAR * LAMP_FAR || sdf(at.x, at.y, at.z) < 0.05) continue;
          const bare = kind !== 'switch' && room.lamp.def.bulb && brokenLamps.has(room.key);
          list.forEach(({ part, rel }, i) => {
            if (part === 'glowOn' && !room.lit) return;
            if (part === 'glowOff' && (room.lit || bare)) return;
            if (part === 'glass' && bare) return;
            const m = new THREE.Matrix4().multiplyMatrices(kind === 'switch' ? room.swRest : room.rest, rel);
            if (part === 'key') m.multiply(_tilt.makeRotationX(room.on ? -KEY_TILT : KEY_TILT));
            rows[i].push([m]);
          });
        }
      }
      list.forEach(({ pool: p }, i) => p.set(rows[i]));
    }
  }

  // ---------------------------------------------------------------- doors
  const leafPools = {};
  for (const [style, meshes] of Object.entries(leaves)) {
    leafPools[style] = meshes.map((o) => ({ pool: pool(o.geometry, o.material, { room: true }), rel: o.matrixWorld.clone() }));
  }
  const doors = [];                // the doors that are drawn; the form of `addDoor` of main.js
  let doorsDirty = false;
  const _scale = new THREE.Matrix4();
  function addDoor(h, i) {
    const d = h.def.doors[i], node = new THREE.Group();
    node.position.fromArray(d.at);
    node.rotation.order = 'YXZ';
    node.rotation.y = d.yaw;
    const meshes = [];
    for (const src of leaves[d.style] ?? leaves.inner ?? []) {
      const mesh = new THREE.Mesh(src.geometry, src.material);
      mesh.matrixAutoUpdate = false;
      mesh.matrix.makeScale(d.w, d.h, d.t).multiply(src.matrixWorld);
      mesh.layers.set(LEAF_LAYER);
      node.add(mesh);
      meshes.push(mesh);
    }
    const key = keyOf(h.id, i), angle = doorState.get(key) ?? 0;
    // the light of the leaf: the first room at its sides
    const side = d.rooms?.find((r) => r >= 0) ?? 0;
    const door = {
      node, town: key, box: new THREE.Box3(new THREE.Vector3(0, 0, -d.t / 2), new THREE.Vector3(d.w, d.h, d.t / 2)), house: h, chunk: d.c,
      at: node.position.clone(), yaw: d.yaw, pitch: 0, angle, target: angle, openAngle: d.open, kind: d.style === 'gate' ? 'house_gate' : d.ext ? 'house_door' : 'door', fixed: true, hatch: false,
      ext: !!d.ext, reach: Math.hypot(d.w, d.h) + 0.05, meshes, parts: [], tint: d.tint, style: d.style, room: h.roomBase + side + KEEP_BIT,
      size: new THREE.Matrix4().makeScale(d.w, d.h, d.t),
    };
    for (const m of meshes) m.userData.door = door;
    node.rotation.y = d.yaw + angle;
    node.updateMatrix();
    node.matrixAutoUpdate = false;
    group.add(node);
    node.updateMatrixWorld(true);
    doors.push(door);
    doorsDirty = true;
    return door;
  }
  function dropDoors(gone) {
    for (let i = doors.length - 1; i >= 0; i--) {
      if (!gone(doors[i])) continue;
      group.remove(doors[i].node);
      doors.splice(i, 1);
      doorsDirty = true;
    }
  }
  function drawDoors() {
    doorsDirty = false;
    const cam = camera.position, rows = {};
    for (const d of doors) {
      const near = d.at.distanceToSquared(cam) < DOOR_FAR * DOOR_FAR * (d.ext ? 9 : 1);
      if (!near || sdf(d.at.x, d.at.y + 1, d.at.z) < -0.3) continue;
      (rows[d.style] ??= []).push(d);
    }
    for (const [style, list] of Object.entries(leafPools)) {
      for (const { pool: p, rel } of list) {
        p.set((rows[style] ?? []).map((d) => [new THREE.Matrix4().multiplyMatrices(d.node.matrix, d.size).multiply(rel), d.tint, d.room]));
      }
    }
    renderer.shadowMap.needsUpdate = true;
  }

  // ---------------------------------------------------------------- the houses of the loaded tiles
  const houses = new Map();        // id -> the house
  const tiles = new Map();         // "i,j" -> { ids, props }
  let link = null;                 // { collision, fetchChunk } of town.js
  let roomsDirty = false, panesDirty = false;

  function writeRoom(r) {
    const o = r.i * 8, L = r.lamp;
    if (L) {
      const direct = L.def.power * L.level * (1 - L.w), back = L.def.power * L.level * r.bounce;
      roomData[o] = L.pos.x; roomData[o + 1] = L.pos.y; roomData[o + 2] = L.pos.z;
      roomData[o + 3] = direct;
      roomData[o + 4] = L.color.r * back; roomData[o + 5] = L.color.g * back; roomData[o + 6] = L.color.b * back;
    } else for (let k = 0; k < 7; k++) roomData[o + k] = 0;
    roomData[o + 7] = r.shown ? -r.sky : r.sky;
    roomsDirty = true;
  }

  // the hours of the lamp of room `r` in the night that starts at noon of day `d` (as `night` in lights.js)
  const _iv = [];
  function night(r, d, out) {
    const noon = 24 * d + 12, h = (k) => hash(r.key, d, k);
    const add = (a, b) => out.push(noon + a, noon + b);
    if (r.kind === 'stair') { add(4.67, 19.33); return; }
    if (h(1) < 0.62) add(4.5 + 1.5 * h(2), 9.0 + 2.0 * h(3));
    if (h(4) < 0.07) add(11.1, 17.9);
    if (h(5) < 0.40) add(18 + 0.5 * h(6), 19.3 + 0.7 * h(7));
  }
  function relight(r, T) {
    const d = Math.floor((T - 12) / 24);
    _iv.length = 0;
    night(r, d - 1, _iv);
    night(r, d, _iv);
    let on = false, edge = -Infinity, next = 24 * (d + 1) + 12;
    for (let k = 0; k < _iv.length; k += 2) {
      const a = _iv[k], b = _iv[k + 1];
      if (T >= a && T < b) on = true;
      if (a <= T && a > edge) edge = a;
      if (b <= T && b > edge) edge = b;
      if (a > T && a < next) next = a;
      if (b > T && b < next) next = b;
    }
    r.next = next;
    r.seen = T;
    // the switch of a player wins until the next edge of the schedule
    const s = swState.get(r.key);
    r.on = s && s.at >= edge ? s.on : on;
    const lit = !!r.lamp && r.on && !brokenLamps.has(r.key) && !(active.length && sdf(r.at.x, r.at.y, r.at.z) < 0);
    if (lit !== r.lit) {
      r.lit = r.lamp.lit = lit;
      r.lamp.level = lit ? 1 : 0;
      writeRoom(r);
    }
    if (r.shown) fixturesDirty = true;
  }
  const now = () => autumn.state().abs;

  /** Shows the houses and the things of a tile. Returns the instanced meshes of the street for things.js. */
  function addTile(key, D, tileGroup) {
    if (!D) return null;
    const ids = [];
    for (const def of D.houses ?? []) {
      const base = bases.get(def.id);
      if (!base) continue;
      const h = {
        id: def.id, def, roomBase: base[0], paneBase: base[1], rooms: [], chunks: new Map(),
        cos: Math.cos(def.rect[2]), sin: Math.sin(def.rect[2]),
        box: new THREE.Box3(new THREE.Vector3(def.box[0], def.y0 - 1, def.box[1]), new THREE.Vector3(def.box[2], def.top + 0.5, def.box[3])),
      };
      h.rooms = def.rooms.map((m, i) => makeRoom(h, m, i));
      h.panes = def.panes.map((p, i) => {
        const c = new THREE.Vector3().fromArray(p.c), u = new THREE.Vector3().fromArray(p.u);
        return { key: keyOf(h.id, i), i: h.paneBase + i, c, u, n: new THREE.Vector3(-u.z, 0, u.x), w: p.w, h: p.h };
      });
      for (const c of def.chunks) {
        h.chunks.set(c.c, { c: c.c, box: new THREE.Box3(new THREE.Vector3(c.box[0], c.box[1], c.box[2]), new THREE.Vector3(c.box[3], c.box[4], c.box[5])), state: 'far', back: null, group: null, cancel: null });
      }
      houses.set(def.id, h);
      ids.push(def.id);
      def.doors.forEach((d, i) => { if (d.ext) addDoor(h, i); });
      const T = now();
      for (const r of h.rooms) { writeRoom(r); relight(r, T); }
    }
    // the instanced props of the street
    const put = (im) => {
      im.castShadow = im.receiveShadow = true;
      im.matrixAutoUpdate = false;
      tileGroup.add(im);
      meshes.push(im);
      return im;
    };
    const meshes = [], ims = {};
    for (const [name, rows] of Object.entries(D.inst ?? {})) {
      const part = partOf(name, D.brk), leaves = part?.kind === 'gate' || part?.kind === 'wicket' ? part.boxes.length : 0;
      if (leaves) {       // each leaf of a gate turns: things.js puts it at its hinge
        ims[name] = Array.from({ length: leaves }, (_, k) => (props[name] ?? []).map((src) => {
          const im = new THREE.InstancedMesh(things.leaf(src, k, leaves), src.material, rows.length);
          rows.forEach((row, i) => { if (row.length > 9) im.setColorAt(i, _tint.setRGB(row[9], row[10], row[11])); });
          return put(im);
        }));
      } else for (const src of props[name] ?? []) {
        const im = new THREE.InstancedMesh(src.geometry, src.material, rows.length);
        // the optional rest of a row (detail_street.py `inst_frame`): more scale along the own axes, rise per metre, colour
        rows.forEach(([x, y, z, yaw, s = 1, sx = 1, sy = 1, sz = 1, rise = 0, r, g, b], i) => {
          _m.makeRotationY(yaw);
          if (rise) _m.multiply(_rise.makeShear(rise, 0, 0, 0, 0, 0));
          _m.scale(_v.set(s * sx, s * sy, s * sz)).setPosition(x, y, z).multiply(src.matrixWorld);
          im.setMatrixAt(i, _m);
          if (r !== undefined) im.setColorAt(i, _tint.setRGB(r, g, b));
        });
        im.computeBoundingSphere();
        (ims[name] ??= []).push(put(im));
      }
      if (!props[name]) console.warn('detail: no prop', name);
    }
    tiles.set(key, { ids, meshes });
    dryTimer = 0;
    return { inst: D.inst ?? {}, brk: D.brk, ims, srcs: props };
  }
  function makeRoom(h, m, i) {
    const def = LAMP_KINDS[m.k] ?? LAMP_KINDS.plafond;
    const [w, l] = m.r ? [m.r[2] - m.r[0], m.r[3] - m.r[1]] : [4, 4], H = m.h ?? CEIL;
    const r = {
      house: h, i: h.roomBase + i, key: keyOf(h.id, i), name: m.name, kind: m.kind, c: m.c, sky: Math.min(0.75, Math.max(SKY_MIN, 1.5 * (m.sky ?? 0.2))), k: m.k, r: m.r ?? null, y: m.y ?? 0, h: H,
      bounce: BOUNCE * 4 * Math.PI / (2 * (w * l + H * w + H * l)), shown: false, on: false, lit: false, next: -Infinity, seen: 0,
      at: new THREE.Vector3(), rest: null, lamp: null, swRest: null, swPos: null,
    };
    // the windows of a house without rooms glow too: they have a lamp without a model
    r.at.fromArray(m.lamp ?? [(h.def.box[0] + h.def.box[2]) / 2, h.def.y0 + 2.3, (h.def.box[1] + h.def.box[3]) / 2]);
    r.rest = new THREE.Matrix4().setPosition(r.at);
    const pos = new THREE.Vector3(...def.at).add(r.at);
    r.lamp = {
      i: -1, room: r, pos, color: new THREE.Color(def.color), def, level: 0, w: 0, lit: false, slot: false, score: 0, out: false, stair: m.kind === 'stair',
      writeRow: () => writeRoom(r),
    };
    if (m.sw) {
      const [x, y, z, nx, nz] = m.sw;
      r.swPos = new THREE.Vector3(x, y, z);
      r.swRest = new THREE.Matrix4().makeRotationY(Math.atan2(nx, nz)).setPosition(x, y, z);
    }
    return r;
  }
  function removeTile(key) {
    const t = tiles.get(key);
    if (!t) return;
    const ids = new Set(t.ids);
    dropDoors((d) => ids.has(d.house.id));
    for (const id of ids) {
      const h = houses.get(id);
      for (const c of h.chunks.values()) dropChunk(h, c);
      for (const r of h.rooms) r.lamp.lit = false;       // lights.js lets the lamp go
      houses.delete(id);
    }
    for (const im of t.meshes) im.dispose();
    tiles.delete(key);
    dryTimer = 0;
  }

  // ---------------------------------------------------------------- the interiors
  const ready = [];                // decoded chunks that wait for a frame: [house, chunk, answer]
  let inflight = 0;
  function loadChunk(h, c) {
    c.state = 'loading';
    inflight++;
    const cx = (c.box.min.x + c.box.max.x) / 2, cz = (c.box.min.z + c.box.max.z) / 2;
    const tile = { x0: cx - CHUNK / 2, z0: cz - CHUNK / 2, size: CHUNK };
    const cancel = link.fetchChunk({ url: tileFile(`detail/n_${h.id}_${c.c}.glb`), tile, bases: new Map([[h.id, bases.get(h.id)]]) }, (d) => {
      inflight--;
      c.cancel = null;
      if (d.op === 'error') {
        if (!c.back) console.warn(`detail: the interior ${h.id}/${c.c} failed: ${d.error}`);
        c.state = 'far';
        (c.back ??= new Backoff()).fail(performance.now());
      } else { if (c.back) { c.back = null; Backoff.retryNow(); } ready.push([h, c, d, tile]); }
    });
    c.cancel = () => { cancel(); inflight--; };
  }
  function showChunk(h, c, d, tile) {
    c.state = 'ready';
    c.group = new THREE.Group();
    c.group.name = `chunk_${h.id}_${c.c}`;
    c.group.matrixAutoUpdate = false;
    c.group.userData.k16static = true;
    for (const m of d.meshes) {
      if (m.name.startsWith('col__')) continue;
      const mat = mats[m.material];
      if (!mat) { console.warn('detail: no material', m.material); continue; }
      const g = new THREE.BufferGeometry();
      g.setAttribute('position', new THREE.BufferAttribute(m.pos, 3));
      if (m.nor) g.setAttribute('normal', new THREE.BufferAttribute(m.nor, 3));
      if (m.uv) g.setAttribute('uv', new THREE.BufferAttribute(m.uv, 2));
      g.setAttribute('color', m.col ? new THREE.BufferAttribute(m.col, 3) : new THREE.Float32BufferAttribute(new Float32Array(m.pos.length).fill(1), 3));
      g.setAttribute('_feature_id_1', new THREE.BufferAttribute(m.fid1 ?? new Float32Array(m.pos.length / 3).fill(h.roomBase), 1));
      g.setIndex(new THREE.BufferAttribute(m.idx, 1));
      g.boundingBox = c.box.clone();
      g.boundingSphere = c.box.getBoundingSphere(new THREE.Sphere());
      const mesh = new THREE.Mesh(g, mat);
      mesh.matrixAutoUpdate = false;
      mesh.castShadow = mesh.receiveShadow = true;
      mesh.userData.k16static = true;
      c.group.add(mesh);
    }
    scene.add(c.group);
    link.collision.add(`n:${h.id}:${c.c}`, new TileCollision(d, tile));
    physics.refresh(c.box.getCenter(_v), c.box.getSize(_w).length() / 2 + 1);
    h.def.doors.forEach((x, i) => { if (!x.ext && x.c === c.c) addDoor(h, i); });
    for (const r of h.rooms) if (r.c === c.c) { r.shown = true; writeRoom(r); }
    fixturesDirty = true;
    renderer.shadowMap.needsUpdate = true;
    occlusion.hold();
  }
  function dropChunk(h, c) {
    c.cancel?.();
    c.cancel = null;
    for (let i = ready.length - 1; i >= 0; i--) if (ready[i][1] === c) ready.splice(i, 1);
    if (c.state === 'ready') {
      scene.remove(c.group);
      for (const m of c.group.children) m.geometry.dispose();
      c.group = null;
      link.collision.remove(`n:${h.id}:${c.c}`);
      dropDoors((d) => d.house === h && !d.ext && d.chunk === c.c);
      for (const r of h.rooms) if (r.c === c.c) { r.shown = false; writeRoom(r); }
      fixturesDirty = true;
      renderer.shadowMap.needsUpdate = true;
    }
    c.state = 'far';
  }
  function planChunks() {
    const cam = camera.position;
    let best = null, bd = LOAD_R;
    for (const h of houses.values()) {
      if (h.box.distanceToPoint(cam) > UNLOAD_R && ![...h.chunks.values()].some((c) => c.state !== 'far')) continue;
      for (const c of h.chunks.values()) {
        const d = c.box.distanceToPoint(cam);
        if (c.state !== 'far' && d > UNLOAD_R) dropChunk(h, c);
        else if (c.state === 'far' && d < bd && (c.back?.ready(performance.now()) ?? true)) { bd = d; best = [h, c]; }
      }
    }
    if (best && inflight < INFLIGHT) loadChunk(...best);
  }

  // ---------------------------------------------------------------- holes
  const _v = new THREE.Vector3(), _w = new THREE.Vector3(), _m = new THREE.Matrix4(), _rise = new THREE.Matrix4(), _tint = new THREE.Color(), _n = new THREE.Vector3(), _c = new THREE.Vector3();
  /** Distance to the holes that reach a detailed house: negative inside, at most 1. */
  function sdf(x, y, z) {
    let d = 1;
    for (const h of active) d = Math.min(d, Math.hypot(x - h[0], y - h[1], z - h[2]) - h[3]);
    return d;
  }
  const slab = (t) => (Math.abs((t.k16n ??= t.getNormal(new THREE.Vector3())).y) > 0.7 ? SLAB_CUT : 0);
  function holesChanged(at = null) {
    holeGen++;
    active = holes.filter(reaches);
    holeTimer = 0;
    fixturesDirty = doorsDirty = true;
    const T = now();
    for (const h of houses.values()) for (const r of h.rooms) relight(r, T);
    if (at) physics.refresh(_v.set(at[0], at[1], at[2]), at[3] + 0.5);
    else physics.refresh();
    renderer.shadowMap.needsUpdate = true;
  }
  let holeTimer = 0;
  function nearHoles() {
    const cam = camera.position;
    const near = active.map((h) => [Math.hypot(h[0] - cam.x, h[1] - cam.y, h[2] - cam.z), h]).filter(([d]) => d < HOLE_FAR).sort((a, b) => a[0] - b[0]).slice(0, HOLE_MAX);
    near.forEach(([, h], i) => holeU[i].set(h[0], h[1], h[2], h[3]));
    uniforms.k16DtHoleN.value = near.length;
    setCutting(cutReady && near.length > 0);
  }

  // ---------------------------------------------------------------- panes and lamps that break
  function setPane(i, on) {
    const base = bases.get(i >> PART_BITS);
    if (!base) return;
    paneData[base[1] + (i & 1023)] = on ? 255 : 0;
    panesDirty = true;
  }
  const roomOf = (i) => houses.get(i >> PART_BITS)?.rooms[i & 1023];
  function breakPane(i, dir = null, quiet = false) {
    if (brokenPanes.has(i)) return false;
    brokenPanes.add(i);
    setPane(i, true);
    const p = houses.get(i >> PART_BITS)?.panes[i & 1023];
    if (p && !quiet) {
      fx.particles({ n: 26, p: p.c, v: _v.copy(dir ?? p.n).multiplyScalar(1.5), spread: 2.2, tile: 6, color: 0xdfe9e6, size: 0.05, life: 1.2, gravity: 1, drag: 0.4, spin: 12, hold: true });
      audio.play('glass_break', p.c);
    }
    return true;
  }
  function breakLamp(i, dir = null, quiet = false) {
    if (brokenLamps.has(i)) return false;
    const r = roomOf(i), shone = r?.lit;
    brokenLamps.add(i);
    if (r) relight(r, now());
    if (r && !quiet) {
      fx.particles({ n: 10, p: r.lamp.pos, v: _v.copy(dir ?? DOWN).multiplyScalar(1.5), spread: 2, tile: 4, color: 0xf2f2f0, size: 0.012, life: 0.9, gravity: 1, drag: 0.6, spin: 14, hold: true });
      if (shone) {
        fx.electric(r.lamp.pos, DOWN, { power: 0.7, life: 0.6, size: 0.8 });
        audio.play('spark', r.lamp.pos, 0.6);
      }
      audio.play('glass_break', r.lamp.pos, 0.5);
    }
    return true;
  }
  const DOWN = new THREE.Vector3(0, -1, 0);
  const nearRay = (h, o, d, max) => {
    _c.copy(h.box.min).add(h.box.max).multiplyScalar(0.5);
    const R = h.box.min.distanceTo(h.box.max) / 2;
    const t = THREE.MathUtils.clamp(_v.subVectors(_c, o).dot(d), 0, max);
    return _v.copy(o).addScaledVector(d, t).distanceToSquared(_c) < R * R;
  };
  /** The whole panes and lamps on a ray (origin `o`, unit direction `d`), the nearest first: [{ kind: 'g' | 'l', i, dist, point }]. */
  function rayParts(o, d, max) {
    const hits = [];
    for (const h of houses.values()) {
      if (!nearRay(h, o, d, max)) continue;
      for (const p of h.panes) {
        const dn = d.dot(p.n);
        if (Math.abs(dn) < 1e-4 || brokenPanes.has(p.key)) continue;
        const t = _w.subVectors(p.c, o).dot(p.n) / dn;
        if (t < 0 || t > max) continue;
        const at = new THREE.Vector3().copy(o).addScaledVector(d, t);
        _w.subVectors(at, p.c);
        if (Math.abs(_w.dot(p.u)) > p.w / 2 || Math.abs(_w.y) > p.h / 2 || sdf(at.x, at.y, at.z) < 0) continue;
        hits.push({ kind: 'g', i: p.key, dist: t, point: at });
      }
      for (const r of h.rooms) {
        if (!r.shown || brokenLamps.has(r.key)) continue;
        const L = r.lamp, t = _w.subVectors(L.pos, o).dot(d);
        if (t < 0 || t > max) continue;
        const at = new THREE.Vector3().copy(o).addScaledVector(d, t);
        if (at.distanceToSquared(L.pos) < (L.def.hit + L.def.half * 0.5) ** 2) hits.push({ kind: 'l', i: r.key, dist: t, point: at });
      }
    }
    return hits.sort((a, b) => a.dist - b.dist);
  }
  /** The panes within `r` of `p`, whole or broken: { town, i, c, u, n, w, h } into `out` (windows.js). */
  function panesNear(p, r, out) {
    for (const h of houses.values()) {
      if (h.box.distanceToPoint(p) > r) continue;
      for (const q of h.panes) {
        if (Math.hypot(q.c.x - p.x, q.c.z - p.z) < r + q.w / 2) out.push({ town: true, i: q.key, c: q.c, u: q.u, n: q.n, w: q.w, h: q.h });
      }
    }
  }
  const _ray = new THREE.Ray();
  /** What a blast at `p` breaks: the panes within `radius`, the lamps in the hole or in sight. { g, l } */
  function blastParts(p, radius, hole) {
    const g = [], l = [];
    for (const h of houses.values()) {
      if (h.box.distanceToPoint(p) > radius) continue;
      for (const q of h.panes) if (!brokenPanes.has(q.key) && q.c.distanceTo(p) < radius) g.push(q.key);
      for (const r of h.rooms) {
        if (!r.shown || brokenLamps.has(r.key)) continue;
        const d = r.lamp.pos.distanceTo(p);
        if (d > radius) continue;
        _ray.origin.copy(p);
        _ray.direction.subVectors(r.lamp.pos, p).divideScalar(d || 1);
        if (d < hole || destruction.world.rayDistance(_ray, d) >= d - 0.2) l.push(r.key);
      }
    }
    g.length = Math.min(g.length, 64);
    l.length = Math.min(l.length, 16);
    return { g, l };
  }

  // ---------------------------------------------------------------- the dry places and each frame
  let dryTimer = 0, planTimer = 0, roomTimer = 0, fixtureTimer = 0;
  const local = (h, x, z) => {
    const dx = x - h.def.rect[0], dz = z - h.def.rect[1];
    return [dx * h.cos - dz * h.sin, dx * h.sin + dz * h.cos];
  };
  /** The rectangles under the roofs of a house: [x, z, yaw, length, width, top]. Most have one (`parts`: blender/detail_kita.py). */
  const roofs = (h) => h.def.parts ?? (h.roof ??= [[...h.def.rect, h.def.ye]]);
  const under = (h, x, z) => roofs(h).some((r) => {
    const dx = x - r[0], dz = z - r[1];
    return Math.abs(dx * h.cos - dz * h.sin) < r[3] / 2 && Math.abs(dx * h.sin + dz * h.cos) < r[4] / 2;
  });
  /** The house with rooms round a point, or null. */
  function houseAt(x, y, z) {
    for (const h of houses.values()) {
      if (!h.chunks.size || !h.box.containsPoint(_v.set(x, y, z))) continue;
      if (under(h, x, z)) return h;
    }
    return null;
  }
  function roomAt(x, y, z) {
    const h = houseAt(x, y, z);
    if (!h) return null;
    const [lx, lz] = local(h, x, z);
    return h.rooms.find((r) => r.r && y > r.y - 0.3 && y < r.y + r.h + 0.2 && lx > r.r[0] - 0.1 && lx < r.r[2] + 0.1 && lz > r.r[1] - 0.1 && lz < r.r[3] + 0.1) ?? null;
  }

  const api = {
    materials: mats,
    get holeGen() { return holeGen; },
    get doors() { return doors; },
    attach(o) {
      link = o;
      link.collision.detail = api;
    },
    /** The detail part of the load message of tile `key` for townWorker.js, or null. */
    tile(key) {
      const t = catalog.tiles[key];
      if (!t) return null;
      // a placeholder without an entry in the catalog goes without a detailed house: it is a greenhouse, a thing of the yard
      const own = new Map(t.drop.filter((id) => bases.has(id)).map((id) => [id, bases.get(id)]));
      return { url: tileFile(`detail/d_${key.replace(',', '_')}.glb`), drop: t.drop, clear: t.clear ?? [], bases: own };
    },
    addTile, removeTile, sdf, houseAt, roomAt, rayParts, blastParts, panesNear,
    isBroken: (i) => brokenPanes.has(i),

    // ---- collision (destruction.js `world`, townCollide.js)
    /** True when the ray goes through triangle `t` at the point `p`: a hole. */
    cuts: (t, p) => active.length > 0 && sdf(p.x, p.y, p.z) + slab(t) < 0,
    capsulePasses(t, cap) {
      if (t.k16pane >= 0) return paneData[t.k16pane & (KEEP_BIT - 1)] > 0;
      if (!t.k16dt || !active.length) return false;
      let near = false;
      for (let i = 0; i < 3; i++) {
        _v.lerpVectors(cap.start, cap.end, i / 2);
        t.closestPointToPoint(_v, _w);
        if (_v.distanceToSquared(_w) > cap.radius * cap.radius) continue;
        near = true;
        if (sdf(_w.x, _w.y, _w.z) + slab(t) > -cap.radius * 0.85) return false;
      }
      return near;
    },
    spherePasses(t, s) {
      if (t.k16pane >= 0) return paneData[t.k16pane & (KEEP_BIT - 1)] > 0;
      if (!t.k16dt || !active.length) return false;
      t.closestPointToPoint(s.center, _w);
      return sdf(_w.x, _w.y, _w.z) + slab(t) < -s.radius * 0.85;
    },
    nearHole(t) {
      for (const h of active) {
        t.closestPointToPoint(_v.set(h[0], h[1], h[2]), _w);
        if (_w.distanceToSquared(_v) < h[3] * h[3]) return true;
      }
      return false;
    },
    /** Rigid-body physics: the parts of triangle `t` in the cell `box` that no hole took. */
    solidParts(t, box, out) {
      const cut = slab(t), tri = new THREE.Triangle();
      const split = (a, b, c) => {
        if (!box.intersectsTriangle(tri.set(a, b, c))) return;
        const mid = new THREE.Vector3().add(a).add(b).add(c).divideScalar(3);
        const reach = Math.max(mid.distanceTo(a), mid.distanceTo(b), mid.distanceTo(c));
        let d = Infinity;
        for (const h of active) d = Math.min(d, Math.hypot(mid.x - h[0], mid.y - h[1], mid.z - h[2]) - h[3]);
        d += cut;
        if (d > reach) { out.push([a.clone(), b.clone(), c.clone()]); return; }
        if (d < -reach) return;
        if (reach < 0.15) { if (d > 0) out.push([a, b, c]); return; }
        const ab = a.clone().lerp(b, 0.5), bc = b.clone().lerp(c, 0.5), ca = c.clone().lerp(a, 0.5);
        split(a, ab, ca); split(ab, b, bc); split(ca, bc, c); split(ab, bc, ca);
      };
      split(t.a, t.b, t.c);
    },

    // ---- doors and switches (main.js)
    /** The meshes of the leaves that the segment can hit. */
    doorsOn(o, d, len, out) {
      for (const door of doors) {
        const t = THREE.MathUtils.clamp(_v.subVectors(door.at, o).dot(d), 0, len);
        if (_v.copy(o).addScaledVector(d, t).distanceToSquared(door.at) < door.reach * door.reach) out.push(...door.meshes);
      }
      return out;
    },
    /** The interior behind the door is there. */
    usable: (door) => door.house.chunks.get(door.chunk)?.state === 'ready',
    /** The leaf turned (main.js `animateDoors`); `was` = its angle before. */
    turned(door, was) {
      doorsDirty = true;
      if (was !== 0 && door.angle !== 0) return;
      _c.copy(door.at).y += 1;
      audio.play(door.angle === 0 ? 'door_close' : 'door_open', _c, 0.7);
    },
    /** The own player opened or closed a door. */
    useDoor(door) { this.setDoor(door.town, door.target); },
    setDoor(i, v) {
      if (v) doorState.set(i, v); else doorState.delete(i);
      const door = doors.find((d) => d.town === i);
      if (door) door.target = v;
    },
    aimSwitch(ray) {
      let best = null;
      for (const h of houses.values()) {
        if (h.box.distanceToPoint(ray.origin) > SWITCH_FAR) continue;
        for (const r of h.rooms) {
          if (!r.shown || !r.swPos || r.swPos.distanceToSquared(ray.origin) > (SWITCH_FAR + SWITCH_R) ** 2) continue;
          const t = _v.subVectors(r.swPos, ray.origin).dot(ray.direction);
          if (t < 0 || t > (best?.dist ?? SWITCH_FAR) || _v.copy(ray.origin).addScaledVector(ray.direction, t).distanceToSquared(r.swPos) > SWITCH_R * SWITCH_R) continue;
          best = { i: r.key, dist: t, on: r.on, town: true };
        }
      }
      return best;
    },
    toggle(i) {
      const r = roomOf(i);
      if (!r) return false;
      this.setSwitch(i, !r.on, now());
      return r.on;
    },
    setSwitch(i, on, at) {
      swState.set(i, { on, at });
      const r = roomOf(i);
      if (!r) return;
      const was = r.on;
      relight(r, Math.max(at, now()));
      if (r.swPos && was !== r.on && r.shown) audio.play('switch', r.swPos);
    },

    // ---- the server (game.js)
    setServer(t) {
      doorState.clear();
      swState.clear();
      for (const i of brokenPanes) setPane(i, false);
      brokenPanes.clear();
      brokenLamps.clear();
      for (const [i, v] of t.door) doorState.set(i, v);
      for (const [i, on, at] of t.sw) swState.set(i, { on: !!on, at });
      for (const i of t.g) { brokenPanes.add(i); setPane(i, true); }
      for (const i of t.l) brokenLamps.add(i);
      for (const d of doors) d.target = doorState.get(d.town) ?? 0;
      holes = t.holes.map((h) => [...h]);
      holesChanged();
    },
    breakParts({ g = [], l = [] }, dir = null, quiet = false) {
      for (const i of g) breakPane(i, dir, quiet);
      for (const i of l) breakLamp(i, dir, quiet);
    },
    mendParts({ g = [], l = [] }) {
      for (const i of g) { brokenPanes.delete(i); setPane(i, false); }
      const T = now();
      for (const i of l) {
        brokenLamps.delete(i);
        const r = roomOf(i);
        if (r) relight(r, T);
      }
    },
    /** A blast hole of the server; true when it reaches a detailed house (else nothing breaks there). */
    addHole(p, r) {
      const h = [p[0], p[1], p[2], r];
      holes.push(h);
      if (!reaches(h)) return false;
      holesChanged(h);
      // what was in the hole is gone; the server does not count it as broken
      const at = new THREE.Vector3(...p);
      const parts = blastParts(at, r, r);
      this.breakParts(parts, null, true);
      return true;
    },
    /** The server mended the `n` oldest holes. */
    heal(n) {
      holes.splice(0, n);
      holesChanged();
    },
    reset() { this.setServer({ door: [], sw: [], g: [], l: [], holes: [] }); },

    /** The room (or the house) of a game point for the HUD: { house, name } or null. */
    loc(x, z, feet) {
      const h = houseAt(x, feet + 1, z);
      return h && { house: h.id, name: roomAt(x, feet + 1, z)?.name ?? '' };
    },
    update(dt) {
      if (ready.length) showChunk(...ready.shift());
      if ((planTimer -= dt) <= 0) { planTimer = 0.2; if (link) planChunks(); }
      if ((roomTimer -= dt) <= 0) {
        roomTimer = 1;
        const T = now();
        for (const h of houses.values()) for (const r of h.rooms) if (T >= r.next || T < r.seen) relight(r, T);
      }
      if ((holeTimer -= dt) <= 0) { holeTimer = 0.5; if (active.length || cutting) nearHoles(); }
      if ((fixtureTimer -= dt) <= 0) { fixtureTimer = 1; fixturesDirty = doorsDirty = true; }
      if (fixturesDirty) drawFixtures();
      if (doorsDirty) drawDoors();
      if ((dryTimer -= dt) <= 0) {
        dryTimer = 1;
        const cam = camera.position;
        const near = [...houses.values()].filter((h) => h.chunks.size).sort((a, b) => a.box.distanceToPoint(cam) - b.box.distanceToPoint(cam)).slice(0, 4);
        const rows = near.flatMap(roofs);
        if (rows.length > near.length) rows.sort((a, b) => Math.hypot(a[0] - cam.x, a[1] - cam.z) - Math.hypot(b[0] - cam.x, b[1] - cam.z));
        autumn.setHouses(rows.map((r) => ({ rect: r, top: r[5] })));
      }
      if (roomsDirty) { roomsDirty = false; roomTex.needsUpdate = true; }
      if (panesDirty) { panesDirty = false; paneTex.needsUpdate = true; }
    },
    /** For the shader queue: a quad of each material, never drawn. */
    warmStart() {
      const g = new THREE.Group();
      g.visible = false;
      quads.forEach((q) => {
        const geo = q.geometry.clone(), n = geo.attributes.position.count;
        // the meshes of the tiles have a colour without alpha: another program than with it
        geo.setAttribute('color', new THREE.Float32BufferAttribute(new Float32Array(n * 3).fill(1), 3));
        geo.setAttribute('_feature_id_1', new THREE.Float32BufferAttribute(new Float32Array(n), 1));
        const mesh = new THREE.Mesh(geo, q.material);
        mesh.castShadow = mesh.receiveShadow = true;
        g.add(mesh);
      });
      // the instanced parts: the lamps, the switches and the doors with a colour, the props of the street with and without
      const add = (geometry, material, tinted) => {
        const im = new THREE.InstancedMesh(geometry, material, 1);
        if (tinted) im.instanceColor = new THREE.InstancedBufferAttribute(new Float32Array(3), 3);
        im.castShadow = im.receiveShadow = true;
        g.add(im);
      };
      for (const [geometry, material] of samples) add(geometry, material, true);
      for (const src of Object.values(props).flat()) for (const tinted of [false, true]) add(src.geometry, src.material, tinted);
      return g;
    },
    /** The materials with the holes while `fn` runs. */
    withCut(fn) {
      const was = cutting;
      setCutting(true);
      try { fn(); } finally { setCutting(was); }
    },
    /** The programs without holes are compiled (main.js `prepareRest`): the tiles of town.js come into the scene. */
    drawable: false,
    get cutReady() { return cutReady; },
    set cutReady(on) { cutReady = on; },
    state: () => ({
      houses: houses.size, chunks: [...houses.values()].flatMap((h) => [...h.chunks.values()].filter((c) => c.state === 'ready').map((c) => [h.id, c.c])),
      loading: inflight, ready: ready.length, doors: doors.length, lit: [...houses.values()].reduce((n, h) => n + h.rooms.filter((r) => r.lit).length, 0),
      holes: holes.length, active: active.length, panes: brokenPanes.size, lamps: brokenLamps.size,
    }),
    houses,
  };
  destruction.world.setDetail(api);
  // the lit lamps near the camera, on its floor, for the real lights with shadows
  lights.setExternal((out) => {
    const cam = camera.position, here = roomAt(cam.x, cam.y, cam.z);
    for (const h of houses.values()) {
      if (h.box.distanceToPoint(cam) > REAL_REACH) continue;
      for (const r of h.rooms) {
        if (!r.shown || !r.lit) continue;
        const d = r.lamp.pos.distanceTo(cam), up = r.lamp.pos.y - cam.y;
        if (d > REAL_REACH || up < -0.6 || up > 3) continue;
        r.lamp.score = d - (r === here ? 100 : 0);
        out.push(r.lamp);
      }
    }
  });
  return api;
}
