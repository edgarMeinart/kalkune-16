// The ground, the trees and the poles of published tiles of the territory, for the builders of the detail layer
// (blender/build_detail.py, blender/detail_street.py). The published tile is the only source of heights: the raw
// scan and the height grid are not in git, and the new road surface must meet the vertices that the game draws.
//
//   bun tools/town_ground.mjs [--force] [--water] 14,6 [13,6 ...]
//
// Writes into ../.street/tiles/ (outside git): t_<i>_<j>.glb as served, and g_<i>_<j>.json:
//   meshes  [{material, pos, nor, col, idx}] of solid__W_<i>_<j>_ground, one per material, triangle order as in the file
//   trees   [[kind, x, y, z, yaw, scale]]    (kind = index in web/public/trees/trees.json `kinds`)
//   inst    {pole, sign, barrier: [[x, y, z, yaw]]}
//   rails   [{pts, s0, width}]
//   decks   [[[x, z] x 3]] the triangles of the bridge slabs (the road there is not the ground)
//   curbs   [[ax, ay, az, bx, by, bz]] the middle of the top at both ends of each part (0.15 m wide), with those of the
//           neighbour tiles up to 4 m beyond the border
//   curb_mesh {pos, idx} of solid__W_<i>_<j>_curbs, triangle order as in the file
//   houses  {bid: {ymin, ymax}} of the placeholder houses
//   tile    {x0, z0, size},  version of the tiles
// With --water also s_<i>_<j>.json for blender/detail_water.py: what the base tile has of its waters
//   water   [{material, n}]                          n = the length of the index
//   shore   {n, at: [[x, z], ...]}                   the middle of each triangle of the invisible wall on the shore
//   decks   [[[x, y, z] x 3]]                        the slabs of the bridges
//
//   bun tools/town_ground.mjs site
//
// The ground of the site (the houses 14 to 22), which is a part of web/public/k16.glb: g_site.json with the same keys. A mesh
// has a `key` too, "<node>|<material of k16.glb>": blender/build_site_roads.py gives the triangles to cut by it.
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const OUT = join(ROOT, '..', '.street', 'tiles');
// the packages of a worktree without `bun install`: those of the main checkout next to it
const LIBS = 'web/node_modules/three/examples/jsm/libs/meshopt_decoder.module.js';
const lib = [ROOT, join(ROOT, '..', 'kalkune-16')].map((r) => join(r, LIBS)).find(existsSync);
if (!lib) throw new Error(`${LIBS} not found: run bun install in web/`);
const { MeshoptDecoder } = await import(lib);
await MeshoptDecoder.ready;

const META = JSON.parse(readFileSync(join(ROOT, 'web', 'public', 'town_meta.json'), 'utf8'));
const HOST = JSON.parse(readFileSync(join(ROOT, 'web', 'tiles.json'), 'utf8')).host;
const COMPONENT = { 5120: [Int8Array, 'getInt8'], 5121: [Uint8Array, 'getUint8'], 5122: [Int16Array, 'getInt16'], 5123: [Uint16Array, 'getUint16'], 5125: [Uint32Array, 'getUint32'], 5126: [Float32Array, 'getFloat32'] };
const SIZE = { SCALAR: 1, VEC2: 2, VEC3: 3, VEC4: 4 };

/** {json, view(k)}: the JSON of a GLB and its decoded buffer views. */
function parse(bytes) {
  const dv = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  if (dv.getUint32(0, true) !== 0x46546c67) throw new Error('not a GLB');
  let json = null, bin = null;
  for (let off = 12; off < bytes.byteLength;) {
    const len = dv.getUint32(off, true), type = dv.getUint32(off + 4, true), data = bytes.subarray(off + 8, off + 8 + len);
    if (type === 0x4e4f534a) json = JSON.parse(new TextDecoder().decode(data));
    else if (type === 0x004e4942) bin = data;
    off += 8 + len;
  }
  const cache = new Map();
  const view = (k) => {
    if (cache.has(k)) return cache.get(k);
    const bv = json.bufferViews[k], ext = bv.extensions?.EXT_meshopt_compression;
    let r;
    if (ext) {
      const data = new Uint8Array(ext.count * ext.byteStride);
      const at = ext.byteOffset ?? 0;
      MeshoptDecoder.decodeGltfBuffer(data, ext.count, ext.byteStride, bin.subarray(at, at + ext.byteLength), ext.mode, ext.filter);
      r = { data, stride: ext.byteStride };
    } else r = { data: bin.subarray(bv.byteOffset ?? 0, (bv.byteOffset ?? 0) + bv.byteLength), stride: bv.byteStride ?? 0 };
    cache.set(k, r);
    return r;
  };
  return { json, view };
}

