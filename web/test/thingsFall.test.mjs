import assert from 'node:assert/strict';
import test from 'node:test';
import * as THREE from 'three';
import { createPhysics } from '../src/physics.js';
import { thingsOf, thingId } from '../src/thingKinds.js';
import { createThings, dirOf, through } from '../src/things.js';

// A street of one tile on a flat ground: the real physics and the real module, without a picture.
async function street(inst, spans = []) {
  const ground = [new THREE.Triangle(new THREE.Vector3(-200, 0, -200), new THREE.Vector3(0, 0, 400), new THREE.Vector3(200, 0, -200))];
  const physics = await createPhysics({ getBoxTriangles: (box, out) => out.push(...ground) });
  const world = { rayDistance: (ray, max) => Math.min(max, ray.origin.y) };
  const none = () => {};
  const things = createThings({ scene: new THREE.Scene(), renderer: { shadowMap: {} }, physics, world, audio: { play: none }, fx: { wipe: none, particles: none, electric: none }, camera: new THREE.Object3D(), grass: { lay: none } });
  const material = new THREE.MeshBasicMaterial({ name: 'k16_dt_st_wood' }), lamp = new THREE.MeshBasicMaterial({ name: 'k16_town_lamp' });
  const src = new THREE.Mesh(new THREE.BoxGeometry(3.2, 1, 0.1).translate(1.6, 0.5, 0), material);
  const list = thingsOf([[inst, null]]), ims = {}, srcs = {};
  for (const [name, rows] of Object.entries(inst)) {
    const make = (m = material) => {
      const im = new THREE.InstancedMesh(src.geometry, m, rows.length);
      rows.forEach((r, i) => im.setMatrixAt(i, new THREE.Matrix4().makeRotationY(r[3]).setPosition(r[0], r[1], r[2])));
      return im;
    };
    srcs[name] = [src];
    ims[name] = /^yg/.test(name) ? [[make()], [make()]] : /^yw/.test(name) ? [[make()]] : name === 'pole' ? [make(), make(lamp)] : [make()];
  }
  // the wires: a ribbon of 2 triangles for each span
  const pos = spans.flatMap(([ax, az, bx, bz]) => [ax, 8, az, bx, 8, bz, bx, 8.1, bz, ax, 8, az, bx, 8.1, bz, ax, 8.1, az]);
  const wire = new THREE.Mesh(new THREE.BufferGeometry().setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)).setIndex(pos.length ? [...Array(pos.length / 3).keys()] : []), material);
  things.addTile('0,0', list, [{ inst, ims, srcs }], spans.length ? [wire] : [], spans);
  const cars = [];
  things.setCars({ cars, isMine: () => true });
  /** A car of 1100 kg at (x, z) that drives to +z with `v` m/s for `s` seconds. Returns its body. */
  const drive = (x, z, v, s) => {
    const R = physics.RAPIER, body = physics.world.createRigidBody(R.RigidBodyDesc.dynamic().setTranslation(x, 0.05, z).setGravityScale(0).setLinvel(0, 0, v).enabledRotations(false, false, false));
    physics.world.createCollider(R.ColliderDesc.cuboid(0.8, 0.5, 2.1).setTranslation(0, 0.8, 0).setMass(1100).setFriction(0).setCollisionGroups(0x0010001f), body);
    body.recomputeMassPropertiesFromColliders();
    cars.push({ c: cars.length, body });
    for (let t = 0; t < s; t += 1 / 60) {
      physics.ensureStatic(body.translation(), 5);
      physics.step(1 / 60);
      things.update(1 / 60);
    }
    return body;
  };
  return { things, physics, list, ims, wire, drive };
}
const at = (im, i) => { const m = new THREE.Matrix4(); im.getMatrixAt(i, m); return m; };

test('a car goes through a picket fence and tells it once, and a wall of concrete stops it', async () => {
  const s = await street({ yf_picket: [[-1.25, 0, 10, 0, 1]], yf_concrete: [[-1.25, 0, 30, 0, 1]] });
  const [picket, wall] = s.list, told = [];
  s.things.onFell = (f, v) => told.push([f, v]);
  const body = s.drive(0, 0, 12, 4);
  assert.ok(picket.down && !wall.down);
  assert.deepEqual(told, [[[picket.id, dirOf(0, 1)], 12]]);
  const { z } = body.translation();
  assert.ok(z > 25 && z < 28, `the nose stands at the wall: ${z}`);
  // the panel lies on the ground behind its place
  const m = at(s.ims.yf_picket[0], 0).elements;
  assert.ok(Math.abs(m[5]) < 0.35 && m[14] > 9, 'it lies: its height is no more up');
});

