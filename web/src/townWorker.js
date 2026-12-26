// The tiles of the territory off the main thread (town.js): a tile GLB (tools/pack_town.sh: meshopt buffers, no
// textures, no quantization) is fetched, decoded and turned into typed arrays: the meshes, the collision columns,
// the height field, the instance matrices of the parts (fence panels and pillars, sleepers, poles, signs, barriers)
// and the trees. The main thread only makes the BufferGeometry objects from the arrays (town.js integrates one tile
// a frame).
import { MeshoptDecoder } from 'three/addons/libs/meshopt_decoder.module.js';
import { ownWalls, thingMeshes, thingsOf } from './thingKinds.js';
import OFF from './townOff.json';            // posts of the tiles that stand on a carriageway (tools/base_things.py)
import { trisOf } from './cuts.js';
import { borderOf, onBorder } from './border.js';
import { cityOwns, fenceInRiver, hidesCity, nearCity, onBridge, withoutCity } from './citySide.js';

const GLB_MAGIC = 0x46546c67, CHUNK_JSON = 0x4e4f534a, CHUNK_BIN = 0x004e4942;
const COMPONENT = { 5120: Int8Array, 5121: Uint8Array, 5122: Int16Array, 5123: Uint16Array, 5125: Uint32Array, 5126: Float32Array };
const SIZE = { SCALAR: 1, VEC2: 2, VEC3: 3, VEC4: 4, MAT4: 16 };
const COLS = 32;                 // collision columns across a tile
const HF_N = 129;                // height field nodes across a tile (2 m)
const PANEL = 2.5, PANEL_H = 2.0, PANEL_T = 0.12, SLEEPER = 0.6;
const KEEP = 1024, PART = 1023, KEEP_BIT = 1 << 19;      // `_FEATURE_ID_1` of the detail files; as in detail.js
const GROUND = /^solid__W_\d+_\d+_ground$/;
const STALL_MS = 15000;
const cancelled = new Set();

/** The JSON and the binary chunk of a GLB. */
function parseGlb(buf) {
  const dv = new DataView(buf);
  if (dv.getUint32(0, true) !== GLB_MAGIC) throw new Error('not a GLB');
  let off = 12, json = null, bin = null;
  while (off < buf.byteLength) {
    const len = dv.getUint32(off, true), type = dv.getUint32(off + 4, true);
    const data = new Uint8Array(buf, off + 8, len);
    if (type === CHUNK_JSON) json = JSON.parse(new TextDecoder().decode(data));
    else if (type === CHUNK_BIN) bin = data;
    off += 8 + len;
  }
  return { json, bin };
}

/** The bytes of each bufferView (meshopt-compressed views decoded). */
async function bufferViews(json, bin) {
  await MeshoptDecoder.ready;
  const buffers = json.buffers.map((b) => (b.uri ? null : bin));      // a GLB has one binary chunk; fallback buffers are empty
  return (json.bufferViews ?? []).map((bv) => {
    const ext = bv.extensions?.EXT_meshopt_compression;
    if (ext) {
      const src = buffers[ext.buffer];
      const out = new Uint8Array(ext.count * ext.byteStride);
      MeshoptDecoder.decodeGltfBuffer(out, ext.count, ext.byteStride, new Uint8Array(src.buffer, src.byteOffset + (ext.byteOffset ?? 0), ext.byteLength), ext.mode, ext.filter);
      return { data: out, stride: ext.byteStride };
    }
    const src = buffers[bv.buffer];
    return { data: new Uint8Array(src.buffer, src.byteOffset + (bv.byteOffset ?? 0), bv.byteLength), stride: bv.byteStride ?? 0 };
  });
}

/** A typed array of an accessor (de-interleaved when the view has a stride). */
function accessor(json, views, index) {
  const a = json.accessors[index];
  const T = COMPONENT[a.componentType], n = SIZE[a.type];
  const out = new T(a.count * n);
  if (a.bufferView === undefined) return out;
  const v = views[a.bufferView];
  const elem = n * T.BYTES_PER_ELEMENT;
  const stride = v.stride || elem;
  const base = v.data.byteOffset + (a.byteOffset ?? 0);
  if (stride === elem && base % T.BYTES_PER_ELEMENT === 0) {
    out.set(new T(v.data.buffer, base, a.count * n));
    return out;
  }
  const dv = new DataView(v.data.buffer);
  const get = { 5120: 'getInt8', 5121: 'getUint8', 5122: 'getInt16', 5123: 'getUint16', 5125: 'getUint32', 5126: 'getFloat32' }[a.componentType];
  for (let i = 0; i < a.count; i++) for (let k = 0; k < n; k++) out[i * n + k] = dv[get](base + i * stride + k * T.BYTES_PER_ELEMENT, true);
  return out;
}

