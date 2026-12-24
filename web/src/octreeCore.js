// The build of the collision tree (octree.js) without three.js: octreeWorker.js runs it off the main thread.

const CELL = 0.6;       // the smallest cell is not larger than this (m)
const EPS = 1e-6;       // margin of the box tests (m); far above the rounding of the exact test

/**
 * The nodes of the tree for the triangles `verts` (9 numbers each: a, b, c), as `CubeOctree` reads them.
 * @param {Float64Array} verts
 * @param {number[]} bounds            x0, y0, z0, x1, y1, z1 of all triangles
 * @param {number} trianglesPerLeaf
 * @returns {{ nodes: Uint32Array, refs: Uint32Array, box: number[], maxLevel: number }}  `box` in the order of `bounds`
 */
export function buildTree(verts, [x0, y0, z0, x1, y1, z1], trianglesPerLeaf) {
  // as Box3.getSize and getCenter: an empty box has the size and the centre 0
  const empty = x1 < x0 || y1 < y0 || z1 < z0;
  const half = (empty ? 0 : Math.max(x1 - x0, y1 - y0, z1 - z0)) / 2 + 0.01;
  const cx = empty ? 0 : (x0 + x1) * 0.5, cy = empty ? 0 : (y0 + y1) * 0.5, cz = empty ? 0 : (z0 + z1) * 0.5;
  const box = [cx - half, cy - half, cz - half, cx + half, cy + half, cz + half];
  const maxLevel = Math.max(0, Math.ceil(Math.log2(2 * half / CELL)) - 1);
  const n = verts.length / 9;
  const boxes = new Float64Array(n * 9);       // x0, x1, y0, y1, z0, z1 and the centre of each triangle
  for (let o = 0; o < verts.length; o += 9) {
    const ax = verts[o], ay = verts[o + 1], az = verts[o + 2], bx = verts[o + 3], by = verts[o + 4], bz = verts[o + 5], cx = verts[o + 6], cy = verts[o + 7], cz = verts[o + 8];
    boxes[o + 6] = (ax + bx + cx) / 3; boxes[o + 7] = (ay + by + cy) / 3; boxes[o + 8] = (az + bz + cz) / 3;
    boxes[o] = Math.min(ax, bx, cx); boxes[o + 1] = Math.max(ax, bx, cx);
    boxes[o + 2] = Math.min(ay, by, cy); boxes[o + 3] = Math.max(ay, by, cy);
    boxes[o + 4] = Math.min(az, bz, cz); boxes[o + 5] = Math.max(az, bz, cz);
  }
  // the lists of the triangle indices on the path from the root to a leaf: each list is not longer than its parent
  const depth = maxLevel + 2;
  const b = {
    verts, bounds: boxes, trianglesPerLeaf, maxLevel, list: new Int32Array(n * depth), member: new Uint8Array(n * depth),
    boxes: Array.from({ length: depth }, () => new Float64Array(48)), path: Array.from({ length: depth }, () => new Float64Array(6)),
    // Reserve close to two nodes and nine leaf references per face for the site. Grow as needed.
    nodes: new Uint32Array(Math.max(32, 4 * n)), refs: new Uint32Array(Math.max(32, 9 * n)), nextNode: 0, nextRef: 0,
  };
  for (let i = 0; i < n; i++) b.list[i] = i;
  splitNode(b, box, 0, n, 0);
  return { nodes: b.nodes.subarray(0, b.nextNode), refs: b.refs.subarray(0, b.nextRef), box, maxLevel };
}

function grow(a, min) {
  const next = new Uint32Array(Math.max(a.length * 2, min));
  next.set(a);
  return next;
}

// The bounds x0..x1, y0..y1, z0..z1 are inside the child box at box[p], with the margin EPS.
function inBox(box, p, x0, x1, y0, y1, z0, z1) {
  return x0 >= box[p] + EPS && x1 <= box[p + 1] - EPS && y0 >= box[p + 2] + EPS && y1 <= box[p + 3] - EPS && z0 >= box[p + 4] + EPS && z1 <= box[p + 5] - EPS;
}

