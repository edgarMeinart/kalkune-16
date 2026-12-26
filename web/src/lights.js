import * as THREE from 'three';
import { house20 } from './house20.js';
import { FX_LAYER } from './autumn.js';
import { GUNS } from './arsenal.js';
import { nameKey } from './names.js';

// Lamps, wall switches and the electrical panels of the stair halls of the 4 houses.
//
// The build script puts them into k16_meta.json (`lamps`, `switches`, `panels`): house 16 first, then house 18
// (`h: 1`), then house 14 (`h: 3`). House 20 has the lamps, switches and panels of house 16 in its own frame: this
// file makes them from the entries of house 16. The index of a lamp, a switch, a panel and a meter is the same on all
// clients and on the server: house 16, then house 18, then house 20 (number in house 16 + count of house 16 + count
// of house 18), then house 14. The models are in lights.glb (blender/build_lights.py).
//
// Light: each material gets the light of the lamps of its own room from 2 textures (`patch`). A grid tells which
// 2 lamps shine on a point, so the light does not go through walls and no shader has a light count. The grid is one
// texture: the cells of house 16 (5 cm, one row of the texture for each level; house 20 reads the same cells in its
// frame, with an offset to its lamps) and beside them the cells of house 18 and of house 14 (10 cm; these 2 houses
// have the same rules, with the data of `meta.k18` and `meta.k14`). The point selects the house, so one rule and
// one grid texture serve all materials: a house adds no texture unit to a shader. This light has no shadows. The
// 3 lamps nearest to the camera are also real point lights with cube shadow maps; their part of the texture light
// fades out while the real light fades in.
//
// The garages (house 6, `meta.gar`) have one lamp and one switch in each box. Their rows are turned, so their grid has
// one level: slot 0 of a cell = the lamp of the box, slot 1 = the height of its ceiling (game y + 10, mm); above it is
// the open air. The walls between 2 boxes are thinner than 3 cells: the shader takes the cell 7 cm in front of the
// surface (`GAR_OUT`). The sky factor of a box follows its gate (`setSky`, main.js).
//
// Short lights (`flash`): the flash of a shot, the motor of a rocket, a blast, an electric arc. Up to 6 of them shine in the same
// shader, without shadows. The same grid keeps a short light in the rooms that it is in.
//
// Schedule: at night the lamps of the flats go on and off by a hash of the house, the flat, the switch and the day,
// the same on all clients. A switch that a player used wins until the next edge of the schedule.
//
// Panels: each stair panel has 2 leaves that open and close, and 4 meters. A meter feeds the lamps of one flat of
// its floor (the landing bulb for the 4th). A meter that a player switched off or that a shot broke gives no power.
// The index of a meter is 4 x panel + n.
//
// Cost: of a house that is farther than `FAR`, only the glass of the lit lamps is drawn (a lamp shows in its window
// and under its canopy from far away), and its fixtures have no work in a frame. The schedule works for all houses
// (their windows show from far away), but only at the edges of the schedule. All lamps of the yard shine in the
// shaders at each distance: a light must not go on when a player comes near.

const LEVELS = ['B1', 'F1', 'F2', 'F3', 'F4', 'F5', 'AT'];      // houses 16 and 20
const LEVELS_K = { 18: ['B1', 'F1', 'F2', 'F3'], 14: ['B1', 'F1', 'F2', 'F3', 'F4', 'F5'] };      // houses 18 and 14: the levels with lamps
const FH = 2.8, CEIL = 2.58;                          // floor to floor, floor to ceiling (build_k16.py)
const GRID_W = 1288, GRID_H = 204, CELL = 0.05, GRID_MIN = -0.2;     // house 16: 64.4 x 10.2 m for each level
// Houses 18 and 14 (the `K` in a name):
const CELL_K = 0.1, PAD_K = 0.2;                      // house 18: 30 x 78 m for each level, 3.7 MB with these cells; house 14: 15 x 49 m, 1.8 MB
const EDGE_K = 0.16;                                  // the outer walls are the open air to this depth, as in house 16
const EPS_K = 0.0015;                                 // a wall face on the edge of a cell lights both cells
const GROW_K = 2;                                     // the light of a room goes this many cells into its walls (reveals, door leaves)
const FACE_K = 0.005;                                 // a surface reads the cell this far in front of it: a face on the edge of 2 cells has one answer
const GAR = 6, GAR_OUT = 0.07;                        // the garages: the index of the house; a surface reads the cell this far in front of it
const NO_LAMP = 65535;                                // a cell inside the walls of the house without a lamp
const ATTIC = 13.9;                                   // above this height no lamp shines
const POOL = 3;                                       // real lights with shadows
const REAL_REACH = 14, KEEP = 1.5, FADE_S = 0.3;
const CAST_NEAR = 4;                                  // a body nearer than this to a lamp casts a shadow also from another room (a doorway)
const ROAD_LAMPS = 8;                                 // places in the list of the yard lamps for the nearest lamps of the roads (roadLamps.js)
const FAR = 60, MID = 22;                             // fixtures: only the lit glass farther than MID; a house farther than FAR has no other work
const BOUNCE = 0.35;                                  // part of the light that the room reflects
// The body of a house hides the yard lamps and the flashes in the open air from the yard behind it. The body is
// BODY_IN inside the facades: the facades, their reveals, the balconies and the loggias stay outside it.
// BODY16 = the body of the plan of house 16 (x0, y0, z0, x1, y1, z1) in the frame of the house (houses 16 and 20).
// Houses 18 and 14: the footprint rectangles of the meta, from the basement floor to BODY_IN below the roof.
const BODY_IN = 0.3;
const BODY16 = [0.3, -2.4, 0.3, 63.7, 13.7, 9.5];
const FX_MAX = 6;                                     // short lights in the shaders: the strongest at the camera
const FX_CAP = 24;                                    // a surface at a flash does not burn out: its light rises to this
const PANEL_OPEN = -100 * Math.PI / 180;              // the leaves turn about the hinge (model y) when open
const PANEL_SPEED = 4;                                // rad/s
const LEAF_Z = 0.113, LEAF_W = 0.44, LEAF_H = 0.43;   // front of the closed leaves; size of a leaf pair
// The meters in the axes of the panel model (x right as seen from the front, y up, z out of the wall): the centre of
// the dial. `sides` of a plan (below) gives the flat that each meter feeds.
const METERS = [[-0.255, -0.020], [-0.110, -0.020], [-0.255, -0.250], [-0.110, -0.250]];
const METER_Z = 0.093, METER_R = 0.065;               // dial face; radius of the head
const ARC_OUT = 0.15;                                 // the light of an electric arc is this far in front of it

/**
 * `at` = the light source in the axes of the fixture (x, y up, z out of the wall); `hit` = radius and `half` = half
 * length along x of the shape that a bullet breaks; `start` = a fluorescent tube (it blinks when it goes on);
 * `warm` = seconds to the full light; `bulb` = a bare bulb (a broken one has no glass); `real: false` = never a real
 * light with shadows (the cube map of a lamp with a long range holds the whole facade).
 */
// Halos (fog, rain, night): at most HALO_MAX nearest lit lamps within HALO_FAR m; the radius (m) of each kind.
const HALO_MAX = 512, HALO_FAR = 80;
const HALO_R = { street: 2.6, bulkhead: 1.0, bulb_wall: 0.6, bulb_ceiling: 0.6, chandelier: 0.9, abazhur: 0.8, plafond: 0.8, fluor_wood: 0.9, fluor_flat: 0.9 };
function glowTexture() {
  const c = document.createElement('canvas');
  c.width = c.height = 64;
  const g = c.getContext('2d'), gr = g.createRadialGradient(32, 32, 0, 32, 32, 32);
  for (const [t, a] of [[0, 1], [0.15, 0.6], [0.45, 0.12], [1, 0]]) gr.addColorStop(t, `rgba(255,255,255,${a})`);
  g.fillStyle = gr;
  g.fillRect(0, 0, 64, 64);
  return new THREE.CanvasTexture(c);
}

export const LAMP_KINDS = {
  chandelier: { color: 0xffb469, power: 6.0, range: 9, glow: 2.2, at: [0, -0.25, 0], hit: 0.30, half: 0 },
  abazhur: { color: 0xff9a4d, power: 3.4, range: 7, glow: 1.6, at: [0, -0.47, 0], hit: 0.24, half: 0 },
  plafond: { color: 0xffc98a, power: 3.2, range: 7, glow: 2.0, at: [0, -0.10, 0], hit: 0.15, half: 0 },
  bulb_ceiling: { color: 0xffb469, power: 2.6, range: 7, glow: 5, at: [0, -0.38, 0], hit: 0.07, half: 0, bulb: true },
  bulb_wall: { color: 0xffb469, power: 2.6, range: 7, glow: 5, at: [0, 0.075, 0.10], hit: 0.07, half: 0, bulb: true },
  fluor_wood: { color: 0xffc266, power: 5.0, range: 8, glow: 1.8, at: [0, -0.13, 0], hit: 0.13, half: 0.55, start: true },
  fluor_flat: { color: 0xf2f3d6, power: 5.5, range: 8, glow: 2.0, at: [0, -0.09, 0], hit: 0.13, half: 0.55, start: true },
  bulkhead: { color: 0xffc98a, power: 2.4, range: 8, glow: 2.5, at: [0, -0.06, 0], hit: 0.11, half: 0 },
  bell: { color: 0xffd6a0, power: 24, range: 16, glow: 5, at: [0, -0.38, 0], hit: 0.10, half: 0, bulb: true, model: 'bulb_ceiling' },      // under the steel shade of a hall of the boiler house
  street: { color: 0xffb057, power: 30, range: 26, glow: 4, at: [0, 7.15, 1.45], hit: 0.30, half: 0, warm: 8, real: false },
};

/**
 * Short lights. `power` and `range` as a lamp; `life` = seconds to dark (the light falls with the square of the rest
 * of its life); `tail` = a second, slower part (the fire after the flash); `flicker` = the part of the power that
 * changes at random; `hold` = the light stays until `end()`.
 */
export const FLASHES = {
  // the muzzle flash of each gun (`light` of arsenal.json; the RPG-7: flame at both ends of the tube)
  ...Object.fromEntries(GUNS.filter((g) => g.light).map((g) => [g.id, g.light])),
  rocket: { color: 0xffa050, power: 60, range: 14, flicker: 0.3, hold: true },    // the motor of the PG-7V in flight
  // a shaped charge: a short white flash and little fire
  heat: { color: 0xfff2dc, power: 320, range: 24, life: 0.09, tail: { color: 0xff8a3a, power: 45, life: 0.5 } },
  c4: { color: 0xffe2b0, power: 900, range: 40, life: 0.14, tail: { color: 0xff7a2a, power: 160, life: 0.9 } },
  arc: { color: 0xc4d6ff, power: 8, range: 4, life: 0.07 },                     // an electric arc (`flare`): one crackle
  rico: { color: 0xffd08a, power: 1.5, range: 2.5, life: 0.04 },                // sparks of a bullet ricochet
  glance: { color: 0xffc070, power: 30, range: 8, life: 0.12 },                 // a rocket glancing off
  // the headlamps of a car (vehicles.js): a held light 7 m ahead of the bumper; no spot light (one RE_Direct loop)
  headlight: { color: 0xfff0d0, power: 30, range: 16, hold: true },
  torch: { color: 0xfff1d6, power: 26, range: 14, hold: true },                 // the light of a gun (devices.js)
  inspect: { color: 0xffffff, power: 16, range: 4, hold: true },                  // the gun in the inventory (inventory.js)
  frag: { color: 0xffe6b8, power: 260, range: 20, life: 0.07, tail: { color: 0xff8a3a, power: 30, life: 0.25 } },      // a hand grenade
  shoplamp: { color: 0xffb060, power: 9, range: 9, flicker: 0.06, hold: true },   // the lamp of a dealer (shops.js)
  kpvt: { color: 0xffc27a, power: 34, range: 18, life: 0.07 },                   // the 14.5 mm gun of a BTR (btrGuns.js)
  carfire: { color: 0xff7a2a, power: 60, range: 14, flicker: 0.5, hold: true },  // a burning car
};
const flashLife = (d) => Math.max(d.life ?? 0, d.tail?.life ?? 0);
const flashRgb = new Map();      // colour number -> THREE.Color in the working colour space
const rgbOf = (hex) => flashRgb.get(hex) ?? flashRgb.set(hex, new THREE.Color(hex)).get(hex);

// Integer hash of 3 numbers -> [0, 1): the same on all clients.
function hash(a, b = 0, c = 0) {
  let h = Math.imul(a | 0, 0x9e3779b1) ^ Math.imul((b | 0) + 0x7f4a7c15, 0x85ebca6b) ^ Math.imul((c | 0) + 0x165667b1, 0xc2b2ae35);
  h ^= h >>> 16; h = Math.imul(h, 0x7feb352d);
  h ^= h >>> 15; h = Math.imul(h, 0x846ca68b);
  h ^= h >>> 16;
  return (h >>> 0) / 4294967296;
}

const ROOM_TYPES = { 'name.room': 'room', 'name.rest': 'room', 'name.kitchen': 'kitchen', 'name.hall': 'hall', 'name.corridor': 'hall', 'name.lobby': 'hall' };
const roomType = (name) => ROOM_TYPES[nameKey(name)] ?? 'bath';

// Houses 16 and 20: level row of the grid for a point of the frame of the house, as `k16LCell` (GLSL) below.
function gridRow(x, y, z) {
  const xw = ((x % 16) + 16) % 16;
  if (xw > 6.4 && xw < 9.6 && z < 4.9) return Math.min(6, Math.max(0, Math.floor((y + 0.6) / FH) + 1));     // stair hall: between 2 bulbs
  return y < -0.11 ? 0 : Math.min(6, Math.floor((y + 0.11) / FH) + 1);
}

// A number as a GLSL float.
const gl = (v) => {
  const s = String(+(+v).toFixed(5));
  return /[.e]/.test(s) ? s : `${s}.0`;
};

/**
 * The GLSL of the lamps. `k`: `k20` (frame of house 20: x, y, z, cos, sin), `off20` (first lamp of house 20), `grids`
 * (the grid of house 18 and that of house 14; `gar` = the grid of the garages; see `kPlan` in `setupLights`: `id` (index of the house), `key`, `x0`,
 * `z0`, `nx`, `nz`, `u0` (its first column of the texture), `rules` ([x0, x1, z0, z1] of each stair hall), `cuts` and
 * `slabs` (the heights between the level rows: in a stair hall, in a room), `top` (no lamp above it), `body`
 * ([x0, z0, x1, z1] of each part of the body of the house) with its heights `bodyY` ([y0, y1])).
 * `cellAt` (JS, in `setupLights`) must give the same result as `k16LCell`.
 */