test('a slow car does not fell a fence, bins and wires need less', async () => {
  assert.equal(through('picket', 1100, 1.5), null);
  assert.ok(through('wire', 1100, 1.5) < 1.5);
  assert.equal(through('lamp_concrete', 1100, 15), null);
  assert.ok(through('lamp_concrete', 1100, 25) < 20);
  assert.ok(through('lamp_concrete', 3500, 12) > 7, 'a heavy vehicle fells it at a lower speed');
  const s = await street({ yf_picket: [[-1.25, 0, 6, 0, 1]] });
  const body = s.drive(0, 0, 1.5, 4);
  assert.ok(!s.list[0].down && body.translation().z < 4.2);
});

test('the physics has boxes only near the bodies', async () => {
  const s = await street({ yf_picket: Array.from({ length: 40 }, (_, k) => [-1.25, 0, 20 + 4 * k, 0, 1]) });
  assert.equal(s.things.state().colliders, 0);
  s.drive(0, 0, 0, 0.1);
  assert.equal(s.things.state().colliders, 0, 'nothing is near');
  s.physics.ensureStatic(new THREE.Vector3(0, 0, 40), 3);
  const n = s.things.state().colliders;
  assert.ok(n > 0 && n < 6, `${n}`);
  s.things.removeTile('0,0');
  assert.deepEqual(s.things.state(), { things: 0, doors: 0, fell: 0, gates: 0, flying: 0, colliders: 0 });
});

test('a page that comes later sees what lies and which gates are open; a restored map stands', async () => {
  const inst = { yf_picket: [[-1.25, 0, 10, 0, 1]], pole: [[0, 0, 0, 0], [35, 0, 0, 0], [70, 0, 0, 0]], yg_sheet: [[10, 0, 10, 0, 1]], yw_sheet: [[20, 0, 10, -1.35, 1]] };
  const s = await street(inst, [[0, 0, 35, 0], [35, 0, 70, 0]]);
  const by = (kind) => s.list.find((t) => t.kind === kind), gate = by('gate'), wicket = by('wicket'), panel = by('panel');
  const angles = () => s.things.doors.map((d) => d.angle);
  assert.deepEqual(angles(), [0, 0, -1.5], 'a gate is closed, a wicket stands open');
  const stood = at(s.ims.pole[1], 0);
  s.things.setServer({ fell: [panel.id, 16, thingId(0, 0), 0], gate: [[gate.id, 1], [wicket.id, 0]] });
  assert.deepEqual(angles(), [-1.5, 1.5, 0]);
  assert.ok(panel.down && s.things.get(thingId(0, 0)).down);
  assert.equal(at(s.ims.pole[1], 0).determinant(), 0, 'the lamp is dark');
  assert.equal(s.wire.geometry.index.count, 6, 'one span of two is left');
  s.things.reset();
  assert.ok(!panel.down);
  assert.deepEqual(at(s.ims.pole[1], 0).elements, stood.elements);
  assert.equal(s.wire.geometry.index.count, 12);
  assert.deepEqual(angles(), [0, 0, -1.5]);
});

test('a blast fells by its distance and the strength; the page of another player waits for the news', async () => {
  const s = await street({ yf_picket: [[-1.25, 0, 3, 0, 1]], yf_concrete: [[-1.25, 0, -3, 0, 1]], yf_sheet: [[-1.25, 0, 8, 0, 1]] });
  const [picket, wall, sheet] = s.list, told = [];
  s.things.onFell = (f) => told.push(...f);
  s.things.blast(new THREE.Vector3(0, 0.5, 0), 5, false);
  s.things.update(0.1);
  assert.ok(!picket.down);
  s.things.fall([picket.id, 16], 9);
  for (let k = 0; k < 20; k++) s.things.update(0.1);
  assert.deepEqual(told, [], 'the other page told it, the rest is too strong or too far');
  assert.ok(!wall.down && !sheet.down);
  s.things.blast(new THREE.Vector3(0, 0.5, -1.5), 5, true);
  s.things.update(0.1);
  assert.deepEqual(told, [wall.id, dirOf(0, -1)]);
  s.things.raise([wall.id]);
  assert.ok(!wall.down, 'the server refused it');
});
