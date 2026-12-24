import * as THREE from 'three';
import { NOISE_GLSL, valueNoise } from './noise.js';
import { asset } from './assets.js';

// Craters and the soil under the yard of the 5 houses.
//
// The yard has the heights of the laser scan (k16_meta.json `ground`, blender/build_site.py): the base ground. Round
// each house it is level at the street level of that house. A blast near the ground (server events `boom`/`blast` with
// `crater` > 0) lowers a height map: a bowl with a raised rim and thrown soil round it. A blast under the surface (a
// basement wall) blows out a pit
// down to it. Every client applies the same list in the same order, so all clients agree; a blast at the bottom of a
// crater makes it deeper. One mesh shows the changed tiles of the map. The building shaders (destruction.js) drop the
// low site faces above a changed part (grass, asphalt, curbs, porches, benches) and darken the ground with the thrown
// soil. Soil plates stand against the outer faces of the basement walls: a hole in such a wall shows the earth behind
// it. The soil shader layers humus, loam, sand and moraine loam by the depth below the old ground.
// Collision (world in destruction.js): the low site faces over a changed part do not count; the height map and the
// soil behind the basement walls do. Rapier (physics.js) gets the same through `staticParts`.
//
// The map is in game coordinates and covers the whole site. Each house has its wall rule in its own frame
// (houses.js): the rectangles of its outer wall faces (`out`), its street level and the footing of its basement walls
// (game heights). The map and its texture are made at the first crater, or at the first hole below the ground.