/** The values of an accessor; `norm`: normalized integers become 0..1. */
function accessor({ json, view }, index, norm = false) {
  const a = json.accessors[index], [T, get] = COMPONENT[a.componentType], n = SIZE[a.type];
  const out = new (norm ? Float64Array : T)(a.count * n);
  if (a.bufferView === undefined) return out;
  const { data, stride } = view(a.bufferView);
  const dv = new DataView(data.buffer, data.byteOffset, data.byteLength);
  const step = stride || n * T.BYTES_PER_ELEMENT, base = a.byteOffset ?? 0;
  const scale = norm && T !== Float32Array ? 1 / (2 ** (8 * T.BYTES_PER_ELEMENT) - 1) : 1;
  for (let i = 0; i < a.count; i++) for (let k = 0; k < n; k++) out[i * n + k] = dv[get](base + i * step + k * T.BYTES_PER_ELEMENT, true) * scale;
  return out;
}

const plain = (n) => !n.matrix && !n.translation && !n.rotation && !n.scale;

/** The parts of the curbs of a tile: its top is two triangles with a common side. */
function curbsOf(glb) {
  const out = [];
  for (const node of glb.json.nodes) {
    if (node.mesh === undefined || !/^solid__W_.*_curbs$/.test(node.name)) continue;
    if (!plain(node)) throw new Error(`${node.name}: the node has a transform`);
    for (const p of glb.json.meshes[node.mesh].primitives) {
      const pos = accessor(glb, p.attributes.POSITION), idx = accessor(glb, p.indices);
      const len = (a, b) => Math.hypot(...a.map((v, k) => v - b[k])), mid = (a, b) => a.map((v, k) => (v + b[k]) / 2);
      const tops = [], sides = new Map();
      for (let t = 0; t < idx.length; t += 3) {
        const c = [0, 1, 2].map((k) => { const v = idx[t + k] * 3; return [pos[v], pos[v + 1], pos[v + 2]]; });
        const u = c[1].map((v, k) => v - c[0][k]), w = c[2].map((v, k) => v - c[0][k]);
        const n = [u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0]];
        if (n[1] < 0.7 * Math.hypot(...n)) continue;
        for (let k = 0; k < 3; k++) {
          const key = [c[k], c[(k + 1) % 3]].map(String).sort().join('|');
          if (!sides.has(key)) sides.set(key, []);
          sides.get(key).push({ t: tops.length, a: c[k], b: c[(k + 1) % 3], r: c[(k + 2) % 3] });
        }
        tops.push(false);
      }
      // the two halves of a part lie together on their diagonal, two parts on a side of 0.15 m: the longer first
      const pairs = [...sides.values()].filter((q) => q.length === 2).sort((x, y) => len(y[0].a, y[0].b) - len(x[0].a, x[0].b));
      for (const [x, y] of pairs) {
        if (tops[x.t] || tops[y.t] || len(x.a, x.b) < 0.152) continue;
        tops[x.t] = tops[y.t] = true;
        // the short sides of the quad a r b r'
        const [e, f] = Math.abs(len(x.a, x.r) - 0.15) < Math.abs(len(x.b, x.r) - 0.15) ? [mid(x.a, x.r), mid(x.b, y.r)] : [mid(x.b, x.r), mid(x.a, y.r)];
        out.push([...e, ...f].map((v) => Math.round(v * 1e4) / 1e4));
      }
      const left = tops.filter((q) => !q).length;
      if (left) console.warn(`${node.name}: ${left} triangles on top of the curbs belong to no part`);
    }
  }
  return out;
}