function shaders(k) {
  const in16 = (g) => `(${g}.x >= 0.0 && ${g}.x < ${GRID_W}.0 && ${g}.y >= 0.0 && ${g}.y < ${GRID_H}.0)`;
  // a game point (GLSL vec3 expression) in the frame of house 20
  const to20 = (p) => `vec3((${p}.x - ${gl(k.k20.x)}) * ${gl(k.k20.cos)} - (${p}.z - ${gl(k.k20.z)}) * ${gl(k.k20.sin)}, ${p}.y - ${gl(k.k20.y)}, `
    + `(${p}.x - ${gl(k.k20.x)}) * ${gl(k.k20.sin)} + (${p}.z - ${gl(k.k20.z)}) * ${gl(k.k20.cos)})`;
  const vec4s = (name, rects) => `const vec4 ${name}[${rects.length}] = vec4[${rects.length}](${rects.map((r) => `vec4(${r.map(gl).join(', ')})`).join(', ')});`;
  // houses 18 and 14: the cell of the point FACE_K in front of the surface (`w`, plan) in the grid `G`
  const kCell = (G) => /* glsl */ `
  g = (w - vec2(${gl(G.x0)}, ${gl(G.z0)})) * ${gl(1 / CELL_K)};
  if (g.x >= 0.0 && g.x < ${G.nx}.0 && g.y >= 0.0 && g.y < ${G.nz}.0) {      // house ${G.key}
    bool stair = false;
    for (int i = 0; i < ${G.rules.length}; i++) {
      vec4 r = k16LStairs${G.key}[i];
      if (p.x > r.x && p.x < r.y && p.z > r.z && p.z < r.w) stair = true;
    }
    float row = ${G.slabs.map((s, i) => `step(stair ? ${gl(G.cuts[i])} : ${gl(s)}, p.y)`).join(' + ')};
    vec4 c = floor(texelFetch(k16LGrid, ivec2(${G.u0} + int(g.y), int(g.x) + int(row) * ${G.nx}), 0) * 255.0 + 0.5);
    ab = vec2(c.r + c.g * 256.0, c.b + c.a * 256.0);
    yard = ab.x + ab.y < 0.5;
    if (ab.x > ${NO_LAMP - 0.5} || p.y >= ${gl(G.top)}) ab = vec2(0.0);
    return ab;
  }`;
  // the garages: the cell of the point GAR_OUT in front of the surface
  const garCell = (G) => (G ? /* glsl */ `
  vec3 s = p + n * ${gl(GAR_OUT)};
  g = (s.xz - vec2(${gl(G.x0)}, ${gl(G.z0)})) * ${gl(1 / CELL_K)};
  if (g.x >= 0.0 && g.x < ${G.nx}.0 && g.y >= 0.0 && g.y < ${G.nz}.0) {
    vec4 c = floor(texelFetch(k16LGrid, ivec2(${G.u0} + int(g.y), int(g.x)), 0) * 255.0 + 0.5);
    float id = c.r + c.g * 256.0;
    if (id > 0.5 && s.y < (c.b + c.a * 256.0) * 0.001 - 10.0) {
      ab.x = id;
      yard = false;
    }
  }` : '');
  // houses 18 and 14: the segment from a to b goes into the body of the house
  const kBehind = (G) => {
    const b = G.body, [y0, y1] = G.bodyY;
    const all = [Math.min(...b.map((r) => r[0])), Math.min(...b.map((r) => r[1])), Math.max(...b.map((r) => r[2])), Math.max(...b.map((r) => r[3]))];
    return /* glsl */ `
  {      // house ${G.key}: first the box of all its parts, then each part
    s = k16LSpan(a, b, vec3(${gl(all[0])}, ${gl(y0)}, ${gl(all[1])}), vec3(${gl(all[2])}, ${gl(y1)}, ${gl(all[3])}));
    if (s.x < s.y && s.x < 1.0 && s.y > 0.0) {
      bool into = false;
      for (int i = 0; i < ${b.length}; i++) {
        vec4 r = k16LBody${G.key}[i];
        s = k16LSpan(a, b, vec3(r.x, ${gl(y0)}, r.y), vec3(r.z, ${gl(y1)}, r.w));
        if (s.x >= s.y) continue;
        if (s.x <= 0.0 && s.y > 0.0) {      // the light is in the house
          into = false;
          break;
        }
        if (s.x < 1.0) into = true;
      }
      if (into) return true;
    }
  }`;
  };
  // `k16LCell`: needs only the sampler k16LGrid (`checkCells` compiles it alone)
  // The quarter at Jubilejas iela: the grids of its buildings (`zones`), each in the axes of its building. A surface
  // takes the cell `out` m in front of it: thin walls have no cell of their own. Only the materials of the quarter
  // (K16L_KVONLY) and of the things that move (K16L_KV) have this code: the ground and the other houses do not need it.
  const zoneCell = (Z) => /* glsl */ `
  #ifdef K16L_KV
  if (p.z < ${gl(Z.max)} && p.z > ${gl(Z.min)}) {
    for (int i = 0; i < ${Z.list.length}; i++) {
      vec2 d = p.xz + n.xz * k16KvB[i].w - k16KvA[i].xy, a = k16KvA[i].zw;
      vec2 q = vec2(d.x * a.x + d.y * a.y, d.y * a.x - d.x * a.y);
      if (q.x < 0.0 || q.y < 0.0 || q.x >= k16KvB[i].x || q.y >= k16KvB[i].y || p.y > k16KvC[i].z) continue;
      int row = (p.y > k16KvC[i].x ? 1 : 0) + (p.y > k16KvC[i].y ? 1 : 0);
      ivec2 c = ivec2(q * k16KvB[i].z);
      vec4 t = floor(texelFetch(k16LGrid, ivec2(k16KvD[i].x + c.y, k16KvD[i].y + c.x + row * k16KvD[i].z), 0) * 255.0 + 0.5);
      vec2 ids = vec2(t.r + t.g * 256.0, t.b + t.a * 256.0);
      if (ids.x + ids.y > 0.5) { yard = false; return ids; }
    }
  }
  #ifdef K16L_KVONLY
  yard = true;
  return vec2(0.0);
  #endif
  #endif`;
  const zoneArrays = (Z) => {
    const v4 = (name, f) => `const vec4 ${name}[${Z.list.length}] = vec4[${Z.list.length}](${Z.list.map((z) => `vec4(${f(z).map(gl).join(', ')})`).join(', ')});`;
    return `#ifdef K16L_KV
${v4('k16KvA', (z) => [z.ox, z.oz, z.c, z.s])}
${v4('k16KvB', (z) => [z.w, z.l, 1 / z.cell, z.out])}
${v4('k16KvC', (z) => [z.cuts[0], z.cuts[1], z.top, 0])}
const ivec3 k16KvD[${Z.list.length}] = ivec3[${Z.list.length}](${Z.list.map((z) => `ivec3(${z.u0}, ${z.v0}, ${z.nx})`).join(', ')});
#endif`;
  };
  const cell = /* glsl */ `
${k.zones ? zoneArrays(k.zones) : ''}
${k.grids.map((G) => vec4s(`k16LStairs${G.key}`, G.rules)).join('\n')}
// The 2 lamps that shine on the game point p, as row of k16LData + 1 (0 = no lamp). yard = the point is in the open
// air: not inside the walls of a house. n = the normal of the surface (game axes; 0 = none).
vec2 k16LCell(vec3 p, vec3 n, out bool yard) {${k.zones ? zoneCell(k.zones) : ''}
  vec2 q = p.xz;
  vec2 g = (q - ${gl(GRID_MIN)}) * ${gl(1 / CELL)};
  float shift = 0.0, y = p.y;      // y = the height in the frame of the house
  bool own = ${in16('g')};
  if (!own) {      // house 20: the point in the frame of house 16
    vec3 f = ${to20('p')};
    q = f.xz;
    y = f.y;
    g = (q - ${gl(GRID_MIN)}) * ${gl(1 / CELL)};
    own = ${in16('g')};
    shift = ${gl(k.off20)};
  }
  vec2 ab = vec2(0.0);
  if (own) {
    yard = q.y < 0.16 || q.y > 9.64 || q.x < 0.16 || q.x > 63.84;
    if (y < ${gl(ATTIC)}) {
      float xw = mod(q.x, 16.0);
      bool stair = xw > 6.4 && xw < 9.6 && q.y < 4.9;
      float row = stair ? clamp(floor((y + 0.6) / ${gl(FH)}) + 1.0, 0.0, 6.0)
        : (y < -0.11 ? 0.0 : min(6.0, floor((y + 0.11) / ${gl(FH)}) + 1.0));
      vec4 c = floor(texelFetch(k16LGrid, ivec2(int(g.x), int(g.y) + int(row) * ${GRID_H}), 0) * 255.0 + 0.5);
      ab = vec2(c.r + c.g * 256.0, c.b + c.a * 256.0);
      ab += shift * step(0.5, ab);
    }
    return ab;
  }
  yard = true;
  vec2 w = p.xz + n.xz * ${gl(FACE_K)};${k.grids.map(kCell).join('')}${garCell(k.gar)}
  return ab;
}
`;
  // the lamps of the yard and the short lights: also for a vertex shader (`yard`)
  const yardPars = /* glsl */ `
uniform vec4 k16LOutPos[${k.outs}];     // the lamps of the yard: place, range (0 = the lamp is off)
uniform vec3 k16LOutCol[${k.outs}];
uniform vec4 k16LFxPos[${FX_MAX}];      // place, range
uniform vec4 k16LFxCol[${FX_MAX}];      // light; w: 1 = it is in the open air, 2 = in a part of a house without lamps
uniform int k16LFxN;
uniform int k16LOutN;                  // the lamps of the yard: the slots from this one on are off
${k.grids.map((G) => vec4s(`k16LBody${G.key}`, G.body)).join('\n')}
const vec3 k16LBodyMin = vec3(${BODY16.slice(0, 3).map(gl).join(', ')});
const vec3 k16LBodyMax = vec3(${BODY16.slice(3).map(gl).join(', ')});
// The part of the segment from a to b in the box (lo, hi): (t of the entry, t of the exit), a at t = 0, b at t = 1.
// The segment meets the box when the entry is before the exit and before 1, and the exit is after 0.
vec2 k16LSpan(vec3 a, vec3 b, vec3 lo, vec3 hi) {
  vec3 d = b - a;
  d = mix(d, vec3(1e-4), lessThan(abs(d), vec3(1e-4)));
  vec3 t0 = (lo - a) / d, t1 = (hi - a) / d;
  vec3 tn = min(t0, t1), tf = max(t0, t1);
  return vec2(max(max(tn.x, tn.y), tn.z), min(min(tf.x, tf.y), tf.z));
}
// The segment from the light a to the surface b (game points) goes into the body of a house. A light in a house
// hides nothing behind that house.
bool k16Behind(vec3 a, vec3 b) {
  vec2 s = k16LSpan(a, b, k16LBodyMin, k16LBodyMax);
  if (s.x < s.y && s.x > 0.0 && s.x < 1.0) return true;
  // house 20: the body of house 16 in the frame of house 20
  s = k16LSpan(${to20('a')}, ${to20('b')}, k16LBodyMin, k16LBodyMax);
  if (s.x < s.y && s.x > 0.0 && s.x < 1.0) return true;
${k.grids.map(kBehind).join('')}
  return false;
}
`;
  // The irradiance of the yard lamps and of the short lights in the open air at the game point p, for a thin blade
  // (grass.js): the rules of `main` below, half of it as light from the side.
  const yard = yardPars + /* glsl */ `
vec3 k16YardLight(vec3 p) {
  vec3 sum = vec3(0.0);
  int n = k16LOutN + k16LFxN;
  for (int i = 0; i < ${k.outs + FX_MAX}; i++) {
    if (i >= n) break;
    bool fx = i >= k16LOutN;
    int j = fx ? i - k16LOutN : i;
    vec4 s;
    vec3 c;
    if (fx) {
      s = k16LFxPos[j];
      c = k16LFxCol[j].rgb;
      if (mod(k16LFxCol[j].w, 2.0) < 0.5) continue;
    } else {
      s = k16LOutPos[j];
      c = k16LOutCol[j];
    }
    vec3 l = s.xyz - p;
    float d2 = dot(l, l), r2 = s.w * s.w;
    if (d2 >= r2 || k16Behind(s.xyz, p)) continue;
    float q = 1.0 - d2 * d2 / (r2 * r2);
    c *= q * q / max(d2, fx ? 0.04 : 0.01);
    if (fx) c /= 1.0 + max(c.r, max(c.g, c.b)) / ${FX_CAP.toFixed(1)};
    sum += c * mix(max(l.y, 0.0) / sqrt(max(d2, 1e-4)), 0.5, 0.4);
  }
  return sum;
}
`;
  const pars = yardPars + /* glsl */ `
uniform highp sampler2D k16LGrid;
uniform highp sampler2D k16LData;
uniform vec4 k16LFxZone[${FX_MAX}];     // the lamps (id of the grid) of the rooms that a short light is in
${cell}// The light of lamp id - 1 at the view-space point p; false for id 0 (no lamp).
bool k16LampLight(float id, vec3 p, out IncidentLight light, out vec3 bounce, out float sky) {
  sky = 0.0;
  if (id < 0.5) return false;
  int row = int(id) - 1;
  vec4 a = texelFetch(k16LData, ivec2(0, row), 0);
  vec3 l = (viewMatrix * vec4(a.xyz, 1.0)).xyz - p;
  float d = length(l);
  light.direction = l / max(d, 1e-4);
  light.color = texelFetch(k16LData, ivec2(1, row), 0).rgb * getDistanceAttenuation(d, a.w, 2.0);
  light.visible = true;
  vec4 k16b = texelFetch(k16LData, ivec2(2, row), 0);
  bounce = k16b.rgb;
  sky = k16b.a;          // the sky factor of the room (build_k16.py sky_factors)
  return true;
}
`;
  const main = /* glsl */ `
float k16SkyF = 1.0;      // the part of the sky that the room of the point sees (the light of the sky and its reflection)
{
  vec3 k16wp = ((vec4(geometryPosition, 1.0) - viewMatrix[3]) * viewMatrix).xyz;
  bool k16Out;
  vec2 k16AB = k16LCell(k16wp, (vec4(geometryNormal, 0.0) * viewMatrix).xyz, k16Out);
  float k16A = k16AB.x, k16B = k16AB.y;
  bool k16Any = k16A + k16B > 0.5;
  vec3 k16Irr = vec3(0.0);
  float k16Sky = 0.0;
  // One loop: the 2 lamps of the room, the lit lamps of the yard (all that is outside the rooms), the cap of the
  // lamp light, the short lights. RE_Direct and k16Behind MUST have one call each: with a second call of one of
  // them in a loop, the whole shader is 2 times slower on Metal (ANGLE), also when the loop does not run.
  int k16Cap = 2 + (!k16Any && k16Out ? k16LOutN : 0);
  int k16End = k16Cap + 1 + k16LFxN;
  for (int i = 0; i < ${3 + k.outs + FX_MAX}; i++) {
    if (i >= k16End) break;
    bool k16On = false;
    if (i < 2) {
      vec3 k16Bounce;
      float k16S;
      k16On = k16LampLight(i == 0 ? k16A : k16B, geometryPosition, directLight, k16Bounce, k16S);
      if (k16On) k16Irr += k16Bounce;
      k16Sky = max(k16Sky, k16S);
    } else if (i == k16Cap) {
      // A surface near a lamp does not burn out: above half of K16L_CAP the light rises more and more slowly to it.
      float k16Top = max(max(reflectedLight.directDiffuse.r, reflectedLight.directDiffuse.g), reflectedLight.directDiffuse.b);
      float k16Knee = 0.5 * K16L_CAP;
      if (k16Top > k16Knee) reflectedLight.directDiffuse *= (k16Knee + k16Knee * (1.0 - exp((k16Knee - k16Top) / k16Knee))) / k16Top;
      #ifdef K16L_FIXTURE
      reflectedLight.directSpecular = min(reflectedLight.directSpecular, vec3(K16L_CAP));
      #endif
    } else {
      // a lamp of the yard (before the cap) or a short light of a shot, a rocket, a blast (after it)
      bool k16Fx = i > k16Cap;
      int k16j = k16Fx ? i - k16Cap - 1 : i - 2;
      vec4 k16s;
      if (k16Fx) k16s = k16LFxPos[k16j]; else k16s = k16LOutPos[k16j];
      vec3 k16l = k16s.xyz - k16wp;
      float k16d2 = dot(k16l, k16l), k16r2 = k16s.w * k16s.w;
      if (k16d2 < k16r2) {
        bool k16Air = false;      // the light must not come through the body of a house
        vec3 k16c;
        if (k16Fx) {
          // A short light shines only in its own rooms: not through a wall.
          vec4 k16z = k16LFxZone[k16j];
          float k16o = k16LFxCol[k16j].w;
          if (k16Any) k16On = (k16A > 0.5 && any(equal(k16z, vec4(k16A)))) || (k16B > 0.5 && any(equal(k16z, vec4(k16B))));
          else if (k16Out) k16Air = mod(k16o, 2.0) > 0.5;
          else k16On = k16o > 1.5;
          float k16w = 1.0 - k16d2 * k16d2 / (k16r2 * k16r2);
          k16c = k16LFxCol[k16j].rgb * (k16w * k16w / max(k16d2, 0.04));
          k16c /= 1.0 + max(k16c.r, max(k16c.g, k16c.b)) / ${FX_CAP.toFixed(1)};
        } else {
          k16Air = true;
          k16c = k16LOutCol[k16j] * getDistanceAttenuation(sqrt(k16d2), k16s.w, 2.0);
        }
        if (k16Air) k16On = !k16Behind(k16s.xyz, k16wp);
        directLight.direction = normalize((viewMatrix * vec4(k16l, 0.0)).xyz);
        directLight.color = k16c;
        directLight.visible = true;
      }
    }
    if (k16On) RE_Direct(directLight, geometryPosition, geometryNormal, geometryViewDir, geometryClearcoatNormal, material, reflectedLight);
  }
  if (k16Any) k16SkyF = k16Sky;
  #if defined( RE_IndirectDiffuse )
  irradiance *= k16SkyF;
  irradiance += k16Irr;
  #endif
}
`;
  return { pars, main, cell, yard };
}

