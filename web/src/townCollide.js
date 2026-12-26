import * as THREE from 'three';
import { SITE } from './destruction.js';
import { surfaceOf } from './fx.js';
import { groundOf } from './ground.js';
import { KEEP_BIT } from './detail.js';
import { onlyGround } from './thingKinds.js';

// The collision of the streamed tiles of the territory (town.js, townWorker.js). A tile keeps the typed arrays of
// the worker (positions, indices, the triangles by 8 m column, the height field); `gather*` fill THREE.Triangle
// objects from a shared pool (reused in each call, as the octree reuses its triangles) with the tags of the houses'
// triangles (`k16h` = SITE, `surface`, `seeThrough`), and `k16town` = the id of the placeholder house (-1 for the
// ground, the fence, the shore). A triangle of a detailed house (detail.js) has `k16dt` when the holes cut it, a pane of
// it has its number in `k16pane` (else -1). A triangle of a fence, a post, a sign has its thing in `k16thing` (things.js): a
// thing that lies on the ground has no collision. destruction.js `world` joins these triangles to the octree's.

const COLS = 32, HF_N = 129;
const pool = [];
let used = 0;
const _scratch = [], _scratch2 = [];
/** The column of a position in tile units; a position beyond the tile is in its edge column. */
const clampCol = (v) => Math.min(COLS - 1, Math.max(0, Math.floor(v)));
function take(mesh, t) {
  let tri = pool[used];
  if (!tri) pool[used] = tri = new THREE.Triangle();
  used++;
  const { pos, idx } = mesh;
  const a = idx[t] * 3, b = idx[t + 1] * 3, c = idx[t + 2] * 3;
  tri.a.set(pos[a], pos[a + 1], pos[a + 2]);
  tri.b.set(pos[b], pos[b + 1], pos[b + 2]);
  tri.c.set(pos[c], pos[c + 1], pos[c + 2]);
  tri.k16h = SITE;
  tri.surface = mesh.surface;
  tri.seeThrough = mesh.seeThrough;
  tri.k16town = mesh.fid ? mesh.fid[idx[t]] : -1;
  tri.k16n = null;
  tri.k16tile = true;
  tri.k16g = mesh.ground;
  tri.k16thing = mesh.thing ? mesh.things[mesh.thing[idx[t]]] : null;
  tri.k16pane = mesh.pane ? mesh.fid1[idx[t]] : -1;
  tri.k16dt = mesh.cut && mesh.fid1[idx[t]] < KEEP_BIT;
  return tri;
}

export class TileCollision {
  /** @param {object} r  the worker result of the tile ({ meshes, col, hf }) and its rectangle */
  constructor(r, tile) {
    this.tile = tile;
    this.meshes = r.meshes.map((m) => ({
      pos: m.pos, idx: m.idx, fid: m.fid, fid1: m.fid1, surface: surfaceOf(m.material), ground: groundOf(m.material),
      seeThrough: m.material === 'k16_town_shore' || m.material === 'k16_dt_glass' || !!m.thru,      // a bullet breaks the pane and flies on
      thing: m.thing ?? null, things: r.things,
      pane: m.material === 'k16_dt_glass', cut: !!m.fid1 && /^k16_dt_(ex|in)_/.test(m.material),
    }));
    this.cellStart = r.col.cellStart;
    this.cellTri = r.col.cellTri;
    this.bounds = r.col.bounds;       // xz box of the collision triangles (a house can reach out of the tile)
    this.hf = r.hf;
    this.stamp = 0;        // the gather in progress: a triangle in several columns is taken once
    this.marks = new Map();   // mesh index -> Int32Array(triangles) of stamps
  }

  _mark(mi, t) {
    let m = this.marks.get(mi);
    if (!m) this.marks.set(mi, m = new Int32Array(this.meshes[mi].idx.length / 3));
    if (m[t] === this.stamp) return false;
    m[t] = this.stamp;
    return true;
  }

  /** The triangles of the columns that the xz box touches (each once) into `out`. The edge columns hold the
   * triangles beyond the tile too (the worker clamps them in). */
  gatherBox(x0, z0, x1, z1, out) {
    const { tile, bounds } = this;
    if (x1 < bounds[0] || x0 > bounds[2] || z1 < bounds[1] || z0 > bounds[3]) return;
    const s = tile.size / COLS;
    const i0 = clampCol((x0 - tile.x0) / s), i1 = clampCol((x1 - tile.x0) / s);
    const k0 = clampCol((z0 - tile.z0) / s), k1 = clampCol((z1 - tile.z0) / s);
    this.stamp++;
    for (let i = i0; i <= i1; i++) for (let k = k0; k <= k1; k++) this._column(i * COLS + k, out);
  }

