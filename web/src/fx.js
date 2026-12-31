import * as THREE from 'three';
import { asset } from './assets.js';
import { FX_LAYER, SOFT, FOG } from './autumn.js';
import { GUN } from './arsenal.js';
import { createPits } from './pits.js';
import { createSoot } from './soot.js';

// Shot effects: bullet holes and stains (decals), dust, chips, sparks, blood, muzzle flashes, rocket trails,
// electric arcs.
// Atlases from blender/build_props.py: fx/decals.png + fx/decals_n.png (4 x 4 tiles). From blender/build_fx.py:
// fx/particles.png (4 x 4 tiles) and fx/volumes.png (the flipbooks of fire, smoke and dust).

const SURFACES = {
  plaster: ['dt_ex_plaster', 'dt_ex_plaster_worn', 'dt_ex_panel', 'dt_ex_plinth', 'dt_ex_concrete', 'dt_ex_roof_slate', 'dt_ex_roof_felt', 'dt_in_wall_stripe', 'dt_in_wall_rhomb', 'dt_in_wall_floral', 'dt_in_wall_herring', 'dt_in_plaster', 'dt_in_whitewash', 'dt_in_paint', 'dt_in_concrete', 'dt_in_misc', 'dt_st_concrete', 'dt_blind', 'dt_rd_concrete_slab', 'dt_in_props', 'dt_ex_props', 'gar_slate', 'gar_slate_dark', 'gar_slate_brown', 'gar_felt', 'gar_concrete', 'gar_pebble', 'gar_floor', 'plaster', 'whitewash', 'ceiling', 'wallpaper', 'wallpaper_hall', 'kitchen_paint', 'stairpaint', 'insert', 'screen', 'stone', 'plinth', 'concrete', 'sands_concrete', 'porch', 'moss', 'curb', 'terrazzo', 'roof', 'insulation', 'seam', 'k18_panel', 'k18_infill', 'k18_shield', 'k14_panel', 'k14_infill', 'k14_base', 'wt_concrete', 'wt_radome', 'k22_stone', 'k22_cast', 'k22_foundation', 'k22_closure', 'k22_bitumen', 'town_wall_plaster', 'town_wall_panel', 'town_plinth', 'town_fence', 'town_fence_far', 'town_far', 'town_curb', 'town_sleeper', 'town_pole', 'town_wallpaper', 'town_ceiling', 'town_frame', 'town_roof_felt', 'town_roof_slate',
    'kv_concrete', 'kv_conc_floor', 'kv_boulder', 'kv_slate', 'kv_slate_brown', 'kv_felt', 'kv_wp2', 'kv_paint_office', 'kv_paint_green', 'kv_paint_shop', 'kv_plaster_beige', 'kv_plaster_lime', 'kv_pebble', 'kv_pebble_dark', 'kv_panel_grey', 'kv_slate_old', 'kv_slate_dark',
    ...['pink', 'pale', 'yellow', 'white', 'peach', 'orange', 'green', 'hut'].map((n) => `kv_plaster_${n}`)],
  brick: ['dt_ex_brick_red', 'dt_ex_brick_old', 'dt_ex_brick_silicate', 'dt_ex_roof_tile', 'dt_rubble', 'dt_st_brick', 'gar_brick', 'gar_redbrick', 'gar_inner', 'brick', 'k18_brick', 'k14_brick', 'k22_silicate', 'k22_rainbrick', 'town_wall_brick', 'town_wall_silicate', 'kv_brick_white', 'kv_brick_rose', 'kv_brick_redpaint', 'kv_brick_red', 'kv_brick_chimney', 'kv_brick_old', 'kv_brick_yellow'],
  wood: ['dt_ex_boards_h', 'dt_ex_boards_v', 'dt_ex_boards_peel', 'dt_ex_boards_green', 'dt_ex_log', 'dt_ex_trim', 'dt_in_floor_planks', 'dt_in_wood', 'dt_in_wood_dark', 'dt_st_wood', 'dt_in_floor_parquet', 'lake_paint', 'gar_wood', 'gar_ceil', 'gar_shelf', 'door_planks', 'bench_wood', 'parquet', 'boards', 'door_white', 'door_apartment', 'handrail', 'frame', 'sash', 'k18_door', 'k14_door', 'furn_veneer', 'furn_laminate', 'pond_bark', 'pond_cut', 'town_wall_wood', 'town_door', 'kv_paint', 'kv_door_shed', 'kv_door_red', 'kv_door_green', 'kv_wood_old', 'kv_wood_log', 'kv_wood_brown', 'kv_wood_green', 'kv_wood_pale'],
  metal: ['dt_ex_metal', 'dt_ex_roof_metal', 'dt_in_metal', 'dt_in_enamel', 'dt_st_metal', 'dt_st_sign', 'dt_st_lamp', 'dt_st_mesh', 'dt_st_wire', 'dt_st_rust', 'lake_roof', 'lake_solid', 'lake_mesh', 'gar_door', 'gar_zinc', 'gar_white', 'gar_blue', 'gar_maroon', 'gar_steel', 'gar_redsteel', 'gar_rust', 'gar_pipe', 'gar_black', 'gar_yellow', 'gar_tool', 'gar_jar', 'k14_steel_door', 'k14_sheet_green', 'k14_sheet_orange', 'k14_sheet_white', 'k14_sheet_rust', 'galvanized', 'grate', 'drip', 'metal_dark', 'flashing', 'vent', 'sign', 'k18_gutter', 'wt_tank', 'wt_tank_low', 'wt_rust', 'wt_booth', 'wt_roof', 'wt_door', 'wt_mesh', 'wt_red', 'wt_white', 'wt_rru', 'wt_dish', 'wt_louvre', 'wt_rack', 'wt_beacon', 'furn_enamel', 'furn_metal', 'door_brass', 'town_roof_metal', 'town_rail', 'town_rail_top', 'town_barrier', 'town_sign', 'town_lamp', 'town_cabinet', 'car_body', 'car_burnt', 'kv_metal', 'kv_door_sub', 'kv_door_rust', 'kv_tank', 'kv_wall_white',
    ...['grey', 'green', 'white', 'yellow', 'old', 'red'].map((n) => `kv_sheet_${n}`)],
  tile: ['dt_in_tile', 'dt_in_floor_tile', 'tile_floor', 'tile_wall', 'kitchen_floor', 'furn_dark'],
  soft: ['dt_in_floor_lino', 'dt_in_floor_lino_brown', 'dt_in_fabric', 'dt_in_carpet', 'dt_in_carpet_wall', 'dt_st_hay', 'dt_st_film', 'gar_rubber', 'linoleum', 'town_linoleum', 'mat', 'furn_fabric', 'furn_bedding', 'furn_carpet', 'furn_carpet_wall', 'door_leather', 'kv_small'],
  asphalt: ['dt_rd_asphalt', 'dt_rd_asphalt_old', 'dt_rd_gravel', 'dt_rd_sett', 'dt_rd_paver', 'dt_rd_tar', 'dt_rd_curb', 'asphalt', 'kv_asphalt_old', 'kv_asphalt_lot', 'town_asphalt', 'town_pavement', 'town_ballast'],
  grass: ['dt_rd_dirt', 'dt_rd_mud', 'dt_rd_puddle', 'dt_rd_stubble', 'dt_rd_ploughed', 'dt_rd_winter', 'dt_st_shrub', 'lake_sand', 'lake_soil', 'lake_bed', 'lake_gravel', 'gar_dirt', 'grass', 'town_grass', 'dirt', 'town_dirt', 'soil', 'leaf', 'petal', 'pond_mud', 'pond_willow', 'park_floor', 'kv_sand', 'kv_chips', 'kv_soil', 'kv_hay', 'kv_manure', 'kv_track', 'sands_sand', 'sands_turf', 'sands_cliff', 'sands_road'],
};
const SURFACE_OF = new Map();
for (const [s, names] of Object.entries(SURFACES)) for (const n of names) SURFACE_OF.set(n, s);