/** The world matrix (column-major 16) of a node from its TRS (the tiles export identity: still applied). */
function nodeMatrix(node) {
  if (node.matrix) return Float64Array.from(node.matrix);
  const [tx, ty, tz] = node.translation ?? [0, 0, 0];
  const [qx, qy, qz, qw] = node.rotation ?? [0, 0, 0, 1];
  const [sx, sy, sz] = node.scale ?? [1, 1, 1];
  const xx = qx * qx, yy = qy * qy, zz = qz * qz, xy = qx * qy, xz = qx * qz, yz = qy * qz, wx = qw * qx, wy = qw * qy, wz = qw * qz;
  return Float64Array.of(
    (1 - 2 * (yy + zz)) * sx, 2 * (xy + wz) * sx, 2 * (xz - wy) * sx, 0,
    2 * (xy - wz) * sy, (1 - 2 * (xx + zz)) * sy, 2 * (yz + wx) * sy, 0,
    2 * (xz + wy) * sz, 2 * (yz - wx) * sz, (1 - 2 * (xx + yy)) * sz, 0,
    tx, ty, tz, 1);
}
const isIdentity = (m) => m[0] === 1 && m[5] === 1 && m[10] === 1 && m[12] === 0 && m[13] === 0 && m[14] === 0 && m[1] === 0 && m[2] === 0 && m[4] === 0 && m[6] === 0 && m[8] === 0 && m[9] === 0;

function transform(pos, nor, m) {
  for (let i = 0; i < pos.length; i += 3) {
    const x = pos[i], y = pos[i + 1], z = pos[i + 2];
    pos[i] = m[0] * x + m[4] * y + m[8] * z + m[12];
    pos[i + 1] = m[1] * x + m[5] * y + m[9] * z + m[13];
    pos[i + 2] = m[2] * x + m[6] * y + m[10] * z + m[14];
    if (nor) {
      const nx = nor[i], ny = nor[i + 1], nz = nor[i + 2];
      let ox = m[0] * nx + m[4] * ny + m[8] * nz, oy = m[1] * nx + m[5] * ny + m[9] * nz, oz = m[2] * nx + m[6] * ny + m[10] * nz;
      const l = Math.hypot(ox, oy, oz) || 1;
      nor[i] = ox / l; nor[i + 1] = oy / l; nor[i + 2] = oz / l;
    }
  }
}

/** The meshes of a tile GLB: one entry per primitive, with the node name and the material name. */
async function readTile(buf) {
  const { json, bin } = parseGlb(buf);
  const views = await bufferViews(json, bin);
  const meshes = [];
  let extras = null, detail = null, water = null;
  const visit = (ni, parent) => {
    const node = json.nodes[ni];
    let m = nodeMatrix(node);
    if (parent) m = mul(parent, m);
    if (node.name === 'town_extras') extras = JSON.parse(node.extras?.json ?? '{}');
    if (node.name === 'detail_extras') detail = JSON.parse(node.extras?.json ?? '{}');
    if (node.name === 'water_extras') water = JSON.parse(node.extras?.json ?? '{}');
    if (node.mesh !== undefined) {
      for (const prim of json.meshes[node.mesh].primitives) {
        const at = prim.attributes;
        const pos = accessor(json, views, at.POSITION);
        const nor = at.NORMAL !== undefined ? accessor(json, views, at.NORMAL) : null;
        if (!isIdentity(m)) transform(pos, nor, m);
        const f32 = (a) => (a === undefined ? null : Float32Array.from(accessor(json, views, a)));
        let idx = prim.indices !== undefined ? accessor(json, views, prim.indices) : null;
        if (!idx) { idx = new Uint32Array(pos.length / 3); for (let i = 0; i < idx.length; i++) idx[i] = i; }
        else if (!(idx instanceof Uint32Array)) idx = Uint32Array.from(idx);
        let col = null;
        if (at.COLOR_0 !== undefined) {
          const c = accessor(json, views, at.COLOR_0);
          const n = json.accessors[at.COLOR_0], k = SIZE[n.type];
          const scale = c instanceof Uint8Array ? 1 / 255 : c instanceof Uint16Array ? 1 / 65535 : 1;
          col = new Float32Array((c.length / k) * 3);
          for (let i = 0; i < c.length / k; i++) for (let q = 0; q < 3; q++) col[i * 3 + q] = c[i * k + q] * scale;
        }
        meshes.push({
          name: node.name, material: json.materials?.[prim.material]?.name ?? '',
          pos, nor, uv: f32(at.TEXCOORD_0), uv1: f32(at.TEXCOORD_1), uv2: f32(at.TEXCOORD_2), col,
          fid: f32(at._FEATURE_ID_0), fid1: f32(at._FEATURE_ID_1), idx,
        });
      }
    }
    for (const c of node.children ?? []) visit(c, m);
  };
  for (const ni of json.scenes?.[json.scene ?? 0]?.nodes ?? []) visit(ni, null);
  return { meshes, extras: extras ?? {}, detail, water };
}

