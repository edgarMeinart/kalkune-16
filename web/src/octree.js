import * as THREE from 'three';
import { Octree } from 'three/addons/math/Octree.js';

const CELL = 0.6;       // the smallest cell is not larger than this (m)
const EPS = 1e-6;       // margin of the box tests (m); far above the rounding of the exact test
const _v = new THREE.Vector3();

/**
 * The collision tree of three.js with cells of one size in all directions.
 *
 * `Octree.build` halves the bounds of all triangles down to 17 levels. The site is 544 x 480 m and 20 m high: its cells
 * are flat (8 mm x 0.3 mm x 7 mm at the last level), each wall is in thousands of them, and the tree of houses 16 and
 * 18 had 5 million cells. Here the bounds are a cube and the last level has cells of about 0.5 m: 0.14 million cells
 * for the 3 houses, with the same time for a capsule and for a ray.
 *
 * The build makes the tree of `Octree.split` (the same child boxes, the same triangles in each leaf in the same order),
 * but faster: `Octree.split` runs the exact test (`Box3.intersectsTriangle`) for each triangle and each of the 8
 * children, and copies the triangle arrays at each level (2-3 s for the site, most of it the exact test and garbage).
 * Here the bounds of each triangle decide first: a child that they do not reach gets no test, a child that holds them
 * whole gets the triangle without a test; the exact test has no temporary objects. The inner levels keep typed lists
 * of triangle indices. Children are stored in depth-first order as pairs of integers. A leaf has a range in the
 * triangle index array. A branch has the offset past its descendants. The query reconstructs the exact box of
 * each child from its octant, so inactive nodes need no objects or vectors.
 */
export class CubeOctree extends Octree {
  build() {
    const size = this.bounds.getSize(_v);
    const half = Math.max(size.x, size.y, size.z) / 2 + 0.01;
    this.bounds.getCenter(_v);
    this.box = new THREE.Box3(_v.clone().subScalar(half), _v.clone().addScalar(half));
    this.maxLevel = Math.max(0, Math.ceil(Math.log2(2 * half / CELL)) - 1);
    const tris = this.triangles, n = tris.length;
    const bounds = new Float64Array(n * 9);       // x0, x1, y0, y1, z0, z1 and the centre of each triangle
    for (let i = 0; i < n; i++) {
      const { a, b, c } = tris[i], o = i * 9;
      bounds[o + 6] = (a.x + b.x + c.x) / 3; bounds[o + 7] = (a.y + b.y + c.y) / 3; bounds[o + 8] = (a.z + b.z + c.z) / 3;
      bounds[o] = Math.min(a.x, b.x, c.x); bounds[o + 1] = Math.max(a.x, b.x, c.x);
      bounds[o + 2] = Math.min(a.y, b.y, c.y); bounds[o + 3] = Math.max(a.y, b.y, c.y);
      bounds[o + 4] = Math.min(a.z, b.z, c.z); bounds[o + 5] = Math.max(a.z, b.z, c.z);
    }
    // the lists of the triangle indices on the path from the root to a leaf: each list is not longer than its parent
    const depth = this.maxLevel + 2;
    const b = { tris, bounds, list: new Int32Array(n * depth), member: new Uint8Array(n * depth), boxes: [] };
    for (let i = 0; i < depth; i++) b.boxes.push(new Float64Array(48));
    for (let i = 0; i < n; i++) b.list[i] = i;
    this.triangles = [];
    // Reserve close to two nodes and nine leaf references per face for the site. Grow as needed.
    b.nodes = new Uint32Array(Math.max(32, 4 * n));
    b.refs = new Uint32Array(Math.max(32, 9 * n));
    this.boxes = b.path = Array.from({ length: depth }, () => new THREE.Box3());
    b.nextNode = b.nextRef = 0;
    splitNode(b, this, this.box, 0, n, 0);
    this.nodes = b.nodes.subarray(0, b.nextNode);
    this.refs = b.refs.subarray(0, b.nextRef);
    this.faces = tris;
    this.marks = new Uint32Array(n);
    this.stamp = 0;
    return this;
  }

  clear() {
    this.nodes = this.refs = this.faces = this.boxes = this.marks = null;
    return super.clear();
  }

