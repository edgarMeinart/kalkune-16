// Run with node --test test/octree.test.mjs from web/. Compare candidate order as well as positions:
// Three.js resolves contacts sequentially, so a different order can move the player.
import assert from 'node:assert/strict';
import test from 'node:test';
import { Box3, Ray, Sphere, Triangle, Vector3 } from 'three';
import { Capsule } from 'three/addons/math/Capsule.js';
import { Octree } from 'three/addons/math/Octree.js';
import { CubeOctree } from '../src/octree.js';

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
