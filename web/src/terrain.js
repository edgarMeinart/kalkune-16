import * as THREE from 'three';
import { NOISE_GLSL, valueNoise } from './noise.js';
import { asset } from './assets.js';
import { CURB, GROUNDS, PIT, SITE_RECT, SOIL, TONES, groundOf } from './ground.js';

// Craters, and the soil under the ground, on the site and in the whole territory.
//
// The ground has the heights of the laser scan: the base ground (`ground` of k16_meta.json on the site, the height field of
// each loaded tile outside it). A blast near the ground (server events `boom`/`blast` with `crater` > 0) lowers a height
// map: a bowl, its size by the kind of the ground (ground.js). Soft ground rises in a rim; a hard cover (asphalt, setts,
// slabs) breaks with a ragged edge and shows its layers. A blast under the surface (a basement wall) blows out a pit down
// to it. Every client applies the same list in the same order, so all clients agree; a blast at the bottom of a crater
// makes it deeper.
//
// The map is a store of squares of 4 m, made where a crater comes; the height and the kind of the ground in a square come
// from the drawn triangles. The shaders see it through one texture, a window of 292 x 256 m: the site, or the place of the
// player outside it (`update`). One mesh shows the changed squares of the window. The building shaders (destruction.js)
// and the ground of the territory (`patchGround`) drop the low faces above a changed part (grass, asphalt, curbs, porches,
// benches) and darken the ground with the thrown soil. Soil plates stand against the outer faces of the basement walls: a
// hole in such a wall shows the earth behind it. The soil shader layers humus, loam, sand and moraine loam by the depth.
// Collision (world in destruction.js): the low site faces over a changed part do not count; the height map and the
// soil behind the basement walls do. Rapier (physics.js) gets the same through `staticParts`.
//
// Each house of the site has its wall rule in its own frame (houses.js): the rectangles of its outer wall faces (`out`), its
// street level and the footing of its basement walls (game heights). All other buildings are `blocks`: no crater under
// them, a slope of loose earth down from their foot.

/** The ground round house 16 (its street level): the base ground is level here (build_site.py PLATFORM16). */
export const GROUND = -0.96;
const X0 = -100, Z0 = -92, CELL = 0.25, NX = 1168, NZ = 1024;   // the window at home: game x -100..192, z -92..164; its corner is the corner of the squares everywhere
const TILE = 16, SIDE = CELL * TILE;                             // texels per side of a square: 4 m
const TX = NX / TILE, TZ = NZ / TILE;
const LOOSE = [58, 40], LOOSE_HOME = [86, 64];                   // the window goes with the player when he is this far (x, z) from its middle
const NONE = -1000;                                              // the base ground where the map has no square
const BLOCK_GAP = 0.3;                                           // the ground stays this near to a building without a basement here
const BROKEN = 0.1;                                              // a hard cover is gone where the ground lies this much lower
const DEEPEST = 6;            // metres below the base ground
/** The site faces lower than this above the base ground go where the ground changed. */
export const LOW_UP = 0.45;
const CHANGED = 0.003;        // metres
// The map changes this far into the outer walls (hidden), so that a pit meets the wall face: all 4 texels round a
// point at the wall face must change, also at a wall that is not parallel to the map (the diagonal of a texel).
const IN_WALL = 0.36;
const IN_SOIL = 0.2;          // a point this far in a house is in the wall, on the soil side: deeper is the house
const IN_MESH = 0.18;         // the crater mesh has the cells this far in a house (the shader cuts it at the wall face)
const RIM_MAX = 0.6;          // highest rim above the ground (collision and ray bounds)

/** Soil layers from the top down: Poly Haven texture, bottom depth (metres below the old ground), flat colour. */
export const SOIL_LAYERS = [
  ['farm_soil', 0.3, 0x3a2a1e],
  ['excavated_soil_wall', 1.2, 0x6b4a2c],
  ['dense_sand', 2.5, 0xa08a66],
  ['red_mud_stones', Infinity, 0x6e3a24],
];

const f = (v) => v.toFixed(6);
/**
 * GLSL for every shader that reads the map (game coordinates): changed ground, thrown soil. Needs NOISE_GLSL
 * (k16dVal) before it.
 */
export const TERRAIN_GLSL = /* glsl */ `
uniform sampler2D k16tMap;   // r: surface - base ground (m), g: changed (see k16tGone), b: thrown soil (0..1), a: base ground (game y)
uniform vec2 k16tOrg;        // the corner of the window
uniform vec3 k16tTone;       // the colour of the thrown soil on this material (toneOf)
// (a division by the size of the map: a rounded factor moves the map by 0.5 m at the far end of the site)
vec4 k16tAt(vec2 xz) {
  vec2 q = (xz - k16tOrg) / vec2(${f(NX * CELL)}, ${f(NZ * CELL)});
  return any(lessThan(q, vec2(0.0))) || any(greaterThan(q, vec2(1.0))) ? vec4(0.0, 0.0, 0.0, ${f(NONE)}) : textureLod(k16tMap, q, 0.0);
}
// the old surface is gone here: green goes from 0 to 1 over about half a metre at the edge of a hard cover (over one texel
// in soft ground), and this moves the edge to and fro: bays, teeth, single setts
bool k16tGone(vec4 t, vec2 p) {
  if (t.g < 0.02) return false;
  vec2 c = floor(mat2(0.83, 0.56, -0.56, 0.83) * p * 7.5);
  return t.g + 0.14 * (float(k16dPcg(uvec3(ivec3(c, 5) + 65536))) / 65535.0 - 0.5) + 0.34 * (k16dVal(vec3(p * 2.1, 4.0)) - 0.5) + 0.26 * (k16dVal(vec3(p * 7.3, 8.0)) - 0.5) > 0.5;
}
// clods of thrown soil: coverage 0..1 for the amount 'a'
float k16tClods(vec3 p, float a) {
  if (a <= 0.0) return 0.0;
  float n = 0.6 * k16dVal(vec3(p.xz * 3.1, 7.0)) + 0.4 * k16dVal(vec3(p.xz * 9.7, 3.0));
  return smoothstep(0.4, 0.62, a * 1.15 + (n - 0.5) * 0.7);
}
vec3 k16tDirt(vec3 p) { return k16tTone * (0.7 + 0.35 * k16dVal(vec3(p.xz * 5.3, 1.0)) + 0.3 * k16dVal(vec3(p.xz * 27.0, 6.0))); }
`;

/** The uniform `k16tTone` of a material. */
export const toneOf = (materialName) => ({ value: new THREE.Vector3(...(TONES[groundOf(materialName)] ?? TONES[SOIL])) });

const smooth = (a, b, x) => {
  const t = Math.min(1, Math.max(0, (x - a) / (b - a)));
  return t * t * (3 - 2 * t);
};

// ---------------------------------------------------------------- the footprint of a house in its frame
// `h` = { x, y, z, cos, sin, turned, group, out, ground, footing, drive }: the frame (houses.js), the rectangles of the
// outer wall faces, the street level and the footing of the basement walls (heights in the frame of the house), the
// drive in front of the house ([x0, z0, x1, z1] or null).
function makeSite(h) {
  const rects = h.out;
  // the outline: the parts of each rectangle edge that are not inside another rectangle. An edge goes a -> b with
  // the house on its left hand; (nx, nz) = the normal into the house.
  const edges = [];
  for (const [i, [x0, z0, x1, z1]] of rects.entries()) {
    for (const [fix, lo, hi, alongX, nx, nz] of [[z0, x0, x1, true, 0, 1], [z1, x0, x1, true, 0, -1], [x0, z0, z1, false, 1, 0], [x1, z0, z1, false, -1, 0]]) {
      let free = [[lo, hi]];
      const probe = fix - (alongX ? nz : nx) * 0.02;      // just outside this edge
      for (const [j, r] of rects.entries()) {
        if (j === i) continue;
        const [c0, c1, a0, a1] = alongX ? [r[1], r[3], r[0], r[2]] : [r[0], r[2], r[1], r[3]];
        if (probe <= c0 || probe >= c1) continue;
        free = free.flatMap(([p, q]) => [[p, Math.min(q, a0)], [Math.max(p, a1), q]].filter(([u, v]) => v - u > 1e-3));
      }
      for (const [p, q] of free) {
        const a = alongX ? [p, fix] : [fix, p], b = alongX ? [q, fix] : [fix, q];
        const flip = alongX ? nz < 0 : nx > 0;
        edges.push(flip ? { ax: b[0], az: b[1], bx: a[0], bz: a[1], nx, nz } : { ax: a[0], az: a[1], bx: b[0], bz: b[1], nx, nz });
      }
    }
  }
  const s = {
    x: h.x, y: h.y, z: h.z, cos: h.cos, sin: h.sin, turned: h.turned, group: h.group, rects, edges, drive: h.drive ?? null,
    // game heights
    ground: h.ground + h.y, footing: h.footing + h.y,
    gb: null,
  };
  // bounds in game coordinates
  const b = [Infinity, Infinity, -Infinity, -Infinity];
  for (const [x0, z0, x1, z1] of rects) {
    for (const [x, z] of [[x0, z0], [x1, z0], [x0, z1], [x1, z1]]) {
      const gx = s.x + x * s.cos + z * s.sin, gz = s.z - x * s.sin + z * s.cos;
      b[0] = Math.min(b[0], gx); b[1] = Math.min(b[1], gz); b[2] = Math.max(b[2], gx); b[3] = Math.max(b[3], gz);
    }
  }
  s.gb = b;
  return s;
}
// game point -> the frame of the house: _l
const _l = [0, 0];
function toLocal(s, x, z) {
  if (!s.turned) { _l[0] = x; _l[1] = z; return _l; }
  const dx = x - s.x, dz = z - s.z;
  _l[0] = dx * s.cos - dz * s.sin;
  _l[1] = dx * s.sin + dz * s.cos;
  return _l;
}
const gameX = (s, x, z) => s.x + x * s.cos + z * s.sin;
const gameZ = (s, x, z) => s.z - x * s.sin + z * s.cos;
const siteNear = (s, x0, z0, x1, z1) => x1 > s.gb[0] && x0 < s.gb[2] && z1 > s.gb[1] && z0 < s.gb[3];
function inSite(s, x, z) {
  for (const r of s.rects) if (x > r[0] && x < r[2] && z > r[1] && z < r[3]) return true;
  return false;
}
// distance of the frame point (x, z) to the outline of the house; `_edge.e` = the nearest edge, (fx, fz) = the nearest
// point of it
const _edge = { e: null, fx: 0, fz: 0 };
function edgeDist(s, x, z) {
  let best = Infinity;
  for (const e of s.edges) {
    const ux = e.bx - e.ax, uz = e.bz - e.az;
    const t = Math.min(1, Math.max(0, ((x - e.ax) * ux + (z - e.az) * uz) / (ux * ux + uz * uz)));
    const fx = e.ax + ux * t, fz = e.az + uz * t;
    const d = (x - fx) * (x - fx) + (z - fz) * (z - fz);
    if (d < best) { best = d; _edge.e = e; _edge.fx = fx; _edge.fz = fz; }
  }
  return Math.sqrt(best);
}