// Octree.split of the box `parent` (min, max) for the triangles b.list[start .. start + n), recursive. The lists of the children follow
// this list in b.list, one child after the other.
function splitNode(b, parent, start, n, level) {
  const { verts, bounds, list, member } = b;
  const hx = (parent[3] - parent[0]) * 0.5, hy = (parent[4] - parent[1]) * 0.5, hz = (parent[5] - parent[2]) * 0.5;
  const box = b.boxes[level];       // x0, x1, y0, y1, z0, z1 of each child
  for (let i = 0; i < 8; i++) {
    // child order of Octree.split: x, then y, then z; box.min = min + v * halfsize, box.max = box.min + halfsize
    const o = i * 6;
    box[o] = parent[0] + (i >> 2) * hx; box[o + 1] = box[o] + hx;
    box[o + 2] = parent[1] + ((i >> 1) & 1) * hy; box[o + 3] = box[o + 2] + hy;
    box[o + 4] = parent[2] + (i & 1) * hz; box[o + 5] = box[o + 4] + hz;
  }
  let c0 = 0, c1 = 0, c2 = 0, c3 = 0, c4 = 0, c5 = 0, c6 = 0, c7 = 0;
  // Octree.split pops the triangles: each child gets them from the last to the first. member[start + m]: bit i = the
  // m-th popped triangle goes to child i.
  for (let m = 0; m < n; m++) {
    const t = list[start + n - 1 - m], o = t * 9;
    const x0 = bounds[o], x1 = bounds[o + 1], y0 = bounds[o + 2], y1 = bounds[o + 3], z0 = bounds[o + 4], z1 = bounds[o + 5];
    const mx = bounds[o + 6], my = bounds[o + 7], mz = bounds[o + 8];
    let bits = 0;
    for (let i = 0; i < 8; i++) {
      const p = i * 6, bx0 = box[p], bx1 = box[p + 1], by0 = box[p + 2], by1 = box[p + 3], bz0 = box[p + 4], bz1 = box[p + 5];
      if (x1 < bx0 - EPS || x0 > bx1 + EPS || y1 < by0 - EPS || y0 > by1 + EPS || z1 < bz0 - EPS || z0 > bz1 + EPS) continue;
      // whole in the box, or its centre in the box (the triangle meets the box), or the exact test
      if (inBox(box, p, x0, x1, y0, y1, z0, z1) || inBox(box, p, mx, mx, my, my, mz, mz) || exact(box, p, verts, o)) bits |= 1 << i;
    }
    member[start + m] = bits;
    c0 += bits & 1; c1 += (bits >> 1) & 1; c2 += (bits >> 2) & 1; c3 += (bits >> 3) & 1;
    c4 += (bits >> 4) & 1; c5 += (bits >> 5) & 1; c6 += (bits >> 6) & 1; c7 += bits >> 7;
  }
  const counts = [c0, c1, c2, c3, c4, c5, c6, c7], next = start + n;
  for (let i = 0; i < 8; i++) {
    const len = counts[i];
    if (len === 0) continue;
    const o = i * 6;
    const k = b.nextNode;
    b.nextNode += 2;
    if (b.nextNode > b.nodes.length) b.nodes = grow(b.nodes, b.nextNode);
    const bit = 1 << i;
    if (len > b.trianglesPerLeaf && level < b.maxLevel) {
      for (let m = 0, j = next; m < n; m++) if (member[start + m] & bit) list[j++] = list[start + n - 1 - m];
      const sub = b.path[level];
      sub[0] = box[o]; sub[1] = box[o + 2]; sub[2] = box[o + 4];
      sub[3] = box[o + 1]; sub[4] = box[o + 3]; sub[5] = box[o + 5];
      splitNode(b, sub, next, len, level + 1);
      b.nodes[k] = i;
      b.nodes[k + 1] = b.nextNode;
    } else {
      b.nodes[k] = (len << 3) | i;
      b.nodes[k + 1] = b.nextRef;
      if (b.nextRef + len > b.refs.length) b.refs = grow(b.refs, b.nextRef + len);
      for (let m = 0; m < n; m++) if (member[start + m] & bit) b.refs[b.nextRef++] = list[start + n - 1 - m];
    }
  }
}

// The exact test of Octree.split (Box3.intersectsTriangle) for the child box at box[p], with the same arithmetic in the
// same order (the same result to the last bit), without its temporary vectors and arrays.
function exact(box, p, v, o) {
  const cx = (box[p] + box[p + 1]) * 0.5, cy = (box[p + 2] + box[p + 3]) * 0.5, cz = (box[p + 4] + box[p + 5]) * 0.5;
  const v0x = v[o] - cx, v0y = v[o + 1] - cy, v0z = v[o + 2] - cz;
  const v1x = v[o + 3] - cx, v1y = v[o + 4] - cy, v1z = v[o + 5] - cz;
  const v2x = v[o + 6] - cx, v2y = v[o + 7] - cy, v2z = v[o + 8] - cz;
  const f0x = v1x - v0x, f0y = v1y - v0y, f0z = v1z - v0z;
  const f1x = v2x - v1x, f1y = v2y - v1y, f1z = v2z - v1z;
  const f2x = v0x - v2x, f2y = v0y - v2y, f2z = v0z - v2z;
  _t[0] = box[p + 1] - cx; _t[1] = box[p + 3] - cy; _t[2] = box[p + 5] - cz;
  _t[3] = v0x; _t[4] = v0y; _t[5] = v0z; _t[6] = v1x; _t[7] = v1y; _t[8] = v1z; _t[9] = v2x; _t[10] = v2y; _t[11] = v2z;
  if (sat(0, -f0z, f0y) || sat(0, -f1z, f1y) || sat(0, -f2z, f2y)
    || sat(f0z, 0, -f0x) || sat(f1z, 0, -f1x) || sat(f2z, 0, -f2x)
    || sat(-f0y, f0x, 0) || sat(-f1y, f1x, 0) || sat(-f2y, f2x, 0)
    || sat(1, 0, 0) || sat(0, 1, 0) || sat(0, 0, 1)) return false;
  // the normal of the triangle: Vector3.crossVectors(f0, f1)
  return !sat(f0y * f1z - f0z * f1y, f0z * f1x - f0x * f1z, f0x * f1y - f0y * f1x);
}

// The half sizes of the box and the corners of the triangle relative to the box centre, for `sat`.
const _t = new Float64Array(12);

// The axis (x, y, z) separates the box and the triangle of _t.
function sat(x, y, z) {
  const t = _t;
  const r = t[0] * Math.abs(x) + t[1] * Math.abs(y) + t[2] * Math.abs(z);
  const p0 = t[3] * x + t[4] * y + t[5] * z, p1 = t[6] * x + t[7] * y + t[8] * z, p2 = t[9] * x + t[10] * y + t[11] * z;
  return Math.max(-Math.max(p0, p1, p2), Math.min(p0, p1, p2)) > r;
}