/** The ground round house 16 (its street level): the base ground is level here (build_site.py PLATFORM16). */
export const GROUND = -0.96;
const X0 = -100, Z0 = -92, CELL = 0.25, NX = 1168, NZ = 1024;   // game x -100..192, z -92..164: the site (server `MAP`)
const TILE = 16;                                                 // texels per tile side: 4 m
const TX = NX / TILE, TZ = NZ / TILE;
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
uniform sampler2D k16tMap;   // r: surface - base ground (m), g: changed (0/1), b: thrown soil (0..1), a: base ground (game y)
// (a division by the size of the map: a rounded factor moves the map by 0.5 m at the far end of the site)
vec4 k16tAt(vec2 xz) { return texture(k16tMap, (xz - vec2(${f(X0)}, ${f(Z0)})) / vec2(${f(NX * CELL)}, ${f(NZ * CELL)})); }
// clods of thrown soil: coverage 0..1 for the amount 'a'
float k16tClods(vec3 p, float a) {
  if (a <= 0.0) return 0.0;
  float n = 0.6 * k16dVal(vec3(p.xz * 3.1, 7.0)) + 0.4 * k16dVal(vec3(p.xz * 9.7, 3.0));
  return smoothstep(0.42, 0.55, a * 1.15 + (n - 0.5) * 0.7);
}
vec3 k16tDirt(vec3 p) { return vec3(0.062, 0.044, 0.031) * (0.75 + 0.5 * k16dVal(vec3(p.xz * 5.3, 1.0))); }
`;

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
  const sites = houses.map(makeSite);
  // the base ground: bilinear between the grid nodes, clamped at the edges (the server samples it in the same way)
  const gh = Float64Array.from(ground.h, (v) => v / 1000);
  let top = -Infinity, bottom = Infinity;      // the highest and the lowest base ground
  for (const v of gh) {
    if (v > top) top = v;
    if (v < bottom) bottom = v;
  }
  const more = grids.map((g) => ({ g, h: Float64Array.from(g.h, (v) => v / 1000) }));
  /** Adds a grid of the base ground (`unit: 'm'`: `h` is a Float32Array in metres, as the tiles of the territory). */
  function addGrid(g) {
    more.push({ g, h: g.unit === 'm' ? g.h : Float64Array.from(g.h, (v) => v / 1000) });
  }
  function removeGrid(g) {
    const i = more.findIndex((m) => m.g === g);
    if (i >= 0) more.splice(i, 1);
  }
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
      for (const m of more) {
        if (!covers(m.g, x, z)) continue;
        const y = bilinear(m.g, m.h, x, z);
        if (y === y) return y;          // a tile node inside the site rectangle is NaN: the next grid
      }
    }
    return bilinear(ground, gh, x, z);
  }
  // the map: made at the first crater (21 MB)
  let baseH = null;            // the base ground at the texel centres
  let dh = null;               // surface height minus the base ground
  let dirt = null;             // thrown soil
  let dug = null;              // changed, or next to a changed texel
  let tileDug = null;
  let data = null;
  let texture = new THREE.DataTexture(new Uint16Array(4), 1, 1, THREE.RGBAFormat, THREE.HalfFloatType);
  texture.needsUpdate = true;
  /** The uniform `k16tMap` of all shaders: its value becomes the map at the first crater. */
  const uniform = { value: texture };
  const baseData = () => { for (let a = 0; a < NX * NZ; a++) data[a * 4 + 3] = THREE.DataUtils.toHalfFloat(baseH[a]); };
  function alloc() {
    if (dh) return;
    baseH = new Float32Array(NX * NZ);
    for (let k = 0; k < NZ; k++) for (let i = 0; i < NX; i++) baseH[k * NX + i] = baseY(X0 + (i + 0.5) * CELL, Z0 + (k + 0.5) * CELL);
    dh = new Float32Array(NX * NZ);
    dirt = new Float32Array(NX * NZ);
    dug = new Uint8Array(NX * NZ);
    tileDug = new Uint8Array(TX * TZ);
    data = new Uint16Array(NX * NZ * 4);
    baseData();
    texture.dispose();
    texture = new THREE.DataTexture(data, NX, NZ, THREE.RGBAFormat, THREE.HalfFloatType);
    texture.minFilter = texture.magFilter = THREE.LinearFilter;
    texture.wrapS = texture.wrapT = THREE.ClampToEdgeWrapping;
    texture.generateMipmaps = false;
    texture.needsUpdate = true;
    uniform.value = texture;
  }
  const craters = [];
  let gen = 0;                                  // changes with the map (cached triangle tests)

  // ---------------------------------------------------------------- map queries (the same filter as the GPU)
  function sample(arr, x, z) {
    let fx = (x - X0) / CELL - 0.5, fz = (z - Z0) / CELL - 0.5;
    fx = Math.min(NX - 1.001, Math.max(0, fx));
    fz = Math.min(NZ - 1.001, Math.max(0, fz));
    const i = Math.floor(fx), k = Math.floor(fz), tx = fx - i, tz = fz - k;
    const a = k * NX + i;
    return (arr[a] * (1 - tx) + arr[a + 1] * tx) * (1 - tz) + (arr[a + NX] * (1 - tx) + arr[a + NX + 1] * tx) * tz;
  }
  const inMap = (x, z) => x > X0 + CELL && x < X0 + (NX - 1) * CELL && z > Z0 + CELL && z < Z0 + (NZ - 1) * CELL;
  /** Height of the ground at (x, z). */
  const surfaceY = (x, z) => baseY(x, z) + (craters.length && inMap(x, z) ? sample(dh, x, z) : 0);
  /** The ground at (x, z) changed: the low site faces there are gone. */
  const dugAt = (x, z) => craters.length > 0 && inMap(x, z) && sample(dug, x, z) > 0.5;
  function tileAt(x, z) {
    const i = Math.floor((x - X0) / (CELL * TILE)), k = Math.floor((z - Z0) / (CELL * TILE));
    return i >= 0 && k >= 0 && i < TX && k < TZ ? tileDug[k * TX + i] : 0;
  }
  /** Some changed tile touches the xz box. */
  function near(x0, z0, x1, z1) {
    if (!craters.length) return false;
    const i0 = Math.max(0, Math.floor((x0 - X0) / (CELL * TILE))), i1 = Math.min(TX - 1, Math.floor((x1 - X0) / (CELL * TILE)));
    const k0 = Math.max(0, Math.floor((z0 - Z0) / (CELL * TILE))), k1 = Math.min(TZ - 1, Math.floor((z1 - Z0) / (CELL * TILE)));
    for (let k = k0; k <= k1; k++) for (let i = i0; i <= i1; i++) if (tileDug[k * TX + i]) return true;
    return false;
  }
  function normalAt(x, z, out) {
    const e = CELL * 0.5;
    return out.set(surfaceY(x - e, z) - surfaceY(x + e, z), 2 * e, surfaceY(x, z - e) - surfaceY(x, z + e)).normalize();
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
  // Lowers the map by the bowl of one blast; returns false when the blast is too high above the ground.
  function carve(x, y, z, r) {
    if (!inMap(x, z)) return false;
    // in a house: only at an outer wall below the ground (the server has the same rule, `blast_ground`)
    const at = houseAt(sites, x, z, 0);
    const inside = !!at.s && at.depth > 0;
    if (inside && (at.depth > 0.6 || y >= at.s.ground)) return false;
    const s0 = inside ? at.s.ground : surfaceY(x, z);
    const above = y - s0;
    const A0 = 0.8 * r, B0 = 0.4 * r;
    if (above > 0.8 * B0) return false;
    alloc();
    let A, D;
    if (above >= 0) {
      const k = 1 - above / (0.8 * B0);
      A = A0 * (0.6 + 0.4 * k);
      D = B0 * k;
    } else {
      // under the surface: the soil above the blast goes too
      A = A0 + -above;
      D = B0 + -above * 1.6;
    }
    const reach = A * 2.3;
    const i0 = Math.max(1, Math.floor((x - reach - X0) / CELL)), i1 = Math.min(NX - 2, Math.ceil((x + reach - X0) / CELL));
    const k0 = Math.max(1, Math.floor((z - reach - Z0) / CELL)), k1 = Math.min(NZ - 2, Math.ceil((z + reach - Z0) / CELL));
    const list = sitesNear(x - reach - 1.5, z - reach - 1.5, x + reach + 1.5, z + reach + 1.5);
    for (let k = k0; k <= k1; k++) {
      const pz = Z0 + (k + 0.5) * CELL;
      for (let i = i0; i <= i1; i++) {
        const px = X0 + (i + 0.5) * CELL;
        const dist = Math.hypot(px - x, pz - z), u = dist / A;
        if (u >= 2.3) continue;
        // the house at this texel: no change inside it, behind its outer walls
        let hd = Infinity, footing = 0;
        if (list.length) {
          const h = houseAt(list, px, pz, 1.5);
          if (h.s) {
            if (h.depth > IN_WALL) continue;
            hd = Math.max(0, -h.depth);
            footing = h.s.footing;
          }
        }
        const a = k * NX + i;
        const n = valueNoise(px * 1.4, 5, pz * 1.4), n2 = valueNoise(px * 3.3, 9, pz * 3.3);
        let h = dh[a];
        if (u < 1) h -= D * (1 - u * u) * (0.82 + 0.36 * n);
        // no rim at a house: a raised ground at a street door would keep the player in
        if (u > 0.6 && u < 1.6 && hd > 1) h += Math.min(0.22, 0.12 * D) * Math.exp(-(((u - 1.02) / 0.2) ** 2)) * (0.6 + 0.8 * n2);
        // not lower than the footing of the basement walls within 1.2 m of a house
        const floor = hd < 1.2 ? footing - baseH[a] : -DEEPEST;
        dh[a] = Math.max(floor, h);
        // thrown soil: all over the rim (the edge of the changed ground is covered), patchy further out
        dirt[a] = Math.max(dirt[a], smooth(1.6 * A + Math.min(1.1 * A, 2.2), 1.6 * A, dist) * (u < 1.7 ? 1 : 0.55 + 0.45 * n2));
      }
    }
    return { i0, i1, k0, k1 };
  }

  // the changed flags, tiles and texture texels of the box (and one texel round it); `upload`: these rows of the
  // texture only (the whole map costs 6 MB for each crater)
  function refreshBox({ i0, i1, k0, k1 }, upload) {
    i0 = Math.max(1, i0 - 1); i1 = Math.min(NX - 2, i1 + 1);
    k0 = Math.max(1, k0 - 1); k1 = Math.min(NZ - 2, k1 + 1);
    const list = sitesNear(X0 + i0 * CELL, Z0 + k0 * CELL, X0 + (i1 + 1) * CELL, Z0 + (k1 + 1) * CELL);
    for (let k = k0; k <= k1; k++) {
      for (let i = i0; i <= i1; i++) {
        const px = X0 + (i + 0.5) * CELL, pz = Z0 + (k + 0.5) * CELL;
        let d = 0;
        const h = list.length ? houseAt(list, px, pz, 0) : _at;
        if (!(list.length && h.s && h.depth > IN_WALL)) {
          for (let dk = -1; dk <= 1 && !d; dk++) {
            for (let di = -1; di <= 1; di++) {
              if (Math.abs(dh[(k + dk) * NX + i + di]) > CHANGED) { d = 1; break; }
            }
          }
        }
        const a = k * NX + i;
        dug[a] = d;
        if (d) tileDug[Math.floor(k / TILE) * TX + Math.floor(i / TILE)] = 1;
        data[a * 4] = THREE.DataUtils.toHalfFloat(dh[a]);
        data[a * 4 + 1] = THREE.DataUtils.toHalfFloat(d);
        data[a * 4 + 2] = THREE.DataUtils.toHalfFloat(dirt[a]);
      }
      if (upload) texture.addUpdateRange((k * NX + i0) * 4, (i1 - i0 + 1) * 4);
    }
    texture.needsUpdate = true;
  }

  // ---------------------------------------------------------------- soil material
  const SIZE = 1024;
  const soilUniforms = {
    k16tMap: uniform,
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
bool k16sOnDrive(vec2 g) {
${sites.filter((s) => s.drive).map((s) => `  {
    vec2 d = g - vec2(${f(s.x)}, ${f(s.z)});
    vec2 q = ${frameGlsl(s)};
    if (q.x > ${f(s.drive[0])} && q.x < ${f(s.drive[2])} && q.y > ${f(s.drive[1])} && q.y < ${f(s.drive[3])}) return true;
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
    // the mesh shows only the changed ground outside the houses (it ends at the outer wall faces); the building
    // shaders draw the rest
    : 'if (st.g < 0.5 || k16sInHouse(sp.xz)) discard;'}`)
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
  // under the drive of a house: 7 cm of asphalt on 30 cm of crushed stone (build_k16.py DRIVE)
  float rd = st.a - sp.y;
  if (rd < 0.37 && k16sOnDrive(sp.xz)) {
    float pebble = k16dVal(sp * 23.0);
    if (rd < 0.07) sCol = vec3(0.05, 0.05, 0.053) * (0.75 + 0.5 * pebble);
    else sCol = mix(vec3(0.075, 0.068, 0.06), vec3(0.15, 0.142, 0.13), smoothstep(0.4, 0.8, pebble)) * (0.8 + 0.3 * k16dVal(sp * 61.0));
  }
  // wet October soil
  sCol *= 0.66;
  ${plate ? '' : /* glsl */ `
  // the old surface round the crater: thrown soil as on the ground round it (the same colour at the edge), the rim
  // and the top of the crater wall darker humus
  if (sp.y > st.a - 0.08) {
    vec3 skin = mix(k16tDirt(sp), k16sTriCol(0, sp, sW) * 0.55, smoothstep(0.0, 0.08, abs(st.r)));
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
    alloc();      // the soil plates read the base ground from the map
    loading ??= (async () => {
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
    const a = k * NX + i;
    if (!(dug[a] | dug[a + 1] | dug[a + NX] | dug[a + NX + 1])) return false;
    if (!list.length) return true;
    const h = houseAt(list, X0 + (i + 1) * CELL, Z0 + (k + 1) * CELL, 0);
    return !h.s || h.depth <= band;
  }
  const heightAt = (a) => baseH[a] + dh[a];
  function buildSurface() {
    const pos = [], nrm = [], idx = [];
    const _n = new THREE.Vector3();
    const side = CELL * TILE;
    for (let tk = 0; tk < TZ; tk++) {
      for (let ti = 0; ti < TX; ti++) {
        if (!tileDug[tk * TX + ti]) continue;
        const base = pos.length / 3;
        const iEnd = Math.min(NX - 1, ti * TILE + TILE), kEnd = Math.min(NZ - 1, tk * TILE + TILE);
        const w = iEnd - ti * TILE + 1;
        const list = sitesNear(X0 + ti * side, Z0 + tk * side, X0 + (ti + 1) * side + CELL, Z0 + (tk + 1) * side + CELL);
        for (let k = tk * TILE; k <= kEnd; k++) {
          for (let i = ti * TILE; i <= iEnd; i++) {
            const x = X0 + (i + 0.5) * CELL, z = Z0 + (k + 0.5) * CELL;
            pos.push(x, heightAt(k * NX + i), z);
            const l = heightAt(k * NX + Math.max(0, i - 1)), r = heightAt(k * NX + Math.min(NX - 1, i + 1));
            const d = heightAt(Math.max(0, k - 1) * NX + i), u = heightAt(Math.min(NZ - 1, k + 1) * NX + i);
            _n.set(l - r, 2 * CELL, d - u).normalize();
            nrm.push(_n.x, _n.y, _n.z);
          }
        }
        for (let k = tk * TILE; k < kEnd; k++) {
          for (let i = ti * TILE; i < iEnd; i++) {
            if (!cellShown(i, k, list, IN_MESH)) continue;
            const a = base + (k - tk * TILE) * w + (i - ti * TILE);
            idx.push(a, a + w, a + 1, a + 1, a + w, a + w + 1);
          }
        }
      }
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
    g.setAttribute('normal', new THREE.Float32BufferAttribute(nrm, 3));
    g.setIndex(idx);
    surface.geometry.dispose();
    surface.geometry = g;
    surface.visible = idx.length > 0;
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
    if (c.y - r > top + RIM_MAX) return 0;
    const at = houseAt(sites, c.x, c.z, r + 0.05);
    const nearHouse = !!at.s && c.y - r < at.s.ground;
    if (!nearHouse && !near(c.x - r, c.z - r, c.x + r, c.z + r)) return 0;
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
    const ceil = top + RIM_MAX;
    if (o.y > ceil) {
      if (d.y >= 0) return best;
      t0 = (ceil - o.y) / d.y;
    }
    if (d.y > 0) t1 = Math.min(t1, (ceil - o.y) / d.y);
    let prev = t0, t = t0, steps = 0;
    while (t <= t1 && steps++ < 600) {
      ray.at(t, _p);
      if (!inMap(_p.x, _p.z)) break;
      if (!tileAt(_p.x, _p.z)) {
        // jump to the next tile
        const s = CELL * TILE;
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
    if (box.min.y > top + RIM_MAX || box.max.y < bottom - DEEPEST) return;
    const V = (x, z) => new THREE.Vector3(x, surfaceY(x, z), z);
    const list = sitesNear(box.min.x - 0.5, box.min.z - 0.5, box.max.x + 0.5, box.max.z + 0.5);
    if (near(box.min.x, box.min.z, box.max.x, box.max.z)) {
      const i0 = Math.max(0, Math.floor((box.min.x - X0) / CELL - 0.5)), i1 = Math.min(NX - 2, Math.ceil((box.max.x - X0) / CELL - 0.5));
      const k0 = Math.max(0, Math.floor((box.min.z - Z0) / CELL - 0.5)), k1 = Math.min(NZ - 2, Math.ceil((box.max.z - Z0) / CELL - 0.5));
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
      if (box.max.y < s.footing) continue;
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
    dh.fill(0);
    dirt.fill(0);
    dug.fill(0);
    tileDug.fill(0);
    data.fill(0);
    baseData();
    texture.clearUpdateRanges();
    texture.needsUpdate = true;
    buildSurface();
  }

  return {
    uniform,
    baseY,
    addGrid,
    removeGrid,
    /** The highest base ground of the site. */
    top,
    surfaceY,
    dugAt,
    near,
    normalAt,
    soilDepth,
    raycast,
    staticParts,
    loadTextures,
    inHouse,
    get count() { return craters.length; },
    get gen() { return gen; },
    /** The craters in the order of the server: [x, y, z, r]. */
    craters,
    /** Applies one blast to the ground; returns true when the ground changed. */
    crater(x, y, z, r, rebuild = true) {
      const box = carve(x, y, z, r);
      if (!box) return false;
      craters.push([x, y, z, r]);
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
      texture.clearUpdateRanges();        // the whole map
      buildSurface();
    },
    clear,
    plates,
    surface,
  };
}
