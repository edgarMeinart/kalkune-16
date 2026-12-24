// Run with node --test test/octree.test.mjs from web/. Compare candidate order as well as positions:
// Three.js resolves contacts sequentially, so a different order can move the player.
import assert from 'node:assert/strict';
import test from 'node:test';
import { Box3, Ray, Sphere, Triangle, Vector3 } from 'three';
import { Capsule } from 'three/addons/math/Capsule.js';
import { Octree } from 'three/addons/math/Octree.js';
import { CubeOctree } from '../src/octree.js';
import { buildTree } from '../src/octreeCore.js';

test('collision queries preserve the order and identity of three.js triangles', () => {
  const tree = new CubeOctree(), old = new Octree();
  const v = (x, y, z) => new Vector3(x, y, z);
  const a = v(-4, 0, -4), b = v(-4, 0, 4), c = v(4, 0, 4), d = v(4, 0, -4);
  // Large triangles hit many leaves and force buffer growth. Include coincident but distinct faces.
  for (let i = 0; i < 10; i++) {
    for (const t of [new Triangle(a, b, c), new Triangle(c, d, a)]) {
      old.addTriangle(t);
      tree.addTriangle(t);
    }
  }
  tree.build();
  old.box = tree.box.clone();
  old.maxLevel = tree.maxLevel;
  old.split(0);
  tree.stamp = 0xfffffffe;     // force the per-query mark to wrap
  for (const x of [-4, -0.5, 0, 0.5, 4, 5]) {
    const p = v(x, 0, 0);
    for (const [kind, shape] of [
      ['Capsule', new Capsule(p, v(x, 1, 0), 0.3)],
      ['Sphere', new Sphere(p, 0.5)],
      ['Ray', new Ray(v(x, 1, 0), v(0, -1, 0))],
      ['Box', new Box3().setFromCenterAndSize(p, v(1, 1, 1))],
    ]) {
      const expected = [], actual = [], query = 'get' + kind + 'Triangles';
      old[query](shape, expected);
      tree[query](shape, actual);
      assert.equal(actual.length, expected.length);
      for (let i = 0; i < expected.length; i++) assert.equal(actual[i], expected[i]);
      tree[query](shape, actual);
      assert.equal(actual.length, expected.length);
    }
  }
  tree.clear();
  const out = [];
  tree.getBoxTriangles(old.box, out);
  assert.equal(out.length, 0);
});

// The leaves of three.js in the order of its children, with the numbers of the triangles.
function flat(tree, ids) {
  const nodes = [], refs = [];
  const walk = (node) => node.subTrees.forEach((sub) => {
    const s = sub.box.min, p = node.box.min;
    const octant = (s.x > p.x ? 4 : 0) | (s.y > p.y ? 2 : 0) | (s.z > p.z ? 1 : 0), k = nodes.length;
    if (sub.subTrees.length) {
      nodes.push(octant, 0);
      walk(sub);
      nodes[k + 1] = nodes.length;
    } else {
      nodes.push((sub.triangles.length << 3) | octant, refs.length);
      for (const t of sub.triangles) refs.push(ids.get(t));
    }
  });
  walk(tree);
  return { nodes, refs };
}

test('the tree of the worker has the nodes and the triangle order of three.js', () => {
  let seed = 7;
  const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
  const old = new Octree(), ids = new Map(), verts = [];
  for (let i = 0; i < 1500; i++) {
    const at = new Vector3(rnd() * 14, rnd() * 5, rnd() * 9), size = i % 20 ? 0.8 : 9;
    const [a, b, c] = [0, 1, 2].map(() => new Vector3(rnd() - 0.5, rnd() - 0.5, i % 3 ? rnd() - 0.5 : 0).multiplyScalar(size).add(at));
    const t = new Triangle(a, b, c);
    ids.set(t, i);
    old.addTriangle(t);
    verts.push(...a.toArray(), ...b.toArray(), ...c.toArray());
  }
  const { min, max } = old.bounds;
  const tree = buildTree(new Float64Array(verts), [...min.toArray(), ...max.toArray()], old.trianglesPerLeaf);
  old.box = new Box3(new Vector3().fromArray(tree.box), new Vector3().fromArray(tree.box, 3));
  old.maxLevel = tree.maxLevel;
  old.split(0);
  const expected = flat(old, ids);
  assert.ok(expected.nodes.length > 200);
  assert.deepEqual([...tree.nodes], expected.nodes);
  assert.deepEqual([...tree.refs], expected.refs);
});