function mul(a, b) {
  const o = new Float64Array(16);
  for (let c = 0; c < 4; c++) for (let r = 0; r < 4; r++) {
    o[c * 4 + r] = a[r] * b[c * 4] + a[4 + r] * b[c * 4 + 1] + a[8 + r] * b[c * 4 + 2] + a[12 + r] * b[c * 4 + 3];
  }
  return o;
}

/** A matrix (column-major) of a part at (x, y, z) turned by `yaw` about y (three.js rotation.y), scaled `sx` along x. */
function place(out, o, x, y, z, yaw, sx = 1) {
  const c = Math.cos(yaw), s = Math.sin(yaw);
  out[o] = c * sx; out[o + 1] = 0; out[o + 2] = -s * sx; out[o + 3] = 0;
  out[o + 4] = 0; out[o + 5] = 1; out[o + 6] = 0; out[o + 7] = 0;
  out[o + 8] = s; out[o + 9] = 0; out[o + 10] = c; out[o + 11] = 0;
  out[o + 12] = x; out[o + 13] = y; out[o + 14] = z; out[o + 15] = 1;
}

/** The height field of the tile from the ground mesh (NaN where no ground face is: the site rectangle). */
function heightField(meshes, tile) {
  const hf = new Float32Array(HF_N * HF_N).fill(NaN);
  const ground = meshes.filter((m) => GROUND.test(m.name) || m.name.startsWith('solid__wt_'));      // with the beds of the waters
  if (!ground.length) return hf;
  const cell = tile.size / (HF_N - 1);          // the nodes 2 m apart, the last one on the far edge (hfAt, terrain.addGrid)
  const { x0, z0, size } = tile;
  // the ground triangles by 8 m column
  const colOf = (x, z) => Math.min(COLS - 1, Math.max(0, Math.floor((x - x0) / size * COLS))) * COLS + Math.min(COLS - 1, Math.max(0, Math.floor((z - z0) / size * COLS)));
  const cols = new Map();
  for (const m of ground) {
    const { pos, idx } = m;
    for (let t = 0; t < idx.length; t += 3) {
      const a = idx[t] * 3, b = idx[t + 1] * 3, c = idx[t + 2] * 3;
      const xa = pos[a], za = pos[a + 2], xb = pos[b], zb = pos[b + 2], xc = pos[c], zc = pos[c + 2];
      const i0 = Math.floor((Math.min(xa, xb, xc) - x0) / size * COLS), i1 = Math.floor((Math.max(xa, xb, xc) - x0) / size * COLS);
      const k0 = Math.floor((Math.min(za, zb, zc) - z0) / size * COLS), k1 = Math.floor((Math.max(za, zb, zc) - z0) / size * COLS);
      for (let i = Math.max(0, i0); i <= Math.min(COLS - 1, i1); i++) for (let k = Math.max(0, k0); k <= Math.min(COLS - 1, k1); k++) {
        const key = i * COLS + k;
        let l = cols.get(key);
        if (!l) cols.set(key, l = []);
        l.push(m, t);
      }
    }
  }
  const eps = 1e-6;
  for (let kz = 0; kz < HF_N; kz++) {
    const z = z0 + Math.min(kz * cell, size - 0.001);
    for (let ix = 0; ix < HF_N; ix++) {
      const x = x0 + Math.min(ix * cell, size - 0.001);
      const l = cols.get(colOf(x, z));
      if (!l) continue;
      for (let q = 0; q < l.length; q += 2) {
        const m = l[q], t = l[q + 1], pos = m.pos, idx = m.idx;
        const a = idx[t] * 3, b = idx[t + 1] * 3, c = idx[t + 2] * 3;
        const xa = pos[a], za = pos[a + 2], xb = pos[b], zb = pos[b + 2], xc = pos[c], zc = pos[c + 2];
        const d = (zb - zc) * (xa - xc) + (xc - xb) * (za - zc);
        if (Math.abs(d) < 1e-12) continue;
        const l0 = ((zb - zc) * (x - xc) + (xc - xb) * (z - zc)) / d;
        const l1 = ((zc - za) * (x - xc) + (xa - xc) * (z - zc)) / d;
        const l2 = 1 - l0 - l1;
        if (l0 < -eps || l1 < -eps || l2 < -eps) continue;
        hf[kz * HF_N + ix] = l0 * pos[a + 1] + l1 * pos[b + 1] + l2 * pos[c + 1];
        break;
      }
    }
  }
  return hf;
}

