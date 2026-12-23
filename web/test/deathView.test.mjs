import assert from 'node:assert/strict';
import test from 'node:test';
import * as THREE from 'three';
import { createFlight } from '../src/deathView.js';

const START = { eye: new THREE.Vector3(10, 7.2, 5), yaw: 3, pitch: 0.2, room: 1, roof: 15.4, total: 5 };
const at = (f, t) => { const v = f.at(t); return { ...v, pos: v.pos.clone() }; };

test('the flight starts in the eyes of the dead player and ends in those of the new one, in colour', () => {
  const f = createFlight(START);
  f.aim([60, -0.9, -20], -3);
  const a = at(f, 0), b = at(f, 5);
  assert.deepEqual([a.pos.toArray(), a.yaw, a.pitch, a.gray], [[10, 7.2, 5], 3, 0.2, 0]);
  assert.ok(b.pos.distanceTo(new THREE.Vector3(60, 0.73, -20)) < 1e-6);
  assert.ok(Math.abs(Math.sin(b.yaw + 3)) < 1e-6 && b.pitch === 0 && b.gray === 0 && b.flash === 0);
  assert.ok(Math.abs(b.yaw - 3) < Math.PI, 'the short way round');
});

test('under a roof the camera never passes the slabs: it cuts from the room to the air over the roof', () => {
  const f = createFlight(START);
  f.aim([60, -0.9, -20], 0);
  for (let t = 0; t < 3.8; t += 0.01) {
    const { pos, flash } = at(f, t);
    assert.ok(pos.y < 7.2 + 1 || pos.y > 15.4, `t ${t}: y ${pos.y}`);
    if (Math.abs(t - 1.3) < 0.02) assert.ok(flash > 0.85, 'the light hides the cut');
  }
});

test('under the sky the way has no jump', () => {
  const f = createFlight({ ...START, room: 6, roof: null });
  f.aim([1500, -0.9, 900], 0);
  let last = at(f, 0).pos;
  for (let t = 0.01; t <= 5; t += 0.01) {
    const { pos } = at(f, t);
    assert.ok(Math.abs(pos.y - last.y) < 5, `t ${t}`);
    last = pos;
  }
});

test('without a place the camera waits over the body, also after the time', () => {
  const v = at(createFlight(START), 9);
  assert.deepEqual([v.pos.x, v.pos.z, v.gray], [10, 5, 1]);
  assert.ok(v.pos.y > 60);
});