  // All four three.js queries visit children in the same order. Their shapes each have intersectsBox().
  getRayTriangles(ray, out) { this.gather(ray, out); }
  getSphereTriangles(sphere, out) { this.gather(sphere, out); }
  getCapsuleTriangles(capsule, out) { this.gather(capsule, out); }
  getBoxTriangles(box, out) { this.gather(box, out); }

  gather(shape, out) {
    if (!this.nodes) return;
    if (++this.stamp > 0xffffffff) { this.marks.fill(0); this.stamp = 1; }
    visit(this, shape, out, out.length ? new Set(out) : null, this.box, 0, this.nodes.length, 0);
  }
}

// A triangle can touch many leaves. Mark its index at the first encounter instead of searching the whole
// growing result. A caller that passed a non-empty array keeps its original entries without duplicates.
function visit(tree, shape, out, prefix, parent, start, end, depth) {
  const { nodes, refs, faces, marks, stamp } = tree;
  const { min, max } = parent;
  const hx = (max.x - min.x) * 0.5, hy = (max.y - min.y) * 0.5, hz = (max.z - min.z) * 0.5;
  const box = tree.boxes[depth];
  for (let i = start; i < end;) {
    // The low three bits select the octant. A zero face count marks a branch.
    const code = nodes[i], p = nodes[i + 1], count = code >>> 3;
    i += 2;
    box.min.set(min.x + ((code >> 2) & 1) * hx, min.y + ((code >> 1) & 1) * hy, min.z + (code & 1) * hz);
    box.max.set(box.min.x + hx, box.min.y + hy, box.min.z + hz);
    if (!count) {
      if (shape.intersectsBox(box)) visit(tree, shape, out, prefix, box, i, p, depth + 1);
      i = p;
    } else if (shape.intersectsBox(box)) {
      for (let j = p; j < p + count; j++) {
        const id = refs[j];
        if (marks[id] === stamp) continue;
        marks[id] = stamp;
        if (!prefix?.has(faces[id])) out.push(faces[id]);
      }
    }
  }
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

// Octree.split of `parent` for the triangles b.list[start .. start + n), recursive. The lists of the children follow
// this list in b.list, one child after the other.
function splitNode(b, tree, parent, start, n, level) {
  const { tris, bounds, list, member } = b;
  const { min, max } = parent;
  const hx = (max.x - min.x) * 0.5, hy = (max.y - min.y) * 0.5, hz = (max.z - min.z) * 0.5;
  const box = b.boxes[level];       // x0, x1, y0, y1, z0, z1 of each child
  for (let i = 0; i < 8; i++) {
    // child order of Octree.split: x, then y, then z; box.min = min + v * halfsize, box.max = box.min + halfsize
    const o = i * 6;
    box[o] = min.x + (i >> 2) * hx; box[o + 1] = box[o] + hx;
    box[o + 2] = min.y + ((i >> 1) & 1) * hy; box[o + 3] = box[o + 2] + hy;
    box[o + 4] = min.z + (i & 1) * hz; box[o + 5] = box[o + 4] + hz;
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
      if (inBox(box, p, x0, x1, y0, y1, z0, z1) || inBox(box, p, mx, mx, my, my, mz, mz) || exact(box, p, tris[t])) bits |= 1 << i;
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
    if (len > tree.trianglesPerLeaf && level < tree.maxLevel) {
      for (let m = 0, j = next; m < n; m++) if (member[start + m] & bit) list[j++] = list[start + n - 1 - m];
      const sub = b.path[level];
      sub.min.set(box[o], box[o + 2], box[o + 4]);
      sub.max.set(box[o + 1], box[o + 3], box[o + 5]);
      splitNode(b, tree, sub, next, len, level + 1);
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
function exact(box, p, { a, b, c }) {
  const cx = (box[p] + box[p + 1]) * 0.5, cy = (box[p + 2] + box[p + 3]) * 0.5, cz = (box[p + 4] + box[p + 5]) * 0.5;
  const v0x = a.x - cx, v0y = a.y - cy, v0z = a.z - cz;
  const v1x = b.x - cx, v1y = b.y - cy, v1z = b.z - cz;
  const v2x = c.x - cx, v2y = c.y - cy, v2z = c.z - cz;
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