function hfAt(hf, tile, x, z) {
  const cell = tile.size / (HF_N - 1);
  const fx = Math.min(HF_N - 1.000001, Math.max(0, (x - tile.x0) / cell)), fz = Math.min(HF_N - 1.000001, Math.max(0, (z - tile.z0) / cell));
  const i = Math.floor(fx), k = Math.floor(fz), tx = fx - i, tz = fz - k, a = k * HF_N + i;
  const v = (hf[a] * (1 - tx) + hf[a + 1] * tx) * (1 - tz) + (hf[a + HF_N] * (1 - tx) + hf[a + HF_N + 1] * tx) * tz;
  if (v === v) return v;
  // a node inside the site rectangle: the nearest node with a value
  for (const q of [a, a + 1, a + HF_N, a + HF_N + 1]) if (hf[q] === hf[q]) return hf[q];
  return 0;
}

/** The instances of the parts of a tile from its extras: Float32Array(n × 16) per part, and the fence boxes. */
function instances(extras, hf, tile) {
  const out = { fence_panel: [], fence_pillar: [], sleeper: [], pole: [], sign: [], barrier: [] };
  const boxes = [];          // the collision of the fence: [x, y, z, yaw, len]
  for (const f of extras.fence ?? []) {
    const [ax, az] = f.a, [bx, bz] = f.b;
    const L = Math.hypot(bx - ax, bz - az);
    if (L < 1e-3) continue;
    const ux = (bx - ax) / L, uz = (bz - az) / L;
    const yaw = Math.atan2(-uz, ux);
    const first = (PANEL - (f.s0 % PANEL) + PANEL) % PANEL;      // the first panel joint after a
    let s = first === PANEL ? 0 : first;
    if (f.s0 === 0) s = 0;
    const pillarAt = (sp) => {
      const px = ax + ux * sp, pz = az + uz * sp;
      out.fence_pillar.push(px, hfAt(hf, tile, px, pz) - 0.1, pz, yaw, 1);
    };
    while (s < L - 1e-6) {
      let len = PANEL;
      if (f.end && s + PANEL > L) len = L - s;          // the last panel of a polygon edge
      if (len < 0.4) break;
      const cx = ax + ux * (s + len / 2), cz = az + uz * (s + len / 2);
      const y = hfAt(hf, tile, cx, cz) - 0.1;
      out.fence_panel.push(ax + ux * s, y, az + uz * s, yaw, len / PANEL);
      boxes.push(cx, y, cz, yaw, len);
      pillarAt(s);
      if (f.end && s + len >= L - 1e-6) pillarAt(L);
      s += len;
    }
  }
  for (const r of extras.rails ?? []) {
    const pts = r.pts;
    let s = 0, next = (SLEEPER - (r.s0 % SLEEPER) + SLEEPER) % SLEEPER;
    for (let i = 0; i + 1 < pts.length; i++) {
      const [ax, az] = pts[i], [bx, bz] = pts[i + 1];
      const L = Math.hypot(bx - ax, bz - az);
      if (L < 1e-6) continue;
      const ux = (bx - ax) / L, uz = (bz - az) / L;
      const yaw = Math.atan2(-uz, ux);               // the long side of the sleeper (local z) across the track
      while (next <= s + L) {
        const t = next - s;
        const px = ax + ux * t, pz = az + uz * t;
        out.sleeper.push(px, hfAt(hf, tile, px, pz) - 0.06, pz, yaw, 1);      // its top 2 cm over the foot of the rails
        next += SLEEPER;
      }
      s += L;
    }
  }
  for (const [k, rows] of Object.entries(extras.inst ?? {})) {
    if (!out[k]) continue;
    for (const [x, y, z, yaw] of rows) out[k].push(x, y, z, yaw, 1);
  }
  const mats = {};
  for (const [k, rows] of Object.entries(out)) {
    const n = rows.length / 5;
    const m = new Float32Array(n * 16);
    for (let i = 0; i < n; i++) place(m, i * 16, rows[i * 5], rows[i * 5 + 1], rows[i * 5 + 2], rows[i * 5 + 3], rows[i * 5 + 4]);
    mats[k] = m;
  }
  return { mats, boxes };
}