function extract(glb, i, j) {
  const { json } = glb;
  const meshes = [], houses = {}, decks = [];
  let extras = {}, curbMesh = null;
  for (const node of json.nodes) {
    if (node.name === 'town_extras') extras = JSON.parse(node.extras?.json ?? '{}');
    if (node.mesh === undefined) continue;
    if (node.name === `solid__W_${i}_${j}_curbs`) {
      const P = json.meshes[node.mesh].primitives;
      if (P.length !== 1) throw new Error(`${node.name}: ${P.length} primitives`);
      curbMesh = { pos: Array.from(accessor(glb, P[0].attributes.POSITION)), idx: Array.from(accessor(glb, P[0].indices)) };
    }
    const ground = node.name === `solid__W_${i}_${j}_ground`, house = /_(houses|dachas)$/.test(node.name), deck = node.name.endsWith('_decks');
    if (!ground && !house && !deck) continue;
    if (!plain(node)) throw new Error(`${node.name}: the node has a transform`);
    for (const p of json.meshes[node.mesh].primitives) {
      const pos = accessor(glb, p.attributes.POSITION);
      if (ground) {
        const c = accessor(glb, p.attributes.COLOR_0, true), n = SIZE[json.accessors[p.attributes.COLOR_0].type];
        // the distance to the border of two surfaces / 2 m (build_town.py); the blue channel (mown lots) has no use here
        const col = Array.from({ length: pos.length / 3 }, (_, k) => Math.round(c[k * n] * 1e4) / 1e4);
        const nor = Array.from(accessor(glb, p.attributes.NORMAL), (v) => Math.round(v * 1e4) / 1e4);
        meshes.push({ material: json.materials[p.material].name, pos: Array.from(pos), nor, col, idx: Array.from(accessor(glb, p.indices)) });
      } else if (deck) {
        const idx = accessor(glb, p.indices);
        for (let t = 0; t < idx.length; t += 3) decks.push([0, 1, 2].map((k) => [pos[idx[t + k] * 3], pos[idx[t + k] * 3 + 2]]));
      } else if (p.attributes._FEATURE_ID_0 !== undefined) {
        const fid = accessor(glb, p.attributes._FEATURE_ID_0);
        for (let k = 0; k < fid.length; k++) {
          const h = (houses[Math.round(fid[k])] ??= { ymin: Infinity, ymax: -Infinity }), y = pos[k * 3 + 1];
          h.ymin = Math.min(h.ymin, y);
          h.ymax = Math.max(h.ymax, y);
        }
      }
    }
  }
  const T = META.tiles;
  return {
    version: META.version, tile: { x0: T.x0 + T.size * i, z0: T.z0 + T.size * j, size: T.size },
    meshes, houses, trees: extras.trees ?? [], inst: extras.inst ?? {}, rails: extras.rails ?? [], decks, curbs: curbsOf(glb), curb_mesh: curbMesh,
  };
}

/** The water surfaces, the walls on the shore and the bridge slabs of a tile. */
function waters(glb) {
  const out = { version: META.version, water: [], shore: { n: 0, at: [] }, decks: [] };
  const { json } = glb;
  for (const node of json.nodes) {
    if (node.mesh === undefined || !/^(water__|col__W_)|_decks$/.test(node.name)) continue;
    for (const p of json.meshes[node.mesh].primitives) {
      const material = json.materials[p.material].name, idx = accessor(glb, p.indices);
      if (node.name.startsWith('water__')) { out.water.push({ material, n: idx.length }); continue; }
      const deck = node.name.endsWith('_decks');
      if (!deck && material !== 'k16_town_shore') continue;
      const pos = accessor(glb, p.attributes.POSITION);
      if (!deck) out.shore.n = idx.length;
      for (let t = 0; t < idx.length; t += 3) {
        const c = [0, 1, 2].map((k) => Array.from(pos.subarray(idx[t + k] * 3, idx[t + k] * 3 + 3), (v) => Math.round(v * 1e3) / 1e3));
        if (deck) out.decks.push(c);
        else out.shore.at.push([(c[0][0] + c[1][0] + c[2][0]) / 3, (c[0][2] + c[1][2] + c[2][2]) / 3].map((v) => Math.round(v * 100) / 100));
      }
    }
  }
  return out;
}