  _column(c, out) {
    const { cellStart, cellTri } = this;
    for (let q = cellStart[c]; q < cellStart[c + 1]; q++) {
      const v = cellTri[q], mi = v >>> 24, t = v & 0xffffff;
      const m = this.meshes[mi];
      if (m.thing && (onlyGround() || m.things[m.thing[m.idx[t * 3]]].down)) continue;
      if (!this._mark(mi, t)) continue;
      out.push(take(m, t * 3));
    }
  }

  /** The triangles of the columns along the ray (a 2D walk), up to `max` metres. */
  gatherRay(ray, max, out) {
    const { tile, bounds } = this;
    const s = tile.size / COLS;
    const ox = ray.origin.x, oz = ray.origin.z, dx = ray.direction.x, dz = ray.direction.z;
    // the part of the ray inside the box of the collision (the tile, and what reaches out of it)
    let t0 = 0, t1 = max;
    for (const [o, d, lo, hi] of [[ox, dx, Math.min(tile.x0, bounds[0]), Math.max(tile.x0 + tile.size, bounds[2])], [oz, dz, Math.min(tile.z0, bounds[1]), Math.max(tile.z0 + tile.size, bounds[3])]]) {
      if (Math.abs(d) < 1e-9) { if (o < lo || o > hi) return; continue; }
      let a = (lo - o) / d, b = (hi - o) / d;
      if (a > b) [a, b] = [b, a];
      t0 = Math.max(t0, a);
      t1 = Math.min(t1, b);
    }
    if (t0 > t1) return;
    this.stamp++;
    let x = ox + dx * t0, z = oz + dz * t0;
    let i = Math.min(COLS - 1, Math.max(0, Math.floor((x - tile.x0) / s))), k = Math.min(COLS - 1, Math.max(0, Math.floor((z - tile.z0) / s)));
    const si = dx > 0 ? 1 : -1, sk = dz > 0 ? 1 : -1;
    const tdx = Math.abs(dx) < 1e-9 ? Infinity : s / Math.abs(dx), tdz = Math.abs(dz) < 1e-9 ? Infinity : s / Math.abs(dz);
    let nx = Math.abs(dx) < 1e-9 ? Infinity : ((dx > 0 ? (i + 1) * s + tile.x0 - x : x - (i * s + tile.x0)) / Math.abs(dx));
    let nz = Math.abs(dz) < 1e-9 ? Infinity : ((dz > 0 ? (k + 1) * s + tile.z0 - z : z - (k * s + tile.z0)) / Math.abs(dz));
    let t = t0;
    for (let n = 0; n < 2 * COLS + 2; n++) {
      this._column(i * COLS + k, out);
      if (nx < nz) { t = t0 + nx; nx += tdx; i += si; } else { t = t0 + nz; nz += tdz; k += sk; }
      if (t > t1) break;
      // beyond the tile the walk stays in the edge column (it holds the triangles that reach out)
      if (i < 0 || i >= COLS || k < 0 || k >= COLS) {
        i = Math.min(COLS - 1, Math.max(0, i));
        k = Math.min(COLS - 1, Math.max(0, k));
        this._column(i * COLS + k, out);
        break;
      }
    }
  }

  /** [a, b, c] Vector3 triples (new vectors) of the triangles inside the box (physics.js static cells). */
  rapier(box, out, detail, dug) {
    const tmp = [];
    this.gatherBox(box.min.x, box.min.z, box.max.x, box.max.z, tmp);
    for (const t of tmp) {
      if (t.seeThrough || t.k16thing || !box.intersectsTriangle(t)) continue;      // the things have boxes of their own (things.js)
      if (t.k16dt && detail?.nearHole(t)) detail.solidParts(t, box, out);
      else if (t.k16g !== undefined && dug?.(t, box, out)) continue;
      else out.push([t.a.clone(), t.b.clone(), t.c.clone()]);
    }
    used = 0;
  }

