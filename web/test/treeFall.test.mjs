import assert from 'node:assert/strict';
import test from 'node:test';
import * as THREE from 'three';
import { createPhysics } from '../src/physics.js';
import { thingId } from '../src/thingKinds.js';
import { blown, createTreeFall, FELLED, FLAT, LEAN_MAX, ram, STEP, strength, trunkPoint } from '../src/treeFall.js';

const CAR = 1100, BTR = 13600, km = (v) => v / 3.6;
const falls = (kind, v, D, a = 0) => ram(kind, kind ? BTR : CAR, km(v), D, a).a === FELLED;

test('the vehicle and the trunk decide: a car stops at a trunk that a BTR breaks', () => {
  assert.ok(falls(0, 5, 0.08) && falls(1, 3, 0.08), 'a young tree');
  assert.ok(!falls(0, 25, 0.25) && falls(1, 5, 0.25), 'a birch');
  assert.ok(!falls(0, 50, 0.4) && falls(1, 20, 0.4), 'a spruce');
  assert.ok(!falls(1, 10, 0.8) && falls(1, 45, 0.7), 'a willow');
  // a BTR that crawls pushes over what its engine can push, and no more
  assert.ok(falls(1, 1, 0.35) && !falls(1, 1, 0.45));
  // the thicker the trunk, the more speed it takes
  const left = [0.1, 0.2, 0.3, 0.4].map((D) => ram(1, BTR, 10, D).left);
  assert.ok(left.every((v, i) => v < 10 && (!i || v < left[i - 1])), `${left}`);
});

test('a tree that holds leans, and falls after some more rams', () => {
  let a = 0, n = 0;
  for (; a < FELLED && n < 9; n++) {
    const next = ram(0, CAR, km(40), 0.3, a);
    assert.ok(next.a > a);
    a = next.a;
  }
  assert.ok(n > 1 && n < 7, `${n} rams`);
});

test('a blast fells thin trunks near it and leans the others', () => {
  assert.equal(blown(5, 1, 0.2), FELLED);
  const far = blown(5, 5, 0.3);
  assert.ok(far > 0 && far < LEAN_MAX);
  assert.equal(blown(5, 7.5, 0.1), 0);
  assert.ok(blown(9, 2, 0.45) > blown(5, 2, 0.45));
  assert.ok(strength(0.4) > 3 * strength(0.2));
});

/** One tree on a flat ground in the real physics; `wall` = a wall at this x. */
async function wood({ D, h = 12, wall = Infinity }) {
  const ground = [new THREE.Triangle(new THREE.Vector3(-200, 0, -200), new THREE.Vector3(0, 0, 400), new THREE.Vector3(200, 0, -200))];
  const physics = await createPhysics({ getBoxTriangles: (box, out) => out.push(...ground) }), none = () => {};
  const t = { id: thingId(0, 0), x: 0, y: 0, z: 0, h, r: D / 2, leanX: 0, leanZ: 0, fall: [0, 0, 0, 1], down: false, hash: 0.5, shown: true };
  const world = { rayDistance: ({ origin: o, direction: d }, max) => Math.min(max, d.y < 0 ? -o.y / d.y : Infinity, d.x > 0 && o.x < wall ? (wall - o.x) / d.x : Infinity) };
  const trees = {
    near: (x, z, r, fn) => { if (Math.hypot(x, z) < r) fn(t); }, get: (id) => (id === t.id ? t : null), recheck: none, conifer: () => false, crown: () => ({ y: 0.6 * h, r: 2 }),
    bend: (_, ...v) => { t.fall = v; }, trunkOver: (_, y, out) => { const f = Math.hypot(t.fall[0], t.fall[1]) || 1, s = Math.max(0, y - t.fall[2]) * Math.tan(Math.min(f, 1.3)) / f; return out.set(t.fall[0] * s, y, t.fall[1] * s); }, thru: () => [],
  };
  const fall = createTreeFall({ scene: new THREE.Scene(), camera: new THREE.Object3D(), renderer: { shadowMap: {} }, trees, physics, world, terrain: { baseY: () => 0 }, fx: { particles: none }, audio: { play: none }, lights: null });
  const cars = [], told = [];
  fall.setCars({ cars, isMine: () => true });
  fall.onLean = (f, v) => told.push([...f, v]);
  const R = physics.RAPIER;
  const step = (s) => {
    for (let i = 0; i < s * 60; i++) {
      for (const C of cars) { const p = C.body.translation(), v = C.body.linvel(); C.pos.set(p.x, p.y, p.z); C.vel.set(v.x, v.y, v.z); physics.ensureStatic(p, 5); }
      physics.step(1 / 60);
      fall.update(1 / 60);
    }
  };
  /** A vehicle at 12 m before the tree drives to +x. */
  const drive = (kind, v, s) => {
    const [mass, half, y] = kind ? [BTR, [3.8, 0.8, 1.45], 1.2] : [CAR, [2.1, 0.5, 0.8], 0.8];
    const body = physics.world.createRigidBody(R.RigidBodyDesc.dynamic().setTranslation(-12, 0.05, 0).setRotation({ x: 0, y: -Math.SQRT1_2, z: 0, w: Math.SQRT1_2 }).setGravityScale(0).setLinvel(v, 0, 0).enabledRotations(false, false, false));
    physics.world.createCollider(R.ColliderDesc.cuboid(half[2], half[1], half[0]).setTranslation(0, y, 0).setMass(mass).setFriction(0).setCollisionGroups(0x0010001f), body);
    body.recomputeMassPropertiesFromColliders();
    cars.push({ c: cars.length, kind, body, pos: new THREE.Vector3(-12, 0, 0), vel: new THREE.Vector3(v, 0, 0), quat: new THREE.Quaternion(0, -Math.SQRT1_2, 0, Math.SQRT1_2) });
    step(s);
    return body;
  };
  return { t, fall, told, physics, drive, step, angle: () => THREE.MathUtils.radToDeg(Math.hypot(t.fall[0], t.fall[1])) };
}