/** Surface class of a building material: plaster, brick, wood, metal, tile, soft, asphalt or grass. */
export function surfaceOf(materialName = '') {
  return SURFACE_OF.get(materialName.replace(/^k16_/, '')) ?? 'plaster';
}

// decal atlas tiles
export const TILE = {
  plasterA: 0, plasterB: 1, plasterSoft: 2, brick: 3, woodA: 4, woodB: 5, metal: 6, ceramic: 7, asphalt: 8,
  bloodA: 9, bloodB: 10, drops: 11, scorch: 12, woundCloth: 13, woundSkin: 14, armorScuff: 15,
};
const HOLE_TILES = { plaster: [0, 1], soft: [2], brick: [3], wood: [4, 5], metal: [6], tile: [7], asphalt: [8], grass: [] };
const HOLE_SIZE = { metal: 0.05, asphalt: 0.08 };
// particle atlas tiles; 8..11 and 12..15 are 4 variants of each flash. A tile from 16 is a flipbook of fx/volumes.png:
// 16 + the book (BOOK_GLSL).
export const P = { smoke: 0, dust: 1, spark: 2, drop: 3, chip: 4, glitter: 5, shard: 6, glow: 7, flashSide: 8, flashFront: 12,
  fireBook: 16, smokeBook: 17, dustBook: 18 };
const FLASH_JET = P.flashSide + 3;      // the side flash without the jets of a muzzle brake
const variant = (tile) => tile + Math.floor(Math.random() * 4);

const DECALS = 2048;
const DOOR_DECALS = 16, DOOR_TOTAL = 64;
const CAP_NORMAL = 2200, CAP_ADD = 800;
const MAX_ZAPS = 12;          // electric arcs at one time

const rand = (a, b) => a + Math.random() * (b - a);
const pick = (a) => a[Math.floor(Math.random() * a.length)];

const _m = new THREE.Matrix4(), _q = new THREE.Quaternion(), _s = new THREE.Vector3(), _z = new THREE.Vector3(0, 0, 1);
const _v = new THREE.Vector3(), _w = new THREE.Vector3(), _n = new THREE.Vector3(), _ray = new THREE.Ray();
const _dn = new THREE.Vector3(), _roll = new THREE.Quaternion(), _zero = new THREE.Matrix4().makeScale(0, 0, 0), _c = new THREE.Color();
const _ax = new THREE.Vector3(), _ay = new THREE.Vector3(), _al = new THREE.Vector3();
const DOWN = new THREE.Vector3(0, -1, 0);

/**
 * The flipbooks of fx/volumes.png (blender/build_fx.py). Book 0 = a fireball (8 x 4 frames, the top half), 1 = a puff
 * of smoke (4 x 4, the bottom left quarter), 2 = a burst of dust (4 x 4, the bottom right quarter); frame 0 at the top
 * left. A texel has sqrt(heat, light × opacity, opacity): `k16BookSample` squares it. The light is premultiplied.
 * Vertex: `k16Book` gives the uv of the 2 frames of the life fraction `t` and their blend.
 */
export const BOOK_GLSL = /* glsl */ `
  float k16BookFrames(float book) { return book < 0.5 ? 32.0 : 16.0; }
  vec2 k16BookUv(float book, float f, vec2 q) {
    float cols = book < 0.5 ? 8.0 : 4.0;
    vec2 o = book < 0.5 ? vec2(0.0, 0.5) : vec2(book < 1.5 ? 0.0 : 0.5, 0.0);
    return o + (vec2(mod(f, cols), 3.0 - floor(f / cols)) + q) * 0.125;
  }
  void k16Book(float book, float t, vec2 q, out vec4 uv2, out float blend) {
    float last = k16BookFrames(book) - 1.0, f = clamp(t, 0.0, 1.0) * last, f0 = floor(f);
    uv2 = vec4(k16BookUv(book, f0, q), k16BookUv(book, min(f0 + 1.0, last), q));
    blend = f - f0;
  }
  vec3 k16BookSample(sampler2D tex, vec4 uv2, float blend) {
    vec3 s = mix(texture2D(tex, uv2.xy).rgb, texture2D(tex, uv2.zw).rgb, blend);
    return s * s;
  }
  // the colour of a flame of heat h (0..1), linear: dark red at the edge, deep orange, yellow white in the core. The
  // tone mapping (AgX) turns a bright red-orange to pink: the orange has more green than hot_colour of build_fx.py,
  // and little blue below the core.
  vec3 k16HeatColor(float h) {
    vec3 c = mix(vec3(0.3, 0.01, 0.0), vec3(0.8, 0.1, 0.0), smoothstep(0.0, 0.3, h));
    c = mix(c, vec3(1.0, 0.3, 0.01), smoothstep(0.3, 0.6, h));
    c = mix(c, vec3(1.0, 0.5, 0.06), smoothstep(0.6, 0.85, h));
    return mix(c, vec3(1.0, 0.72, 0.3), smoothstep(0.85, 1.0, h));
  }`;

let volumes = null;
/** The texture of the flipbooks (one GPU texture for fx.js and destruction.js). */
export function volumesTexture() {
  if (!volumes) {
    volumes = new THREE.TextureLoader().load(asset('fx/volumes.png'));      // data: no colour space
    volumes.generateMipmaps = true;
  }
  return volumes;
}

// a random unit vector inside the cone of half-angle `ang` around the unit vector `axis`
function coneDir(axis, ang, out) {
  const cosA = Math.cos(ang);
  const z = cosA + Math.random() * (1 - cosA), phi = Math.random() * Math.PI * 2, r = Math.sqrt(1 - z * z);
  _w.set(r * Math.cos(phi), r * Math.sin(phi), z);
  _q.setFromUnitVectors(_z, axis);
  return out.copy(_w).applyQuaternion(_q);
}

/**
 * @param {object} o
 * @param {THREE.Scene} o.scene
 * @param {import('three/addons/math/Octree.js').Octree} o.octree    building collision (triangles carry `surface`)
 * @param {object} o.world     destruction.world: rayDistance, sdf (holes)
 * @param {object} o.light     lights.js: `patch(material)` adds the light of the lamps
 * @param {{ value: THREE.Color }} o.ambient   light on smoke, dust and chips (autumn.js `light`)
 */