/** A collision mesh of the fence panels: 12 triangles per panel box. */
function fenceMesh(boxes) {
  const n = boxes.length / 5;
  const pos = new Float32Array(n * 8 * 3), idx = new Uint32Array(n * 36);
  const faces = [0, 1, 2, 0, 2, 3, 4, 6, 5, 4, 7, 6, 0, 4, 5, 0, 5, 1, 1, 5, 6, 1, 6, 2, 2, 6, 7, 2, 7, 3, 3, 7, 4, 3, 4, 0];
  for (let i = 0; i < n; i++) {
    const [cx, y, cz, yaw, len] = [boxes[i * 5], boxes[i * 5 + 1], boxes[i * 5 + 2], boxes[i * 5 + 3], boxes[i * 5 + 4]];
    const c = Math.cos(yaw), s = Math.sin(yaw);
    const ux = c, uz = -s, vx = s, vz = c;       // local x and z in the game frame
    let q = 0;
    for (const h of [0, PANEL_H + 0.35]) for (const [a, b] of [[-len / 2, -PANEL_T / 2], [len / 2, -PANEL_T / 2], [len / 2, PANEL_T / 2], [-len / 2, PANEL_T / 2]]) {
      pos[(i * 8 + q) * 3] = cx + ux * a + vx * b;
      pos[(i * 8 + q) * 3 + 1] = y - 0.3 + h;
      pos[(i * 8 + q) * 3 + 2] = cz + uz * a + vz * b;
      q++;
    }
    for (let f = 0; f < 36; f++) idx[i * 36 + f] = i * 8 + faces[f];
  }
  return { name: 'col__fence', material: 'k16_town_fence', pos, nor: null, uv: null, uv1: null, uv2: null, col: null, fid: null, fid1: null, idx };
}

/** The collision columns: the triangles of the solid__, col__ and glass__ meshes by 8 m column of the tile, and the
 * xz box of all of them (a house of the tile can reach into the next tile: townCollide.js selects tiles by this box). */
const col = (v) => Math.min(COLS - 1, Math.max(0, Math.floor(v)));
function collision(meshes, tile) {
  const meshOf = new Uint8Array(meshes.length);
  const counts = new Int32Array(COLS * COLS);
  const { x0, z0, size } = tile;
  const bounds = new Float32Array([Infinity, Infinity, -Infinity, -Infinity]);
  const span = (m, t) => {
    const { pos, idx } = m;
    const a = idx[t] * 3, b = idx[t + 1] * 3, c = idx[t + 2] * 3;
    const xa = pos[a], za = pos[a + 2], xb = pos[b], zb = pos[b + 2], xc = pos[c], zc = pos[c + 2];
    // a triangle beyond the tile (a house that reaches into the next tile) goes into the edge column: both ends clamped
    return [col((Math.min(xa, xb, xc) - x0) / size * COLS), col((Math.max(xa, xb, xc) - x0) / size * COLS),
      col((Math.min(za, zb, zc) - z0) / size * COLS), col((Math.max(za, zb, zc) - z0) / size * COLS)];
  };
  if (meshes.length > 256) throw new Error(`${meshes.length} meshes: a triangle has 8 bits for its mesh`);
  meshes.forEach((m, mi) => {
    // Measure each mesh in game coordinates while the worker has its vertices.
    // Geometry can cross a tile edge. Keep the collision extent independent of
    // the visual meshes (water, paint, etc.).
    let x1 = Infinity, y1 = Infinity, z1 = Infinity, x2 = -Infinity, y2 = -Infinity, z2 = -Infinity;
    for (let v = 0; v < m.pos.length; v += 3) {
      const x = m.pos[v], y = m.pos[v + 1], z = m.pos[v + 2];
      x1 = Math.min(x1, x); y1 = Math.min(y1, y); z1 = Math.min(z1, z);
      x2 = Math.max(x2, x); y2 = Math.max(y2, y); z2 = Math.max(z2, z);
    }
    if (m.pos.length) m.box = [x1, y1, z1, x2, y2, z2];
    if (!/^(solid|col|glass)__/.test(m.name)) return;
    meshOf[mi] = 1;
    bounds[0] = Math.min(bounds[0], x1); bounds[1] = Math.min(bounds[1], z1);
    bounds[2] = Math.max(bounds[2], x2); bounds[3] = Math.max(bounds[3], z2);
    for (let t = 0; t < m.idx.length; t += 3) {
      const [i0, i1, k0, k1] = span(m, t);
      for (let i = i0; i <= i1; i++) for (let k = k0; k <= k1; k++) counts[i * COLS + k]++;
    }
  });
  const cellStart = new Int32Array(COLS * COLS + 1);
  for (let c = 0; c < COLS * COLS; c++) cellStart[c + 1] = cellStart[c] + counts[c];
  const cellTri = new Int32Array(cellStart[COLS * COLS]);
  const fill = new Int32Array(COLS * COLS);
  meshes.forEach((m, mi) => {
    if (!meshOf[mi]) return;
    for (let t = 0; t < m.idx.length; t += 3) {
      const [i0, i1, k0, k1] = span(m, t);
      for (let i = i0; i <= i1; i++) for (let k = k0; k <= k1; k++) {
        const c = i * COLS + k;
        cellTri[cellStart[c] + fill[c]++] = (mi << 24) | (t / 3);
      }
    }
  });
  return { cellStart, cellTri, meshOf, bounds };
}