test('a BTR drives over a birch: it falls ahead of it, and the server hears it once', async () => {
  const s = await wood({ D: 0.24 }), body = s.drive(1, 8, 5);
  assert.ok(body.translation().x > 10 && body.linvel().x > 5, 'the BTR goes on');
  assert.equal(s.t.down, true);
  assert.ok(s.angle() > 70 && s.t.fall[0] > 0 && Math.abs(s.t.fall[1]) < 0.1, `it lies in the direction of the way: ${s.t.fall}`);
  assert.deepEqual(s.told.map((f) => f.slice(0, 3)), [[s.t.id, FELLED, 0], [s.t.id, FLAT, 0]], 'it falls, then the wheels press its crown');
});

test('the same birch stops a slow car and leans', async () => {
  const s = await wood({ D: 0.24 }), body = s.drive(0, 6, 4);
  assert.ok(body.translation().x < -1.8, `${body.translation().x}`);
  assert.ok(!s.t.down && s.angle() > 2 && s.angle() < 40, `${s.angle()}`);
});

test('a tree that sways keeps its collider, one that falls loses it', async () => {
  const s = await wood({ D: 0.24 }), seen = new Set(), all = () => { const o = []; s.physics.world.colliders.forEach((c) => { if (c.shape.type === s.physics.RAPIER.ShapeType.Cylinder) o.push(c.handle); }); return o; };
  s.drive(0, 6, 1);
  for (let i = 0; i < 40; i++) { s.step(0.05); for (const h of all()) seen.add(h); assert.equal(all().length, 1); }
  assert.ok(s.angle() > 2 && seen.size === 1, `${seen.size} colliders`);
  s.fall.lean([s.t.id, FELLED, 0, 0], 5);
  assert.equal(all().length, 0);
});

test('a bush bows under a car, comes up again and keeps a part of it; the next car presses it lower', async () => {
  const s = await wood({ D: 0.045, h: 4 }), body = s.drive(0, 6, 2);
  assert.ok(body.linvel().x > 5.9, 'it does not brake the car');
  assert.ok(s.angle() > 55, `under the car: ${s.angle()}`);
  s.step(6);
  const one = s.angle();
  assert.ok(one > 15 && one < 45, `${one}`);
  s.drive(0, 6, 8);
  assert.ok(s.angle() > one + 8, `${s.angle()}`);
});

test('a tree falls against a wall and stays there', async () => {
  const s = await wood({ D: 0.24, wall: 4 });
  s.fall.lean([s.t.id, FELLED, 0, 0], 5);
  s.step(8);
  assert.ok(s.angle() > 15 && s.angle() < 40, `${s.angle()}`);
});

test('a page that comes later sees the trees as they are; a restored map has them upright', async () => {
  const s = await wood({ D: 0.3 });
  s.fall.setServer({ trees: [s.t.id, 10, 16, 20] });
  assert.ok(Math.abs(s.angle() - THREE.MathUtils.radToDeg(10 * STEP)) < 1e-6 && s.t.fall[1] > 0);
  s.fall.lean([s.t.id, 4, 0, 0], 5);
  s.step(1);
  assert.equal(s.fall.state(s.t.id)[0], 10, 'an angle only grows');
  s.fall.set([s.t.id, 0, 0, 0]);
  assert.equal(s.angle(), 0);
  s.fall.setServer({ trees: [s.t.id, FELLED, 0, 0] });
  s.fall.reset();
  assert.ok(!s.t.down && s.angle() === 0);
});

test('the trunk bends without a gap and keeps its length', () => {
  const t = { x: 0, y: 0, z: 0, leanX: 0, leanZ: 0, fall: [1.2, 0, 1, 2] }, p = new THREE.Vector3(), q = new THREE.Vector3();
  let way = 0;
  for (let y = 0; y < 10; y += 0.01) way += trunkPoint(t, y, p).distanceTo(trunkPoint(t, y + 0.01, q));
  assert.ok(Math.abs(way - 10) < 0.01, `${way}`);
});