/**
 * @param {object} o
 * @param {THREE.WebGLRenderer} o.renderer
 * @param {THREE.Scene} o.scene
 * @param {THREE.Camera} o.camera
 * @param {object} o.meta          k16_meta.json (`lamps`, `switches`, `panels`, `k18`, `k20`, `k14`)
 * @param {number} o.fpLayer       layer of the first-person arms: the real lights shine on it
 * @param {object} o.autumn        autumn.js: `state()` (the clock), `sun`, `light`
 */
export function setupLights({ renderer, scene, camera, meta, fpLayer, autumn, shadows: shadowMaps }) {
  let world = null, destruction = null, audio = null, fx = null;      // `attach`
  let T = autumn.state().abs;        // game hours

  // ---------------------------------------------------------------- houses
  // A plan has the rules of a project: houses 16 and 20 have the plan of house 16. All points of a rule are in the
  // frame of the house.
  const k20 = house20(meta.k20);
  const PLAN16 = {
    levels: LEVELS,
    /** The level row of a height in a room. */
    row: (y) => (y < -0.11 ? 0 : Math.min(6, Math.floor((y + 0.11) / FH) + 1)),
    stair(x, z) {
      const xw = ((x % 16) + 16) % 16;
      return xw > 6.4 && xw < 9.6 && z > 0 && z < 4.9;
    },
    /** The camera is inside the house. */
    inside: (x, y, z) => x > 0 && x < 64 && z > 0 && z < 9.8 && y < 15.2,
    floor: (li) => (li === 0 ? -2.4 : (li - 1) * FH),
    top: (li) => (li === 0 ? 0.4 : li * FH),
    section: (m) => Math.floor(m.p[0] / 16),
    panelLevel: (m) => Math.min(5, Math.floor(m.p[1] / FH) + 1),
    flat: (sec, li, side) => `${'ABCD'[sec]}-${LEVELS[li]}-${side}`,
    // From the landing the east flat (3 rooms) is on the left, the west flat (2 rooms) on the right.
    sides: ['R', 'L', 'M', null],
  };
  /**
   * The plan of house 18 or of house 14 from its data of the meta: `key` = '18' or '14' (`meta.k18`, `meta.k14`),
   * `h` = the index of the house. `grid` of the plan = the grid of the house (`shaders` tells its fields; also `K`,
   * `halls`, `open`, `inHall`, `gridRow` and `y0`, the floor of its basement). A house of this kind has its own plan.
   */
  function kPlan(key, h) {
    const K = meta[`k${key}`], levels = LEVELS_K[key], last = levels.length - 1;
    const floors = levels.map((l) => K.floors[l]), ceils = levels.map((l) => K.ceil[l]);
    const slabs = floors.slice(1).map((f, i) => (ceils[i] + f) / 2);      // the middle of each floor slab
    // The stair halls (2 cm into their walls), from the entries of the landing bulbs. A bulb with `column` is in the
    // hall when its room is the hall. House 14: 3 cm into the side walls, a window sash of tower S1 is at 2 cm.
    const side = key === '14' ? 0.03 : 0.02;
    const bulbs = meta.lamps.filter((m) => m.h === h && m.stair), halls = [];
    for (const m of bulbs) {
      if (m.column < 1 || halls.some((s) => s.sec === m.sec)) continue;
      const [x0, x1, z0, z1] = m.rooms[0];
      halls.push({ sec: m.sec, hall: m.rooms[0], rule: [x0 - 0.02, x1 + 0.02, z0 - side, z1 + side] });
    }
    const inHall = (m) => halls.some((s) => s.sec === m.sec && s.hall.every((v, i) => v === m.rooms[0][i]));
    // The heights between the level rows of a stair hall: the heights of its bulbs. House 18: the hall goes down to
    // the basement and has a bulb there (`open`). House 14: the hall starts at the street door, on a slab of 0.2 m
    // above a room of the basement; the bulb of column 0 is in the room at the foot of the flight behind the landing.
    const cuts = slabs.map(() => 1e3);
    for (const m of bulbs) if (m.column < last && inHall(m)) cuts[m.column] = m.p[1];
    const open = bulbs.some((m) => m.column === 0 && inHall(m));
    if (!open) cuts[0] = K.entry - 0.1;
    const inStair = (x, z) => {
      for (const { rule: r } of halls) if (x > r[0] && x < r[1] && z > r[2] && z < r[3]) return true;
      return false;
    };
    const count = (list, y) => {
      let n = 0;
      for (const v of list) n += y >= v;
      return n;
    };
    const row = (y) => count(slabs, y);
    // The loggias of house 14 are cut into its box (those of house 18 stand in front of its boxes): the body for the
    // yard lamps ends at the wall behind them.
    const bodyEnd = (b) => Math.min(b[2], ...K.loggias.filter((r) => r[0] > b[0] && r[2] <= b[2] && r[1] > b[1] && r[3] < b[3]).map((r) => r[0]));
    const x0 = Math.min(...K.boxes.map((b) => b[0])) - PAD_K, z0 = Math.min(...K.boxes.map((b) => b[1])) - PAD_K;
    return {
      levels,
      row,
      stair: inStair,
      inside: (x, y, z) => y < K.roof + 1.5 && K.boxes.some((b) => x > b[0] && x < b[2] && z > b[1] && z < b[3]),
      floor: (li) => floors[li],
      top: (li) => (li < last ? floors[li + 1] : K.floors.AT ?? K.roof),      // house 18 has no attic
      section: (m) => m.sec,
      panelLevel: (m) => levels.indexOf(m.lvl),
      flat: (sec, li, side) => `${sec}-${levels[li]}-${side}`,
      // From the landing flat L is on the left, flat R on the right, flat M (house 14, floors 2..5) straight ahead
      // (AGENTS.md, section 3).
      sides: ['L', 'R', 'M', null],
      grid: {
        id: h, key, K, halls, open, inHall, slabs, cuts, y0: floors[0], top: ceils[last] + 0.1,      // the attic of house 14 has no lamp
        x0, z0, u0: 0,
        nx: Math.ceil((Math.max(...K.boxes.map((b) => b[2])) + PAD_K - x0) / CELL_K),
        nz: Math.ceil((Math.max(...K.boxes.map((b) => b[3])) + PAD_K - z0) / CELL_K),
        gridRow: (x, y, z) => (inStair(x, z) ? count(cuts, y) : row(y)),
        rules: halls.length ? halls.map((s) => s.rule) : [[0, 0, 0, 0]],
        // the tower of a stair hall of house 18 (1.2 m) is too thin for a part of the body
        body: K.boxes.filter((b) => Math.min(b[2] - b[0], b[3] - b[1]) > 2).map((b) => [b[0] + BODY_IN, b[1] + BODY_IN, bodyEnd(b) - BODY_IN, b[3] - BODY_IN]),
        bodyY: [floors[0], K.roof - BODY_IN],
      },
    };
  }
  // The garages: one level, no stair hall. `gar` = their grid (see the head of this file).
  function garPlan() {
    const Q = (meta.gar?.gates ?? []).flatMap((g) => g.q);
    const x0 = Math.min(...Q.map((q) => q[0])) - PAD_K, z0 = Math.min(...Q.map((q) => q[1])) - PAD_K;
    return {
      levels: ['G'], row: () => 0, stair: () => false, inside: () => false, floor: () => 0, top: () => 0,
      section: (m) => m.sec, panelLevel: () => 0, flat: () => null, sides: [], whole: true,
      gar: Q.length ? {
        x0, z0, u0: 0,
        nx: Math.ceil((Math.max(...Q.map((q) => q[0])) + PAD_K - x0) / CELL_K), nz: Math.ceil((Math.max(...Q.map((q) => q[1])) + PAD_K - z0) / CELL_K),
      } : null,
    };
  }
  // the water tower and house 22 have no lamps: their places in `houses` are empty
  const BARE = { ...garPlan(), gar: null };
  /**
   * The quarter at Jubilejas iela (`zones` of kvartal.json): each zone has a grid in the axes of its building, with one
   * layer for each storey (`cuts`); `ox`, `oz` = its corner (game point), `c`, `s` = its x axis.
   */
  function kvPlan() {
    const list = meta.kv.zones.map((z) => {
      const P = meta.kv.parts[z.part], c = Math.cos(P.yaw), s = -Math.sin(P.yaw), [x0, y0, x1, y1] = z.box;
      return {
        z, part: z.part, x0, y0, ox: P.x + x0 * c - y0 * s, oz: P.z + x0 * s + y0 * c, c, s, w: x1 - x0, l: y1 - y0, cell: z.cell, out: 0.7 * z.cell,
        cuts: [0, 1].map((i) => (i < z.cuts.length ? P.y + z.cuts[i] : 1e3)), top: P.y + z.top, y: P.y, nx: Math.ceil((x1 - x0) / z.cell), ny: Math.ceil((y1 - y0) / z.cell), u0: 0, v0: 0,
      };
    });
    const zs = meta.kv.parts.map((p) => p.z);
    const zoneAt = (x, z, pad = 0) => list.find((Z) => {
      const dx = x - Z.ox, dz = z - Z.oz, qx = dx * Z.c + dz * Z.s, qy = dz * Z.c - dx * Z.s;
      return qx > -pad && qy > -pad && qx < Z.w + pad && qy < Z.l + pad;
    });
    const rowOf = (Z, y) => (y > Z.cuts[0] ? 1 : 0) + (y > Z.cuts[1] ? 1 : 0);
    return {
      levels: ['L0', 'L1', 'L2', 'B1'], whole: true, zones: { list, min: Math.min(...zs) - 80, max: Math.max(...zs) + 80, rowOf },
      row: (y, x, z) => { const Z = zoneAt(x, z, 1); return Z ? rowOf(Z, y) : 0; },
      stair: () => false, inside: () => false, floor: () => 0, top: () => 0, section: () => 0, panelLevel: () => 0, flat: () => null, sides: [],
    };
  }
  // houses[h]: h = 0 house 16, 1 house 18, 2 house 20, 3 house 14, 6 the garages, the last one the quarter. `group` has the frame of the house: its fixtures
  // are its children, in the coordinates of the plan. `box` = [x0, z0, x1, z1] of its fixtures in its frame.
  const houses = [[PLAN16, null], [kPlan('18', 1), null], [PLAN16, k20], [kPlan('14', 3), null], ...meta.houses.slice(4).map((h) => [h.key === 'KV' ? kvPlan() : h.key === 'G' ? garPlan() : BARE, null])].map(([plan, f], id) => {
    const group = new THREE.Group();
    group.name = `lights${id}`;
    if (f) {
      group.position.set(f.x, f.y, f.z);
      group.rotation.y = f.yaw;
    }
    group.updateMatrix();
    group.matrixAutoUpdate = false;
    scene.add(group);
    return {
      id, plan, group, matrix: group.matrix, x: f?.x ?? 0, y: f?.y ?? 0, z: f?.z ?? 0, cos: f?.cos ?? 1, sin: f?.sin ?? 0,
      lamps: [], switches: [], panels: [], meters: [], units: [], outs: [], batches: [], anim: new Set(), meterOf: new Map(),
      box: [Infinity, Infinity, -Infinity, -Infinity],
      holes: 0, near: true, next: -Infinity, seen: -Infinity,
    };
  });
  // a game point in the frame of a house
  const localX = (H, x, z) => (x - H.x) * H.cos - (z - H.z) * H.sin;
  const localZ = (H, x, z) => (x - H.x) * H.sin + (z - H.z) * H.cos;
  /** Distance (m, in the plan) from a game point to the box of the fixtures of a house. */
  function away(H, x, z) {
    const px = localX(H, x, z), pz = localZ(H, x, z), b = H.box;
    return Math.hypot(Math.max(b[0] - px, 0, px - b[2]), Math.max(b[1] - pz, 0, pz - b[3]));
  }
  // The segment from `o` along `d` (length `max`) comes nearer than `pad` to the fixtures of a house (in the plan).
  function rayNear(H, o, d, max, pad) {
    const b = H.box;
    let t0 = 0, t1 = max;
    for (let axis = 0; axis < 2; axis++) {
      const p = axis ? localZ(H, o.x, o.z) : localX(H, o.x, o.z), v = axis ? localZ(H, d.x + H.x, d.z + H.z) : localX(H, d.x + H.x, d.z + H.z);
      const lo = b[axis] - pad, hi = b[axis + 2] + pad;
      if (Math.abs(v) < 1e-9) {
        if (p < lo || p > hi) return false;
        continue;
      }
      const a = (lo - p) / v, c = (hi - p) / v;
      t0 = Math.max(t0, Math.min(a, c));
      t1 = Math.min(t1, Math.max(a, c));
      if (t0 > t1) return false;
    }
    return true;
  }

  // ---------------------------------------------------------------- lamps, switches, panels
  // The entries of the meta in the order of their numbers: house 16, house 18, house 16 again for house 20, house 14, the garages.
  const ofHouse = (list, h) => list.filter((m) => (h === 2 ? !m.h : (m.h ?? 0) === h));
  const numbered = (list) => {
    if (list.some((m, j) => j > 0 && (m.h ?? 0) < (list[j - 1].h ?? 0))) throw new Error('k16_meta.json: the lamps, switches and panels must be in the order of the houses 16, 18, 14, ...');
    return houses.flatMap((H) => ofHouse(list, H.id).map((m) => [m, H.id]));
  };
  // An index of the meta in an entry of house h -> the number in the game: + shift[h]. The entries of house 20 stand
  // between those of house 18 and those of house 14 (and of the garages).
  const shifts = (list) => {
    const n16 = ofHouse(list, 0).length;
    return houses.map((H) => (H.id < 2 ? 0 : H.id === 2 ? n16 + ofHouse(list, 1).length : n16));
  };
  const lampShifts = shifts(meta.lamps), switchShifts = shifts(meta.switches);
  const lampShift = (h) => lampShifts[h], switchShift = (h) => switchShifts[h];
  const restOf = (p, r) => new THREE.Matrix4().makeRotationY(r).setPosition(p[0], p[1], p[2]);
  const widen = (H, p) => {
    const b = H.box;
    b[0] = Math.min(b[0], p[0]); b[1] = Math.min(b[1], p[2]); b[2] = Math.max(b[2], p[0]); b[3] = Math.max(b[3], p[2]);
  };
  const point = (H, p) => new THREE.Vector3(p[0], p[1], p[2]).applyMatrix4(H.matrix);
  const normalOf = (H, r) => new THREE.Vector3(Math.sin(r), 0, Math.cos(r)).transformDirection(H.matrix);

  const lamps = numbered(meta.lamps).map(([m, h], i) => {
    const H = houses[h], def = LAMP_KINDS[m.k];
    const c = Math.cos(m.r), s = Math.sin(m.r), [ox, oy, oz] = def.at;
    const [x0, x1, z0, z1] = m.rooms[0] ?? [0, 0, 0, 0];
    const [w, l] = m.size ?? [x1 - x0, z1 - z0];
    const stair = !!m.stair, column = m.column ?? -1;
    // 12% of the landing bulbs are dead: by the meta in houses 16, 18 and 14, by a hash in house 20
    const dead = h === 2 && stair && column >= 1 ? hash(i, 12) < 0.12 : !!m.dead;
    const lamp = {
      i, house: H, k: m.k, def, p: m.p, r: m.r, lvl: m.lvl, li: H.plan.levels.indexOf(m.lvl), rooms: m.rooms,
      sw: m.sw < 0 ? -1 : m.sw + switchShift(h), stair, column, out: !!m.out, dead, apt: m.apt, name: m.name, sec: H.plan.section(m),
      rest: restOf(m.p, m.r), cell: -1, sky: m.sky ?? 1,
      at: point(H, m.p),                                                                          // the fixture (game point)
      pos: point(H, [m.p[0] + ox * c + oz * s, m.p[1] + oy, m.p[2] - ox * s + oz * c]),      // the light source (game point)
      axis: new THREE.Vector3(c, 0, -s).transformDirection(H.matrix), normal: normalOf(H, m.r), color: new THREE.Color(def.color),
      bounce: m.out ? 0 : BOUNCE * 4 * Math.PI / (2 * (w * l + CEIL * w + CEIL * l)),
      blinker: !!def.start && hash(i, 7) < 0.06,      // a worn tube: it blinks all the time
      on: false, broken: false, gone: false, tier: 0,
      lit: false, level: 0, w: 0, slot: false, flick: 0, hold: 0, warm: -1, score: 0, outIndex: -1, parts: [],
    };
    H.lamps.push(lamp);
    if (lamp.out) H.outs.push(lamp);
    widen(H, m.p);
    return lamp;
  });
  const switches = numbered(meta.switches).map(([m, h], i) => {
    const H = houses[h], ids = m.lamps.map((j) => j + lampShift(h)), pos = point(H, m.p);
    const sw = {
      i, house: H, p: m.p, r: m.r, lamps: ids, rest: restOf(m.p, m.r), cell: -1, li: lamps[ids[0]].li, out: false,
      at: pos, pos, normal: normalOf(H, m.r), gone: false, tier: 0, parts: [],
    };
    H.switches.push(sw);
    widen(H, m.p);
    return sw;
  });
  const panels = numbered(meta.panels).map(([m, h], i) => {
    const H = houses[h], rest = restOf(m.p, m.r), pos = point(H, m.p);
    const pn = {
      i, house: H, p: m.p, r: m.r, rest, inv: new THREE.Matrix4().multiplyMatrices(H.matrix, rest).invert(), cell: -1,
      li: H.plan.panelLevel(m), sec: H.plan.section(m), stair: true, out: false, gone: false, tier: 0, parts: [],
      at: pos, pos, normal: normalOf(H, m.r), open: false, angle: 0,
    };
    H.panels.push(pn);
    widen(H, m.p);
    return pn;
  });
  const meters = panels.flatMap((pn) => METERS.map(([x, y], n) => {
    const H = pn.house, side = H.plan.sides[n];
    const meter = {
      i: pn.i * 4 + n, panel: pn, n, apt: side && H.plan.flat(pn.sec, pn.li, side),
      pos: new THREE.Vector3(x, y, METER_Z).applyMatrix4(pn.rest).applyMatrix4(H.matrix), off: false, broken: false, lamps: [],
    };
    H.meters.push(meter);
    if (meter.apt) H.meterOf.set(meter.apt, meter);
    return meter;
  }));
  // the meter of each lamp: a lamp of a flat, or the landing bulb of a floor; the others have none
  for (const l of lamps) {
    const H = l.house;
    l.meter = l.apt ? H.meterOf.get(l.apt) ?? null
      : l.stair && l.column >= 1 ? H.meters.find((m) => !m.apt && m.panel.li === l.column && m.panel.sec === l.sec) ?? null : null;
    l.meter?.lamps.push(l);
  }

  // A unit of the schedule: one switch with its lamps, or a lamp without a switch. units[j] = switch j.
  // `apt` = a number of the flat for the hash. House 20 has the flat IDs of house 16: the house is a part of the key,
  // so that the 2 houses have different evenings (house 16 comes first and keeps its numbers).
  const aptIds = new Map();
  const units = switches.map((s, j) => {
    const first = lamps[s.lamps[0]], key = first.apt && `${s.house.id}:${first.apt}`;
    if (key && !aptIds.has(key)) aptIds.set(key, aptIds.size);
    // no flat: the corridor of house 14 has the hours of the stair halls, a basement and a garage only their switch
    return { id: j, sw: j, house: s.house, lamps: s.lamps, type: first.apt ? 'flat' : first.lvl === 'B1' || first.lvl === 'G' ? 'none' : 'common', room: roomType(first.name), apt: key ? aptIds.get(key) : -1, on: false, override: null, next: -Infinity };
  });
  for (const l of lamps) {
    if (l.sw >= 0) continue;
    units.push({ id: 1000 + l.i, sw: -1, house: l.house, lamps: [l.i], type: l.out || (l.stair && l.column >= 1) ? 'common' : 'none', room: '', apt: -1, on: false, override: null, next: -Infinity });
  }
  for (const u of units) u.house.units.push(u);

  // ---------------------------------------------------------------- textures: which lamps shine where
  // One texture: the grid of house 16 (GRID_W x GRID_H x 7 levels) and, to the right of it, the grids of house 18
  // and of house 14 (the z of the house along the width, its x and its levels along the height).
  const grids = houses.filter((H) => H.plan.grid).map((H) => H.plan.grid);
  let ATLAS_W = GRID_W;
  for (const G of grids) {
    G.u0 = ATLAS_W;
    ATLAS_W += G.nz;
  }
  const gar = houses[GAR].plan.gar;
  if (gar) {
    gar.u0 = ATLAS_W;
    ATLAS_W += gar.nz;
  }
  // the grids of the quarter in columns beside them
  const KV = houses.find((H) => H.plan.zones), zones = KV?.plan.zones;
  const COLUMN = 1428;
  let colW = 0, colH = COLUMN;
  for (const Z of [...(zones?.list ?? [])].sort((a, b) => b.ny - a.ny)) {
    const h = Z.nx * (Z.z.cuts.length + 1);
    if (colH + h > COLUMN) {
      ATLAS_W += colW;
      colW = Z.ny;
      colH = 0;
    }
    Z.u0 = ATLAS_W;
    Z.v0 = colH;
    colH += h;
  }
  ATLAS_W += colW;
  const ATLAS_H = Math.max(GRID_H * LEVELS.length, gar?.nx ?? 0, ...(zones?.list ?? []).map((Z) => Z.v0 + Z.nx * (Z.z.cuts.length + 1)), ...grids.map((G) => G.nx * (G.slabs.length + 1)));
  const grid = new Uint8Array(ATLAS_W * ATLAS_H * 4);
  const at16 = (i, k, row) => 4 * (i + ATLAS_W * (k + row * GRID_H));
  const atK = (G, ix, kz, row) => 4 * (G.u0 + kz + ATLAS_W * (ix + row * G.nx));
  const setCell = (o, slot, id) => {
    grid[o + slot * 2] = id & 255;
    grid[o + slot * 2 + 1] = id >> 8;
  };
  const idAt = (o, slot) => grid[o + slot * 2] + grid[o + slot * 2 + 1] * 256;
  // a lamp shines on a cell: the first lamp in slot 0, another lamp in slot 1
  const shine = (o, id) => {
    const a = idAt(o, 0);
    if (!a || a === NO_LAMP) setCell(o, 0, id);
    else if (a !== id) setCell(o, 1, id);
  };
  // House 16 (the lamps of house 20 are the same cells + `off20`): the cells with their centre in a room.
  const cells = (lo, hi, n) => [Math.max(0, Math.ceil((lo - GRID_MIN) / CELL - 0.5)), Math.min(n - 1, Math.floor((hi - GRID_MIN) / CELL - 0.5))];
  for (const l of houses[0].lamps) {
    if (l.stair || l.out) continue;
    for (const [x0, x1, z0, z1] of l.rooms) {
      const [i0, i1] = cells(x0, x1, GRID_W), [k0, k1] = cells(z0, z1, GRID_H);
      for (let k = k0; k <= k1; k++) for (let i = i0; i <= i1; i++) shine(at16(i, k, l.li), l.i + 1);
    }
  }
  // the stair halls are open from the basement to the 5th floor: a point gets the bulb below it and the bulb above it
  for (let sec = 0; sec < 4; sec++) {
    const bulbs = houses[0].lamps.filter((l) => l.stair && l.sec === sec);
    const [i0, i1] = cells(16 * sec + 6.4, 16 * sec + 9.6, GRID_W), [k0, k1] = cells(0, 4.9, GRID_H);
    for (let row = 0; row < LEVELS.length; row++) {
      const below = bulbs.find((l) => l.column === row - 1), above = bulbs.find((l) => l.column === row);
      for (let k = k0; k <= k1; k++) {
        for (let i = i0; i <= i1; i++) {
          const o = at16(i, k, row);
          grid[o] = grid[o + 1] = grid[o + 2] = grid[o + 3] = 0;
          if (below) setCell(o, 0, below.i + 1);
          if (above) setCell(o, 1, above.i + 1);
        }
      }
    }
  }
  // Houses 18 and 14. The cells are as wide as the thin walls, so a cell gets the lamp of each room that it touches
  // (a wall face is then lit by the lamp on its side: the lamp behind a face gives it no light). The walls have no
  // cell of a room: the light of the nearest room goes GROW_K cells into them, for the reveals and the door leaves.
  for (const H of houses) {
    const G = H.plan.grid;
    if (!G) continue;
    const { x0: gx, z0: gz, nx, nz, K } = G, rows = H.plan.levels.length;
    const at = (i, k, row) => atK(G, i, k, row);
    const inHall = (l) => l.stair && G.inHall(l);
    const inBox = (x, z) => K.boxes.some((b) => x >= b[0] && x <= b[2] && z >= b[1] && z <= b[3]);
    // EDGE_K and more behind the faces of the recess of a tower (it is open to -x and lies on the +z side of the
    // refuse chamber)
    const inWalls = (x, z) => inBox(x - EDGE_K, z) && inBox(x, z + EDGE_K);
    // the cells that touch [lo, hi] (`pad` wider), or the cells with their centre in it (pad < 0: narrower)
    const touch = (lo, hi, o, n, pad) => (pad < 0
      ? [Math.max(0, Math.ceil((lo - pad - o) / CELL_K - 0.5)), Math.min(n - 1, Math.floor((hi + pad - o) / CELL_K - 0.5))]
      : [Math.max(0, Math.floor((lo - pad - o) / CELL_K)), Math.min(n - 1, Math.floor((hi + pad - o) / CELL_K))]);
    for (const [bx0, bz0, bx1, bz1] of K.boxes) {      // inside the outer walls
      const [i0, i1] = touch(bx0, bx1, gx, nx, -EDGE_K), [k0, k1] = touch(bz0, bz1, gz, nz, -EDGE_K);
      for (let row = 0; row < rows; row++) for (let i = i0; i <= i1; i++) for (let k = k0; k <= k1; k++) setCell(at(i, k, row), 0, NO_LAMP);
    }
    // The loggias and the yard niches of house 14 are cut into its box: they and the faces of their walls are the open
    // air, as the facades. Else the light of a room goes through the wall and shows on the brick of the loggia.
    const openAir = ([ax0, az0, ax1, az1], row0, row1) => {
      const [i0, i1] = touch(ax0 - EDGE_K, ax1 + EDGE_K, gx, nx, -1e-6), [k0, k1] = touch(az0 - EDGE_K, az1 + EDGE_K, gz, nz, -1e-6);
      for (let row = row0; row <= row1; row++) for (let i = i0; i <= i1; i++) for (let k = k0; k <= k1; k++) setCell(at(i, k, row), 0, 0);
    };
    for (const r of K.loggias) openAir(r, 1, rows - 1);
    for (const r of K.niches ?? []) openAir(r, 0, 1);      // its floor is below the 1st floor
    const free = new Uint8Array(nx * nz * rows);          // the cells that touch a room: not a wall
    H.plan.levels.forEach((lvl, row) => {
      for (const r of K.levels[lvl].rooms) {
        const [i0, i1] = touch(r.X0, r.X1, gx, nx, EPS_K), [k0, k1] = touch(r.Y0, r.Y1, gz, nz, EPS_K);
        for (let i = i0; i <= i1; i++) for (let k = k0; k <= k1; k++) free[i + nx * (k + nz * row)] = 1;
      }
    });
    for (const l of H.lamps) {
      if (inHall(l) || l.out) continue;
      for (const [x0, x1, z0, z1] of l.rooms) {
        const [i0, i1] = touch(x0, x1, gx, nx, EPS_K), [k0, k1] = touch(z0, z1, gz, nz, EPS_K);
        for (let i = i0; i <= i1; i++) for (let k = k0; k <= k1; k++) shine(at(i, k, l.li), l.i + 1);
      }
    }
    // The stair halls are open from their lowest level (house 18: the basement, house 14: the street door) to the
    // roof: the bulb below a point and the bulb above it.
    const hall = new Uint8Array(nx * nz * rows);          // the cells with the light of a stair hall
    for (const { sec, hall: [x0, x1, z0, z1] } of G.halls) {
      const bulbs = H.lamps.filter((l) => l.sec === sec && inHall(l));
      const [i0, i1] = touch(x0, x1, gx, nx, EPS_K), [k0, k1] = touch(z0, z1, gz, nz, EPS_K);
      for (let row = G.open ? 0 : 1; row < rows; row++) {
        const below = bulbs.find((l) => l.column === row - 1), above = bulbs.find((l) => l.column === row);
        for (let i = i0; i <= i1; i++) {
          for (let k = k0; k <= k1; k++) {
            // house 14: the recess of the street door is in the rectangle of the hall, but in the open air
            if (!G.open && !inWalls(gx + (i + 0.5) * CELL_K, gz + (k + 0.5) * CELL_K)) continue;
            const o = at(i, k, row);
            grid[o] = grid[o + 1] = grid[o + 2] = grid[o + 3] = 0;
            if (below) setCell(o, 0, below.i + 1);
            if (above) setCell(o, 1, above.i + 1);
            hall[i + nx * (k + nz * row)] = 1;
          }
        }
      }
    }
    // The light of a stair hall goes only 1 cell into a wall: the wall with the street doors is 0.25 m thick, and its
    // outer face must stay in the open air (the bulbs behind it would give it their reflected light).
    const source = (i, k, row, pass) => {
      if (i < 0 || i >= nx || k < 0 || k >= nz || (pass && hall[i + nx * (k + nz * row)])) return false;
      const o = at(i, k, row), a = idAt(o, 0);
      return (a && a !== NO_LAMP) || idAt(o, 1) > 0;
    };
    for (let pass = 0; pass < GROW_K; pass++) {
      const fill = [];
      for (let row = 0; row < rows; row++) {
        for (let i = 0; i < nx; i++) {
          for (let k = 0; k < nz; k++) {
            if (free[i + nx * (k + nz * row)] || idAt(at(i, k, row), 0) !== NO_LAMP) continue;      // only a wall cell inside the house
            const di = source(i - 1, k, row, pass) ? -1 : source(i + 1, k, row, pass) ? 1 : 0;
            const dk = di ? 0 : source(i, k - 1, row, pass) ? -1 : source(i, k + 1, row, pass) ? 1 : 0;
            if (di || dk) fill.push(i, k, row, i + di, k + dk);
          }
        }
      }
      for (let j = 0; j < fill.length; j += 5) {
        const row = fill[j + 2], from = at(fill[j + 3], fill[j + 4], row);
        grid.copyWithin(at(fill[j], fill[j + 1], row), from, from + 4);
        hall[fill[j] + nx * (fill[j + 1] + nz * row)] = hall[fill[j + 3] + nx * (fill[j + 4] + nz * row)];
      }
    }
  }
  // The garages: the cells with their centre in a box (`q` = its corners: front left, front right, back right, back
  // left; `y` = floor, ceiling at the front, ceiling at the back).
  const garO = (i, k) => 4 * (gar.u0 + k + ATLAS_W * i);
  for (const { q, y, lamp } of gar ? meta.gar.gates : []) {
    const [a, b, , d] = q, ux = b[0] - a[0], uz = b[1] - a[1], wx = d[0] - a[0], wz = d[1] - a[1], uu = ux * ux + uz * uz, ww = wx * wx + wz * wz;
    const lo = (n, o) => Math.floor((Math.min(...q.map((p) => p[n])) - o) / CELL_K), hi = (n, o) => Math.ceil((Math.max(...q.map((p) => p[n])) - o) / CELL_K);
    for (let i = lo(0, gar.x0); i <= hi(0, gar.x0); i++) {
      for (let k = lo(1, gar.z0); k <= hi(1, gar.z0); k++) {
        const px = gar.x0 + (i + 0.5) * CELL_K - a[0], pz = gar.z0 + (k + 0.5) * CELL_K - a[1];
        const u = (px * ux + pz * uz) / uu, w = (px * wx + pz * wz) / ww;
        if (u < 0 || u > 1 || w < 0 || w > 1) continue;
        setCell(garO(i, k), 0, lamp + 1);
        setCell(garO(i, k), 1, Math.round((y[1] + (y[2] - y[1]) * w + 10) * 1000));
      }
    }
  }
  // The quarter: a cell gets the 2 nearest lamps of its room (the smallest room at the middle of the storey), a cell in a
  // wall those of the nearest room cell (2 cells: reveals, door leaves). Between the storeys the distance counts 3 times.
  const zoneO = (Z, i, k, row) => 4 * (Z.u0 + k + ATLAS_W * (Z.v0 + i + row * Z.nx));
  for (const Z of zones?.list ?? []) {
    const first = lampShift(KV.id) + meta.lamps.findIndex((m) => m.h === KV.id), cuts = Z.z.cuts;
    const own = new Map();      // lamp -> its place in the axes of the building
    const cut = !!meta.kv.parts[Z.part].cut;
    for (const R of Z.z.rooms) for (const id of R.l) {
      if (cut) (lamps[first + id].kv ??= []).push({ Z, r: R.r, lo: Z.y + R.z[0], hi: Z.y + R.z[1] });      // the room that a hole reaches (inRoom)
      const p = lamps[first + id].pos, dx = p.x - Z.ox, dz = p.z - Z.oz;
      own.set(id, [dx * Z.c + dz * Z.s + Z.x0, dz * Z.c - dx * Z.s + Z.y0, p.y - Z.y]);
    }
    const lows = [Math.min(...Z.z.rooms.map((r) => r.z[0])), ...cuts], highs = [...cuts, Z.z.top];
    const bySize = [...Z.z.rooms].sort((a, b) => (a.r[2] - a.r[0]) * (a.r[3] - a.r[1]) - (b.r[2] - b.r[0]) * (b.r[3] - b.r[1]));
    for (let row = 0; row <= cuts.length; row++) {
      const mid = (lows[row] + highs[row]) / 2, here = bySize.filter((r) => Math.min(r.z[1], highs[row]) - Math.max(r.z[0], lows[row]) > 0.4), filled = [];
      for (let i = 0; i < Z.nx; i++) {
        for (let k = 0; k < Z.ny; k++) {
          const x = Z.x0 + (i + 0.5) * Z.cell, y = Z.y0 + (k + 0.5) * Z.cell;
          const R = here.find((r) => x > r.r[0] && x < r.r[2] && y > r.r[1] && y < r.r[3]);
          if (!R) continue;
          let a = -1, b = -1, da = Infinity, db = Infinity;
          for (const id of R.l) {
            const [lx, ly, lz] = own.get(id), d = Math.hypot(lx - x, ly - y, 3 * (lz - mid));
            if (d < da) { b = a; db = da; a = id; da = d; } else if (d < db) { b = id; db = d; }
          }
          const o = zoneO(Z, i, k, row);
          setCell(o, 0, first + a + 1);
          if (b >= 0) setCell(o, 1, first + b + 1);
          filled.push(i, k);
        }
      }
      for (let step = Z.cell > 0.15 ? 1 : 2, list = filled; step > 0; step--) {
        const next = [];
        for (let j = 0; j < list.length; j += 2) {
          const from = zoneO(Z, list[j], list[j + 1], row);
          for (const [di, dk] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) {
            const i = list[j] + di, k = list[j + 1] + dk;
            if (i < 0 || k < 0 || i >= Z.nx || k >= Z.ny) continue;
            const o = zoneO(Z, i, k, row);
            if (idAt(o, 0)) continue;
            grid.copyWithin(o, from, from + 4);
            next.push(i, k);
          }
        }
        list = next;
      }
    }
  }
  const gridTex = new THREE.DataTexture(grid, ATLAS_W, ATLAS_H, THREE.RGBAFormat, THREE.UnsignedByteType);
  gridTex.minFilter = gridTex.magFilter = THREE.NearestFilter;
  gridTex.needsUpdate = true;
  const off20 = lampShift(2);

  // The 2 lamps (index + 1, 0 = none) that shine on a game point, and `yard` (the point is in the open air: not
  // inside the walls of a house). The twin of `k16LCell` (GLSL). The object is reused.
  const _cell = { a: 0, b: 0, yard: true };
  const inGrid16 = (x, z) => {
    const i = Math.floor((x - GRID_MIN) / CELL), k = Math.floor((z - GRID_MIN) / CELL);
    return i >= 0 && i < GRID_W && k >= 0 && k < GRID_H;
  };
  function cellAt(x, y, z) {
    const c = _cell;
    c.a = c.b = 0;
    if (zones && z < zones.max && z > zones.min) {
      for (const Z of zones.list) {
        const dx = x - Z.ox, dz = z - Z.oz, qx = dx * Z.c + dz * Z.s, qy = dz * Z.c - dx * Z.s;
        if (qx < 0 || qy < 0 || qx >= Z.w || qy >= Z.l || y > Z.top) continue;
        const o = zoneO(Z, Math.floor(qx / Z.cell), Math.floor(qy / Z.cell), zones.rowOf(Z, y));
        c.a = idAt(o, 0);
        c.b = idAt(o, 1);
        c.yard = false;
        if (c.a + c.b) return c;
      }
    }
    let qx = x, qy = y, qz = z, shift = 0, own = inGrid16(x, z);      // the point in the frame of the house
    if (!own) {
      qx = localX(houses[2], x, z);
      qy = y - houses[2].y;
      qz = localZ(houses[2], x, z);
      own = inGrid16(qx, qz);
      shift = off20;
    }
    if (own) {
      c.yard = qz < 0.16 || qz > 9.64 || qx < 0.16 || qx > 63.84;
      if (qy < ATTIC) {
        const o = at16(Math.floor((qx - GRID_MIN) / CELL), Math.floor((qz - GRID_MIN) / CELL), gridRow(qx, qy, qz));
        c.a = idAt(o, 0);
        c.b = idAt(o, 1);
        if (c.a) c.a += shift;
        if (c.b) c.b += shift;
      }
      return c;
    }
    c.yard = true;
    for (const G of grids) {
      const i = Math.floor((x - G.x0) / CELL_K), k = Math.floor((z - G.z0) / CELL_K);
      if (i < 0 || i >= G.nx || k < 0 || k >= G.nz) continue;
      const o = atK(G, i, k, G.gridRow(x, y, z));
      c.a = idAt(o, 0);
      c.b = idAt(o, 1);
      c.yard = c.a + c.b === 0;
      if (c.a === NO_LAMP || y >= G.top) c.a = c.b = 0;
      return c;
    }
    if (gar) {
      const i = Math.floor((x - gar.x0) / CELL_K), k = Math.floor((z - gar.z0) / CELL_K);
      if (i >= 0 && i < gar.nx && k >= 0 && k < gar.nz) {
        const id = idAt(garO(i, k), 0);
        if (id && y < idAt(garO(i, k), 1) * 0.001 - 10) {
          c.a = id;
          c.yard = false;
        }
      }
    }
    return c;
  }

  /**
   * A check of the 2 twins: `cellAt` (JS) against `k16LCell` (GLSL, on the GPU) at `n` random points in and round the
   * houses with lamps, on all levels. The points keep 2 mm clear of the edges of the rules, where the rounding of the GPU
   * decides. Returns { n, lamps (points with a lamp), differ, first }: `differ` must be 0; `first` = the first
   * point that differs, [x, y, z, [JS a, b, yard], [GLSL a, b, yard]].
   */
  function checkCells(n = 4096, seed = 1) {
    n = Math.min(n, 8192);
    const pts = new Float32Array(n * 4);
    let s = seed;
    const rnd = () => (s = (s * 16807) % 2147483647) / 2147483647;
    const cuts16 = [ATTIC];      // the heights where a level rule changes
    for (let k = -1; k < 7; k++) cuts16.push(k * FH - 0.11, k * FH - 0.6);
    const clear = (v, cuts) => cuts.every((c) => Math.abs(v - c) > 0.002);
    // a point in a random cell (also 20 or 10 cells outside the grid), in the middle half of the cell
    const inCell = (lo, count, more, size) => lo + (Math.floor(rnd() * (count + 2 * more)) - more + 0.25 + 0.5 * rnd()) * size;
    for (let i = 0; i < n;) {
      const H = houses[Math.floor(rnd() * houses.length)], G = H.plan.grid, Q = H.plan.gar;
      let x, y, z;
      if (!H.lamps.length) continue;
      if (H === KV) {
        const Z = zones.list[Math.floor(rnd() * zones.list.length)];
        const a = (Math.floor(rnd() * Z.nx) + 0.25 + 0.5 * rnd()) * Z.cell, b = (Math.floor(rnd() * Z.ny) + 0.25 + 0.5 * rnd()) * Z.cell;
        y = Z.y - 3 + rnd() * (Z.top - Z.y + 4);
        if (!clear(y, [...Z.cuts, Z.top]) || a > Z.w - 0.002 || b > Z.l - 0.002) continue;
        x = Z.ox + a * Z.c - b * Z.s;
        z = Z.oz + a * Z.s + b * Z.c;
      } else if (Q) {
        const ix = Math.floor(rnd() * Q.nx), iz = Math.floor(rnd() * Q.nz), top = idAt(garO(ix, iz), 1) * 0.001 - 10;
        x = Q.x0 + (ix + 0.25 + 0.5 * rnd()) * CELL_K;
        z = Q.z0 + (iz + 0.25 + 0.5 * rnd()) * CELL_K;
        y = -5 + 8 * rnd();
        if (Math.abs(y - top) < 0.002) continue;
      } else if (G) {
        x = inCell(G.x0, G.nx, 10, CELL_K);
        z = inCell(G.z0, G.nz, 10, CELL_K);
        y = G.y0 - 1 + rnd() * (G.top - G.y0 + 2);
        if (!clear(y, G.slabs) || !clear(y, G.cuts) || !clear(y, [G.top])
          || G.rules.some((r) => Math.min(Math.abs(x - r[0]), Math.abs(x - r[1]), Math.abs(z - r[2]), Math.abs(z - r[3])) < 0.002)) continue;
      } else {
        const lx = inCell(GRID_MIN, GRID_W, 20, CELL), lz = inCell(GRID_MIN, GRID_H, 20, CELL), ly = -3.4 + 18.5 * rnd();
        if (!clear(ly, cuts16)) continue;
        x = H.x + lx * H.cos + lz * H.sin;
        y = H.y + ly;
        z = H.z - lx * H.sin + lz * H.cos;
      }
      pts.set([x, y, z, 0], 4 * i++);
    }
    const tex = new THREE.DataTexture(pts, n, 1, THREE.RGBAFormat, THREE.FloatType);
    tex.needsUpdate = true;
    const material = new THREE.ShaderMaterial({
      uniforms: { k16LGrid: uniforms.k16LGrid, k16LPts: { value: tex } },
      vertexShader: 'void main() { gl_Position = vec4(position.xy, 0.0, 1.0); }',
      // the 2 lamps as 2 bytes each; the top bit of the 2nd byte = yard
      fragmentShader: `${zones ? '#define K16L_KV' : ''}
uniform highp sampler2D k16LGrid;\nuniform highp sampler2D k16LPts;\n${CELL_GLSL}
void main() {
  bool yard;
  vec2 ab = k16LCell(texelFetch(k16LPts, ivec2(int(gl_FragCoord.x), 0), 0).xyz, vec3(0.0), yard);
  gl_FragColor = vec4(mod(ab.x, 256.0), floor(ab.x / 256.0) + (yard ? 128.0 : 0.0), mod(ab.y, 256.0), floor(ab.y / 256.0)) / 255.0;
}`,
      depthTest: false, depthWrite: false,
    });
    const mesh = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), material), target = new THREE.WebGLRenderTarget(n, 1, { depthBuffer: false });
    mesh.frustumCulled = false;
    const before = renderer.getRenderTarget(), px = new Uint8Array(n * 4);
    renderer.setRenderTarget(target);
    renderer.render(mesh, camera);
    renderer.readRenderTargetPixels(target, 0, 0, n, 1, px);
    renderer.setRenderTarget(before);
    for (const o of [tex, material, mesh.geometry, target]) o.dispose();
    const out = { n, lamps: 0, differ: 0, first: null };
    for (let i = 0; i < n; i++) {
      const o = 4 * i, c = cellAt(pts[o], pts[o + 1], pts[o + 2]);
      const a = px[o] + 256 * (px[o + 1] & 127), b = px[o + 2] + 256 * px[o + 3], yard = px[o + 1] > 127;
      if (c.a || c.b) out.lamps++;
      if (a === c.a && b === c.b && yard === c.yard) continue;
      out.differ++;
      out.first ??= [pts[o], pts[o + 1], pts[o + 2], [c.a, c.b, c.yard], [a, b, yard]];
    }
    return out;
  }

  // one row for each lamp: (position, range), direct light, reflected light
  const data = new Float32Array(lamps.length * 12);
  const dataTex = new THREE.DataTexture(data, 3, lamps.length, THREE.RGBAFormat, THREE.FloatType);
  dataTex.minFilter = dataTex.magFilter = THREE.NearestFilter;
  let dataDirty = true;
  // the lamps of the yard in the shaders: each has its place in the lists for good (`outIndex`)
  const outLamps = lamps.filter((l) => l.out);
  // Flat arrays: three.js sends the uniforms at each change of the material, and copies a list of vectors first.
  const outs = outLamps.length + ROAD_LAMPS, outPos = new Float32Array(outs * 4), outCol = new Float32Array(outs * 3);
  outLamps.forEach((l, k) => {
    l.outIndex = k;
    outPos.set([l.pos.x, l.pos.y, l.pos.z, 0], k * 4);
  });
  for (const l of lamps) {
    data.set([l.pos.x, l.pos.y, l.pos.z, l.def.range], l.i * 12);
    data[l.i * 12 + 11] = l.sky;      // column 2, alpha: the sky factor of the room
  }
  function writeRow(l) {
    const o = l.i * 12, direct = l.def.power * l.level * (1 - l.w), back = l.def.power * l.level * l.bounce;
    data[o + 4] = l.color.r * direct; data[o + 5] = l.color.g * direct; data[o + 6] = l.color.b * direct;
    data[o + 8] = l.color.r * back; data[o + 9] = l.color.g * back; data[o + 10] = l.color.b * back;
    dataDirty = true;
    if (l.outIndex >= 0) {
      outCol.set([l.color.r * direct, l.color.g * direct, l.color.b * direct], l.outIndex * 3);
      outPos[l.outIndex * 4 + 3] = direct > 0 ? l.def.range : 0;
      countOut();
    }
  }
  function countOut() {
    let n = 0;
    for (let k = 0; k < outs; k++) if (outPos[k * 4 + 3] > 0) n = k + 1;
    outCount.value = n;
  }
  let roadLamps = [];
  /** The nearest lit lamps of the roads: [{ pos, color, def, k, level }], at most ROAD_LAMPS. */
  function setRoadLamps(list) {
    roadLamps = list;
    for (let j = 0; j < ROAD_LAMPS; j++) {
      const l = list[j], k = outLamps.length + j, p = l ? l.def.power * l.level : 0;
      if (l) {
        outPos.set([l.pos.x, l.pos.y, l.pos.z], k * 4);
        outCol.set([l.color.r * p, l.color.g * p, l.color.b * p], k * 3);
      }
      outPos[k * 4 + 3] = p > 0 ? l.def.range : 0;
    }
    countOut();
  }
  const fxPos = new Float32Array(FX_MAX * 4), fxCol = new Float32Array(FX_MAX * 4), fxZone = new Float32Array(FX_MAX * 4);
  const fxCount = { value: 0 };
  const outCount = { value: 0 };
  const uniforms = {
    k16LGrid: { value: gridTex }, k16LData: { value: dataTex }, k16LOutPos: { value: outPos }, k16LOutCol: { value: outCol },
    k16LFxPos: { value: fxPos }, k16LFxCol: { value: fxCol }, k16LFxZone: { value: fxZone }, k16LFxN: fxCount, k16LOutN: outCount,
    ...autumn.FOG,      // the height fog (autumn.js): fog_fragment reads these uniforms
  };
  const { pars: PARS_GLSL, main: MAIN_GLSL, cell: CELL_GLSL, yard: YARD_GLSL } = shaders({ outs, k20: houses[2], off20, grids, gar, zones });

  // ---------------------------------------------------------------- materials
  const patched = new WeakSet();
  const lit = (m) => m.isMeshStandardMaterial || m.isMeshLambertMaterial || m.isMeshPhongMaterial;
  /**
   * Adds the light of the lamps to a material (Standard, Physical, Lambert, Phong); keeps earlier patches.
   * A clone of a material has no patch: call this for each clone. `fixture` = a part of a lamp.
   * The same patch serves the materials of all houses: the point of the surface selects the house. `still` = a material
   * that never comes into the quarter (its lamps are not in the shader).
   */
  function patch(material, fixture = false, still = false) {
    if (!lit(material) || patched.has(material)) return;
    patched.add(material);
    const prev = material.onBeforeCompile;
    const key = `${material.customProgramCacheKey()}|k16l`;
    material.defines = { ...material.defines, K16L_CAP: fixture ? '1.0' : '1.2' };
    if (fixture) material.defines.K16L_FIXTURE = '';
    const own = KV && material.userData.house === KV.id;
    if (KV && (own || !(still || material.userData.house))) material.defines.K16L_KV = '';
    if (own) material.defines.K16L_KVONLY = '';
    material.onBeforeCompile = (shader, r) => {
      prev.call(material, shader, r);
      Object.assign(shader.uniforms, uniforms);
      shader.fragmentShader = shader.fragmentShader
        .replace('#include <lights_pars_begin>', '#include <lights_pars_begin>\n' + PARS_GLSL)
        .replace('#include <lights_fragment_begin>', '#include <lights_fragment_begin>\n' + MAIN_GLSL)
        // the room sky factor also dims the light of the environment map (after the maps; autumn.js SSR comes after it)
        .replace('#include <lights_fragment_maps>', '#include <lights_fragment_maps>\n#if defined( RE_IndirectDiffuse )\niblIrradiance *= k16SkyF;\n#endif\n#if defined( RE_IndirectSpecular )\nradiance *= k16SkyF;\n#endif');
    };
    material.customProgramCacheKey = () => key;
    material.needsUpdate = true;
  }
  const eachMaterial = (root, fn) => root.traverse((o) => {
    if (!o.material) return;
    for (const m of Array.isArray(o.material) ? o.material : [o.material]) fn(m);
  });
  const patchTree = (root, still = false) => eachMaterial(root, (m) => patch(m, false, still));
  /** Names of the lit materials below `root` that have no patch (they stay dark at night). */
  function unpatched(root = scene) {
    const names = new Set();
    eachMaterial(root, (m) => { if (lit(m) && !patched.has(m)) names.add(m.name || m.type); });
    return [...names];
  }

  // ---------------------------------------------------------------- fixtures (lights.glb)
  // One BatchedMesh for each mesh of a model and each house, a child of the group of the house: a house that is far
  // away has no draw call. An entry = one instance: { batch, id, part, m (rest matrix in the frame of the house) }.
  const KEY_TILT = THREE.MathUtils.degToRad(7);
  const _tilt = new THREE.Matrix4();

  function addModel(glb, kind, list) {
    if (!list.length) return;
    const root = glb.getObjectByName(`l_${LAMP_KINDS[kind]?.model ?? kind}`);
    if (!root) throw new Error(`lights.glb: no model l_${kind}`);
    const inv = new THREE.Matrix4().copy(root.matrixWorld).invert();
    root.traverse((o) => {
      if (!o.isMesh) return;
      const part = /_(body|glow|glass|key|door|mglass\d)(_\d+)?$/.exec(o.name)?.[1] ?? /_(body|glow|glass|key|door|mglass\d)$/.exec(o.parent.name)?.[1];
      if (!part) throw new Error(`lights.glb: ${o.name} is not a body, glow, glass, key, door or meter glass`);
      const rel = new THREE.Matrix4().multiplyMatrices(inv, o.matrixWorld);
      const variants = [];
      if (part === 'glow') {
        const def = LAMP_KINDS[kind];
        const on = o.material, off = o.material.clone();
        on.emissiveIntensity = def.glow;
        off.emissive.set(0x000000);
        off.emissiveMap = null;
        off.name = `${on.name}_off`;
        variants.push(['glowOn', on], ['glowOff', off]);
      } else variants.push([part, o.material]);
      for (const [name, material] of variants) {
        if (material.transparent) material.depthWrite = false;
        patch(material, true);
        for (const H of houses) {
          const owners = list.filter((x) => x.house === H);
          if (!owners.length) continue;
          const batch = new THREE.BatchedMesh(owners.length, o.geometry.attributes.position.count, o.geometry.index.count, material);
          const geo = batch.addGeometry(o.geometry);
          batch.castShadow = false;
          batch.receiveShadow = true;
          batch.matrixAutoUpdate = false;
          batch.userData.part = name;
          batch.visible = H.near || name === 'glowOn';
          if (material.transparent) batch.renderOrder = 2;
          for (const owner of owners) {
            const e = { batch, id: batch.addInstance(geo), part: name, rel, m: new THREE.Matrix4().multiplyMatrices(owner.rest, rel) };
            batch.setMatrixAt(e.id, e.m);
            owner.parts.push(e);
          }
          H.batches.push(batch);
          H.group.add(batch);
        }
      }
    });
  }

  // `tier` of a fixture: 0 = all parts, 1 = only the glass that shines (far away), 2 = nothing (behind floors)
  function partVisible(o, part) {
    if (o.hid) return false;      // occlusion.js: walls hide the cell of the fixture
    if (o.gone || o.tier === 2) return false;
    if (o.tier === 1) return part === 'glowOn' && o.level > 0.3;
    if (part.startsWith('mglass')) return !meters[o.i * 4 + Number(part[6])].broken;
    if (!o.def) return true;         // a switch, a panel
    const bare = o.def.bulb && (o.broken || o.dead);      // the bulb is gone: only the socket stays
    if (part === 'glowOn') return o.level > 0.3;
    if (part === 'glowOff') return !(o.level > 0.3) && !bare;
    return part !== 'glass' || !bare;
  }
  function show(o) {
    for (const e of o.parts) e.batch.setVisibleAt(e.id, partVisible(o, e.part));
  }
  // the key of a switch: the top is in when the light is on
  function setKey(s, on) {
    for (const e of s.parts) {
      if (e.part !== 'key') continue;
      e.m.multiplyMatrices(s.rest, e.rel).multiply(_tilt.makeRotationX(on ? -KEY_TILT : KEY_TILT));
      e.batch.setMatrixAt(e.id, e.m);
    }
  }
  // the leaves of a panel: turned by `angle` about the hinge
  function setLeaves(pn) {
    for (const e of pn.parts) {
      if (e.part !== 'door') continue;
      e.m.multiplyMatrices(pn.rest, e.rel).multiply(_tilt.makeRotationY(pn.angle));
      e.batch.setMatrixAt(e.id, e.m);
    }
  }
  const swinging = new Set();      // the panels whose leaves move
  function swingPanels(dt) {
    for (const pn of swinging) {
      const target = pn.open ? PANEL_OPEN : 0;
      const s = Math.sign(target - pn.angle) * dt * PANEL_SPEED;
      pn.angle = Math.abs(target - pn.angle) <= Math.abs(s) ? target : pn.angle + s;
      setLeaves(pn);
      if (pn.angle === target) swinging.delete(pn);
    }
  }
  const owners = (H) => [H.lamps, H.switches, H.panels];

  /** Makes the fixtures, the switches and the panels from the loaded lights.glb. */
  function addFixtures(glb) {
    glb.updateMatrixWorld(true);
    for (const kind of Object.keys(LAMP_KINDS)) addModel(glb, kind, lamps.filter((l) => l.k === kind));
    addModel(glb, 'switch', switches);
    addModel(glb, 'panel', panels);
    for (const u of units) if (u.sw >= 0) setKey(switches[u.sw], u.on);
    for (const H of houses) for (const list of owners(H)) for (const o of list) show(o);
  }

  // ---------------------------------------------------------------- state of a lamp
  // `anim` of a house: the lamps whose light changes in each frame (a tube that starts, a street lamp that warms)
  function relight(l, silent = false) {
    const H = l.house;
    const on = l.on && !l.broken && !l.dead && !l.gone && !(l.meter && (l.meter.off || l.meter.broken));
    if (on !== l.lit) {
      const calm = silent || !H.near;      // nobody sees a tube start in a house that is far away
      l.lit = on;
      l.flick = on && !calm && l.def.start ? 0.8 + 0.7 * Math.random() : 0;
      l.warm = on && !calm && l.def.warm ? 0 : -1;
      l.level = on && !l.flick && l.warm < 0 ? 1 : 0;
      if (on && (l.flick || l.warm >= 0 || l.blinker)) H.anim.add(l);
      else H.anim.delete(l);
      writeRow(l);
    }
    show(l);
  }
  function animate(H, dt) {
    for (const l of H.anim) {
      let level = 1;
      if (l.warm >= 0) {
        l.warm += dt;
        const k = Math.min(1, l.warm / l.def.warm);
        level = 0.1 + 0.9 * k * k;
        if (k === 1) l.warm = -1;
      } else {
        // a tube that starts blinks in short flashes; a worn tube drops out now and then
        l.hold -= dt;
        if (l.flick > 0) l.flick = Math.max(0, l.flick - dt);
        if (l.hold > 0) level = l.level;
        else if (l.flick > 0) {
          level = l.level > 0.5 ? 0 : 1;
          l.hold = level ? 0.03 + 0.05 * Math.random() : 0.05 + 0.2 * Math.random();
        } else if (l.blinker) {
          level = l.level > 0.5 && Math.random() < 0.3 ? 0.15 : 1;
          l.hold = level < 1 ? 0.04 + 0.1 * Math.random() : 0.1 + 1.5 * Math.random();
        }
      }
      if (level === 1 && l.warm < 0 && !l.flick && !l.blinker) H.anim.delete(l);
      if (level === l.level) continue;
      const shown = l.level > 0.3;
      l.level = level;
      writeRow(l);
      if (shown !== level > 0.3) show(l);
    }
  }
  // The house goes out of sight: its lamps get their full light at once. The worn tubes stay in `anim` for later.
  function settle(H) {
    for (const l of H.anim) {
      l.flick = 0;
      l.warm = -1;
      l.hold = 0;
      if (!l.blinker) H.anim.delete(l);
      if (l.level === 1) continue;
      l.level = 1;
      writeRow(l);
      show(l);
    }
  }

  // ---------------------------------------------------------------- schedule
  const _iv = [];
  // The intervals (game hours, start and end in turn) of a unit in the night that starts at noon of day `d`.
  function night(u, d, out) {
    const noon = 24 * d + 12;
    const add = (a, b) => out.push(noon + a, noon + b);
    if (u.type === 'common') { add(4.67, 19.33); return; }       // 16:40 .. 07:20
    if (u.type !== 'flat') return;                                // the basement: the switch only
    if (hash(u.apt, 1) < 0.10 || hash(u.apt, d, 2) >= 0.78) return;      // nobody lives here; nobody is at home
    const h1 = hash(u.id, d, 3), h2 = hash(u.id, d, 4), h3 = hash(u.id, d, 5), h4 = hash(u.id, d, 6);
    const evening = hash(u.id, d, 7), morning = hash(u.id, d, 8);
    if (u.room === 'room') {
      if (evening < 0.85) add(4.6 + 1.6 * h1, 9.5 + 3.5 * h2);
      if (morning < 0.35) add(18.0 + h3, 19.5 + 0.3 * h4);
    } else if (u.room === 'kitchen') {
      if (evening < 0.8) add(5.0 + 1.5 * h1, 7.5 + 2.5 * h2);
      if (morning < 0.5) add(17.8 + h3, 19.4 + 0.5 * h4);
    } else if (u.room === 'hall') {
      if (evening < 0.25) add(4.6 + 1.6 * h1, 10 + h2);
    } else if (evening < 0.3) add(8 + 3 * h1, 8.3 + 3 * h1);
  }
  // The switch of a player wins until the next edge of the schedule. `u.next` = the hour of that edge (all the
  // intervals of a night are in the 24 hours after its noon; without an edge: the noon of the next day).
  function wanted(u) {
    const d = Math.floor((T - 12) / 24);
    _iv.length = 0;
    night(u, d - 1, _iv);
    night(u, d, _iv);
    let on = false, edge = -Infinity, next = 24 * (d + 1) + 12;
    for (let k = 0; k < _iv.length; k += 2) {
      const a = _iv[k], b = _iv[k + 1];
      if (T >= a && T < b) on = true;
      if (a <= T && a > edge) edge = a;
      if (b <= T && b > edge) edge = b;
      if (a > T && a < next) next = a;
      if (b > T && b < next) next = b;
    }
    u.next = next;
    return u.override && u.override.at >= edge ? u.override.on : on;
  }
  function setUnit(u, on, silent) {
    if (u.on === on) return;
    u.on = on;
    if (u.sw >= 0) setKey(switches[u.sw], on);
    for (const i of u.lamps) {
      lamps[i].on = on;
      relight(lamps[i], silent);
    }
  }
  // The schedule of a house: only the units whose edge has come. `all` = each unit (a new state, a new house).
  function schedule(H, silent = false, all = false) {
    const back = T < H.seen;      // the clock went back
    if (!all && !back && T < H.next) return;
    let next = Infinity;
    for (const u of H.units) {
      if (all || back || T >= u.next) setUnit(u, wanted(u), silent);
      if (u.next < next) next = u.next;
    }
    H.next = next;
    H.seen = T;
  }
  for (const H of houses) schedule(H, true, true);

  // ---------------------------------------------------------------- real lights with shadows
  const slots = Array.from({ length: POOL }, () => {
    const light = new THREE.PointLight(0xffffff, 0, 8, 2);
    light.position.set(0, -100, 0);
    light.castShadow = true;
    light.layers.enable(fpLayer);
    light.layers.enable(FX_LAYER);          // the same lights in each pass (autumn.js fxPass): else each material is looked up again
    light.shadow.mapSize.set(512, 512);
    light.shadow.camera.near = 0.05;        // a lamp under a ceiling: the ceiling is 6 cm away
    // The bias is in the depth of the cube faces: with this near plane, 0.003 would be 0.4 m at 2.5 m from the lamp
    // (light under the ceiling of the room below). The shadow pass draws back faces: a small bias is enough.
    light.shadow.bias = -0.00005;
    light.shadow.normalBias = 0.03;
    light.shadow.radius = 2;
    light.shadow.autoUpdate = false;
    light.shadow.needsUpdate = true;        // the first frame makes the map
    light.shadow.camera.layers.enable(3);   // layer 3: the shadow body of the own player (actors.js)
    scene.add(light);
    return { light, lamp: null, want: null, w: 0, moved: false, cast: NaN };
  });
  renderer.shadowMap.needsUpdate = true;
  autumn.sun.shadow.camera.layers.enable(3);      // the own player has a shadow from the sun too
  const _cand = [];
  let external = null;      // detail.js: pushes the lit lamps of the detailed houses near the camera, with their `score`
  const rowOf = (l) => (l.writeRow ? l.writeRow() : writeRow(l));

  // The 3 lamps that get a real light: the lamps of the room of the camera first, then the nearest. A floor slab
  // stops the light: only the lamps of the floor of the camera count, and in a stair hall (it is open from floor to
  // floor) also the lamps of the floor above and of the floor below. Only the houses at the camera are searched.
  function assign() {
    const cam = camera.position, here = lampAt(cam.x, cam.y, cam.z);
    let n = 0;
    for (const H of houses) {
      if (away(H, cam.x, cam.z) > REAL_REACH) continue;
      const camRow = H.plan.row(cam.y - H.y, cam.x, cam.z), camStair = H.plan.stair(localX(H, cam.x, cam.z), localZ(H, cam.x, cam.z));
      for (const l of H.lamps) {
        if (!l.lit || l.def.real === false) continue;
        const d = l.pos.distanceTo(cam);
        if (d > REAL_REACH || (!l.out && Math.abs(l.li - camRow) > (l.stair || camStair ? 1 : 0))) continue;
        l.score = d - (here.includes(l.i) ? 100 : 0) - (l.slot ? KEEP : 0);
        _cand[n++] = l;
      }
    }
    _cand.length = n;
    if (external) {
      external(_cand);
      for (let k = n; k < _cand.length; k++) if (_cand[k].slot) _cand[k].score -= KEEP;
    }
    _cand.sort((a, b) => a.score - b.score);
    if (_cand.length > POOL) _cand.length = POOL;
    for (const s of slots) {
      if (s.want && !_cand.includes(s.want)) {
        s.want.slot = false;
        s.want = null;
      }
    }
    for (const l of _cand) {
      if (l.slot) continue;
      const free = slots.find((s) => !s.want);
      if (!free) break;
      free.want = l;
      l.slot = true;
    }
  }
  function moveSlots(dt) {
    for (const s of slots) {
      if (s.lamp !== s.want) {
        s.w = Math.max(0, s.w - dt / FADE_S);
        if (s.w === 0) {
          if (s.lamp) {
            s.lamp.w = 0;
            rowOf(s.lamp);
          }
          s.lamp = s.want;
          if (s.lamp) {
            const l = s.lamp;
            s.light.position.copy(l.pos);
            s.light.color.copy(l.color);
            s.light.distance = l.def.range;
            s.moved = true;
          }
        }
      } else if (s.lamp && s.w < 1) s.w = Math.min(1, s.w + dt / FADE_S);
      const l = s.lamp;
      if (l && l.w !== s.w) {
        l.w = s.w;
        rowOf(l);
      }
      s.light.intensity = l ? l.def.power * l.level * s.w : 0;
    }
  }
  // The bodies that cast a shadow from lamp `l`, as one number: it changes when one of them moves by 2 cm, comes or
  // goes. A body counts when it stands in the light of this lamp, or near it (a doorway). `pose` = the own turn.
  function castKey(l, casters, pose) {
    let key = 0;
    for (const p of casters) {
      const d2 = p.distanceToSquared(l.pos);
      if (d2 > l.def.range * l.def.range || (d2 > CAST_NEAR * CAST_NEAR && !l.room && !lampAt(p.x, p.y + 1, p.z).includes(l.i))) continue;
      key += 1e6 + Math.round(p.x * 50) + 3 * Math.round(p.y * 50) + 7 * Math.round(p.z * 50) + Math.round(pose * 30);
    }
    return key;
  }
  // Which shadow maps are drawn in this frame. `casters` = the places of the players and of the bodies that move.
  // `shadow.needsUpdate` of a light = its map with the building is drawn again; `shadowMaps.moved` = only the bodies
  // that move are drawn again, on a copy of that map (shadows.js).
  let sunCast = NaN, sunAt = -Infinity, nextCaster = 0;
  function shadows(casters, pose) {
    const all = renderer.shadowMap.needsUpdate;      // a door moved, a wall broke, the model was loaded
    renderer.shadowMap.needsUpdate = false;
    if (all) autumn.sun.shadow.needsUpdate = true;
    let pick = null;
    for (let k = 0; k < POOL; k++) {
      const s = slots[(nextCaster + k) % POOL];
      if (!s.lamp) continue;
      if (all || s.moved) {
        s.light.shadow.needsUpdate = true;
        s.moved = false;
        s.cast = castKey(s.lamp, casters, pose);
      } else if (!pick && s.light.intensity > 0) {
        const key = castKey(s.lamp, casters, pose);
        if (key !== s.cast) {
          s.cast = key;
          pick = s;
        }
      }
    }
    if (pick) {      // one lamp for the bodies that move in each frame, in turn: a body is drawn in the 6 faces of a cube
      shadowMaps.moved(pick.light);
      nextCaster = (slots.indexOf(pick) + 1) % POOL;
    }
    // the sun or the moon: when a body moved; else 5 times in a second (an item, a shard: no place in `casters`)
    if (autumn.movingShadows) {
      let key = pose * 30;
      for (const p of casters) key += 1e6 + Math.round(p.x * 50) + 3 * Math.round(p.y * 50) + 7 * Math.round(p.z * 50);
      const now = performance.now();
      if (key !== sunCast || now - sunAt > 200) {
        sunCast = key;
        sunAt = now;
        shadowMaps.moved(autumn.sun);
      }
    }
  }

  // ---------------------------------------------------------------- queries
  const _at = [];
  /** Indices of the lamps that shine on a game point (0, 1 or 2). The array is reused. */
  function lampAt(x, y, z) {
    _at.length = 0;
    const c = cellAt(x, y, z);
    if (c.a) _at.push(c.a - 1);
    if (c.b) _at.push(c.b - 1);
    return _at;
  }

  // ---------------------------------------------------------------- short lights: shots, rockets, blasts
  const fxLights = [];
  let fxGlow = 0;      // the short lights at the camera: they light the smoke
  // The rooms that a short light is in, as the shader reads them: the lamps of the room of `pos` and of each point
  // of `also`; `open` 1 = a point is in the open air, 2 = in a part of a house without lamps (a cellar, the attic).
  function setZone(f) {
    const z = f.zone.set(0, 0, 0, 0);
    let n = 0, open = 0;
    for (let k = -1; k < (f.also?.length ?? 0); k++) {
      const p = k < 0 ? f.pos : f.also[k];
      const ids = lampAt(p.x, p.y, p.z);
      if (!ids.length) open |= _cell.yard ? 1 : 2;
      for (const i of ids) {
        let has = false;
        for (let j = 0; j < n; j++) has ||= z.getComponent(j) === i + 1;
        if (!has && n < 4) z.setComponent(n++, i + 1);
      }
    }
    f.open = open;
  }
  /**
   * A short light of kind `kind` (FLASHES) at `pos`. It shines in the room of `pos` and in the rooms of the points
   * `also` (the eye of the shooter; the room behind a wall that a blast breaks), not through the other walls.
   * Returns the light: a held light follows its `pos` and goes out with `end()`; `gain` scales its power.
   */
  function flash(kind, pos, also = null) {
    const def = FLASHES[kind];
    if (!def) return null;
    const f = {
      def, pos: pos.clone(), also: also && also.map((p) => p.clone()), zone: new THREE.Vector4(), open: 0,
      t: 0, fresh: true, dead: false, level: 0, score: 0, r: 0, g: 0, b: 0, gain: 1,
      end() { this.dead = true; },
    };
    setZone(f);
    fxLights.push(f);
    return f;
  }
  function shortLights(dt) {
    const cam = camera.position, day = autumn.state().day;
    fxGlow = 0;
    for (let i = fxLights.length - 1; i >= 0; i--) {
      const f = fxLights[i], d = f.def;
      if (f.fresh) f.fresh = false;      // the first frame shows the full light
      else f.t += dt;
      if (f.dead || (!d.hold && f.t >= flashLife(d))) {
        fxLights[i] = fxLights[fxLights.length - 1];
        fxLights.pop();
        continue;
      }
      if (d.hold) setZone(f);
      const dim = 1 - (f.open & 1 ? 0.75 : 0.35) * day;      // by day a flash shows less, least of all in the open air
      let a = d.hold ? 1 : Math.max(0, 1 - f.t / d.life) ** 2;
      if (d.flicker) a *= 1 - d.flicker * Math.random();
      a *= d.power * dim * f.gain;
      const c = rgbOf(d.color);
      f.r = c.r * a; f.g = c.g * a; f.b = c.b * a;
      f.level = a;
      if (d.tail) {
        const b = d.tail.power * dim * Math.max(0, 1 - f.t / d.tail.life) ** 2, t = rgbOf(d.tail.color);
        f.r += t.r * b; f.g += t.g * b; f.b += t.b * b;
        f.level += b;
      }
      const d2 = f.pos.distanceToSquared(cam);
      f.score = f.level / (4 + d2);
      if (d2 < d.range * d.range) fxGlow += f.level / (1 + d2);
    }
    if (fxLights.length > FX_MAX) fxLights.sort((p, q) => q.score - p.score);
    const n = fxCount.value = Math.min(FX_MAX, fxLights.length);
    for (let i = 0; i < n; i++) {
      const f = fxLights[i];
      const o = i * 4;
      fxPos[o] = f.pos.x; fxPos[o + 1] = f.pos.y; fxPos[o + 2] = f.pos.z; fxPos[o + 3] = f.def.range;
      fxCol[o] = f.r; fxCol[o + 1] = f.g; fxCol[o + 2] = f.b; fxCol[o + 3] = f.open;
      f.zone.toArray(fxZone, o);
    }
  }

  const _v = new THREE.Vector3(), _w = new THREE.Vector3(), DOWN = new THREE.Vector3(0, -1, 0);
  /** The whole lamps on a ray (origin `o`, unit direction `d`, length `max`): up to 4 of { i, dist, point }, nearest first. */
  function rayLamps(o, d, max) {
    const hits = [];
    for (const H of houses) {
      if (!rayNear(H, o, d, max, 1)) continue;
      for (const l of H.lamps) {
        if (l.broken || l.dead || l.gone) continue;
        _w.subVectors(o, l.pos);
        const b = d.dot(l.axis), dw = d.dot(_w), aw = l.axis.dot(_w), r = l.def.hit, h = l.def.half;
        if (-dw < -r - h || -dw > max + r + h) continue;
        // nearest points of the ray and of the axis of the lamp
        let s = 0, t = -dw;
        if (h > 0) {
          const den = 1 - b * b;
          t = den > 1e-6 ? (b * aw - dw) / den : -dw;
          s = THREE.MathUtils.clamp(aw + t * b, -h, h);
          t = s * b - dw;
        }
        t = Math.max(0, t);
        const gap = _v.copy(_w).addScaledVector(d, t).addScaledVector(l.axis, -s).lengthSq();
        if (gap > r * r) continue;
        const dist = Math.max(0, t - Math.sqrt(r * r - gap));
        if (dist <= max) hits.push({ i: l.i, dist, point: new THREE.Vector3().copy(o).addScaledVector(d, dist) });
      }
    }
    hits.sort((a, b) => a.dist - b.dist);
    if (hits.length > 4) hits.length = 4;
    return hits;
  }

  /** A bullet or a blast breaks lamp `i`. A lamp that shone gives an electric arc. `quiet` = no effects. */
  function breakLamp(i, dir, quiet = false) {
    const l = lamps[i];
    if (!l || l.broken) return;
    const shone = l.lit;
    l.broken = true;
    relight(l);
    if (quiet || !fx) return;
    fx.particles({ n: 10, p: l.pos, v: _v.copy(dir ?? DOWN).multiplyScalar(1.5), spread: 2, tile: 4, color: 0xf2f2f0, size: 0.012, life: 0.9, gravity: 1, drag: 0.6, spin: 14, hold: true });
    if (shone) {
      fx.electric(l.pos, l.def.at[2] ? l.normal : DOWN, { power: 0.7, life: 0.6, size: 0.8 });
      audio.play('spark', l.pos, 0.6);
    }
    audio.play('glass_break', l.pos, 0.5);
    audio.play('hit_glass', l.pos);
  }
  /** The server mended these lamps. */
  function mend(list) {
    for (const i of list) {
      const l = lamps[i];
      if (!l) continue;
      l.broken = false;
      relight(l);
    }
  }
  function repower(m) {
    for (const l of m.lamps) relight(l);
  }
  /** A bullet or a blast breaks meter `i`: no power for its flat, arcs and sparks. `quiet` = no effects. */
  function breakMeter(i, dir, quiet = false) {
    const m = meters[i];
    if (!m || m.broken) return;
    m.broken = true;
    show(m.panel);
    repower(m);
    if (quiet || !fx) return;
    const n = m.panel.normal;
    fx.particles({ n: 8, p: m.pos, v: _v.copy(dir ?? n).multiplyScalar(-1).add(n).multiplyScalar(1.2), spread: 1.2, tile: 4, color: 0xf2f2f0, size: 0.01, life: 0.9, gravity: 1, drag: 0.6, spin: 14, hold: true });
    fx.electric(m.pos, n, { power: 1.2, life: 1.6, size: 1 });
    audio.play('spark', m.pos);
    audio.play('hit_glass', m.pos, 0.6);
  }
  /** The server mended these meters. */
  function mendMeters(list) {
    for (const i of list) {
      const m = meters[i];
      if (!m || !m.broken) continue;
      m.broken = false;
      show(m.panel);
      repower(m);
    }
  }
  /** Meter `i` is switched off (`off`) or on: by the own player (`own`) or by another player. */
  function setMeter(i, off, own = false) {
    const m = meters[i];
    if (!m || m.off === off) return;
    m.off = off;
    repower(m);
    if (own || m.pos.distanceToSquared(camera.position) < 100) audio?.play('switch', m.pos);
  }
  /** The leaves of panel `i` open or close. */
  function setPanel(i, open) {
    const pn = panels[i];
    if (!pn || pn.open === open) return;
    pn.open = open;
    swinging.add(pn);
    audio?.play(open ? 'door_open' : 'door_close', pn.pos, 0.35);
  }
  /** The whole meters on a ray (origin `o`, unit direction `d`, length `max`): up to 2 of { i, dist, point }, nearest first. */
  function rayMeters(o, d, max) {
    const hits = [];
    for (const H of houses) {
      if (!rayNear(H, o, d, max, 1)) continue;
      for (const m of H.meters) {
        if (m.broken || m.panel.gone) continue;
        _w.subVectors(m.pos, o);
        const t = _w.dot(d);
        if (t < -METER_R || t > max + METER_R) continue;
        const gap = _w.lengthSq() - t * t;
        if (gap > METER_R * METER_R) continue;
        const dist = Math.max(0, t - Math.sqrt(METER_R * METER_R - gap));
        if (dist <= max) hits.push({ i: m.i, dist, point: new THREE.Vector3().copy(o).addScaledVector(d, dist) });
      }
    }
    hits.sort((a, b) => a.dist - b.dist);
    if (hits.length > 2) hits.length = 2;
    return hits;
  }
  const _bray = new THREE.Ray(), _bp = new THREE.Vector3();
  // nothing solid between the blast and `q` (`d` = distance, `slack` = the part before `q` that may be solid)
  function inSight(p, q, d, slack) {
    _bray.origin.copy(p);
    _bray.direction.subVectors(q, p).divideScalar(d || 1);
    return d < slack || world.rayDistance(_bray, d) >= d - slack;
  }
  // a point is not farther than `pad` from the room of the garage with lamp `i` (its corners `q`: a turned rectangle)
  const garOf = new Map((meta.gar?.gates ?? []).map((g) => [g.lamp, g]));
  function boxNear(i, x, y, z, pad) {
    const g = garOf.get(i);
    if (!g || y < g.y[0] - pad || y > Math.max(g.y[1], g.y[2]) + pad) return false;
    const [a, b, , d] = g.q;
    const out = (p) => {
      const ex = p[0] - a[0], ez = p[1] - a[1], len = Math.hypot(ex, ez), t = ((x - a[0]) * ex + (z - a[1]) * ez) / len;
      return Math.max(-t, 0, t - len);
    };
    return Math.hypot(out(b), out(d)) < pad;
  }
  // the blast reaches the room of lamp `l`: `hole` m around the point (x, y, z) of the frame of its house, also
  // through a wall or a slab
  function inRoom(l, x, y, z, hole) {
    const plan = l.house.plan;
    if (l.out) return false;
    if (plan.gar) return boxNear(l.i, x, y, z, hole);
    if (plan.whole) return !!l.kv?.some(({ Z, r, lo, hi }) => {      // the rooms of the zones of the quarter
      const dx = x - Z.ox, dz = z - Z.oz, qx = dx * Z.c + dz * Z.s + Z.x0, qy = dz * Z.c - dx * Z.s + Z.y0;
      return y > lo - hole && y < hi + hole && qx > r[0] - hole && qx < r[2] + hole && qy > r[1] - hole && qy < r[3] + hole;
    });
    if (y < plan.floor(l.li) - hole || y > plan.top(l.li) + hole) return false;
    return l.rooms.some(([x0, x1, z0, z1]) => x > x0 - hole && x < x1 + hole && z > z0 - hole && z < z1 + hole);
  }
  /**
   * The lamps and the meters that a blast at `p` (array or Vector3) breaks: the ones within `reach` m in sight of
   * the blast, and the lamps of the rooms that its hole (`hole` m) reaches. At most `maxLamps` and `maxMeters`.
   */
  function blastHits(p, reach, hole, maxLamps = 16, maxMeters = 8) {
    const c = Array.isArray(p) ? _bp.fromArray(p) : _bp.copy(p);
    const out = { lamps: [], meters: [] };
    for (const H of houses) {
      if (away(H, c.x, c.z) > reach) continue;
      const x = localX(H, c.x, c.z), z = localZ(H, c.x, c.z);
      for (const l of H.lamps) {
        if (l.broken || l.gone || out.lamps.length >= maxLamps) continue;
        const d = l.pos.distanceTo(c);
        if (d <= reach && (inRoom(l, x, c.y - H.y, z, hole) || inSight(c, l.pos, d, 0.25))) out.lamps.push(l.i);
      }
      for (const m of H.meters) {
        if (m.broken || m.panel.gone || out.meters.length >= maxMeters) continue;
        const d = m.pos.distanceTo(c);
        if (d <= reach && inSight(c, m.pos, d, 0.15)) out.meters.push(m.i);      // the meter is 2 cm behind the front of the panel body
      }
    }
    return out;
  }
  /** A switch was used: `at` = the game hour of the server. */
  function setOverride(i, on, at) {
    const u = units[i];
    if (!u || u.sw < 0) return;
    u.override = { on, at };
    setUnit(u, wanted(u), false);
  }
  /**
   * The state of the server at `welcome`: the used switches [i, on, at], the broken lamps, the open panels, the
   * meters that are switched off and the broken meters.
   */
  function setServer({ sw, lamps: broken, panels: open, off, meters: dead }) {
    T = autumn.state().abs;
    for (const u of units) u.override = null;
    for (const [i, on, at] of sw) if (units[i]?.sw >= 0) units[i].override = { on, at };
    const set = new Set(broken);
    for (const l of lamps) l.broken = set.has(l.i);
    const opened = new Set(open), offSet = new Set(off), deadSet = new Set(dead);
    swinging.clear();
    for (const pn of panels) {
      pn.open = opened.has(pn.i);
      pn.angle = pn.open ? PANEL_OPEN : 0;
      setLeaves(pn);
    }
    for (const m of meters) {
      m.off = offSet.has(m.i);
      m.broken = deadSet.has(m.i);
    }
    for (const pn of panels) show(pn);
    for (const H of houses) schedule(H, true, true);
    for (const l of lamps) relight(l, true);
  }
  /** The sky factor of the room of lamp `i` (0..1): a garage with an open gate gets the light of the day. */
  function setSky(i, sky) {
    data[i * 12 + 11] = sky;
    dataDirty = true;
  }
  const _aim = { i: -1, dist: 0, on: false };
  /** The switch on the ray, not farther than `reach`: { i, dist, on } (reused) or null. */
  function aimSwitch(ray, reach = 1.6) {
    let best = null;
    for (const H of houses) {
      if (away(H, ray.origin.x, ray.origin.z) > reach + 0.5) continue;
      for (const s of H.switches) {
        if (s.gone) continue;
        _v.subVectors(s.pos, ray.origin);
        const t = _v.dot(ray.direction);
        if (t < 0 || t > reach + 0.1) continue;
        const gap = _v.lengthSq() - t * t;
        if (gap > 0.0081 || s.normal.dot(ray.direction) > -0.2) continue;       // a sphere of 9 cm, seen from the front
        const dist = t - Math.sqrt(0.0081 - gap);
        if (dist > reach || (best && dist >= best.dist) || world.sdf(s.pos.x, s.pos.y, s.pos.z) <= 0.05) continue;
        _aim.i = s.i;
        _aim.dist = dist;
        _aim.on = units[s.i].on;
        best = _aim;
      }
    }
    return best;
  }
  const _paim = { panel: -1, meter: -1, dist: 0, open: false, off: false, broken: false, apt: null };
  const _lo = new THREE.Vector3(), _ld = new THREE.Vector3();
  /**
   * The panel on the ray, not farther than `reach`: { panel, meter (-1 = the panel itself), dist, open, off,
   * broken, apt } (reused) or null. A meter can be reached only when its panel is open.
   */
  function aimPanel(ray, reach = 1.6) {
    let best = Infinity, panel = -1, meter = -1;
    for (const H of houses) {
      if (away(H, ray.origin.x, ray.origin.z) > reach + 1) continue;
      for (const pn of H.panels) {
        if (pn.gone || pn.pos.distanceToSquared(ray.origin) > (reach + 0.6) ** 2) continue;
        _lo.copy(ray.origin).applyMatrix4(pn.inv);
        _ld.copy(ray.direction).transformDirection(pn.inv);
        const at = (z) => (z - _lo.z) / _ld.z;
        if (_ld.z < -0.1) {                // from the front
          let t = at(METER_Z), hit = -1;
          if (pn.open) {
            const x = _lo.x + _ld.x * t, y = _lo.y + _ld.y * t;
            for (let n = 0; n < 4; n++) if ((x - METERS[n][0]) ** 2 + (y - METERS[n][1]) ** 2 < METER_R * METER_R) hit = n;
          }
          if (hit < 0) {
            t = at(LEAF_Z);
            const x = _lo.x + _ld.x * t, y = _lo.y + _ld.y * t;
            if (Math.abs(x) > 0.37 || Math.abs(y) > 0.46) t = Infinity;
          }
          if (t >= 0 && t < best) { best = t; panel = pn.i; meter = hit < 0 ? -1 : pn.i * 4 + hit; }
        }
        if (pn.angle) {                    // the open leaves: both faces
          const c = Math.cos(-pn.angle), s = Math.sin(-pn.angle);
          const px = _lo.x + 0.37, pz = _lo.z - (LEAF_Z - 0.0015);
          const qx = c * px + s * pz, qz = -s * px + c * pz, dx = c * _ld.x + s * _ld.z, dz = -s * _ld.x + c * _ld.z;
          if (Math.abs(dz) > 1e-4) {
            const t = -qz / dz, x = qx + dx * t, y = _lo.y + _ld.y * t;
            if (t >= 0 && t < best && x > 0 && x < LEAF_W && Math.abs(y) < LEAF_H) { best = t; panel = pn.i; meter = -1; }
          }
        }
      }
    }
    if (panel < 0 || best > reach) return null;
    const pn = panels[panel], m = meters[meter];
    _paim.panel = panel;
    _paim.meter = meter;
    _paim.dist = best;
    _paim.open = pn.open;
    _paim.off = !!m?.off;
    _paim.broken = !!m?.broken;
    _paim.apt = m ? m.apt : null;
    return _paim;
  }
  const _push = { normal: new THREE.Vector3(), depth: 0 }, _q = new THREE.Vector3(), _inv = new THREE.Matrix4(), _leaf = new THREE.Matrix4();
  /**
   * The open leaves of the panels push a capsule (`start`, `end`, `radius`) out: { normal, depth } (reused) of the
   * deepest contact, or null.
   */
  function collide(cap) {
    let found = false;
    _push.depth = 0;
    for (const H of houses) {
      if (!H.near) continue;
      for (const pn of H.panels) {
        if (!pn.angle || pn.gone) continue;
        if (Math.abs(pn.pos.x - cap.start.x) > 1.2 || Math.abs(pn.pos.z - cap.start.z) > 1.2 || cap.start.y > pn.pos.y + 1 || cap.end.y < pn.pos.y - 1) continue;
        const e = pn.parts.find((x) => x.part === 'door');
        if (!e) continue;
        _inv.copy(_leaf.multiplyMatrices(H.matrix, e.m)).invert();
        for (const t of [0, 0.5, 1]) {
          _q.lerpVectors(cap.start, cap.end, t).applyMatrix4(_inv);
          const x = THREE.MathUtils.clamp(_q.x, 0, LEAF_W), z = THREE.MathUtils.clamp(_q.z, -0.0015, 0.0015);
          if (Math.abs(_q.y) > LEAF_H + 0.01) continue;
          const dx = _q.x - x, dz = _q.z - z, dist = Math.hypot(dx, dz);
          if (dist === 0 || dist >= cap.radius || cap.radius - dist <= _push.depth) continue;
          _push.depth = cap.radius - dist;
          _push.normal.set(dx / dist, 0, dz / dist).transformDirection(_leaf);
          _push.normal.y = 0;
          _push.normal.normalize();
          found = true;
        }
      }
    }
    return found ? _push : null;
  }
  /** The own player opens or closes panel `i`. Returns the new state. */
  function usePanel(i) {
    setPanel(i, !panels[i].open);
    return panels[i].open;
  }
  /** The own player switches meter `i` off or on. Returns `off`. */
  function useMeter(i) {
    setMeter(i, !meters[i].off, true);
    return meters[i].off;
  }

  /**
   * One crackle of an electric arc at `p` on a surface with the normal `n`: a short light (`arc`) of strength `k`
   * (1 = full), a little in front of the arc, so that the surface at it does not burn out.
   */
  function flare(p, n, k) {
    const f = flash('arc', _q.copy(p).addScaledVector(n, ARC_OUT));
    if (f) f.gain = k;
  }

  /** The own player uses switch `i`. Returns the new state. */
  function toggle(i) {
    const u = units[i];
    if (!u || u.sw < 0) return false;
    setOverride(i, !u.on, T);
    audio?.play('switch', switches[i].pos);
    return u.on;
  }

  // ---------------------------------------------------------------- holes
  // The only place that reads destruction.js: `house(h)` ({ holes, cellAt }, the last in the frame of the house).
  function findGone(H) {
    for (const list of owners(H)) {
      for (const o of list) {
        const gone = !o.out && world.sdf(o.at.x, o.at.y, o.at.z) < 0.15;
        if (gone === o.gone) continue;
        o.gone = gone;
        if (o.def) relight(o);
        else show(o);
      }
    }
  }
  /** occlusion.js: `hidden(cell)` = the main view does not see this cell of house `h`: its fixtures are not drawn. */
  function occlude(h, hidden) {
    const H = houses[h];
    if (!H || !destruction || H.plan.whole) return;
    const D = destruction.house(h);
    for (const list of owners(H)) {
      for (const o of list) {
        if (o.out) continue;
        // the cell of the room of the fixture: 1 m above its floor (a ceiling lamp is at the edge of 2 cells)
        o.occ ??= D.cellAt(o.p[0], H.plan.floor(o.li) + 1, o.p[2]);
        const hid = hidden(o.occ);
        if (hid === !!o.hid) continue;
        o.hid = hid;
        show(o);
      }
    }
  }
  /** House `h` is new: all lamps and meters whole, all panels closed, no used switch. */
  function rebuild(h = 0) {
    const H = houses[h];
    if (!H) return;
    T = autumn.state().abs;
    for (const pn of H.panels) {
      pn.open = false;
      pn.angle = 0;
      swinging.delete(pn);
      setLeaves(pn);
    }
    for (const m of H.meters) m.off = m.broken = false;
    for (const list of owners(H)) for (const o of list) {
      o.gone = false;
      show(o);
    }
    for (const u of H.units) u.override = null;
    for (const l of H.lamps) l.broken = false;
    H.holes = 0;
    schedule(H, true, true);
    for (const l of H.lamps) relight(l, true);
  }

  // ---------------------------------------------------------------- each frame
  let slow = 0, fast = 0;
  const NONE = [];
  /**
   * `casters` = the places (Vector3) of the players and bodies that move: the shadow maps near them are drawn again.
   * `pose` = a number that changes when the own player turns without a step (yaw + pitch).
   */
  function update(dt, casters = NONE, pose = 0) {
    T = autumn.state().abs;
    const cam = camera.position;
    slow -= dt;
    if (slow <= 0) {
      slow = 0.5;
      for (const H of houses) {
        schedule(H);
        // a house that is far away: only the glass of its lit lamps is drawn, and its fixtures have no work
        const near = away(H, cam.x, cam.z) < FAR;
        if (near !== H.near) {
          H.near = near;
          for (const b of H.batches) b.visible = near || b.userData.part === 'glowOn';
          if (!near) {
            settle(H);
            for (const list of owners(H)) {
              for (const o of list) {
                if (o.tier === 1) continue;
                o.tier = 1;
                show(o);
              }
            }
          }
        }
        if (!near) continue;
        // what is drawn: from inside the house only the fixtures of the near floors (the stair hall: 2 floors up and down)
        const x = localX(H, cam.x, cam.z), y = cam.y - H.y, z = localZ(H, cam.x, cam.z), camRow = H.plan.row(y, cam.x, cam.z), inside = H.plan.inside(x, y, z);
        for (const list of owners(H)) {
          for (const o of list) {
            const d2 = (o.p[0] - x) ** 2 + (o.p[1] - y) ** 2 + (o.p[2] - z) ** 2;
            const tier = inside && !o.out && Math.abs(o.li - camRow) > (o.stair ? 2 : 1) ? 2 : d2 > MID * MID ? 1 : 0;
            if (tier === o.tier) continue;
            o.tier = tier;
            show(o);
          }
        }
      }
    }
    if (destruction) {
      for (const H of houses) {
        const holes = destruction.house(H.id).holes.length;
        if (holes !== H.holes) {
          H.holes = holes;
          findGone(H);
        }
      }
    }
    for (const H of houses) if (H.near && H.anim.size) animate(H, dt);
    if (swinging.size) swingPanels(dt);
    fast -= dt;
    if (fast <= 0) {
      fast = 0.25;
      assign();
    }
    moveSlots(dt);
    if (dataDirty) {
      dataTex.needsUpdate = true;
      dataDirty = false;
    }
    shortLights(dt);
    // smoke and dust are lit by the lamps of the room of the camera and by a flash near it
    let near = 0;
    for (const i of lampAt(cam.x, cam.y, cam.z)) near += lamps[i].level;
    const amb = autumn.light.value;
    amb.setScalar(Math.min(1, amb.r + 0.6 * Math.min(1, near) + Math.min(0.5, 0.05 * fxGlow)));
    shadows(casters, pose);
    halos(dt);
  }

  // ---------------------------------------------------------------- halos round the lit lamps in fog and rain at night
  const haloGeo = new THREE.PlaneGeometry(1, 1);
  haloGeo.setAttribute('iColor', new THREE.InstancedBufferAttribute(new Float32Array(HALO_MAX * 3), 3));
  const haloMat = new THREE.ShaderMaterial({
    uniforms: { map: { value: glowTexture() } },
    vertexShader: /* glsl */ `
      attribute vec3 iColor;
      varying vec3 vColor;
      varying vec2 vUv;
      void main() {
        vec4 mv = modelViewMatrix * instanceMatrix * vec4(0.0, 0.0, 0.0, 1.0);
        mv.xy += position.xy * length(instanceMatrix[0].xyz);
        vColor = iColor * smoothstep(0.6, 2.0, -mv.z);
        vUv = uv;
        gl_Position = projectionMatrix * mv;
      }`,
    fragmentShader: /* glsl */ `
      uniform sampler2D map;
      varying vec3 vColor;
      varying vec2 vUv;
      void main() { gl_FragColor = vec4(vColor * texture2D(map, vUv).a, 1.0); }`,
    blending: THREE.AdditiveBlending, depthWrite: false, transparent: true, fog: false,
  });
  const haloMesh = new THREE.InstancedMesh(haloGeo, haloMat, HALO_MAX);
  haloMesh.frustumCulled = false;
  haloMesh.renderOrder = 4;
  haloMesh.count = 0;
  scene.add(haloMesh);
  const haloCol = haloGeo.attributes.iColor, _hm = new THREE.Matrix4(), _hl = [];
  let haloT = 0;
  function halos(dt) {
    haloT -= dt;
    if (haloT > 0) return;
    haloT = 0.25;
    const env = autumn.state(), fog = scene.fog?.density ?? 0;
    const k = Math.min(1, THREE.MathUtils.clamp((fog - 0.004) / 0.012, 0, 1) + 0.6 * env.rain) * (1 - env.day);
    if (k < 0.02) { haloMesh.count = 0; return; }
    const cam = camera.position;
    _hl.length = 0;
    for (const list of [lamps, roadLamps]) for (const l of list) {
      if (list === lamps && !l.lit || l.broken || l.gone || !(l.level > 0)) continue;
      const d2 = l.pos.distanceToSquared(cam);
      if (d2 < HALO_FAR * HALO_FAR) _hl.push([d2, l]);
    }
    _hl.sort((a, b) => a[0] - b[0]);
    const n = Math.min(HALO_MAX, _hl.length);
    for (let j = 0; j < n; j++) {
      const l = _hl[j][1], r = (HALO_R[l.k] ?? 0.8) * (0.7 + 0.6 * k), c = l.level * 0.06 * k * l.def.glow / 2;
      haloMesh.setMatrixAt(j, _hm.makeScale(r, r, r).setPosition(l.pos));
      haloCol.setXYZ(j, l.color.r * c, l.color.g * c, l.color.b * c);
    }
    haloMesh.count = n;
    haloMesh.instanceMatrix.needsUpdate = true;
    haloCol.needsUpdate = true;
  }

  return {
    lamps, switches, panels, meters, units, houses,
    patch, patchTree, unpatched, addFixtures,
    /** The light in the open air for a shader of its own (grass.js): `glsl` has `vec3 k16YardLight(vec3 gamePoint)`. */
    yard: { uniforms, glsl: YARD_GLSL },
    ROAD_LAMPS, setRoadLamps,
    /** `fn(out)` pushes lamps that this file does not know (detail.js) into the choice of the real lights. */
    setExternal(fn) { external = fn; },
    /** `world` and `destruction` of destruction.js, audio.js, fx.js. */
    attach(o) { ({ world, destruction, audio, fx } = o); },
    update, lampAt, checkCells, rayLamps, breakLamp, mend, setServer, setOverride, aimSwitch, toggle, rebuild, flash,
    rayMeters, breakMeter, mendMeters, setMeter, setPanel, aimPanel, usePanel, useMeter, blastHits, flare, collide, occlude, setSky,
    state: () => ({
      lamps: lamps.length, lit: lamps.reduce((n, l) => n + l.lit, 0), broken: lamps.reduce((n, l) => n + l.broken, 0),
      gone: lamps.reduce((n, l) => n + l.gone, 0), switches: switches.length, real: slots.filter((s) => s.lamp).map((s) => (s.lamp.room ? `d${s.lamp.room.key}` : s.lamp.i)),
      flashes: fxLights.length, halos: haloMesh.count,
      open: panels.filter((p) => p.open).map((p) => p.i), off: meters.filter((m) => m.off).map((m) => m.i),
      deadMeters: meters.filter((m) => m.broken).map((m) => m.i),
      yard: outLamps.filter((l) => l.lit).map((l) => l.i),
      houses: houses.map((H) => ({
        lamps: H.lamps.length, lit: H.lamps.reduce((n, l) => n + l.lit, 0), switches: H.switches.length, panels: H.panels.length,
        meters: H.meters.length, first: H.lamps[0]?.i ?? -1, near: H.near,
        draws: H.batches.reduce((n, b) => n + b.visible, 0),
      })),
    }),
  };
}
