import * as THREE from 'three';
import { Octree } from 'three/addons/math/Octree.js';
import { buildTree } from './octreeCore.js';

function inWorker(verts, bounds, trianglesPerLeaf) {
  return new Promise((resolve, reject) => {
    const worker = new Worker(new URL('./octreeWorker.js', import.meta.url), { type: 'module' });
    const end = (fn) => (x) => { worker.terminate(); fn(x); };
    worker.onmessage = end(({ data }) => resolve(data));
    worker.onerror = end((e) => reject(e.message ?? e));
    worker.onmessageerror = end(reject);
    worker.postMessage({ verts, bounds, trianglesPerLeaf }, [verts.buffer]);
  });
}

/**
 * The collision tree of three.js with cells of one size in all directions.
 *
 * `Octree.build` halves the bounds of all triangles down to 17 levels. The site is 544 x 480 m and 20 m high: its cells
 * are flat (8 mm x 0.3 mm x 7 mm at the last level), each wall is in thousands of them, and the tree of houses 16 and
 * 18 had 5 million cells. Here the bounds are a cube and the last level has cells of about 0.5 m: 0.14 million cells
 * for the 3 houses, with the same time for a capsule and for a ray.
 *
 * The build (octreeCore.js) makes the tree of `Octree.split` (the same child boxes, the same triangles in each leaf in the same order),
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
    const verts = this.vertices();
    return this.take(buildTree(verts, this.extent(), this.trianglesPerLeaf));
  }

  /** `build` in octreeWorker.js; on the main thread when the worker fails. */
  async buildAsync() {
    try {
      return this.take(await inWorker(this.vertices(), this.extent(), this.trianglesPerLeaf));
    } catch (e) {
      console.warn('octree worker', e);
      return this.build();
    }
  }

  extent() {
    const { min, max } = this.bounds;
    return [min.x, min.y, min.z, max.x, max.y, max.z];
  }

  vertices() {
    const tris = this.triangles, out = new Float64Array(tris.length * 9);
    for (let i = 0, o = 0; i < tris.length; i++) {
      const { a, b, c } = tris[i];
      out[o++] = a.x; out[o++] = a.y; out[o++] = a.z;
      out[o++] = b.x; out[o++] = b.y; out[o++] = b.z;
      out[o++] = c.x; out[o++] = c.y; out[o++] = c.z;
    }
    return out;
  }

  take({ nodes, refs, box, maxLevel }) {
    this.nodes = nodes;
    this.refs = refs;
    this.box = new THREE.Box3(new THREE.Vector3().fromArray(box), new THREE.Vector3().fromArray(box, 3));
    this.maxLevel = maxLevel;
    this.boxes = Array.from({ length: maxLevel + 2 }, () => new THREE.Box3());
    this.faces = this.triangles;
    this.triangles = [];
    this.marks = new Uint32Array(this.faces.length);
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