/** The bytes of a file. A host that sends nothing for STALL_MS is a fault: the load must not keep its place for minutes. */
async function fetchBuffer(url) {
  const stop = new AbortController();
  let timer;
  const alive = () => { clearTimeout(timer); timer = setTimeout(() => stop.abort(new Error(`nothing for ${STALL_MS / 1000} s`)), STALL_MS); };
  try {
    alive();
    const res = await fetch(url, { signal: stop.signal });
    if (!res.ok) throw new Error(`${res.status}`);
    const parts = [];
    let n = 0;
    for (const reader = res.body.getReader(); ;) {
      alive();
      const { done, value } = await reader.read();
      if (done) break;
      parts.push(value);
      n += value.length;
    }
    const out = new Uint8Array(n);
    n = 0;
    for (const p of parts) { out.set(p, n); n += p.length; }
    return out.buffer;
  } catch (e) {
    throw new Error(`${url}: ${e?.message ?? e}`);
  } finally {
    clearTimeout(timer);
  }
}

/** Removes the triangles for which `gone(first index of the triangle)` is true. */
function dropTriangles(m, gone) {
  const { idx } = m;
  let n = 0;
  for (let t = 0; t < idx.length; t += 3) {
    if (gone(t)) continue;
    idx[n++] = idx[t]; idx[n++] = idx[t + 1]; idx[n++] = idx[t + 2];
  }
  if (n < idx.length) m.idx = idx.slice(0, n);
}

/**
 * The numbers of the parts of the detailed houses (detail.js): `_FEATURE_ID_1` = part + 1024 x keep becomes the number
 * in the whole territory (a room, or a pane for the glass) + KEEP_BIT x keep. `bases`: house -> [first room, first pane];
 * the triangles of a house without an entry go.
 */
function numberParts(meshes, bases) {
  for (const m of meshes) {
    if (!m.fid || !m.fid1) continue;
    const k = m.material === 'k16_dt_glass' ? 1 : 0;
    dropTriangles(m, (t) => !bases.has(m.fid[m.idx[t]]));
    let house = -1, base = 0;
    for (let v = 0; v < m.fid1.length; v++) {
      if (m.fid[v] !== house) {
        house = m.fid[v];
        base = bases.get(house)?.[k] ?? 0;
      }
      const f = m.fid1[v];
      m.fid1[v] = base + (f & PART) + (f >= KEEP ? KEEP_BIT : 0);
    }
  }
}

const inBoxes = (boxes, x, z) => boxes.some(([x0, z0, x1, z1]) => x > x0 && x < x1 && z > z0 && z < z1);
const without = (trees, boxes) => (trees && boxes?.length ? trees.filter((r) => !inBoxes(boxes, r[1], r[3])) : trees);

/** The triangles `cuts` ({material: {n, t}}, `n` = the size of the mesh they were made for, `t` = their numbers, or `r` = runs of
 * them: first, count, …) of the ground go. */
function cutGround(meshes, cuts, size) {
  for (const m of meshes) {
    const c = GROUND.test(m.name) ? cuts[m.material] : null;
    if (!c) continue;
    const tris = trisOf(c), at = size.get(m);
    // the numbers are those of the whole mesh: `at` = the first index of each triangle that is left -> its number
    let n = 0;
    const { idx } = m, kept = [];
    for (let t = 0; t < idx.length; t += 3) {
      if (tris.has(at.num[t / 3])) continue;
      kept.push(at.num[t / 3]);
      idx[n++] = idx[t]; idx[n++] = idx[t + 1]; idx[n++] = idx[t + 2];
    }
    m.idx = idx.slice(0, n);
    at.num = kept;
  }
}
const sizes = (meshes) => new Map(meshes.filter((m) => GROUND.test(m.name)).map((m) => [m, { n: m.idx.length, num: Array.from({ length: m.idx.length / 3 }, (_, t) => t) }]));
const fits = (size, cuts) => Object.entries(cuts).every(([mat, c]) => [...size].find(([m]) => m.material === mat)?.[1].n === c.n);

/** The plants of a water ([x, y, z, height, kind, …] of reeds.js) from their 4 x 16 bits (`plants` in detail_water.py). */
function plants(W, tile) {
  const b = Uint8Array.from(atob(W?.d ?? ''), (c) => c.charCodeAt(0)), v = new Uint16Array(b.buffer), out = [];
  for (let k = 0; k < v.length; k += 4) out.push(tile.x0 + v[k] / 100, W.y0 + v[k + 2] / 100, tile.z0 + v[k + 1] / 100, (v[k + 3] >> 2) / 100, v[k + 3] & 3);
  return out;
}

/**
 * Puts the waters into a tile (blender/detail_water.py): the real bed and the running water take the place of the ground
 * triangles `cut`, of the flat water of the base tile (not of the lake) and of the invisible wall on its shores.
 */