/** The ground nodes of the site, with the names that the ground has in the tiles. */
function site() {
  const glb = parse(new Uint8Array(readFileSync(join(ROOT, 'web', 'public', 'k16.glb')))), { json } = glb;
  const same = { k16_grass: 'k16_town_grass', k16_asphalt: 'k16_town_asphalt', k16_dirt: 'k16_town_dirt' };
  const meshes = [], [x0, z0, x1, z1] = META.site;
  let curbs = null;
  for (const node of json.nodes) {
    if (node.mesh === undefined || !/^solid__K0_(-?\d+_-?\d+|curbs)$/.test(node.name)) continue;
    if (!plain(node)) throw new Error(`${node.name}: the node has a transform`);
    for (const p of json.meshes[node.mesh].primitives) {
      const pos = Array.from(accessor(glb, p.attributes.POSITION)), idx = Array.from(accessor(glb, p.indices)), name = json.materials[p.material].name;
      if (node.name === 'solid__K0_curbs') { curbs = { pos, idx }; continue; }
      const c = accessor(glb, p.attributes.COLOR_0, true), n = SIZE[json.accessors[p.attributes.COLOR_0].type];
      meshes.push({
        material: same[name] ?? name, key: `${node.name}|${name}`, pos, idx,
        nor: Array.from(accessor(glb, p.attributes.NORMAL), (v) => Math.round(v * 1e4) / 1e4), col: Array.from({ length: pos.length / 3 }, (_, k) => Math.round(c[k * n] * 1e4) / 1e4),
      });
    }
  }
  if (!meshes.length || !curbs) throw new Error('k16.glb: no ground of the site');
  const meta = JSON.parse(readFileSync(join(ROOT, 'web', 'public', 'k16_meta.json'), 'utf8'));
  writeFileSync(join(OUT, 'g_site.json'), JSON.stringify({
    version: 'site', tile: { x0, z0, size: x1 - x0, depth: z1 - z0 }, meshes, houses: {}, trees: meta.trees.list, inst: {}, rails: [], decks: [], curbs: [], curb_mesh: curbs,
  }));
  console.log(`site: ${meshes.length} meshes, ${meshes.reduce((n, m) => n + m.idx.length / 3, 0)} triangles, ${curbs.idx.length / 3} of its curbs`);
}

const args = process.argv.slice(2);
if (args[0] === 'site') {
  mkdirSync(OUT, { recursive: true });
  site();
  process.exit(0);
}
const force = args.includes('--force'), withWater = args.includes('--water');
const tiles = args.filter((a) => !a.startsWith('--')).flatMap((a) => a.split(';')).filter(Boolean).map((a) => a.split(',').map(Number));
if (!tiles.length || tiles.some((t) => t.length !== 2 || t.some(Number.isNaN))) {
  console.error('usage: bun tools/town_ground.mjs [--force] i,j [i,j ...]');
  process.exit(2);
}
mkdirSync(OUT, { recursive: true });
for (const [i, j] of tiles) {
  const src = join(OUT, `t_${i}_${j}.glb`), dst = join(OUT, `g_${i}_${j}.json`);
  const more = (bytes) => { if (withWater) writeFileSync(join(OUT, `s_${i}_${j}.json`), JSON.stringify(waters(parse(bytes)))); };
  if (!force && existsSync(dst) && existsSync(src)) {
    const old = JSON.parse(readFileSync(dst, 'utf8'));
    if (old.version === META.version && old.curbs && old.curb_mesh !== undefined) {
      more(readFileSync(src));
      console.log(`tile ${i} ${j}: up to date`);
      continue;
    }
  }
  const url = `${HOST}/${META.version}/t_${i}_${j}.glb`;
  const res = await fetch(url);
  if (!res.ok) throw new Error(`${url}: ${res.status}`);
  const bytes = new Uint8Array(await res.arrayBuffer());
  const g = extract(parse(bytes), i, j);
  const { x0, z0, size } = g.tile, beyond = (c, k) => Math.max(x0 - c[k], c[k] - x0 - size, z0 - c[k + 2], c[k + 2] - z0 - size);
  const own = g.curbs.slice();
  for (const [a, b] of [[-1, 0], [1, 0], [0, -1], [0, 1]]) {
    const gap = (c, k) => (a ? (a < 0 ? c[k] - x0 : x0 + size - c[k]) : b < 0 ? c[k + 2] - z0 : z0 + size - c[k + 2]);
    if (!own.some((c) => gap(c, 0) < 4 || gap(c, 3) < 4)) continue;
    const r = await fetch(`${HOST}/${META.version}/t_${i + a}_${j + b}.glb`);
    if (r.status === 404) continue;                // the edge of the territory
    if (!r.ok) throw new Error(`${r.url}: ${r.status}`);
    g.curbs.push(...curbsOf(parse(new Uint8Array(await r.arrayBuffer()))).filter((c) => Math.min(beyond(c, 0), beyond(c, 3)) < 4));
  }
  if (!g.meshes.length) throw new Error(`tile ${i} ${j}: no ground mesh`);
  writeFileSync(src, bytes);
  writeFileSync(dst, JSON.stringify(g));
  more(bytes);
  console.log(`tile ${i} ${j}: ${g.meshes.map((m) => `${m.material} ${m.idx.length / 3}`).join(', ')} triangles, ${g.trees.length} trees, ${g.curbs.length} parts of curbs, ${Object.keys(g.houses).length} houses`);
}