  /** The height of the ground of the tile at (x, z) from the height field, or null inside the site rectangle. */
  heightAt(x, z) {
    const { tile, hf } = this;
    const cell = tile.size / (HF_N - 1);
    const fx = Math.min(HF_N - 1.000001, Math.max(0, (x - tile.x0) / cell)), fz = Math.min(HF_N - 1.000001, Math.max(0, (z - tile.z0) / cell));
    const i = Math.floor(fx), k = Math.floor(fz), tx = fx - i, tz = fz - k, a = k * HF_N + i;
    const v = (hf[a] * (1 - tx) + hf[a + 1] * tx) * (1 - tz) + (hf[a + HF_N] * (1 - tx) + hf[a + HF_N + 1] * tx) * tz;
    return v === v ? v : null;
  }
}

/** All loaded tiles with collision; the entry point of destruction.js `world` and of physics.js. */
export class TownCollision {
  constructor(tiles) {
    this.grid = tiles;           // { x0, z0, size }
    this.map = new Map();        // "i,j" -> TileCollision; "n:<house>:<chunk>" -> an interior (detail.js)
    this.detail = null;          // detail.js: the holes and the broken panes
    this.dug = null;             // destruction.js `groundParts`: the craters
  }

  key(x, z) {
    const g = this.grid;
    return `${Math.floor((x - g.x0) / g.size)},${Math.floor((z - g.z0) / g.size)}`;
  }

  add(key, tc) { this.map.set(key, tc); }
  remove(key) { this.map.delete(key); }
  get size() { return this.map.size; }

  /** The loaded tile under a game point, or null. */
  at(x, z) {
    return this.map.get(this.key(x, z)) ?? null;
  }

  /** The loaded tiles whose collision box touches the xz box (at most 40 tiles: a loop; `out` is a scratch array). */
  _tiles(x0, z0, x1, z1, out = _scratch) {
    out.length = 0;
    for (const t of this.map.values()) {
      const b = t.bounds;
      if (x1 < b[0] || x0 > b[2] || z1 < b[1] || z0 > b[3]) continue;
      out.push(t);
    }
    return out;
  }

  /** True when a loaded tile lies under the capsule or the sphere. */
  touches(shape) {
    if (!this.map.size) return false;
    const r = shape.radius;
    let x0, z0, x1, z1;
    if (shape.center) { x0 = shape.center.x - r; x1 = shape.center.x + r; z0 = shape.center.z - r; z1 = shape.center.z + r; }
    else { x0 = Math.min(shape.start.x, shape.end.x) - r; x1 = Math.max(shape.start.x, shape.end.x) + r; z0 = Math.min(shape.start.z, shape.end.z) - r; z1 = Math.max(shape.start.z, shape.end.z) + r; }
    return this._tiles(x0, z0, x1, z1).length > 0;
  }

  gatherCapsule(cap, out) {
    used = 0;
    const r = cap.radius;
    const x0 = Math.min(cap.start.x, cap.end.x) - r, x1 = Math.max(cap.start.x, cap.end.x) + r;
    const z0 = Math.min(cap.start.z, cap.end.z) - r, z1 = Math.max(cap.start.z, cap.end.z) + r;
    for (const t of this._tiles(x0, z0, x1, z1)) t.gatherBox(x0, z0, x1, z1, out);
  }

  gatherSphere(sphere, out) {
    used = 0;
    const r = sphere.radius, c = sphere.center;
    for (const t of this._tiles(c.x - r, c.z - r, c.x + r, c.z + r)) t.gatherBox(c.x - r, c.z - r, c.x + r, c.z + r, out);
  }

  gatherRay(ray, max, out) {
    used = 0;
    if (!this.map.size) return;
    const ex = ray.origin.x + ray.direction.x * max, ez = ray.origin.z + ray.direction.z * max;
    for (const t of this._tiles(Math.min(ray.origin.x, ex), Math.min(ray.origin.z, ez), Math.max(ray.origin.x, ex), Math.max(ray.origin.z, ez))) t.gatherRay(ray, max, out);
  }

  rapier(box, out) {
    for (const t of this._tiles(box.min.x, box.min.z, box.max.x, box.max.z, _scratch2)) t.rapier(box, out, this.detail, this.dug);
  }

  /** The tile under the point is loaded with collision. */
  solidAt(x, z) {
    return this.map.has(this.key(x, z));
  }

  heightAt(x, z) {
    return this.at(x, z)?.heightAt(x, z) ?? null;
  }
}