function mergeWater(meshes, extras, file, size, msg) {
  const W = file.water ?? {};
  if (!fits(size, W.cut ?? {})) {
    console.warn(`town: the waters of ${msg.i},${msg.j} were made for another ground`);
    return null;
  }
  cutGround(meshes, W.cut ?? {}, size);
  for (let k = meshes.length - 1; k >= 0; k--) {
    const m = meshes[k];
    if (m.name.startsWith('water__') && m.material !== 'k16_lake_water') meshes.splice(k, 1);
    else if (W.shore && m.material === 'k16_town_shore' && m.idx.length === W.shore.n) {
      const tris = new Set(W.shore.t);
      dropTriangles(m, (t) => tris.has(t / 3));
    }
  }
  meshes.push(...file.meshes);
  extras.trees = without(extras.trees, W.clear);
  extras.reeds = [...(extras.reeds ?? []), ...plants(W.reeds, msg.tile)];
  extras.falls = W.falls;
  return { flow: W.flow ?? [] };
}

/**
 * Puts the detail layer into a tile: the placeholder houses `drop` and the trees in `clear` go, the meshes of the
 * detail file come. A new road surface (`solid__rd_*`) replaces the ground triangles `gcut`, but only when the ground is
 * the one it was made for (`ccut`: the same for the curbs of the base). Returns the extras of the detail file.
 */
function mergeDetail(meshes, extras, file, size, msg) {
  const { drop, clear } = msg.detail;
  const gone = new Set(drop);
  for (const m of meshes) if (m.fid) dropTriangles(m, (t) => gone.has(m.fid[m.idx[t]]));
  extras.trees = without(extras.trees, clear);
  const D = file.detail ?? {};
  if (D.trees) extras.trees = [...(extras.trees ?? []), ...D.trees];
  const same = fits(size, D.gcut ?? {});
  if (!same) console.warn(`town: the roads of ${msg.i},${msg.j} were made for another ground`);
  else cutGround(meshes, D.gcut ?? {}, size);
  // the curbs of the base on the measured roads: the new surface has its own
  const curbs = D.ccut && meshes.find((m) => m.name === `solid__W_${msg.i}_${msg.j}_curbs`);
  if (same && curbs && curbs.idx.length === D.ccut.n) {
    const tris = trisOf(D.ccut);
    dropTriangles(curbs, (t) => tris.has(t / 3));
  }
  numberParts(file.meshes, msg.detail.bases);
  for (const m of file.meshes) if (same || !m.name.startsWith('solid__rd_')) meshes.push(m);
  return D;
}

const buffersOf = (meshes, col) => {
  const out = [col.cellStart.buffer, col.cellTri.buffer, col.meshOf.buffer, col.bounds.buffer];
  for (const m of meshes) for (const k of ['pos', 'nor', 'uv', 'uv1', 'uv2', 'col', 'fid', 'fid1', 'thing', 'idx', 'show']) if (m[k]) out.push(m[k].buffer);
  return out;
};

/** One interior of a detailed house (detail.js): its meshes and their collision columns in the square `tile`. */
async function loadChunk(msg) {
  const buf = await fetchBuffer(msg.url);
  if (cancelled.has(msg.id)) return null;
  const { meshes } = await readTile(buf);
  numberParts(meshes, msg.bases);
  const col = collision(meshes, msg.tile);
  return { out: { op: 'chunk', id: msg.id, meshes, col }, transfer: [...new Set(buffersOf(meshes, col))] };
}

/** The instance matrices without those on the bank of the city and on the bridges. */
function keepParts(m, fence) {
  const out = [];
  for (let i = 0; i < m.length; i += 16) {
    const x = m[i + 12], y = m[i + 13], z = m[i + 14];
    if (!cityOwns(x, z) && !onBridge(x, y, z) && !(fence && fenceInRiver(x, y, z))) out.push(...m.subarray(i, i + 16));
  }
  return out.length === m.length ? m : new Float32Array(out);
}

/** What stands at the measured roads of the site (site_roads.glb): its wires, its things and their walls. Its surfaces: siteRoads.js. */
async function loadSite(msg) {
  const { meshes: all, detail } = await readTile(await fetchBuffer(msg.url));
  const lists = [[undefined, undefined], [detail.inst, detail.brk]], things = thingsOf(lists), own = ownWalls(lists);
  const meshes = all.filter((m) => m.material === 'k16_dt_st_wire' || m.name.startsWith('col__st_'));
  for (const m of meshes) if (m.name.startsWith('col__')) dropTriangles(m, (t) => own(m.pos, m.idx[t], m.idx[t + 1], m.idx[t + 2]));
  meshes.push(...thingMeshes(things));
  const col = collision(meshes, msg.tile);
  return { out: { op: 'site', id: msg.id, meshes, col, detail, things }, transfer: [...new Set(buffersOf(meshes, col))] };
}