/**
 * @param {object} o
 * @param {THREE.Scene} o.scene
 * @param {object} o.light       lights.js: `patch(material)` adds the light of the lamps
 * @param {object[]} o.houses    the footprint of each house in its frame (see `makeSite`)
 * @param {{x0: number, z0: number, cell: number, nx: number, nz: number, h: number[]}} o.ground   the base ground
 *   (k16_meta.json `ground`): game heights in mm on a grid, one row of nx values for each z
 * @param {object[]} [o.grids]   more grids of the base ground in the same form, for points outside `ground` (the
 *   water tower: `wt.ground`). Craters stay on `ground` (the server has only that grid).
 */
export function createTerrain({ scene, light, houses, ground, grids = [] }) {
  const sites = houses.filter((h) => h.out[0][1] < 900).map(makeSite);      // not the garages and the quarter: `blocks`
  // the base ground: bilinear between the grid nodes, clamped at the edges (the server samples it in the same way)
  const gh = Float64Array.from(ground.h, (v) => v / 1000);
  let top = -Infinity;      // the highest base ground of the site
  for (const v of gh) if (v > top) top = v;
  let grids_ = 0;      // + 1 with each new grid: craters that waited for it can come
  const more = grids.map((g) => ({ g, ofSite: true, h: Float64Array.from(g.h, (v) => v / 1000) }));
  /** Adds a grid of the base ground (`unit: 'm'`: `h` is a Float32Array in metres, as the tiles of the territory). */
  function addGrid(g, ofSite = false) {
    more.push({ g, ofSite, h: g.unit === 'm' ? g.h : Float64Array.from(g.h, (v) => v / 1000) });
    if (ofSite) for (const v of g.h) if (v > top) top = v;
    grids_++;
  }
  function removeGrid(g) {
    const i = more.findIndex((m) => m.g === g);
    if (i >= 0) more.splice(i, 1);
  }
  // a grid of the site can reach out of it: there the tiles know the ground
  const inRect = (x, z) => x >= SITE_RECT[0] && x <= SITE_RECT[2] && z >= SITE_RECT[1] && z <= SITE_RECT[3];
  const covers = (g, x, z) => x >= g.x0 && x <= g.x0 + (g.nx - 1) * g.cell && z >= g.z0 && z <= g.z0 + (g.nz - 1) * g.cell;
  function bilinear(g, h, x, z) {
    const fx = Math.min(g.nx - 1.000001, Math.max(0, (x - g.x0) / g.cell));
    const fz = Math.min(g.nz - 1.000001, Math.max(0, (z - g.z0) / g.cell));
    const i = Math.floor(fx), k = Math.floor(fz), tx = fx - i, tz = fz - k, a = k * g.nx + i;
    return (h[a] * (1 - tx) + h[a + 1] * tx) * (1 - tz) + (h[a + g.nx] * (1 - tx) + h[a + g.nx + 1] * tx) * tz;
  }
  /** Height of the base ground (the yard without craters) at (x, z). */
  function baseY(x, z) {
    if (!covers(ground, x, z)) {
      const onSite = inRect(x, z);
      for (const m of more) {
        if (m.ofSite !== onSite || !covers(m.g, x, z)) continue;
        const y = bilinear(m.g, m.h, x, z);
        if (y === y) return y;          // a tile node inside the site rectangle is NaN: the next grid
      }
    }
    return bilinear(ground, gh, x, z);
  }
  /** The ground is known at (x, z): on the site, and in the tiles that are loaded. */
  function known(x, z) {
    if (covers(ground, x, z)) return true;
    const onSite = inRect(x, z);
    for (const m of more) if (m.ofSite === onSite && covers(m.g, x, z)) { const y = bilinear(m.g, m.h, x, z); if (y === y) return true; }
    return false;
  }

  /** How far a blast of radius `r` can change the ground (m), with the squares that it needs. */
  const reachOf = (r) => 2.6 * r + 1.5;
  /** The ground is known in the whole reach of a blast. */
  function knownRound(x, z, r) {
    const R = reachOf(r);
    for (const a of [-R, 0, R]) for (const b of [-R, 0, R]) if (!known(x + a, z + b)) return false;
    return true;
  }

  // ---------------------------------------------------------------- the squares: `i`, `k` = texels from (X0, Z0), also below 0
  const store = new Map();
  const keyOf = (ti, tk) => (tk + 32768) * 65536 + ti + 32768;
  const squareAt = (i, k) => store.get(keyOf(i >> 4, k >> 4));
  let triangles = null;      // (sphere, out) => the collision triangles near a sphere, with `k16g` = groundOf (`setTriangles`)
  let stamp = 0;             // `at` of a square = when it was made or changed the last time: its texels and its part of the mesh are kept until then
  const _tris = [], _ball = new THREE.Sphere(), _up = new THREE.Vector3();
  function makeSquare(ti, tk) {
    const key = keyOf(ti, tk), old = store.get(key);
    if (old) return old;
    const n = TILE * TILE;
    const s = { ti, tk, base: new Float32Array(n), dh: new Float32Array(n), dirt: new Float32Array(n), gone: new Float32Array(n), kind: new Uint8Array(n), dug: false, at: ++stamp, px: null, pxAt: 0, part: null };
    const x0 = X0 + ti * SIDE, z0 = Z0 + tk * SIDE;
    for (let k = 0; k < TILE; k++) for (let i = 0; i < TILE; i++) s.base[k * TILE + i] = baseY(x0 + (i + 0.5) * CELL, z0 + (k + 0.5) * CELL);
    store.set(key, s);
    // the drawn ground: its relief, its curbs, its material
    if (!triangles) return s;
    const near0 = s.base.slice(), found = new Uint8Array(n);
    _tris.length = 0;
    triangles(_ball.set(_up.set(x0 + SIDE / 2, near0[n / 2 + TILE / 2], z0 + SIDE / 2), SIDE * 0.75 + 0.6), _tris);
    for (const { a, b, c, k16g } of _tris) {
      if (k16g === undefined || k16g === CURB) continue;
      const d = (b.z - c.z) * (a.x - c.x) + (c.x - b.x) * (a.z - c.z);
      if (Math.abs(d) < 1e-9) continue;
      const i0 = Math.max(0, Math.ceil((Math.min(a.x, b.x, c.x) - x0) / CELL - 0.5)), i1 = Math.min(TILE - 1, Math.floor((Math.max(a.x, b.x, c.x) - x0) / CELL - 0.5));
      const k0 = Math.max(0, Math.ceil((Math.min(a.z, b.z, c.z) - z0) / CELL - 0.5)), k1 = Math.min(TILE - 1, Math.floor((Math.max(a.z, b.z, c.z) - z0) / CELL - 0.5));
      for (let k = k0; k <= k1; k++) for (let i = i0; i <= i1; i++) {
        const x = x0 + (i + 0.5) * CELL, z = z0 + (k + 0.5) * CELL;
        const u = ((b.z - c.z) * (x - c.x) + (c.x - b.x) * (z - c.z)) / d, v = ((c.z - a.z) * (x - c.x) + (a.x - c.x) * (z - c.z)) / d;
        if (u < -1e-4 || v < -1e-4 || u + v > 1.0001) continue;
        const y = u * a.y + v * b.y + (1 - u - v) * c.y, q = k * TILE + i;
        if (Math.abs(y - near0[q]) > 0.6 || (found[q] && y <= s.base[q])) continue;      // a deck, a floor
        found[q] = 1;
        s.base[q] = y;
        s.kind[q] = k16g;
      }
    }
    return s;
  }
  /** The value of a map (`base`, `dh`, `gone`) at a texel; without a square the base ground, else 0. */
  function texel(name, i, k) {
    const s = squareAt(i, k);
    return s ? s[name][(k & 15) * TILE + (i & 15)] : name === 'base' ? baseY(X0 + (i + 0.5) * CELL, Z0 + (k + 0.5) * CELL) : 0;
  }

  // ---------------------------------------------------------------- the window of the shaders
  let data = null;             // made at the first square (9.6 MB)
  let kinds = null;
  let wi = 0, wk = 0;          // the square at its corner
  const half = THREE.DataUtils.toHalfFloat, EMPTY = half(NONE);
  let texture = new THREE.DataTexture(new Uint16Array([0, 0, 0, EMPTY]), 1, 1, THREE.RGBAFormat, THREE.HalfFloatType);
  texture.needsUpdate = true;
  const kindTexture = (d, w, h) => {
    const t = new THREE.DataTexture(d, w, h, THREE.RedFormat, THREE.UnsignedByteType);
    t.minFilter = t.magFilter = THREE.NearestFilter;
    t.unpackAlignment = 1;
    t.needsUpdate = true;
    return t;
  };
  /** The uniforms of all shaders with TERRAIN_GLSL (`k16tOn`: a changed square is in the window). */
  let full = false;            // the whole texture goes to the GPU next: no parts
  const uniforms = { k16tMap: { value: texture }, k16tOrg: { value: new THREE.Vector2(X0, Z0) }, k16tOn: { value: 0 } };
  const kindUniform = { value: kindTexture(new Uint8Array(1), 1, 1) };
  function clearData() {
    data.fill(0);
    for (let a = 3; a < data.length; a += 4) data[a] = EMPTY;
    kinds.fill(0);
  }
  function alloc() {
    if (data) return;
    data = new Uint16Array(NX * NZ * 4);
    kinds = new Uint8Array(NX * NZ);
    clearData();
    texture.dispose();
    texture = new THREE.DataTexture(data, NX, NZ, THREE.RGBAFormat, THREE.HalfFloatType);
    texture.minFilter = texture.magFilter = THREE.LinearFilter;
    texture.wrapS = texture.wrapT = THREE.ClampToEdgeWrapping;
    texture.generateMipmaps = false;
    texture.onUpdate = () => { full = false; };
    texture.needsUpdate = full = true;
    uniforms.k16tMap.value = texture;
    kindUniform.value.dispose();
    kindUniform.value = kindTexture(kinds, NX, NZ);
  }
  const inWindow = (s) => s.ti >= wi && s.ti < wi + TX && s.tk >= wk && s.tk < wk + TZ;
  /** Writes a square into the window; `rows`: only this part of the texture goes to the GPU. */
  function show(s, rows = false) {
    alloc();
    if (!inWindow(s)) return;
    if (s.pxAt !== s.at) {
      const px = s.px ??= new Uint16Array(TILE * TILE * 4);
      for (let q = 0; q < TILE * TILE; q++) {
        px[q * 4] = half(s.dh[q]);
        px[q * 4 + 1] = half(s.gone[q]);
        px[q * 4 + 2] = half(s.dirt[q]);
        px[q * 4 + 3] = half(s.base[q]);
      }
      s.pxAt = s.at;
    }
    const i0 = (s.ti - wi) * TILE, k0 = (s.tk - wk) * TILE;
    for (let k = 0; k < TILE; k++) {
      const row = (k0 + k) * NX + i0;
      data.set(s.px.subarray(k * TILE * 4, (k + 1) * TILE * 4), row * 4);
      kinds.set(s.kind.subarray(k * TILE, (k + 1) * TILE), row);
      if (rows && !full) texture.addUpdateRange(row * 4, TILE * 4);
    }
    if (!rows) { texture.clearUpdateRanges(); full = true; }
    texture.needsUpdate = true;
    kindUniform.value.needsUpdate = true;
  }
  function showAll() {
    if (!data && !store.size) return;
    alloc();
    clearData();
    for (const s of store.values()) show(s);
    texture.clearUpdateRanges();        // the whole map
    texture.needsUpdate = full = true;
    kindUniform.value.needsUpdate = true;
  }
  const midOf = (i, k) => [X0 + (i + TX / 2) * SIDE, Z0 + (k + TZ / 2) * SIDE];
  const within = (i, k, x, z, r) => { const [mx, mz] = midOf(i, k); return Math.abs(x - mx) <= r[0] && Math.abs(z - mz) <= r[1]; };
  /** Each frame: the window follows the point (x, z), the camera. */
  function update(x, z) {
    const home = within(0, 0, x, z, LOOSE_HOME), [i, k] = home ? [0, 0] : within(wi, wk, x, z, LOOSE) ? [wi, wk] : [Math.round((x - X0) / SIDE - TX / 2), Math.round((z - Z0) / SIDE - TZ / 2)];
    if (i === wi && k === wk) return;
    const had = [...store.values()].some(inWindow);
    wi = i;
    wk = k;
    uniforms.k16tOrg.value.set(X0 + wi * SIDE, Z0 + wk * SIDE);
    if (!had && ![...store.values()].some(inWindow)) return;
    showAll();
    buildSurface();
  }

  const craters = [];
  let gen = 0;                                  // changes with the map (cached triangle tests)
  // the changed squares: their box in squares, the highest and the lowest ground in them
  const dugBox = { i0: Infinity, i1: -Infinity, k0: Infinity, k1: -Infinity, top: -Infinity, bottom: Infinity };
  let siteDug = 0;                              // how many craters touch the site

  // ---------------------------------------------------------------- map queries (the same filter as the GPU)
  function sample(name, x, z) {
    const fx = (x - X0) / CELL - 0.5, fz = (z - Z0) / CELL - 0.5;
    const i = Math.floor(fx), k = Math.floor(fz), tx = fx - i, tz = fz - k;
    return (texel(name, i, k) * (1 - tx) + texel(name, i + 1, k) * tx) * (1 - tz) + (texel(name, i, k + 1) * (1 - tx) + texel(name, i + 1, k + 1) * tx) * tz;
  }
  const squareOf = (x, z) => store.get(keyOf(Math.floor((x - X0) / SIDE), Math.floor((z - Z0) / SIDE)));
  /** Height of the ground at (x, z). */
  const surfaceY = (x, z) => (craters.length && squareOf(x, z) ? sample('base', x, z) + sample('dh', x, z) : baseY(x, z));
  /** The base ground at (x, z), in a square of the map with the relief of the drawn ground. */
  const groundAt = (x, z) => (squareOf(x, z) ? sample('base', x, z) : baseY(x, z));
  /** The ground at (x, z) changed: the low site faces there are gone. */
  const dugAt = (x, z) => craters.length > 0 && !!squareOf(x, z)?.dug && sample('gone', x, z) > 0.5;
  const tileAt = (x, z) => !!squareOf(x, z)?.dug;
  /** Some changed tile touches the xz box. */
  function near(x0, z0, x1, z1) {
    if (!craters.length) return false;
    const i0 = Math.max(dugBox.i0, Math.floor((x0 - X0) / SIDE)), i1 = Math.min(dugBox.i1, Math.floor((x1 - X0) / SIDE));
    const k0 = Math.max(dugBox.k0, Math.floor((z0 - Z0) / SIDE)), k1 = Math.min(dugBox.k1, Math.floor((z1 - Z0) / SIDE));
    for (let k = k0; k <= k1; k++) for (let i = i0; i <= i1; i++) if (store.get(keyOf(i, k))?.dug) return true;
    return false;
  }
  /** The ground changed within `r` of (x, z) (tested in the middle and at 8 points). */
  function dugNear(x, z, r) {
    if (sample('gone', x, z) > 0.02) return true;
    for (const [a, b] of [[r, 0], [-r, 0], [0, r], [0, -r], [0.7 * r, 0.7 * r], [-0.7 * r, 0.7 * r], [0.7 * r, -0.7 * r], [-0.7 * r, -0.7 * r]]) if (sample('gone', x + a, z + b) > 0.02) return true;
    return false;
  }
  function normalAt(x, z, out) {
    const e = CELL * 0.5;
    return out.set(surfaceY(x - e, z) - surfaceY(x + e, z), 2 * e, surfaceY(x, z - e) - surfaceY(x, z + e)).normalize();
  }

  // ---------------------------------------------------------------- the other buildings
  const blocks = new Map(), BLOCK = 32;      // a cell of 32 m -> its rings [x, z, x, z, ...]
  /** Buildings without a wall rule: rings of game points. */
  function addBlocks(rings) {
    for (const ring of rings) {
      let x0 = Infinity, z0 = Infinity, x1 = -Infinity, z1 = -Infinity;
      for (let q = 0; q < ring.length; q += 2) { x0 = Math.min(x0, ring[q]); x1 = Math.max(x1, ring[q]); z0 = Math.min(z0, ring[q + 1]); z1 = Math.max(z1, ring[q + 1]); }
      for (let i = Math.floor((x0 - 8) / BLOCK); i <= Math.floor((x1 + 8) / BLOCK); i++) for (let k = Math.floor((z0 - 8) / BLOCK); k <= Math.floor((z1 + 8) / BLOCK); k++) {
        const c = `${i},${k}`;
        if (!blocks.has(c)) blocks.set(c, []);
        blocks.get(c).push(ring);
      }
    }
  }
  /** How deep (x, z) is in a building of `addBlocks` (< 0: this far outside, down to -8 m). */
  function blockDepth(x, z) {
    let best = -8;
    for (const ring of blocks.get(`${Math.floor(x / BLOCK)},${Math.floor(z / BLOCK)}`) ?? []) {
      let d = Infinity, inside = false;
      for (let q = 0, n = ring.length, p = n - 2; q < n; p = q, q += 2) {
        const ax = ring[p], az = ring[p + 1], ux = ring[q] - ax, uz = ring[q + 1] - az;
        const t = Math.min(1, Math.max(0, ((x - ax) * ux + (z - az) * uz) / (ux * ux + uz * uz || 1)));
        d = Math.min(d, Math.hypot(x - ax - ux * t, z - az - uz * t));
        if ((az > z) !== (az + uz > z) && x < ax + ((z - az) / uz) * ux) inside = !inside;
      }
      best = Math.max(best, inside ? d : -d);
    }
    return best;
  }

  // ---------------------------------------------------------------- the houses at a game point
  // The house at (x, z) or the nearest of `list`: _at = { s, lx, lz (the point in its frame), depth (> 0: this far
  // inside its outer wall faces; < 0: outside) }. `s` is null when no house of the list is within `reach`.
  const _at = { s: null, lx: 0, lz: 0, depth: 0 };
  function houseAt(list, x, z, reach) {
    _at.s = null;
    _at.depth = -Infinity;
    for (const s of list) {
      if (!siteNear(s, x - reach, z - reach, x + reach, z + reach)) continue;
      const [lx, lz] = toLocal(s, x, z);
      const d = inSite(s, lx, lz) ? edgeDist(s, lx, lz) : -edgeDist(s, lx, lz);
      if (d > _at.depth) { _at.s = s; _at.lx = lx; _at.lz = lz; _at.depth = d; }
    }
    if (_at.s && _at.depth < -reach) _at.s = null;
    return _at;
  }
  const sitesNear = (x0, z0, x1, z1) => sites.filter((s) => siteNear(s, x0, z0, x1, z1));
  /** A game point inside the outer wall faces of a house. */
  function inHouse(x, z, list = sites) {
    for (const s of list) {
      if (x < s.gb[0] || x > s.gb[2] || z < s.gb[1] || z > s.gb[3]) continue;
      const [lx, lz] = toLocal(s, x, z);
      if (inSite(s, lx, lz)) return true;
    }
    return false;
  }
  // a point in the thickness of an outer wall moves out to the ground just outside the wall (the map in the wall
  // band is coarse): out = [x, z] in game coordinates. `at` = the result of houseAt for the point (depth > 0).
  const _o = [0, 0];
  function outside(at, x, z) {
    _o[0] = x; _o[1] = z;
    if (!at.s || at.depth <= 0) return _o;
    edgeDist(at.s, at.lx, at.lz);
    const ox = _edge.fx - _edge.e.nx * 0.13, oz = _edge.fz - _edge.e.nz * 0.13;
    _o[0] = gameX(at.s, ox, oz); _o[1] = gameZ(at.s, ox, oz);
    return _o;
  }

  // ---------------------------------------------------------------- craters
  /** The size of the bowl of a blast of radius `r` in the ground `kind`, `above` m over it, or null: too high. */
  function bowl(r, above, kind) {
    const G = GROUNDS[kind === PIT ? SOIL : kind], A0 = 0.8 * r, B0 = 0.4 * r;
    if (above > 0.8 * B0) return null;      // the server has the same rule
    if (above >= 0) {
      const k = 1 - above / (0.8 * B0);
      return { A: A0 * (0.6 + 0.4 * k) * G.wide, D: B0 * k * G.deep };
    }
    // under the surface: the soil above the blast goes too
    return { A: A0 * G.wide - above, D: B0 * G.deep - above * 1.6 };
  }
  /** The kind of the ground at (x, z) as a blast finds it: `PIT` in a crater. */
  function kindAt(x, z) {
    const i = Math.floor((x - X0) / CELL), k = Math.floor((z - Z0) / CELL), s = makeSquare(i >> 4, k >> 4), q = (k & 15) * TILE + (i & 15);
    return s.dh[q] < -0.12 ? PIT : s.kind[q];
  }
  /** The bowl { A, D, kind } of a blast at a game point, or null: too high above the ground, or in a house. The one rule of all clients. */
  function plan(x, y, z, r) {
    // in a house: only at an outer wall below the ground (the server has the same rule, `blast_ground`)
    const at = houseAt(sites, x, z, 0);
    const inside = !!at.s && at.depth > 0;
    if (inside && (at.depth > 0.6 || y >= at.s.ground)) return null;
    if (!inside && blockDepth(x, z) > 0.6) return null;
    if (y > baseY(x, z) + 0.32 * r + 0.6) return null;      // before a square is made for it
    const kind = kindAt(x, z), s0 = inside ? at.s.ground : surfaceIn(x, z);
    const b = bowl(r, y - s0, kind);
    return b && { ...b, kind };
  }
  // Lowers the map by the bowl of one blast; returns false when there is none.
  function carve(x, y, z, r) {
    const b = plan(x, y, z, r);
    if (!b) return false;
    const { A, D, kind } = b, reach = A * 2.3;
    const i0 = Math.floor((x - reach - X0) / CELL), i1 = Math.ceil((x + reach - X0) / CELL);
    const k0 = Math.floor((z - reach - Z0) / CELL), k1 = Math.ceil((z + reach - Z0) / CELL);
    for (let tk = (k0 - 2) >> 4; tk <= (k1 + 2) >> 4; tk++) for (let ti = (i0 - 2) >> 4; ti <= (i1 + 2) >> 4; ti++) makeSquare(ti, tk);
    const list = sitesNear(x - reach - 1.5, z - reach - 1.5, x + reach + 1.5, z + reach + 1.5);
    for (let k = k0; k <= k1; k++) {
      const pz = Z0 + (k + 0.5) * CELL;
      for (let i = i0; i <= i1; i++) {
        const px = X0 + (i + 0.5) * CELL;
        const dist = Math.hypot(px - x, pz - z), u = dist / A;
        if (u >= 2.3) continue;
        const s = squareAt(i, k), a = (k & 15) * TILE + (i & 15);
        // the house at this texel: no change inside it, behind its outer walls
        let hd = Infinity, floor = -DEEPEST;
        if (list.length) {
          const h = houseAt(list, px, pz, 1.5);
          if (h.s) {
            if (h.depth > IN_WALL) continue;
            hd = Math.max(0, -h.depth);
            if (hd < 1.2) floor = h.s.footing - s.base[a];      // not lower than the footing of the basement walls
          }
        }
        const bd = -blockDepth(px, pz) - BLOCK_GAP;
        if (bd < 0) continue;
        hd = Math.min(hd, bd);
        floor = Math.max(floor, -0.2 - 1.1 * bd);
        const n = valueNoise(px * 1.4, 5, pz * 1.4), n2 = valueNoise(px * 3.3, 9, pz * 3.3);
        const hard = GROUNDS[s.kind[a]].hard && s.dh[a] > -BROKEN;
        let h = s.dh[a];
        if (u < 1) h -= D * (1 - u * u) * (0.82 + 0.36 * n);
        // no rim at a house: a raised ground at a street door would keep the player in; a hard cover does not rise
        if (!hard && u > 0.6 && u < 1.6 && hd > 1) h += Math.min(0.22, 0.12 * D) * Math.exp(-(((u - 1.02) / 0.2) ** 2)) * (0.6 + 0.8 * n2);
        s.dh[a] = Math.max(Math.min(floor, s.dh[a]), h);
        // thrown soil: all over the rim (the edge of the changed ground is covered), patchy further out; on a hard cover
        // patches from its broken edge on
        const thrown = hard ? 0.72 * smooth(2.2 * A, 0.95 * A, dist) * (0.3 + 0.7 * n2)
          : smooth(1.6 * A + Math.min(1.1 * A, 2.2), 1.6 * A, dist) * (u < 1.7 ? 1 : 0.55 + 0.45 * n2);
        s.dirt[a] = Math.max(s.dirt[a], thrown);
      }
    }
    return { i0, i1, k0, k1, A, D, kind };
  }
  // the surface at a point of a square that is there
  const surfaceIn = (x, z) => sample('base', x, z) + sample('dh', x, z);

  // the changed flags and the texture of the box (and one texel round it); `upload`: this part of the texture only (the
  // whole map costs 10 MB for each crater)
  function refreshBox({ i0, i1, k0, k1 }, upload) {
    i0--; i1++; k0--; k1++;
    const list = sitesNear(X0 + i0 * CELL, Z0 + k0 * CELL, X0 + (i1 + 1) * CELL, Z0 + (k1 + 1) * CELL);
    const touched = new Set();
    for (let k = k0; k <= k1; k++) {
      for (let i = i0; i <= i1; i++) {
        const s = squareAt(i, k), a = (k & 15) * TILE + (i & 15);
        touched.add(s);
        const px = X0 + (i + 0.5) * CELL, pz = Z0 + (k + 0.5) * CELL;
        if (list.length) {
          const h = houseAt(list, px, pz, 0);
          if (h.s && h.depth > IN_WALL) { s.gone[a] = 0; continue; }
        }
        let g = 0;
        if (GROUNDS[s.kind[a]].hard) g = Math.min(1, Math.max(0, -s.dh[a] / (2 * BROKEN)));
        else if (blockDepth(px, pz) < -BLOCK_GAP) {
          for (let dk = -1; dk <= 1 && !g; dk++) for (let di = -1; di <= 1; di++) if (Math.abs(texel('dh', i + di, k + dk)) > CHANGED) { g = 1; break; }
        }
        s.gone[a] = g;
        if (!g) continue;
        for (const n of [s, squareAt(i - 1, k), squareAt(i, k - 1), squareAt(i - 1, k - 1)]) n.dug = true;      // a cell reaches to the next texel
        dugBox.i0 = Math.min(dugBox.i0, s.ti); dugBox.i1 = Math.max(dugBox.i1, s.ti);
        dugBox.k0 = Math.min(dugBox.k0, s.tk); dugBox.k1 = Math.max(dugBox.k1, s.tk);
        dugBox.top = Math.max(dugBox.top, s.base[a]); dugBox.bottom = Math.min(dugBox.bottom, s.base[a] + s.dh[a]);
      }
    }
    stamp++;
    for (const s of touched) s.at = stamp;
    if (upload) for (const s of touched) show(s, true);
  }

  // ---------------------------------------------------------------- soil material
  const SIZE = 1024;
  const soilUniforms = {
    ...uniforms,
    k16tTone: toneOf(''),
    k16tKind: kindUniform,
    k16sCol: { value: null },
    k16sNrm: { value: null },
    k16sReady: { value: 0 },
  };
  const layerGlsl = SOIL_LAYERS.map(([, bottom, hex], i) => {
    const c = new THREE.Color(hex);
    return `const vec3 K16S_FLAT${i} = vec3(${f(c.r)}, ${f(c.g)}, ${f(c.b)});` + (Number.isFinite(bottom) ? `\nconst float K16S_BOTTOM${i} = ${f(bottom)};` : '');
  }).join('\n');
  // the houses in GLSL: a game point in the frame of house i, inside the outer wall faces, on the drive of a house
  const frameGlsl = (s) => `vec2(d.x * ${f(s.cos)} - d.y * ${f(s.sin)}, d.x * ${f(s.sin)} + d.y * ${f(s.cos)})`;
  const sitesGlsl = /* glsl */ `
bool k16sInHouse(vec2 g) {
${sites.map((s) => `  if (g.x > ${f(s.gb[0])} && g.x < ${f(s.gb[2])} && g.y > ${f(s.gb[1])} && g.y < ${f(s.gb[3])}) {
    vec2 d = g - vec2(${f(s.x)}, ${f(s.z)});
    vec2 q = ${frameGlsl(s)};
    if (${s.rects.map(([x0, z0, x1, z1]) => `(q.x > ${f(x0)} && q.x < ${f(x1)} && q.y > ${f(z0)} && q.y < ${f(z1)})`).join('\n      || ')}) return true;
  }`).join('\n')}
  return false;
}
`;
  function soilMaterial(plate) {
    const m = new THREE.MeshStandardMaterial({ color: 0xffffff, roughness: 0.82, metalness: 0, side: THREE.FrontSide });
    m.onBeforeCompile = (shader) => {
      Object.assign(shader.uniforms, soilUniforms);
      shader.vertexShader = 'varying vec3 vK16sPos;\nvarying vec3 vK16sNrm;\n' + shader.vertexShader.replace(
        '#include <project_vertex>',
        '#include <project_vertex>\nvK16sPos = (modelMatrix * vec4(transformed, 1.0)).xyz;\nvK16sNrm = normalize(mat3(modelMatrix) * objectNormal);',
      );
      shader.fragmentShader = /* glsl */ `
varying vec3 vK16sPos;
varying vec3 vK16sNrm;
uniform highp sampler2DArray k16sCol;
uniform highp sampler2DArray k16sNrm;
uniform float k16sReady;
uniform highp sampler2D k16tKind;
${NOISE_GLSL}
${TERRAIN_GLSL}
${layerGlsl}
${sitesGlsl}
const float K16S_SCALE = 0.62;     // texture repeats per metre
vec3 k16sFlat(int l) { return l == 0 ? K16S_FLAT0 : l == 1 ? K16S_FLAT1 : l == 2 ? K16S_FLAT2 : K16S_FLAT3; }
// the textures in the colours of wet Latvian soil: the sand damp and browner
vec3 k16sTint(int l) { return k16sReady < 0.5 ? vec3(1.0) : l == 2 ? vec3(0.72, 0.62, 0.48) : vec3(1.0); }
vec3 k16sTriCol(int l, vec3 p, vec3 w) {
  if (k16sReady < 0.5) return k16sFlat(l);
  float L = float(l);
  return texture(k16sCol, vec3(p.zy * K16S_SCALE, L)).rgb * w.x + texture(k16sCol, vec3(p.xz * K16S_SCALE, L)).rgb * w.y
    + texture(k16sCol, vec3(p.xy * K16S_SCALE, L)).rgb * w.z;
}
// triplanar normal (UDN blend), world space
vec3 k16sTriNrm(int l, vec3 p, vec3 n, vec3 w) {
  if (k16sReady < 0.5) return n;
  float L = float(l);
  vec2 tx = (texture(k16sNrm, vec3(p.zy * K16S_SCALE, L)).xy * 2.0 - 1.0) * 0.9;
  vec2 ty = (texture(k16sNrm, vec3(p.xz * K16S_SCALE, L)).xy * 2.0 - 1.0) * 0.9;
  vec2 tz = (texture(k16sNrm, vec3(p.xy * K16S_SCALE, L)).xy * 2.0 - 1.0) * 0.9;
  vec3 nx = vec3(n.x, tx.y + n.y, tx.x + n.z);
  vec3 ny = vec3(ty.x + n.x, n.y, ty.y + n.z);
  vec3 nz = vec3(tz.x + n.x, tz.y + n.y, n.z);
  return normalize(nx * w.x + ny * w.y + nz * w.z);
}
` + shader.fragmentShader
        .replace('#include <clipping_planes_fragment>', /* glsl */ `#include <clipping_planes_fragment>
  vec3 sp = vK16sPos;
  vec3 sn = normalize(vK16sNrm);
  vec4 st = k16tAt(sp.xz);
  ${plate
    // a plate stands where the soil is: under the surface just outside the wall
    ? '{ vec4 pt = k16tAt(sp.xz - sn.xz * 0.15); if (sp.y > pt.a + pt.r) discard; }'
    // the mesh shows only the changed ground outside the houses (it ends at the outer wall faces), and the slope under
    // the edge of a broken cover; the building shaders and the tiles draw the rest
    : 'if ((!k16tGone(st, sp.xz) && st.r > -0.02) || k16sInHouse(sp.xz)) discard;'}`)
        .replace('#include <map_fragment>', /* glsl */ `#include <map_fragment>
  // depth below the old ground, with wavy layer boundaries
  float sd = st.a - sp.y + (k16dVal(sp * 1.7) - 0.5) * 0.12 + (k16dVal(vec3(sp.x * 0.33, 2.0, sp.z * 0.33)) - 0.5) * 0.3;
  int sa = sd < K16S_BOTTOM0 ? 0 : sd < K16S_BOTTOM1 ? 1 : sd < K16S_BOTTOM2 ? 2 : 3;
  float sTop = sa == 0 ? -9.0 : sa == 1 ? K16S_BOTTOM0 : sa == 2 ? K16S_BOTTOM1 : K16S_BOTTOM2;
  float sBot = sa == 0 ? K16S_BOTTOM0 : sa == 1 ? K16S_BOTTOM1 : sa == 2 ? K16S_BOTTOM2 : 99.0;
  // the neighbour layer within 7 cm of a boundary
  int sb = sa;
  float sw = 0.0;
  if (sd - sTop < 0.07 && sa > 0) { sb = sa - 1; sw = 0.5 - (sd - sTop) / 0.14; }
  else if (sBot - sd < 0.07 && sa < 3) { sb = sa + 1; sw = 0.5 - (sBot - sd) / 0.14; }
  vec3 sW = pow(abs(sn), vec3(4.0));
  sW /= sW.x + sW.y + sW.z;
  vec3 sCol = k16sTriCol(sa, sp, sW) * k16sTint(sa);
  if (sw > 0.0) sCol = mix(sCol, k16sTriCol(sb, sp, sW) * k16sTint(sb), sw);
  // the cover and its bed (ground.js): asphalt 9 cm, setts 12 cm on sand, slabs, concrete; crushed stone below
  float rd = st.a - sp.y;
  int gk = ${plate ? '0' : `int(texelFetch(k16tKind, ivec2(floor((sp.xz - k16tOrg) / ${f(CELL)})), 0).r * 255.0 + 0.5)`};
  bool soft = gk == 0 || gk >= 5;
  if (gk > 0) {
    float pebble = k16dVal(sp * 31.0), grit = k16dVal(sp * 61.0), wave = rd + (k16dVal(sp * 4.7) - 0.5) * 0.14 + (k16dVal(sp * 1.9) - 0.5) * 0.12;
    vec3 stones = mix(vec3(0.13, 0.115, 0.095), vec3(0.36, 0.325, 0.275), smoothstep(0.4, 0.8, pebble)) * (0.75 + 0.45 * grit);
    vec3 bed = vec3(0.36, 0.28, 0.18) * (0.8 + 0.35 * grit);
    if (gk == 1) {
      if (rd < 0.09) sCol = vec3(0.05, 0.05, 0.053) * (0.7 + 0.6 * pebble) + vec3(0.07) * smoothstep(0.72, 0.8, grit);
      else if (wave < 0.42) sCol = stones;
    } else if (gk == 2) {
      if (rd < 0.12) {
        // the sides of the setts: blocks of granite of about 10 cm with sand between them
        vec2 q = abs(fract(vec2(sp.x + sp.z, sp.x - sp.z) * 5.6) - 0.5);
        float stone = k16dVal(vec3(floor(vec2(sp.x + sp.z, sp.x - sp.z) * 5.6), 2.0));
        sCol = max(q.x, q.y) > 0.44 ? bed * 0.7 : mix(vec3(0.17, 0.16, 0.155), vec3(0.3, 0.27, 0.25), stone) * (0.75 + 0.5 * grit);
      } else if (wave < 0.27) sCol = bed;
      else if (wave < 0.5) sCol = stones;
    } else if (gk == 3) {
      if (rd < 0.07) sCol = vec3(0.31, 0.3, 0.28) * (0.75 + 0.5 * grit);
      else if (wave < 0.18) sCol = bed;
      else if (wave < 0.42) sCol = stones;
    } else if (gk == 4) {
      if (rd < 0.18) sCol = mix(vec3(0.38, 0.37, 0.35), vec3(0.2, 0.185, 0.17), smoothstep(0.62, 0.72, pebble)) * (0.8 + 0.4 * grit);
      else if (wave < 0.45) sCol = stones;
    } else if (gk == 5) {
      if (wave < 0.35) sCol = stones * vec3(1.3, 1.2, 1.05);
    } else if (sd < K16S_BOTTOM2) sCol = k16sTriCol(2, sp, sW) * k16sTint(2) * 1.1;
  }
  // wet October soil
  sCol *= 0.66;
  ${plate ? '' : /* glsl */ `
  // the old surface round the crater: thrown soil as on the ground round it (the same colour at the edge), the rim
  // and the top of the crater wall darker humus
  if (soft && sp.y > st.a - 0.08) {
    vec3 skin = gk > 4 ? sCol * 0.9 : mix(k16tDirt(sp), k16sTriCol(0, sp, sW) * 0.55, smoothstep(0.0, 0.08, abs(st.r)));
    sCol = mix(sCol, skin, smoothstep(st.a - 0.08, st.a - 0.02, sp.y));
  }`}
  diffuseColor.rgb = sCol;`)
        .replace('#include <roughnessmap_fragment>', '#include <roughnessmap_fragment>\n  roughnessFactor = 0.78;')
        .replace('#include <normal_fragment_maps>', /* glsl */ `#include <normal_fragment_maps>
  vec3 sNw = k16sTriNrm(sa, sp, sn, sW);
  normal = normalize((viewMatrix * vec4(sNw, 0.0)).xyz);`);
    };
    m.customProgramCacheKey = () => (plate ? 'k16-soil-plate' : 'k16-soil');
    light.patch(m);
    return m;
  }
  const surfaceMat = soilMaterial(false);
  const plateMat = soilMaterial(true);

  // the layer textures load in the background; flat colours until then
  let loading = null;
  function loadTextures() {
    if (loading) return loading;
    alloc();
    // the soil plates read the base ground just outside the walls from the map
    for (const s of sites) for (const { ax, az, bx, bz, nx, nz } of s.edges) {
      const n = Math.ceil(Math.hypot(bx - ax, bz - az) / 2);
      for (let q = 0; q <= n; q++) for (const o of [0.6, -0.4]) {
        const lx = ax + ((bx - ax) * q) / n - nx * o, lz = az + ((bz - az) * q) / n - nz * o, i = Math.floor((gameX(s, lx, lz) - X0) / SIDE), k = Math.floor((gameZ(s, lx, lz) - Z0) / SIDE);
        if (!store.has(keyOf(i, k))) show(makeSquare(i, k));
      }
    }
    texture.clearUpdateRanges();
    loading = (async () => {
      const loader = new THREE.ImageLoader();
      const canvas = document.createElement('canvas');
      canvas.width = canvas.height = SIZE;
      const ctx = canvas.getContext('2d', { willReadFrequently: true });
      const arrays = [];
      for (const kind of ['diff', 'nor_gl']) {
        const buf = new Uint8Array(SIZE * SIZE * 4 * SOIL_LAYERS.length);
        for (const [i, [name]] of SOIL_LAYERS.entries()) {
          const img = await loader.loadAsync(asset(`soil/${name}_${kind}_1k.jpg`));
          ctx.drawImage(img, 0, 0, SIZE, SIZE);
          buf.set(ctx.getImageData(0, 0, SIZE, SIZE).data, i * SIZE * SIZE * 4);
        }
        const t = new THREE.DataArrayTexture(buf, SIZE, SIZE, SOIL_LAYERS.length);
        t.format = THREE.RGBAFormat;
        t.wrapS = t.wrapT = THREE.RepeatWrapping;
        t.minFilter = THREE.LinearMipmapLinearFilter;
        t.magFilter = THREE.LinearFilter;
        t.generateMipmaps = true;
        t.anisotropy = 4;
        if (kind === 'diff') t.colorSpace = THREE.SRGBColorSpace;
        t.needsUpdate = true;
        arrays.push(t);
      }
      soilUniforms.k16sCol.value = arrays[0];
      soilUniforms.k16sNrm.value = arrays[1];
      soilUniforms.k16sReady.value = 1;
    })().catch((e) => console.warn('soil textures', e));
    return loading;
  }

  // ---------------------------------------------------------------- meshes
  const surface = new THREE.Mesh(new THREE.BufferGeometry(), surfaceMat);
  for (const name of ['position', 'normal']) surface.geometry.setAttribute(name, new THREE.Float32BufferAttribute([], 3));      // the shader queue selects the program by them
  surface.receiveShadow = true;
  surface.frustumCulled = false;
  surface.visible = false;
  scene.add(surface);

  // One cell of the map is soil for the collision when a corner changed and its centre is outside the houses. The
  // mesh has also the cells in the wall band (`band` m into a house): the shader cuts it at the outer wall faces
  // (a house that is turned against the map has no stepped edge).
  function cellShown(i, k, list = sites, band = 0) {
    if (!(texel('gone', i, k) || texel('gone', i + 1, k) || texel('gone', i, k + 1) || texel('gone', i + 1, k + 1))) return false;
    if (!list.length) return true;
    const h = houseAt(list, X0 + (i + 1) * CELL, Z0 + (k + 1) * CELL, 0);
    return !h.s || h.depth <= band;
  }
  const heightAt = (i, k) => texel('base', i, k) + texel('dh', i, k);
  const W = TILE + 3, N = TILE + 1, H = new Float32Array(W * W);      // one texel more on each side: the normals
  // the mesh of one square; it reads one texel of the squares round it, so it is new when one of these 9 changed
  function partOf(s) {
    let at = 0;
    for (let b = -1; b <= 1; b++) for (let a = -1; a <= 1; a++) at = Math.max(at, store.get(keyOf(s.ti + a, s.tk + b))?.at ?? 0);
    if (s.part?.at === at) return s.part;
    const pos = new Float32Array(N * N * 3), nrm = new Float32Array(N * N * 3), idx = [];
    const i0 = s.ti * TILE, k0 = s.tk * TILE;
    const list = sitesNear(X0 + i0 * CELL, Z0 + k0 * CELL, X0 + (i0 + N) * CELL, Z0 + (k0 + N) * CELL);
    for (let k = 0; k < W; k++) for (let i = 0; i < W; i++) H[k * W + i] = heightAt(i0 + i - 1, k0 + k - 1);
    for (let k = 0, o = 0; k < N; k++) {
      for (let i = 0; i < N; i++, o += 3) {
        const a = (k + 1) * W + i + 1;
        pos[o] = X0 + (i0 + i + 0.5) * CELL;
        pos[o + 1] = H[a];
        pos[o + 2] = Z0 + (k0 + k + 0.5) * CELL;
        const nx = H[a - 1] - H[a + 1], nz = H[a - W] - H[a + W], l = 1 / Math.hypot(nx, 2 * CELL, nz);
        nrm[o] = nx * l;
        nrm[o + 1] = 2 * CELL * l;
        nrm[o + 2] = nz * l;
      }
    }
    for (let k = 0; k < TILE; k++) {
      for (let i = 0; i < TILE; i++) {
        if (!cellShown(i0 + i, k0 + k, list, IN_MESH)) continue;
        const a = k * N + i;
        idx.push(a, a + N, a + 1, a + 1, a + N, a + N + 1);
      }
    }
    return (s.part = { at, pos, nrm, idx });
  }
  function buildSurface() {
    const parts = [];
    let on = 0, count = 0;
    for (const s of store.values()) {
      if (!s.dug || !inWindow(s)) continue;
      on = 1;
      const part = partOf(s);
      if (!part.idx.length) continue;
      parts.push(part);
      count += part.idx.length;
    }
    uniforms.k16tOn.value = on;
    const n = N * N, pos = new Float32Array(parts.length * n * 3), nrm = new Float32Array(parts.length * n * 3), idx = new Uint32Array(count);
    let o = 0;
    parts.forEach((part, p) => {
      pos.set(part.pos, p * n * 3);
      nrm.set(part.nrm, p * n * 3);
      for (const a of part.idx) idx[o++] = p * n + a;
    });
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.BufferAttribute(pos, 3));
    g.setAttribute('normal', new THREE.BufferAttribute(nrm, 3));
    g.setIndex(new THREE.BufferAttribute(idx, 1));
    surface.geometry.dispose();
    surface.geometry = g;
    surface.visible = count > 0;
  }

  // soil plates against the outer faces of the basement walls (they face into the house), in the frame of each house
  // (the shader cuts a plate at the ground outside the wall)
  const plates = sites.map((s) => {
    const e = 0.01, y0 = s.footing - s.y, y1 = s.ground - s.y + RIM_MAX;
    const pos = [], nrm = [];
    for (const { ax, az, bx, bz, nx, nz } of s.edges) {
      // the front face of a quad looks along n: a, b seen from inside the house, left to right
      const ox = -nx * e, oz = -nz * e;
      const v = [[ax + ox, y0, az + oz], [bx + ox, y0, bz + oz], [bx + ox, y1, bz + oz], [ax + ox, y1, az + oz]];
      for (const j of [0, 1, 2, 0, 2, 3]) { pos.push(...v[j]); nrm.push(nx, 0, nz); }
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
    g.setAttribute('normal', new THREE.Float32BufferAttribute(nrm, 3));
    const m = new THREE.Mesh(g, plateMat);
    m.receiveShadow = true;
    m.frustumCulled = false;
    s.group.add(m);
    return m;
  });

  // ---------------------------------------------------------------- collision
  const _n = new THREE.Vector3();
  /**
   * Soil round a sphere (centre `c`, radius `r`, game coordinates): returns the depth of the sphere in the soil
   * (0 = free) and sets `normal` to the direction out of it. Air is above the surface and inside a house above its
   * footing.
   */
  function soilDepth(c, r, normal) {
    if (c.y - r > Math.max(top, dugBox.top) + RIM_MAX) return 0;
    const at = houseAt(sites, c.x, c.z, r + 0.05);
    const nearHouse = !!at.s && c.y - r < at.s.ground;
    if (!nearHouse && (!near(c.x - r, c.z - r, c.x + r, c.z + r) || !dugNear(c.x, c.z, r))) return 0;
    // air above the surface (the plane through the surface point under the centre; for a point in a house, the
    // surface just outside its nearest outer wall: a hole in the wall leads there)
    const s = at.s, depth = at.depth, lx = at.lx, lz = at.lz;
    outside(at, c.x, c.z);
    normalAt(_o[0], _o[1], _n);
    let air = (c.y - surfaceY(_o[0], _o[1])) * _n.y;
    normal.copy(_n);
    if (!s) return Math.max(0, r - air);
    // air inside the house, above the footing
    const hy = c.y - s.footing;
    const h = Math.min(depth, hy);
    if (h > air) {
      air = h;
      if (hy < depth) normal.set(0, 1, 0);
      else {
        // into the house from the nearest outer face
        edgeDist(s, lx, lz);
        const { nx, nz } = _edge.e;
        normal.set(nx * s.cos + nz * s.sin, 0, -nx * s.sin + nz * s.cos);
      }
    }
    return Math.max(0, r - air);
  }

  const _p = new THREE.Vector3();
  // a game point in the soil: under the surface, not in a house behind its outer walls
  function soilAt(p) {
    const at = houseAt(sites, p.x, p.z, 0);
    if (at.s && at.depth > IN_SOIL) return false;
    outside(at, p.x, p.z);
    if (!at.s && sample('gone', p.x, p.z) < 0.4) return false;      // the drawn ground is still there
    return p.y < surfaceY(_o[0], _o[1]);
  }
  /** Distance along the ray to the soil (the changed ground or the soil behind a basement wall), not over `max`. */
  function raycast(ray, max, normal) {
    const o = ray.origin, d = ray.direction;
    let best = Infinity;
    // the soil plates: where the ray leaves the outline of a house below the surface
    const at = houseAt(sites, o.x, o.z, 0);
    if (at.s && at.depth > 0) {
      const s = at.s;
      const dx = d.x * s.cos - d.z * s.sin, dz = d.x * s.sin + d.z * s.cos;      // the direction in the frame
      let t = 0, nx = 0, nz = 0, out = false;
      for (let guard = 0; guard < 8 && !out && t < max; guard++) {
        // the rectangle at the point just after t that the ray leaves last
        const x = at.lx + dx * (t + 1e-3), z = at.lz + dz * (t + 1e-3);
        let far = -1;
        for (const r of s.rects) {
          if (!(x > r[0] && x < r[2] && z > r[1] && z < r[3])) continue;
          let e = Infinity, ex = 0, ez = 0;
          if (dx > 1e-6 && (r[2] - at.lx) / dx < e) { e = (r[2] - at.lx) / dx; ex = -1; ez = 0; }
          if (dx < -1e-6 && (r[0] - at.lx) / dx < e) { e = (r[0] - at.lx) / dx; ex = 1; ez = 0; }
          if (dz > 1e-6 && (r[3] - at.lz) / dz < e) { e = (r[3] - at.lz) / dz; ex = 0; ez = -1; }
          if (dz < -1e-6 && (r[1] - at.lz) / dz < e) { e = (r[1] - at.lz) / dz; ex = 0; ez = 1; }
          if (e > far) { far = e; nx = ex; nz = ez; }
        }
        if (far < 0) out = true;
        else if (far === Infinity) break;       // a vertical ray stays in the house
        else t = far;
      }
      if (out && t < max) {
        ray.at(t, _p);
        const gx = nx * s.cos + nz * s.sin, gz = -nx * s.sin + nz * s.cos;      // the normal into the house, game frame
        if (_p.y > s.footing && _p.y < surfaceY(_p.x - gx * 0.15, _p.z - gz * 0.15)) {
          best = t;
          normal?.set(gx, 0, gz);
        }
      }
    }
    if (!craters.length) return best;
    // the changed ground: march through the changed tiles, below the highest rim
    let t0 = 0, t1 = Math.min(max, best);
    // the part of the ray over the box of the changed squares
    for (const [p, q, lo, hi] of [[o.x, d.x, X0 + dugBox.i0 * SIDE, X0 + (dugBox.i1 + 1) * SIDE], [o.z, d.z, Z0 + dugBox.k0 * SIDE, Z0 + (dugBox.k1 + 1) * SIDE]]) {
      if (Math.abs(q) < 1e-9) { if (p < lo || p > hi) return best; continue; }
      t0 = Math.max(t0, Math.min((lo - p) / q, (hi - p) / q));
      t1 = Math.min(t1, Math.max((lo - p) / q, (hi - p) / q));
    }
    const ceil = dugBox.top + RIM_MAX;
    if (o.y > ceil) {
      if (d.y >= 0) return best;
      t0 = Math.max(t0, (ceil - o.y) / d.y);
    }
    if (d.y > 0) t1 = Math.min(t1, (ceil - o.y) / d.y);
    let prev = t0, t = t0, steps = 0;
    while (t <= t1 && steps++ < 600) {
      ray.at(t, _p);
      if (!tileAt(_p.x, _p.z)) {
        // jump to the next tile
        const s = SIDE;
        const fx = (_p.x - X0) / s, fz = (_p.z - Z0) / s;
        const ex = d.x > 0 ? (Math.floor(fx) + 1 - fx) * s / d.x : d.x < 0 ? (fx - Math.floor(fx)) * s / -d.x : Infinity;
        const ez = d.z > 0 ? (Math.floor(fz) + 1 - fz) * s / d.z : d.z < 0 ? (fz - Math.floor(fz)) * s / -d.z : Infinity;
        prev = t;
        t += Math.min(ex, ez, 4) + 1e-3;
        continue;
      }
      if (soilAt(_p)) {
        // between prev (air) and t (soil)
        let a = prev, b = t;
        for (let j = 0; j < 10; j++) {
          const m = (a + b) / 2;
          if (soilAt(ray.at(m, _p))) b = m;
          else a = m;
        }
        if (b < best) {
          best = b;
          if (normal) {
            ray.at(b, _p);
            normalAt(_p.x, _p.z, normal);
            if (normal.dot(d) > 0) normal.negate();
          }
        }
        break;
      }
      prev = t;
      t += 0.06;
    }
    return best;
  }

  // Rapier: the changed ground and the soil plates inside the cell `box`, as [a, b, c] triples
  function staticParts(box, out) {
    const V = (x, z) => new THREE.Vector3(x, surfaceY(x, z), z);
    const list = sitesNear(box.min.x - 0.5, box.min.z - 0.5, box.max.x + 0.5, box.max.z + 0.5);
    if (box.min.y <= dugBox.top + RIM_MAX && box.max.y >= dugBox.bottom && near(box.min.x, box.min.z, box.max.x, box.max.z)) {
      const i0 = Math.floor((box.min.x - X0) / CELL - 0.5), i1 = Math.ceil((box.max.x - X0) / CELL - 0.5);
      const k0 = Math.floor((box.min.z - Z0) / CELL - 0.5), k1 = Math.ceil((box.max.z - Z0) / CELL - 0.5);
      for (let k = k0; k < k1; k++) {
        for (let i = i0; i < i1; i++) {
          if (!cellShown(i, k, list)) continue;
          const xa = X0 + (i + 0.5) * CELL, za = Z0 + (k + 0.5) * CELL, xb = xa + CELL, zb = za + CELL;
          const a = V(xa, za), b = V(xb, za), c = V(xa, zb), e = V(xb, zb);
          out.push([a, c, b], [b, c, e]);
        }
      }
    }
    // plates, in 0.5 m columns up to the surface outside the wall; a column belongs to the cell of its middle
    for (const s of list) {
      if (box.max.y < s.footing || box.min.y > s.ground + RIM_MAX) continue;
      for (const e of s.edges) {
        const len = Math.hypot(e.bx - e.ax, e.bz - e.az), ux = (e.bx - e.ax) / len, uz = (e.bz - e.az) / len;
        const ox = -e.nx * 0.15, oz = -e.nz * 0.15;
        for (let t = 0; t < len; t += 0.5) {
          const t1 = Math.min(len, t + 0.5), tm = (t + t1) / 2;
          const mx = e.ax + ux * tm, mz = e.az + uz * tm;
          const gx = gameX(s, mx, mz), gz = gameZ(s, mx, mz);
          if (gx < box.min.x || gx >= box.max.x || gz < box.min.z || gz >= box.max.z) continue;
          const ax = e.ax + ux * t, az = e.az + uz * t, bx = e.ax + ux * t1, bz = e.az + uz * t1;
          const top = Math.min(surfaceY(gameX(s, ax + ox, az + oz), gameZ(s, ax + ox, az + oz)), surfaceY(gameX(s, bx + ox, bz + oz), gameZ(s, bx + ox, bz + oz)));
          if (top <= s.footing) continue;
          const A = new THREE.Vector3(gameX(s, ax, az), s.footing, gameZ(s, ax, az)), B = new THREE.Vector3(gameX(s, bx, bz), s.footing, gameZ(s, bx, bz));
          const C = new THREE.Vector3(B.x, top, B.z), E = new THREE.Vector3(A.x, top, A.z);
          out.push([A, B, C], [A, C, E]);
        }
      }
    }
  }

  function clear() {
    if (!craters.length) return;
    craters.length = 0;
    gen++;
    siteDug = 0;
    Object.assign(dugBox, { i0: Infinity, i1: -Infinity, k0: Infinity, k1: -Infinity, top: -Infinity, bottom: Infinity });
    stamp++;
    for (const s of store.values()) {
      if (!s.dug && !s.dirt.some(Boolean) && !s.dh.some(Boolean)) continue;
      s.at = stamp;
      s.dh.fill(0);
      s.dirt.fill(0);
      s.gone.fill(0);
      s.dug = false;
    }
    showAll();
    buildSurface();
  }

  // ---------------------------------------------------------------- the ground of the territory
  /**
   * The ground materials of the tiles: the changed ground goes, thrown soil lies on the rest. No variant of the program: a
   * uniform switches it on (`k16tOn`). `up`: what stands this high over the ground goes too (weeds).
   */
  function patchGround(material, up = LOW_UP) {
    if (material.userData.k16t) return;
    material.userData.k16t = true;
    const prev = material.onBeforeCompile, key = material.customProgramCacheKey(), tone = toneOf(material.name);
    material.onBeforeCompile = (shader, r) => {
      prev.call(material, shader, r);
      Object.assign(shader.uniforms, uniforms, { k16tTone: tone });
      shader.vertexShader = 'varying vec3 vK16tP;\n' + shader.vertexShader.replace('#include <project_vertex>', /* glsl */ `#include <project_vertex>
  {
    vec4 k16tV = vec4(transformed, 1.0);
    #ifdef USE_BATCHING
    k16tV = batchingMatrix * k16tV;
    #endif
    #ifdef USE_INSTANCING
    k16tV = instanceMatrix * k16tV;
    #endif
    vK16tP = (modelMatrix * k16tV).xyz;
  }`);
      const own = shader.fragmentShader.includes('float k16dVal(');
      shader.fragmentShader = `varying vec3 vK16tP;\nuniform float k16tOn;\n${own ? '' : NOISE_GLSL}${TERRAIN_GLSL}` + shader.fragmentShader
        .replace('#include <clipping_planes_fragment>', /* glsl */ `#include <clipping_planes_fragment>
  float k16tCover = 0.0;
  if (k16tOn > 0.5) {
    vec4 k16tT = k16tAt(vK16tP.xz);
    if (vK16tP.y < k16tT.a + ${f(up)}) {
      if (k16tGone(k16tT, vK16tP.xz)) discard;
      k16tCover = k16tClods(vK16tP, k16tT.b);
    }
  }`)
        .replace('#include <map_fragment>', '#include <map_fragment>\n  diffuseColor.rgb = mix(diffuseColor.rgb, k16tDirt(vK16tP), k16tCover);');
    };
    material.customProgramCacheKey = () => `${key}|k16t${up}`;
    material.needsUpdate = true;
  }
  // the ground in the depth pass of the sun: without it the pit stays in the shadow of the ground over it
  const groundDepth = new THREE.MeshDepthMaterial();
  patchGround(groundDepth);
  groundDepth.colorWrite = false;       // PCF reads only the depth texture

  return {
    uniforms,
    baseY,
    groundAt,
    known,
    knownRound,
    reachOf,
    /** A blast at the game point digs a crater (the ground is known there). */
    digs: (x, y, z, r) => knownRound(x, z, r) && plan(x, y, z, r) !== null,
    update,
    addBlocks,
    patchGround,
    /** The material of the depth pass for the meshes with a material of `patchGround`. */
    groundDepth,
    /** The source of the drawn ground: (sphere, out) => its collision triangles, `k16g` = groundOf. */
    setTriangles(fn) { triangles = fn; },
    /** The kind of the ground at (x, z) (ground.js), `PIT` in a crater. */
    kindAt,
    addGrid,
    removeGrid,
    /** The highest base ground of the site. */
    get top() { return top; },
    /** + 1 with each new grid (a tile of the territory). */
    get grids() { return grids_; },
    /** Craters on the site: the building shaders need their cut. */
    get siteCraters() { return siteDug; },
    surfaceY,
    dugAt,
    near,
    normalAt,
    soilDepth,
    raycast,
    staticParts,
    loadTextures,
    /** No building over (x, z). */
    free: (x, z) => !inHouse(x, z) && blockDepth(x, z) < -0.15,
    get count() { return craters.length; },
    get gen() { return gen; },
    /** The craters in the order of the server: [x, y, z, r]; `size` = { A: the radius of the bowl, D: its depth, kind }. */
    craters,
    /** Applies one blast to the ground; returns true when the ground changed. */
    crater(x, y, z, r, rebuild = true) {
      const box = carve(x, y, z, r);
      if (!box) return false;
      const c = [x, y, z, r];
      c.size = { A: box.A, D: box.D, kind: box.kind };
      craters.push(c);
      if (x > SITE_RECT[0] - 10 && x < SITE_RECT[2] + 10 && z > SITE_RECT[1] - 10 && z < SITE_RECT[3] + 10) siteDug++;
      gen++;
      refreshBox(box, rebuild);
      if (rebuild) buildSurface();
      loadTextures();
      return true;
    },
    /** The craters of `welcome` (in server order). */
    set(list) {
      clear();
      for (const [x, y, z, r] of list) this.crater(x, y, z, r, false);
      if (!craters.length) return;
      showAll();
      buildSurface();
    },
    clear,
    plates,
    surface,
  };
}