export function createFx({ scene, octree, world, light, ambient }) {
  const loader = new THREE.TextureLoader();
  const srgb = (t) => { t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 4; return t; };
  const decalTex = srgb(loader.load(asset('fx/decals.png')));
  const decalNor = loader.load(asset('fx/decals_n.png'));
  decalNor.anisotropy = 4;
  const partTex = srgb(loader.load(asset('fx/particles.png')));
  const volTex = volumesTexture();

  // ---------------------------------------------------------------- decals
  const decalMat = new THREE.MeshStandardMaterial({
    map: decalTex, normalMap: decalNor, transparent: true, depthWrite: false, roughness: 0.85,
    polygonOffset: true, polygonOffsetFactor: -4, polygonOffsetUnits: -4,
  });
  decalMat.onBeforeCompile = (shader) => {
    shader.vertexShader = 'attribute float aTile;\n' + shader.vertexShader.replace('#include <uv_vertex>', `#include <uv_vertex>
      vec2 k16Tile = vec2(mod(aTile, 4.0), 3.0 - floor(aTile / 4.0));
      vMapUv = (vMapUv + k16Tile) * 0.25;
      vNormalMapUv = (vNormalMapUv + k16Tile) * 0.25;`);
  };
  decalMat.customProgramCacheKey = () => 'k16decal';
  light.patch(decalMat);
  const plane = new THREE.PlaneGeometry(1, 1);

  function decalMesh(cap) {
    const geo = plane.clone();
    const tiles = new THREE.InstancedBufferAttribute(new Float32Array(cap), 1);
    tiles.setUsage(THREE.DynamicDrawUsage);
    geo.setAttribute('aTile', tiles);
    const mesh = new THREE.InstancedMesh(geo, decalMat, cap);
    mesh.instanceMatrix.setUsage(THREE.DynamicDrawUsage);
    for (let i = 0; i < cap; i++) mesh.setMatrixAt(i, _zero);
    mesh.frustumCulled = false;
    mesh.receiveShadow = true;
    mesh.renderOrder = 1;
    return mesh;
  }
  // the same material without instances: its program is that of the pits
  const sootMat = new THREE.MeshStandardMaterial({ name: 'k16_soot', map: decalTex, normalMap: decalNor, transparent: true, depthWrite: false, roughness: 0.85, polygonOffset: true, polygonOffsetFactor: -4, polygonOffsetUnits: -4 });
  light.patch(sootMat);
  const soot = createSoot({ scene, world, material: sootMat, tile: (u, v) => [(TILE.scorch % 4 + u) / 4, (3 - Math.floor(TILE.scorch / 4) + v) / 4] });
  const decals = decalMesh(DECALS);
  decals.count = 0;
  scene.add(decals);
  const decalPos = new Float32Array(DECALS * 3);
  const decalLive = new Uint8Array(DECALS);
  let decalNext = 0, decalCount = 0, holeCheck = 0, sweepGen = -1, sweepLeft = 0;

  // world matrix of a decal at `p` on the plane with normal `n`: 3 mm off the surface. Without `along` the roll is
  // random; with `along` the local x axis lies along the projection of `along` on the plane, `stretch` times longer.
  function decalMatrix(p, n, size, out, along = null, stretch = 1) {
    _q.setFromUnitVectors(_z, _n.copy(n).normalize());
    let roll = Math.random() * Math.PI * 2;
    if (along) {
      _ax.set(1, 0, 0).applyQuaternion(_q);
      _ay.copy(along).addScaledVector(_n, -along.dot(_n));
      // sin of the roll = (_ax × _ay) · n (written out: `p` can be one of the module temps)
      const sin = (_ax.y * _ay.z - _ax.z * _ay.y) * _n.x + (_ax.z * _ay.x - _ax.x * _ay.z) * _n.y + (_ax.x * _ay.y - _ax.y * _ay.x) * _n.z;
      if (_ay.lengthSq() > 1e-8) roll = Math.atan2(sin, _ax.dot(_ay));
    }
    _roll.setFromAxisAngle(_z, roll);
    _q.multiply(_roll);
    const s = size * rand(0.8, 1.2);
    return out.compose(_v.copy(p).addScaledVector(_n, 0.003), _q, _s.set(s * stretch, s, s));
  }

  function decal(point, normal, tile, size, along = null, stretch = 1) {
    const i = decalNext;
    decalNext = (decalNext + 1) % DECALS;
    decals.setMatrixAt(i, decalMatrix(point, normal, size, _m, along, stretch));
    decals.geometry.attributes.aTile.setX(i, tile);
    decals.geometry.attributes.aTile.needsUpdate = true;
    decals.instanceMatrix.needsUpdate = true;
    point.toArray(decalPos, i * 3);
    if (!decalLive[i]) decalCount++;
    decalLive[i] = 1;
    decals.count = Math.max(decals.count, i + 1);
  }
  function killDecal(i) {
    if (!decalLive[i]) return;
    decalLive[i] = 0;
    decalCount--;
    decals.setMatrixAt(i, _zero);
    decals.instanceMatrix.needsUpdate = true;
  }

  // door decals: one small InstancedMesh per door node, 64 in all (the oldest is reused)
  const doorRing = [];      // { mesh, slot } oldest first
  function decalOnDoor(doorNode, point, normal, tile, size, along = null, stretch = 1) {
    let mesh = doorNode.userData.fxDecals;
    if (!mesh) {
      mesh = doorNode.userData.fxDecals = decalMesh(DOOR_DECALS);
      mesh.userData.used = [];      // slot order, oldest first
      doorNode.add(mesh);
    }
    if (doorRing.length >= DOOR_TOTAL) freeDoorSlot(doorRing[0]);
    let slot = -1;
    for (let s = 0; s < DOOR_DECALS; s++) if (!mesh.userData.used.includes(s)) { slot = s; break; }
    if (slot < 0) {
      slot = mesh.userData.used[0];
      freeDoorSlot(doorRing.find((e) => e.mesh === mesh && e.slot === slot));
    }
    doorNode.updateWorldMatrix(true, false);
    const lp = doorNode.worldToLocal(_w.copy(point));
    const ln = _dn.copy(normal).transformDirection(_m.copy(doorNode.matrixWorld).invert());
    const la = along && _al.copy(along).transformDirection(_m);
    mesh.setMatrixAt(slot, decalMatrix(lp, ln, size, _m, la, stretch));
    mesh.geometry.attributes.aTile.setX(slot, tile);
    mesh.geometry.attributes.aTile.needsUpdate = true;
    mesh.instanceMatrix.needsUpdate = true;
    mesh.userData.used.push(slot);
    doorRing.push({ mesh, slot });
  }
  function freeDoorSlot(e) {
    doorRing.splice(doorRing.indexOf(e), 1);
    e.mesh.userData.used.splice(e.mesh.userData.used.indexOf(e.slot), 1);
    e.mesh.setMatrixAt(e.slot, _zero);
    e.mesh.instanceMatrix.needsUpdate = true;
  }

  // ---------------------------------------------------------------- particles
  // Camera-facing quads. Each particle either turns by `rot` or stretches along an axis (its velocity, or a fixed axis).
  // A tile of the atlas, or a flipbook (tile 16 + book): its frame follows the age of the particle.
  const VERT = /* glsl */ `
    attribute vec3 iPos;
    attribute vec4 iAxis;     // xyz direction, w length factor (<= 1: no stretch, rotate instead)
    attribute vec4 iColor;
    attribute vec4 iMisc;     // size, rotation, tile, age / life
    varying vec2 vUv;
    varying vec4 vUv2;        // flipbook: the uv of 2 frames
    varying float vBlend, vBook;
    varying vec4 vColor;
    varying float vK16Z;
    ${BOOK_GLSL}
    #include <fog_pars_vertex>
    void main() {
      vec4 mvPosition = viewMatrix * vec4(iPos, 1.0);
      vec2 c = position.xy;
      float size = iMisc.x;
      vec2 off, q = uv;
      if (iAxis.w > 1.001) {
        vec2 a = (viewMatrix * vec4(iAxis.xyz, 0.0)).xy;
        float l = length(a);
        vec2 d = l > 1e-4 ? a / l : vec2(0.0, 1.0);
        // (d.y, -d.x) keeps the front face to the camera: with (-d.y, d.x) the quad is mirrored and culled
        off = d * c.y * size * mix(1.0, iAxis.w, l) + vec2(d.y, -d.x) * c.x * size;
        q = uv.yx;      // the long side of a sprite (the u of the atlas) goes along the axis
      } else {
        float s = sin(iMisc.y), co = cos(iMisc.y);
        off = mat2(co, s, -s, co) * c * size;
      }
      mvPosition.xy += off;
      vK16Z = -mvPosition.z;
      gl_Position = projectionMatrix * mvPosition;
      vBook = iMisc.z - 16.0;
      if (vBook > -0.5) k16Book(vBook, iMisc.w, q, vUv2, vBlend);
      vUv = (q + vec2(mod(iMisc.z, 4.0), 3.0 - floor(iMisc.z / 4.0))) * 0.25;
      vColor = iColor;
      #include <fog_vertex>
    }`;
  const FRAG = /* glsl */ `
    #include <packing>
    uniform highp sampler2D k16Depth;
    uniform vec3 k16Soft;
    uniform float uSoft;
    varying float vK16Z;
    uniform sampler2D map, vol;
    uniform float gain;
    uniform vec3 k16Amb;
    varying vec2 vUv;
    varying vec4 vUv2;
    varying float vBlend, vBook;
    varying vec4 vColor;
    ${BOOK_GLSL}
    #include <fog_pars_fragment>
    void main() {
      vec4 t;
      if (vBook > -0.5) {
        vec3 s = k16BookSample(vol, vUv2, vBlend);
        #ifdef ADDITIVE
        t = vec4(k16HeatColor(s.x), s.x);          // the flame
        #else
        t = vec4(vec3(0.3 + 0.7 * s.y / max(s.z, 0.02)), s.z);     // white smoke, lit from above
        #endif
      } else t = texture2D(map, vUv);
      float a = t.a * vColor.a;
      // soft particles: fade where the world is near behind (the depth test is off then: this also hides them)
      if (k16Soft.x > 0.5) {
        float sz = -perspectiveDepthToViewZ(texelFetch(k16Depth, ivec2(gl_FragCoord.xy), 0).r, k16Soft.y, k16Soft.z);
        a *= clamp((sz - vK16Z) / uSoft, 0.0, 1.0);
      }
      if (a < 0.004) discard;
      gl_FragColor = vec4(t.rgb * vColor.rgb * gain, a);
      #ifdef ADDITIVE
      gl_FragColor.rgb *= a;
      #else
      gl_FragColor.rgb *= k16Amb;      // the light of the day and of the lamps
      #endif
      #include <tonemapping_fragment>
      #include <colorspace_fragment>
      #include <fog_fragment>
    }`;

  class Particles {
    constructor(cap, additive) {
      this.cap = cap;
      this.n = 0;
      const g = new THREE.InstancedBufferGeometry();
      g.index = plane.index;
      g.setAttribute('position', plane.attributes.position);
      g.setAttribute('uv', plane.attributes.uv);
      const attr = (k) => {
        const a = new THREE.InstancedBufferAttribute(new Float32Array(cap * k), k);
        a.setUsage(THREE.DynamicDrawUsage);
        return a;
      };
      this.aPos = attr(3);
      this.aAxis = attr(4);
      this.aColor = attr(4);
      this.aMisc = attr(4);
      g.setAttribute('iPos', this.aPos);
      g.setAttribute('iAxis', this.aAxis);
      g.setAttribute('iColor', this.aColor);
      g.setAttribute('iMisc', this.aMisc);
      g.instanceCount = 0;
      const mat = new THREE.ShaderMaterial({
        vertexShader: VERT, fragmentShader: FRAG, transparent: true, depthWrite: false, fog: true,
        blending: additive ? THREE.CustomBlending : THREE.NormalBlending,
        uniforms: THREE.UniformsUtils.merge([THREE.UniformsLib.fog, { map: { value: null }, gain: { value: additive ? 1.0 : 0.6 } }]),
        defines: additive ? { ADDITIVE: '' } : {},
      });
      if (additive) {
        mat.blendSrc = THREE.OneFactor;
        mat.blendDst = THREE.OneFactor;
        mat.blendEquation = THREE.AddEquation;
      }
      mat.uniforms.map.value = partTex;
      mat.uniforms.vol = { value: volTex };
      mat.uniforms.k16Amb = ambient;      // shared with autumn.js (a merge would copy it)
      Object.assign(mat.uniforms, FOG, { k16Depth: SOFT.k16Depth, k16Soft: SOFT.k16Soft, uSoft: { value: additive ? 0.05 : 0.15 } });
      this.mesh = new THREE.Mesh(g, mat);
      this.mesh.frustumCulled = false;
      this.mesh.layers.set(FX_LAYER);
      this.mesh.onBeforeRender = (r, s, cam, geo, m) => { m.depthTest = SOFT.k16Soft.value.x < 0.5; };
      this.mesh.renderOrder = 3;
      // state, one record of S floats per particle
      this.s = new Float32Array(cap * Particles.S);
      this.geo = g;
    }
    // record layout
    static S = 26;
    add(o) {
      if (this.n >= this.cap) return;
      const s = this.s, b = this.n++ * Particles.S;
      s[b] = o.p.x; s[b + 1] = o.p.y; s[b + 2] = o.p.z;
      s[b + 3] = o.v.x; s[b + 4] = o.v.y; s[b + 5] = o.v.z;
      s[b + 6] = 0; s[b + 7] = o.life;
      s[b + 8] = o.s0; s[b + 9] = o.s1;
      s[b + 10] = o.r; s[b + 11] = o.g; s[b + 12] = o.b; s[b + 13] = o.a;
      s[b + 14] = o.tile; s[b + 15] = o.drag; s[b + 16] = o.gravity; s[b + 17] = o.stretch;
      s[b + 18] = o.rot; s[b + 19] = o.spin;
      s[b + 20] = o.ax; s[b + 21] = o.ay; s[b + 22] = o.az; s[b + 23] = o.alen;
      s[b + 24] = o.floor; s[b + 25] = o.flags;
    }
    update(dt) {
      const s = this.s, S = Particles.S;
      const pos = this.aPos.array, axis = this.aAxis.array, col = this.aColor.array, misc = this.aMisc.array;
      let i = 0;
      while (i < this.n) {
        const b = i * S;
        s[b + 6] += dt;
        if (s[b + 6] >= s[b + 7]) {
          this.n--;
          if (i < this.n) s.copyWithin(b, this.n * S, this.n * S + S);
          continue;
        }
        const flags = s[b + 25];
        const resting = flags & 4;
        if (!resting) {
          const damp = Math.exp(-s[b + 15] * dt);
          s[b + 3] *= damp; s[b + 4] *= damp; s[b + 5] *= damp;
          s[b + 4] -= s[b + 16] * 9.81 * dt;
          s[b] += s[b + 3] * dt; s[b + 1] += s[b + 4] * dt; s[b + 2] += s[b + 5] * dt;
          s[b + 18] += s[b + 19] * dt;
          // landing on the floor found at spawn: a blood drop leaves a stain, glass glitter stays
          if (s[b + 4] < 0 && s[b + 1] < s[b + 24] + 0.003) {
            if (flags & 1) {
              if (Math.random() < 0.4) decal(_v.set(s[b], s[b + 24], s[b + 2]), _n.set(0, 1, 0), TILE.drops, rand(0.05, 0.12));
              s[b + 6] = s[b + 7];
              i++;
              continue;
            }
            s[b + 1] = s[b + 24] + 0.003;
            s[b + 3] = s[b + 4] = s[b + 5] = 0;
            s[b + 25] = flags | 4;
          }
        }
        const t = s[b + 6] / s[b + 7];
        // a flipbook thins out by itself: it fades later
        const fade = flags & 2 ? Math.min(1, (1 - t) / 0.1) : s[b + 14] >= P.fireBook ? 1 - t * t : 1 - t;
        const o3 = i * 3, o4 = i * 4;
        pos[o3] = s[b]; pos[o3 + 1] = s[b + 1]; pos[o3 + 2] = s[b + 2];
        if (s[b + 23] > 1) {
          axis[o4] = s[b + 20]; axis[o4 + 1] = s[b + 21]; axis[o4 + 2] = s[b + 22]; axis[o4 + 3] = s[b + 23];
        } else if (s[b + 17] > 0 && !resting) {
          const sp = Math.hypot(s[b + 3], s[b + 4], s[b + 5]);
          axis[o4] = s[b + 3] / (sp || 1); axis[o4 + 1] = s[b + 4] / (sp || 1); axis[o4 + 2] = s[b + 5] / (sp || 1);
          axis[o4 + 3] = 1.002 + s[b + 17] * sp;
        } else axis[o4 + 3] = 1;
        col[o4] = s[b + 10]; col[o4 + 1] = s[b + 11]; col[o4 + 2] = s[b + 12]; col[o4 + 3] = s[b + 13] * fade;
        misc[o4] = s[b + 8] + (s[b + 9] - s[b + 8]) * Math.sqrt(t);
        misc[o4 + 1] = s[b + 18];
        misc[o4 + 2] = s[b + 14];
        misc[o4 + 3] = t;
        i++;
      }
      this.geo.instanceCount = this.n;
      for (const a of [this.aPos, this.aAxis, this.aColor, this.aMisc]) {
        a.clearUpdateRanges();
        a.addUpdateRange(0, this.n * a.itemSize);
        a.needsUpdate = true;
      }
    }
  }
  const normal = new Particles(CAP_NORMAL, false);
  const additive = new Particles(CAP_ADD, true);
  scene.add(normal.mesh, additive.mesh);

  const rec = { p: new THREE.Vector3(), v: new THREE.Vector3() };
  const _dir = new THREE.Vector3();
  const range = (x) => (Array.isArray(x) ? rand(x[0], x[1]) : x);

  /**
   * Emits `n` particles. spec: { n, p, v (base velocity), dir + cone (rad) + speed [a, b], spread (random m/s),
   * tile, color (hex), alpha, size [s0, s1] (or number), life [a, b], drag, gravity (x 9.81), stretch (s per m/s),
   * axis (fixed stretch direction) + axisLen, spin (rad/s), jitter (m), floor (y, NaN = none), stain (blood drops),
   * hold (fade only at the end), additive }
   */
  function particles(spec) {
    const sys = spec.additive ? additive : normal;
    _c.set(spec.color ?? 0xffffff);
    // a frame of the smoke and dust books shows its cloud smaller than the quad: `size` is the size of the cloud
    const fill = spec.tile === P.smokeBook || spec.tile === P.dustBook ? 1.8 : 1;
    const sz = spec.size ?? 0.1, s0 = (Array.isArray(sz) ? sz[0] : sz) * fill, s1 = (Array.isArray(sz) ? sz[1] : sz) * fill;
    for (let k = 0; k < (spec.n ?? 1); k++) {
      rec.p.copy(spec.p);
      if (spec.jitter) rec.p.x += rand(-1, 1) * spec.jitter, rec.p.y += rand(-1, 1) * spec.jitter, rec.p.z += rand(-1, 1) * spec.jitter;
      rec.v.set(0, 0, 0);
      if (spec.v) rec.v.copy(spec.v);
      if (spec.dir) rec.v.addScaledVector(coneDir(spec.dir, spec.cone ?? 0, _dir), range(spec.speed ?? 1));
      if (spec.spread) rec.v.add(_dir.randomDirection().multiplyScalar(spec.spread * Math.random()));
      const jit = spec.sizeJitter ?? 0.25;
      const f = 1 + rand(-jit, jit);
      rec.life = range(spec.life ?? 1) * rand(0.85, 1.15);
      rec.s0 = s0 * f; rec.s1 = s1 * f;
      rec.r = _c.r; rec.g = _c.g; rec.b = _c.b; rec.a = spec.alpha ?? 1;
      rec.tile = spec.tiles ? pick(spec.tiles) : spec.tile ?? 0;
      rec.drag = spec.drag ?? 0.5;
      rec.gravity = spec.gravity ?? 0;
      rec.stretch = spec.stretch ?? 0;
      // a flipbook is lit from above: it turns only a little
      const book = rec.tile >= P.fireBook;
      rec.rot = book ? rand(-0.35, 0.35) : Math.random() * Math.PI * 2;
      rec.spin = rand(-1, 1) * (spec.spin ?? 0) * (book ? 0.3 : 1);
      if (spec.axis) { rec.ax = spec.axis.x; rec.ay = spec.axis.y; rec.az = spec.axis.z; rec.alen = spec.axisLen ?? 2; }
      else rec.alen = 0;
      rec.floor = spec.floor ?? -1e9;
      rec.flags = (spec.stain ? 1 : 0) | (spec.hold ? 2 : 0);
      sys.add(rec);
    }
  }

  // floor height under `p` (one ray down), or -1e9
  function floorUnder(p, max = 6) {
    _ray.set(p, DOWN);
    const d = world.rayDistance(_ray, max);
    return d < max ? p.y - d : -1e9;
  }

  // ---------------------------------------------------------------- recipes
  const _refl = new THREE.Vector3(), _back = new THREE.Vector3();
  const DUST = { plaster: 0xcfcac0, soft: 0x6b5d4f, brick: 0xb0644a, wood: 0x8a6a48, metal: 0x8c8c8a, tile: 0xd8d6d0, asphalt: 0x5d5d5a, grass: 0x7a6a55 };
  const CHIP = { plaster: 0xe8e4dc, soft: 0x6b5d4f, brick: 0x8a3b26, wood: 0xa07850, metal: 0x9a9ea2, tile: 0xf0f0ec, asphalt: 0x3a3a38, grass: 0x4a3a28 };

  const CHIPS = [P.chip, P.shard];
  function dust(p, n, color, count, soft) {
    particles({ n: count, p, v: _v.copy(n).multiplyScalar(1.2), spread: 0.6, tile: P.dustBook, color, alpha: soft ? 0.45 : 0.6, size: [0.12, 0.45], life: 0.9, drag: 3 });
  }
  function chips(p, refl, color, count, size = 0.012, axis = false) {
    particles({ n: count, p, dir: refl, cone: 35 * Math.PI / 180, speed: [1.8, 3.6], tiles: CHIPS, color, size, life: 0.8, gravity: 1, drag: 0.6, spin: 14, stretch: axis ? 0.6 : 0, hold: true });
  }
  function sparks(p, dir, count, speed = [6, 9], size = 0.025) {
    particles({ n: count, p, dir, cone: 0.7, speed, tile: P.spark, color: 0xffd27a, size, life: 0.25, gravity: 1, drag: 0.8, stretch: 0.012, additive: true });
  }

  /**
   * A bullet hits a building surface: hole decal and particles. `dir` = shot direction. With `doorNode` the hole
   * goes onto that door leaf (it moves with the door); the particles stay in the world.
   */
  function impact(point, normal, surface, dir, doorNode = null) {
    const tiles = HOLE_TILES[surface] ?? HOLE_TILES.plaster;
    if (tiles.length) {
      if (doorNode) decalOnDoor(doorNode, point, normal, pick(tiles), HOLE_SIZE[surface] ?? 0.07);
      else decal(point, normal, pick(tiles), HOLE_SIZE[surface] ?? 0.07);
    }
    _refl.copy(dir).addScaledVector(normal, -2 * dir.dot(normal)).normalize();
    const p = _back.copy(point).addScaledVector(normal, 0.01);
    switch (surface) {
      case 'metal':
        sparks(p, _refl, 12);
        dust(p, normal, DUST.metal, 3, true);
        break;
      case 'wood':
        dust(p, normal, DUST.wood, 4, true);
        particles({ n: 6, p, dir: _refl, cone: 0.6, speed: [1.5, 3.5], tile: P.shard, color: CHIP.wood, size: 0.012, life: 0.8, gravity: 1, drag: 0.6, stretch: 0.35, hold: true });
        break;
      case 'tile':
        chips(p, _refl, CHIP.tile, 8);
        dust(p, normal, DUST.tile, 4);
        break;
      case 'asphalt':
      case 'grass':
        dust(p, normal, DUST[surface], 8, true);
        if (surface === 'grass') chips(p, _refl, CHIP.grass, 5, 0.02);
        break;
      default:      // plaster, soft, brick
        dust(p, normal, DUST[surface] ?? DUST.plaster, 10);
        chips(p, _refl, CHIP[surface] ?? CHIP.plaster, 6);
    }
  }

  /**
   * A bullet glances off a building surface at `point` and flies on along `out`: a scrape along `out` (on the door
   * leaf `doorNode` when given) and particles thrown along `out`. Returns true when it made sparks.
   */
  function ricochet(point, normal, surface, out, doorNode = null) {
    const tiles = HOLE_TILES[surface] ?? HOLE_TILES.plaster;
    if (tiles.length) {
      const size = (HOLE_SIZE[surface] ?? 0.07) * 0.7;
      if (doorNode) decalOnDoor(doorNode, point, normal, pick(tiles), size, out, 3);
      else decal(point, normal, pick(tiles), size, out, 3);
    }
    const p = _back.copy(point).addScaledVector(normal, 0.01);
    switch (surface) {
      case 'metal':
        sparks(p, out, 16, [8, 14]);
        return true;
      case 'wood':
        particles({ n: 5, p, dir: out, cone: 0.4, speed: [2, 4], tile: P.shard, color: CHIP.wood, size: 0.012, life: 0.8, gravity: 1, drag: 0.6, stretch: 0.35, hold: true });
        dust(p, normal, DUST.wood, 3, true);
        return false;
      case 'grass':
      case 'soft':
        particles({ n: 6, p, dir: out, cone: 0.5, speed: [1.5, 3], tile: P.dustBook, color: DUST[surface], alpha: 0.7, size: [0.1, 0.4], life: 0.8, drag: 3 });
        if (surface === 'grass') chips(p, out, CHIP.grass, 4, 0.02);
        return false;
      default: {    // plaster, brick, tile, asphalt: dust, chips and, from a steel core, sparks
        dust(p, normal, DUST[surface] ?? DUST.plaster, 5);
        chips(p, out, CHIP[surface] ?? CHIP.plaster, 4);
        if (Math.random() >= 0.6) return false;
        sparks(p, out, 6, [6, 10], 0.02);
        return true;
      }
    }
  }

  /** A rocket glances off a surface at `point` and flies on along `out`: a long scorch, a fan of sparks, chips, dust. */
  function glance(point, normal, surface, out) {
    soot.add(point, normal, 1.4, 0.35, out);
    const p = _back.copy(point).addScaledVector(normal, 0.03);
    particles({ n: 50, p, dir: out, cone: 0.45, speed: [6, 18], tile: P.spark, color: 0xffd27a, alpha: 2, size: 0.03, life: [0.25, 0.6], gravity: 1, drag: 1.5, stretch: 0.03, additive: true });
    chips(p, out, CHIP[surface] ?? CHIP.plaster, 14, 0.02);
    dust(p, normal, DUST[surface] ?? DUST.plaster, 10);
  }

  /** A bullet hits flesh: mist, droplets (stains on the floor) and a splat on the wall behind (within 2.5 m). */
  function blood(point, dir, weapon = 'ak74m') {
    const floor = floorUnder(point);
    particles({ n: 6, p: point, spread: 0.6, tile: P.smoke, color: 0x7a0a0a, alpha: 0.7, size: [0.05, 0.25], life: 0.3, drag: 4 });
    particles({ n: 18, p: point, dir, cone: 25 * Math.PI / 180, speed: [2, 5], tile: P.drop, color: 0x5a0a0a, size: 0.012, life: 1.6, gravity: 1, drag: 0.3, stretch: 0.02, floor, stain: true, hold: true });
    particles({ n: 4, p: point, dir: _back.copy(dir).negate(), cone: 0.6, speed: [1, 2.5], tile: P.drop, color: 0x5a0a0a, size: 0.01, life: 1.6, gravity: 1, drag: 0.3, stretch: 0.02, floor, stain: true, hold: true });
    _ray.set(point, dir);
    const d = world.rayDistance(_ray, 2.5, _n);
    if (d < 2.5) decal(_v.copy(point).addScaledVector(dir, d), _w.copy(_n), Math.random() < 0.5 ? TILE.bloodA : TILE.bloodB, GUN[weapon]?.blood ?? 0.35);
  }

  /** A bullet hits the plate carrier: fabric dust, fibres, a few sparks. */
  function armorHit(point, normal, dir) {
    dust(point, normal, 0x5a5e48, 8, true);
    particles({ n: 4, p: point, dir: normal, cone: 0.8, speed: [1, 2.5], tile: P.shard, color: 0x3e4230, size: 0.012, life: 0.7, gravity: 1, drag: 1, stretch: 0.3, hold: true });
    _refl.copy(dir).addScaledVector(normal, -2 * dir.dot(normal)).normalize();
    sparks(point, _refl, 3, [3, 5], 0.015);
  }

  // nearest building triangle within `r` of `p`: { point, normal, surface }
  const _tris = [], _sph = new THREE.Sphere(), _cp = new THREE.Vector3();
  function nearestSurface(p, r) {
    _tris.length = 0;
    _sph.set(p, r);
    world.sphereTriangles(_sph, _tris);      // the houses and the loaded tiles of the territory
    let best = r * r, hit = null;
    for (const t of _tris) {
      t.closestPointToPoint(p, _cp);
      const d = _cp.distanceToSquared(p);
      if (d >= best || world.sdf(_cp.x, _cp.y, _cp.z) < 0) continue;
      best = d;
      hit = { point: _cp.clone(), normal: t.getNormal(new THREE.Vector3()), surface: t.surface ?? 'plaster' };
    }
    if (hit && hit.normal.dot(_v.subVectors(p, hit.point)) < 0) hit.normal.negate();
    return hit;
  }

  // A shaped charge: the jet of white-hot metal (a thin flame, at most JET m long) and the sparks of the copper liner
  // and of the wall: a wide cone back from the wall, a thin one along the jet. The jet and its sparks stop at the next
  // wall: through the fresh hole they reach the far wall of the room; a wall without a hole stops them at once.
  // `p`, `back` and `jet` must not be the vectors of `particles`. An alpha above 1 makes an additive particle brighter.
  const JET = 4.6, JET_DRAG = 6;
  const _from = new THREE.Vector3();
  function heatJet(p, back, jet) {
    _ray.set(p, jet);
    const free = Math.min(JET, world.rayDistance(_ray, JET)), len = Math.max(0.5, free);
    particles({ n: 2, p: _from.copy(p).addScaledVector(jet, len / 2), tile: FLASH_JET, color: 0xfff0c8, alpha: 4, size: [0.42, 0.3], axis: jet, axisLen: len / 0.42, life: 0.16, additive: true, sizeJitter: 0.1 });
    _from.copy(p);
    particles({ n: 44, p: _from, dir: back, cone: 1.25, speed: [6, 26], tile: P.spark, color: 0xffe2a8, alpha: 3, size: 0.035, life: [0.25, 0.7], gravity: 1, drag: 4, stretch: 0.08, additive: true });
    if (free < 1) return;
    _from.addScaledVector(jet, 0.35);
    particles({ n: 36, p: _from, dir: jet, cone: 0.2, speed: [0.35 * free * JET_DRAG, free * JET_DRAG], tile: P.spark, color: 0xfff0c8, alpha: 3, size: 0.04, life: [0.3, 0.8], gravity: 1, drag: JET_DRAG, stretch: 0.1, additive: true });
  }

  /**
   * A blast: soot (not with `scorch` = false) on the surface it hit and chips of that surface (fire and smoke: destruction.js). `jet` = the
   * flight direction of a rocket with a shaped charge: sparks. After a hole `point` and `normal` are those of the wall before it: the
   * soot lies on what is left round the hole.
   */
  function blast(point, normal, surface, jet = null, scorch = true) {
    let p = point;
    if (!normal) {
      const s = nearestSurface(point, 1.5);
      if (!s) {
        if (jet) heatJet(point, _refl.copy(jet).negate(), jet);
        return;
      }
      p = s.point;
      normal = s.normal;
      surface ??= s.surface;
    }
    surface ??= 'plaster';
    if (scorch) soot.add(p, normal, 2.2);
    const q = _back.copy(p).addScaledVector(normal, 0.05);
    particles({ n: 30, p: q, dir: normal, cone: 1.2, speed: [3, 9], tiles: CHIPS, color: CHIP[surface] ?? CHIP.plaster, size: 0.03, life: 1.4, gravity: 1, drag: 0.3, spin: 12, hold: true, sizeJitter: 0.6 });
    if (jet) heatJet(q, normal, jet);
  }

  const pits = createPits({ scene, world, light });

  // ---------------------------------------------------------------- electric arcs
  // A zap crackles for `life` seconds: in short bursts, 1..4 jagged arcs on the surface around its point, a blue
  // glow, sparks and a short light of lights.js (`flare`). Each arc is 8 stretched additive particles that live 0.1 s
  // at full light (`hold`: a particle ages before its first frame, and a slow frame would end it unseen).
  const zaps = [];
  const _pts = Array.from({ length: 9 }, () => new THREE.Vector3());
  const _tu = new THREE.Vector3(), _tv = new THREE.Vector3(), _za = new THREE.Vector3(), _zb = new THREE.Vector3(), _zd = new THREE.Vector3();
  const _seg = new THREE.Vector3();
  function bolt(a, b, width) {
    _pts[0].copy(a);
    _pts[8].copy(b);
    for (let step = 8; step > 1; step >>= 1) {
      for (let i = 0; i < 8; i += step) {
        const m = _pts[i + step / 2], len = _pts[i].distanceTo(_pts[i + step]);
        m.lerpVectors(_pts[i], _pts[i + step], rand(0.4, 0.6)).add(_seg.randomDirection().multiplyScalar(len * 0.35));
      }
    }
    for (let i = 0; i < 8; i++) {
      const len = _seg.subVectors(_pts[i + 1], _pts[i]).length();
      if (len < 1e-4) continue;
      _seg.divideScalar(len);
      _za.addVectors(_pts[i], _pts[i + 1]).multiplyScalar(0.5);
      particles({ p: _za, tile: P.spark, color: 0xeef3ff, alpha: 2, size: width, axis: _seg, axisLen: Math.max(1.01, len / width + 0.5), life: 0.1, additive: true, hold: true, sizeJitter: 0 });
      particles({ p: _za, tile: P.spark, color: 0x4a6cff, alpha: 0.8, size: width * 4, axis: _seg, axisLen: Math.max(1.01, len / (width * 4) + 1), life: 0.1, additive: true, hold: true, sizeJitter: 0 });
    }
  }
  // a random direction in the plane of the surface (normal `n`)
  function inPlane(n, out) {
    _tu.crossVectors(n, Math.abs(n.y) < 0.9 ? _w.set(0, 1, 0) : _w.set(1, 0, 0)).normalize();
    _tv.crossVectors(n, _tu);
    const a = Math.random() * Math.PI * 2;
    return out.copy(_tu).multiplyScalar(Math.cos(a)).addScaledVector(_tv, Math.sin(a));
  }
  /**
   * A short circuit at `p` on a surface with the normal `n`: a burst of sparks and hot drops, a puff of smoke, then
   * arcs that crackle for `life` s. `power` scales the sparks and the light, `size` the arcs (1 = up to 16 cm).
   */
  function electric(p, n, { power = 1, life = 1, size = 1 } = {}) {
    if (zaps.length >= MAX_ZAPS) zaps.shift();
    zaps.push({ p: p.clone(), n: n.clone().normalize(), power, life, size, t: 0, next: 0 });
    sparks(p, n, Math.round(16 * power), [2, 6], 0.02);
    particles({ n: Math.round(8 * power), p, dir: n, cone: 1.3, speed: [0.5, 2.2], tile: P.spark, color: 0xffe2a8, size: 0.012, life: [0.7, 1.3], gravity: 1, drag: 0.4, stretch: 0.01, additive: true, hold: true });
    particles({ n: 3, p, v: _v.copy(n).multiplyScalar(0.3), spread: 0.2, tile: P.smokeBook, color: 0x55575a, alpha: 0.55, size: [0.08, 0.45], life: 1.6, drag: 2, spin: 0.6 });
    light.flare(p, n, power);
  }
  function updateZaps(dt) {
    for (let k = zaps.length - 1; k >= 0; k--) {
      const z = zaps[k];
      z.t += dt;
      z.next -= dt;
      if (z.t >= z.life) { zaps.splice(k, 1); continue; }
      if (z.next > 0) continue;
      const left = 1 - z.t / z.life;
      z.next = rand(0.025, 0.08) / (0.5 + left);
      if (Math.random() > 0.3 + 0.6 * left) continue;          // a pause in the crackle
      const arcs = 1 + Math.floor(Math.random() * (1 + 3 * left * Math.min(1, z.power)));
      for (let j = 0; j < arcs; j++) {
        _za.copy(z.p).addScaledVector(inPlane(z.n, _zd), rand(0, 0.04) * z.size).addScaledVector(z.n, 0.01);
        _zb.copy(z.p).addScaledVector(inPlane(z.n, _zd), rand(0.05, 0.16) * z.size).addScaledVector(z.n, rand(0, 0.06) * z.size);
        bolt(_za, _zb, 0.008 * z.size);
      }
      _za.copy(z.p).addScaledVector(z.n, 0.03);
      particles({ p: _za, tile: P.glow, color: 0x8fb0ff, alpha: 0.8, size: rand(0.12, 0.3) * z.size * (0.5 + left), life: 0.05, additive: true });
      if (Math.random() < 0.15 + 0.5 * left) sparks(z.p, z.n, 1 + Math.floor(5 * left * z.power), [1.5, 4], 0.014);
      light.flare(z.p, z.n, rand(0.4, 1) * (0.3 + 0.7 * left) * z.power);
    }
  }

  /**
   * The trail of a rocket over one frame, from `a` to `b` along `dir`. `stage` (rocketStage of ballistics.js): 0 = the
   * grenade coasts out of the tube (no flame, no smoke), 1 = the sustainer motor burns (flame, dense smoke), 2 = only
   * the tracer glows and the motor leaves a thin haze. At 294 m/s one frame is 5 m or more: the smoke is one streak
   * over the whole segment with puffs on it (each 2.5 m, at most 6) and the glow is a motion streak, so the trail has
   * no gaps at any frame rate and costs at most 10 particles a frame. `head` = also the flame behind the rocket at `b`.
   */
  function trail(a, b, dir, stage, head = true) {
    if (stage === 0) return;
    const len = a.distanceTo(b);
    if (len < 1e-3) return;
    const burn = stage === 1;
    _w.addVectors(a, b).multiplyScalar(0.5);
    const w = burn ? 0.3 : 0.14;
    particles({ p: _w, tile: P.smoke, color: 0xa8a8a2, alpha: burn ? 0.6 : 0.15, size: [w, w * 1.6], axis: dir, axisLen: Math.max(1.01, len / w), life: burn ? 2 : 0.9, drag: 1.5, sizeJitter: 0.1 });
    if (burn) {
      const n = Math.min(6, Math.ceil(len / 2.5));
      for (let i = 0; i < n; i++) {
        particles({ p: _from.lerpVectors(a, b, (i + Math.random()) / n), spread: 0.3, tile: P.smokeBook, color: 0xa8a8a2, alpha: 0.6, size: [0.2, 1.1], life: 1.8, drag: 1.2, spin: 0.6 });
      }
    }
    // the glow of the motor (or of the tracer), smeared over the frame
    const g = burn ? 0.1 : 0.05;
    particles({ p: _w, tile: P.spark, color: burn ? 0xffb060 : 0xff6a30, alpha: burn ? 2.2 : 1.5, size: g, axis: dir, axisLen: Math.max(1.01, len / g), life: 0.04, additive: true, hold: true, sizeJitter: 0 });
    if (!head) return;
    _n.copy(dir).negate();
    if (burn) particles({ p: _from.copy(b).addScaledVector(dir, -0.9), tile: FLASH_JET, color: 0xffc070, alpha: 3, size: 0.3, axis: _n, axisLen: 3, life: 0.05, additive: true, sizeJitter: 0.2 });
    particles({ p: _from.copy(b).addScaledVector(dir, -0.5), tile: P.glow, color: burn ? 0xffb060 : 0xff7040, alpha: 3, size: burn ? 0.3 : 0.12, life: 0.05, additive: true });
  }

  /** The sustainer motor of a PG-7V that flies along `dir` starts at `p` (11 m from the tube): a flash and a puff. */
  function ignite(p, dir) {
    _n.copy(dir).negate();
    particles({ p, tile: variant(P.flashFront), color: 0xffc070, alpha: 2, size: 0.5, life: 0.05, additive: true, hold: true });
    particles({ p, tile: P.fireBook, color: 0xffd090, alpha: 2.5, size: [0.35, 0.9], life: 0.25, additive: true, sizeJitter: 0.1 });
    particles({ n: 4, p, dir: _n, cone: 0.6, speed: [2, 6], tile: P.smokeBook, color: 0x9a968e, alpha: 0.55, size: [0.25, 1.3], life: [0.8, 1.4], drag: 3, spin: 0.8 });
  }

  /**
   * Muzzle flash of a weapon at `pos` along `dir` (the RPG-7 also flashes backward and leaves the smoke of its
   * backblast). `own` = a shot of the own player: actors.js draws its flames on the first-person layer; here only the smoke.
   */
  function muzzle(pos, dir, weapon = 'ak74m', own = false) {
    const L = GUN[weapon]?.flashSize ?? 0.25;
    const side = (d, len, tile = variant(P.flashSide)) => particles({ n: 1, p: _v.copy(pos).addScaledVector(d, len / 2), tile, color: 0xffe0a0, size: len * 0.5, axis: d, axisLen: 2, life: 0.05, additive: true, sizeJitter: 0.1 });
    if (!own) side(dir, L);
    if (weapon === 'rpg7') {
      _n.copy(dir).negate();
      if (!own) side(_n, 1.5, FLASH_JET);
      // the backblast: grey smoke in a cone behind the tube, a puff in front of it
      particles({ n: 8, p: _from.copy(pos).addScaledVector(dir, -0.9), dir: _n, cone: 0.3, speed: [5, 16], tile: P.smokeBook, color: 0xb8b4ac, alpha: 0.6, size: [0.35, 1.9], life: [0.9, 1.8], drag: 3, spin: 0.8 });
      particles({ n: 3, p: _from.copy(pos).addScaledVector(dir, 1.3), dir, cone: 0.4, speed: [2, 5], tile: P.smokeBook, color: 0x9a968e, alpha: 0.45, size: [0.25, 1.0], life: [0.6, 1.1], drag: 3, spin: 0.8 });
    }
    if (!own) particles({ n: 1, p: _w.copy(pos).addScaledVector(dir, 0.02), tile: variant(P.flashFront), color: 0xffe0a0, size: 0.15, life: 0.05, additive: true });
  }

  return {
    surfaceOf,
    impact,
    ricochet,
    glance,
    decal,
    decalOnDoor,
    blood,
    armorHit,
    blast,
    /** The pit of a blast in a wall, a slab or a roof that stands: `size` = its radius. Returns false when the surface has none. */
    pit: pits.add,
    trail,
    ignite,
    muzzle,
    particles,
    sparks,
    electric,
    floorUnder,
    /** Removes all decals and particles (house rebuilt). */
    clear() {
      for (let i = 0; i < DECALS; i++) killDecal(i);
      decals.count = 0;
      decalNext = 0;
      while (doorRing.length) freeDoorSlot(doorRing[0]);
      normal.n = additive.n = 0;
      zaps.length = 0;
      pits.clear();
      soot.clear();
    },
    update(dt) {
      updateZaps(dt);
      normal.update(dt);
      additive.update(dt);
      pits.update();
      soot.update();
      // a blast hole takes the decals on its wall with it: 128 decals per frame, one sweep after each change of holes
      if (world.holeGen !== sweepGen) { sweepGen = world.holeGen; sweepLeft = decals.count; }
      for (let k = 0; k < 128 && sweepLeft > 0 && decalCount; k++, sweepLeft--) {
        holeCheck = (holeCheck + 1) % Math.max(1, decals.count);
        const i = holeCheck;
        if (decalLive[i] && world.sdf(decalPos[i * 3], decalPos[i * 3 + 1], decalPos[i * 3 + 2]) < -0.02) killDecal(i);
      }
    },
    /** Removes the marks of the bullets at the points for which `test(x, y, z)` is true (a fence that falls). */
    wipe(test) {
      for (let i = 0; i < decals.count && decalCount; i++) if (decalLive[i] && test(decalPos[i * 3], decalPos[i * 3 + 1], decalPos[i * 3 + 2])) killDecal(i);
      soot.changed();
    },
    pits,
    stats: () => ({ decals: decalCount + doorRing.length, soot: soot.count, particles: normal.n + additive.n }),
  };
}
