import assert from 'node:assert/strict';
import test from 'node:test';
import * as THREE from 'three';
import { createWindows } from '../src/windows.js';

// One pane in the plane z = 0, its sill 0.93 m over a floor at y = 0; the player stands at z > 0 and looks along -z.
const PANE = { town: false, i: 3, c: new THREE.Vector3(5, 1.57, 0), u: new THREE.Vector3(1, 0, 0), n: new THREE.Vector3(0, 0, 1), w: 0.56, h: 1.28 };
const FREE = { rayDistance: (ray, max) => max, capsuleIntersect: () => null, sdf: () => 1 };
function setup(world = {}, pane = {}) {
  const p = { ...PANE, ...pane };
  return createWindows({ glass: { near: (at, r, out) => out.push(p) }, detail: () => null, world: { ...FREE, ...world }, radius: 0.3, height: 0.88 });
}
const at = (x, y, z) => new THREE.Vector3(x, y, z);

test('a window works from both sides, and the player comes out on the other one', () => {
  const inside = setup().find(at(5, 0, 0.7), 0);
  assert.ok(inside.rest);
  assert.ok(inside.land.z < -0.5 && Math.abs(inside.land.feet - 0.97) < 1e-9);
  assert.ok(setup().find(at(5, 0, -0.7), Math.PI).land.z > 0.5);
});

test('no window: the back to it, too far, beside it, a sill too high, a pane too small', () => {
  assert.equal(setup().find(at(5, 0, 0.7), Math.PI), null);
  assert.equal(setup().find(at(5, 0, 1.3), 0), null);
  assert.equal(setup().find(at(5.6, 0, 0.7), 0), null);
  assert.equal(setup().find(at(5, -1, 0.7), 0), null);
  assert.equal(setup({}, { h: 0.48 }).find(at(5, 0, 0.7), 0), null);
});

test('an obstacle in the opening stops both; a wall behind it stops the jump only', () => {
  assert.equal(setup({ rayDistance: () => 0.4 }).find(at(5, 0, 0.7), 0), null);
  const walled = setup({ capsuleIntersect: () => ({ depth: 0.1 }) }).find(at(5, 0, 0.7), 0);
  assert.deepEqual([walled.rest, walled.land], [true, null]);
});

test('a bar of the frame stops nobody, and the way goes beside it', () => {
  // a mullion in the glass, 4 cm wide, at the middle of a pane of 1.2 m
  const bar = (ray, max) => (Math.abs(ray.origin.x - 5) < 0.02 ? Math.min(max, Math.abs(ray.origin.z) - 0.02) : max);
  const w = setup({ rayDistance: bar }, { w: 1.2 }).find(at(5, 0, 0.7), 0);
  assert.ok(w.rest);
  assert.ok(Math.abs(w.land.x - 5) > 0.1);
});

test('a window that a blast took with its wall is no window', () => {
  assert.equal(setup({ sdf: () => -0.2 }).find(at(5, 0, 0.7), 0), null);
});

test('the player beside the middle goes through inside the frame', () => {
  const w = setup({}, { w: 1.2 }).find(at(5.7, 0, 0.7), 0);
  assert.ok(Math.abs(w.land.x - 5.35) < 1e-9);
});