async function load(msg) {
  const { id, url, tile } = msg;
  // without its detail file a tile shows the placeholder houses, without its waters the flat ones; town.js asks again (`missing`)
  let missing = null;
  const optional = (u, what) => (u ? fetchBuffer(u).then(readTile).catch((e) => { missing = `no ${what}: ${e.message}`; return null; }) : null);
  const [buf, more, wet] = await Promise.all([fetchBuffer(url), optional(msg.detail?.url, 'detail'), optional(msg.water, 'water')]);
  if (cancelled.has(id)) return null;
  const { meshes, extras } = await readTile(buf);
  const off = url.includes(`/${OFF.version}/`) ? OFF.tiles[`${msg.i},${msg.j}`] : null;
  for (const k in off ?? {}) if (extras.inst?.[k]) extras.inst[k] = extras.inst[k].filter((_, n) => !off[k].includes(n));
  for (const k of more?.detail?.icut ?? []) if (extras.inst) delete extras.inst[k];      // the measured poles and signs come with the detail
  const size = sizes(meshes);
  const water = wet && mergeWater(meshes, extras, wet, size, msg);      // before the height field: the bed is the ground there
  const hf = heightField(meshes, tile);
  // the posts and the signs of the other bank go first: a thing (things.js) finds its instance by the number of its row
  if (nearCity([tile.x0, tile.z0])) {
    for (const [k, rows] of Object.entries(extras.inst ?? {})) extras.inst[k] = rows.filter((r) => { const [x, y, z] = r.map(Math.fround); return !cityOwns(x, z) && !onBridge(x, y, z); });      // as keepParts
  }
  extras.fence = borderOf(extras.fence, tile, tile.size);
  const { mats, boxes } = instances(extras, hf, tile);
  const detail = more && mergeDetail(meshes, extras, more, size, msg);      // after the height field: the new roads have holes in the base ground
  if (boxes.length) meshes.push(fenceMesh(boxes));
  if (detail?.inst && nearCity([tile.x0, tile.z0])) {
    for (const [k, rows] of Object.entries(detail.inst)) detail.inst[k] = rows.filter(([x, , z]) => !cityOwns(x, z));      // the city has its own lamps and signs
  }
  // what falls (things.js): the walls of the generator for it go, each thing gets its own
  const lists = [[extras.inst, null], [detail?.inst, detail?.brk]];
  const things = thingsOf(lists), own = ownWalls(lists);
  for (const m of meshes) if (m.name.startsWith('col__st_')) dropTriangles(m, (t) => own(m.pos, m.idx[t], m.idx[t + 1], m.idx[t + 2]));
  meshes.push(...thingMeshes(things));
  const col = collision(meshes, tile);
  // The other bank of the Daugava belongs to the city (city.js): the meshes there stay solid, but are not drawn. The parts
  // go, and so does the wood outside the fence that would stand in the view.
  if (nearCity([tile.x0, tile.z0])) {
    for (const m of meshes) if (!m.name.startsWith('col__')) m.show = withoutCity(m.pos, m.idx);
    for (const [k, m] of Object.entries(mats)) mats[k] = keepParts(m, k.startsWith('fence_'));
    if (extras.trees) extras.trees = extras.trees.filter((r) => !cityOwns(r[1], r[3]) && !hidesCity(r[1], r[3]));
    const R = extras.reeds;                       // five numbers for each plant (`plants`)
    if (R) extras.reeds = R.filter((_, k) => !cityOwns(R[k - k % 5], R[k - k % 5 + 2]));
  }
  if (extras.trees) extras.trees = extras.trees.filter((r) => !onBorder(r[1], r[3], 0.8));
  // [kind, x, y, z, yaw, scale, lean x, lean z, width, height]: the last four only for the measured trees of the yards
  const trees = new Float32Array((extras.trees ?? []).flatMap((r) => (r.length > 6 ? r : [...r, 0, 0, 1, 1])));
  const transfer = [hf.buffer, trees.buffer, ...Object.values(mats).map((m) => m.buffer), ...buffersOf(meshes, col)];
  const out = { op: 'tile', id, i: msg.i, j: msg.j, meshes, col, hf, inst: mats, trees, detail, water, things, missing, extras: { ...extras, trees: undefined } };
  return { out, transfer: [...new Set(transfer)] };
}

self.onmessage = async ({ data }) => {
  if (data.op === 'cancel') { cancelled.add(data.id); return; }
  if (!['load', 'chunk', 'site'].includes(data.op)) return;
  try {
    const r = await { load, chunk: loadChunk, site: loadSite }[data.op](data);
    if (cancelled.has(data.id)) { cancelled.delete(data.id); return; }
    if (r) self.postMessage(r.out, r.transfer);
  } catch (e) {
    if (!cancelled.has(data.id)) self.postMessage({ op: 'error', id: data.id, i: data.i, j: data.j, error: String(e?.message ?? e) });
    cancelled.delete(data.id);
  }
};
