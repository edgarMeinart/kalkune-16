// The BTR-80 (src/btr.js, the kinds of src/vehicles.js, src/btrGuns.js): it drives on a real physics world (drivingGround.mjs).
import { expect, test } from 'bun:test';
import * as THREE from 'three';
import { BTR_ENGINE, NIBBLE, TURRET, packNibbles, slew, unpackNibbles } from '../src/btr.js';
import { drive as gearbox, newDrive } from '../src/drive.js';
import { drivingGround } from './drivingGround.mjs';

const SLOW = 60000;      // ms: other work runs on the machine
const drive = async (o) => {
  const g = await drivingGround(o);
  g.V.setSeat(0, 0, g.V.me);
  g.run(0, 1);
  return { ...g, C: g.V.cars[0], kmh: () => g.V.hud(0).kmh };
};
test('it stands on its springs: each wheel in the middle of its travel, the hull level', async () => {
  const g = await drive();
  g.run(0, 2);
  expect(Math.abs(g.C.pos.y)).toBeLessThan(0.02);
  const view = new DataView(new ArrayBuffer(4));
  packNibbles(g.C.susp, view, 0);
  expect([0, 1, 2, 3].map((i) => view.getUint8(i))).toEqual([0x88, 0x88, 0x88, 0x88]);
}, SLOW);

test('80 km/h on the road; it stops from there in 35 to 55 m', async () => {
  const g = await drive();
  g.run(0, 45, { throttle: 1 });
  expect(g.kmh()).toBeGreaterThan(77);
  expect(g.kmh()).toBeLessThan(85);
  const z = g.C.pos.z;
  g.run(0, 20, { foot: 1 }, () => g.kmh() > 0.5);
  expect(z - g.C.pos.z).toBeGreaterThan(35);
  expect(z - g.C.pos.z).toBeLessThan(55);
}, SLOW);

test('about 60 km/h off the road', async () => {
  const g = await drive({ surface: 'grass' });
  g.run(0, 75, { throttle: 1 });
  expect(g.kmh()).toBeGreaterThan(52);
  expect(g.kmh()).toBeLessThan(66);
}, SLOW);

// the engine and the gearbox alone: a mass on a slope `pct` with the rolling resistance `roll`; [[s, gear], ...]
function gears(s, pct, roll, pedal) {
  const D = newDrive(BTR_ENGINE), M = 13600, out = [];
  let v = 0;
  for (let i = 0; i < s * 60; i++) {
    const load = 3.3 * v * v + (roll + pct / 100) * M * 9.81;
    const { force } = gearbox(D, { throttle: pedal(i / 60), brake: 0, foot: 0 }, v, load, true, true, 1 / 60, BTR_ENGINE);
    v = Math.max(0, v + (force - load) / M / 60);
    if (D.gear !== out.at(-1)?.[1]) out.push([i / 60, D.gear]);
  }
  return out;
}
test('each gear once on the way to the top speed; no hunting on a slope or with a tapped pedal', () => {
  expect(gears(60, 0, 0.022, () => 1).map((x) => x[1])).toEqual([2, 3, 4, 5, 6]);
  for (let pct = 0; pct <= 58; pct += 2) for (const roll of [0.022, 0.051]) {
    expect(gears(90, pct, roll, () => 1).filter(([t]) => t > 30).length).toBeLessThan(2);
  }
  for (const beat of [0.3, 0.5, 1]) {
    expect(gears(80, 0, 0.022, (t) => (t < 20 || Math.floor(t / beat) % 2 ? 1 : 0)).filter(([t]) => t > 24).length).toBeLessThan(4);
  }
});

test('it climbs 30 degrees, stands there without a pedal, and does not tip over', async () => {
  const k = Math.tan(Math.PI / 6), g = await drive({ surface: 'grass', h: (x, z) => (z < -20 ? (-20 - z) * k : 0) });
  g.run(0, 30, { throttle: 1 });
  expect(g.C.pos.y).toBeGreaterThan(12);
  expect(g.kmh()).toBeGreaterThan(3);
  g.run(0, 2);
  const y = g.C.pos.y;
  g.run(0, 4);
  expect(Math.abs(g.C.pos.y - y)).toBeLessThan(0.3);
  expect(new THREE.Vector3(0, 1, 0).applyQuaternion(g.C.quat).y).toBeGreaterThan(0.8);
}, SLOW);

test('it swims at about 9 km/h, level, and comes out on the other bank', async () => {
  const deep = (x, z) => -Math.min(4, Math.max(0, Math.min((-z - 10) * 0.25, (z + 110) * 0.25)));
  const g = await drive({ surface: 'grass', h: deep, water: () => -0.6 });
  g.run(0, 14, { throttle: 1 });
  expect(g.C.pos.y).toBeGreaterThan(-2.4);
  expect(g.C.pos.y).toBeLessThan(-1.6);
  expect(g.kmh()).toBeGreaterThan(7);
  expect(g.kmh()).toBeLessThan(11);
  expect(g.C.stalled).toBe(false);
  g.run(0, 60, { throttle: 1 });
  expect(g.C.pos.z).toBeLessThan(-125);
  expect(g.C.pos.y).toBeGreaterThan(-0.1);
}, SLOW);

test('a wall stops it and tells the crash; a parked car is pushed away', async () => {
  const g = await drive({ walls: [[-10, -1, -61, 10, 5, -60]], cars: [{ x: 0, z: -30, yaw: 1.57 }], btrs: [{ x: 0, z: 0, yaw: 0 }] });
  const [car, btr] = g.V.cars, crashes = [];
  g.V.setSeat(0, 0, 0);
  g.V.setSeat(1, 0, g.V.me);
  g.V.onCrash = (m) => crashes.push(m);
  g.run(1, 14, { throttle: 1 });
  expect(car.pos.z).toBeLessThan(-34);
  expect(crashes.some((m) => m.o?.c === 0 || m.c === 0)).toBe(true);
  expect(btr.pos.z).toBeGreaterThan(-60);
}, SLOW);

test('8 wheels go through 4 bytes', () => {
  const susp = [0, 0.03, 0.24, 0.45, 0.3, 0.12, 0.09, 0.36], view = new DataView(new ArrayBuffer(34));
  packNibbles(susp, view, 30);
  expect(view.getUint8(30)).toBe(0x10);      // wheel 0 low, wheel 1 high
  expect(view.getUint8(31)).toBe(0xf8);
  const back = unpackNibbles(new Uint8Array(view.buffer), 30, Array(8).fill(0));
  back.forEach((v, i) => expect(v).toBeCloseTo(susp[i], 5));
  packNibbles(Array(8).fill(9), view, 30);
  expect(unpackNibbles(new Uint8Array(view.buffer), 30, Array(8).fill(0)).every((v) => Math.abs(v - 15 * NIBBLE) < 1e-9)).toBe(true);
});

test('the turret turns the short way at 60 degrees in a second and keeps its limits', () => {
  const T = { yaw: 3, pitch: 0 }, dt = 1 / 60;
  slew(T, -3, 0, dt);
  expect(T.yaw).toBeCloseTo(3 + Math.PI / 3 / 60, 6);      // over the back, not through the front
  for (let i = 0; i < 60; i++) slew(T, -3, 9, dt);
  expect(T.yaw).toBeCloseTo(-3, 6);
  expect(T.pitch).toBeCloseTo(Math.PI / 4, 1);
  for (let i = 0; i < 120; i++) slew(T, -3, 9, dt);
  expect(T.pitch).toBeCloseTo(TURRET.max, 6);
  for (let i = 0; i < 200; i++) slew(T, -3, -9, dt);
  expect(T.pitch).toBeCloseTo(TURRET.min, 6);
});

test('the turret of a BTR follows its operator, also when the hull turns; without one it stands', async () => {
  const g = await drivingGround(), { V } = g, C = V.cars[0];
  V.setSeat(0, 2, 7);
  V.lookOf = (id) => (id === 7 ? { yaw: 1, pitch: 0.2 } : null);
  g.run(0, 2);
  expect(V.operator(0)).toBe(2);
  const dir = V.gunDir(0, new THREE.Vector3());
  expect(Math.atan2(-dir.x, -dir.z)).toBeCloseTo(1, 2);
  expect(Math.asin(dir.y)).toBeCloseTo(0.2, 2);
  V.setSeat(0, 2, 0);
  const { yaw } = C.turret;
  V.lookOf = () => ({ yaw: -2, pitch: 0 });
  g.run(0, 1);
  expect(V.operator(0)).toBe(-1);
  expect(C.turret.yaw).toBe(yaw);
}, SLOW);

test('a frame of the server draws the BTR of another page', async () => {
  const a = await drivingGround(), b = await drivingGround(), out = new Uint8Array(36);
  a.V.setSeat(0, 0, a.V.me);
  a.run(0, 6, { throttle: 1 });
  a.V.packState(0, out);
  b.V.offline = false;
  b.V.me = 5;
  b.V.setAuth(0, 9);
  b.V.applyRemote(0, 1, new DataView(out.buffer), 2);
  for (let i = 0; i < 60; i++) b.V.update(1 / 60, 1);
  const [A, B] = [a.V.cars[0], b.V.cars[0]];
  expect(B.pos.distanceTo(A.body.translation())).toBeLessThan(0.02);
  expect(B.gear).toBe(A.gear);
  B.susp.forEach((v, i) => expect(Math.abs(v - A.susp[i])).toBeLessThan(0.02));
}, SLOW);

test('a player goes from seat to seat inside without the hatch; one who leaves uses it', async () => {
  const g = await drivingGround(), { V } = g, C = V.cars[0];
  V.setSeat(0, 0, 7);
  g.run(0, 4);
  expect(C.doors.hatch_driver.a).toBe(0);
  V.setSeat(0, 0, 0);
  V.setSeat(0, 2, 7);
  g.run(0, 0.5);
  expect(Object.values(C.doors).every((d) => d.a === 0)).toBe(true);
  V.setSeat(0, 2, 0);
  g.run(0, 0.5);
  expect(C.doors.door_L_up.a + C.doors.door_R_up.a).toBeGreaterThan(0);
}, SLOW);

test('a player stands on the roof and not in the hull', async () => {
  const { V } = await drivingGround(), { Capsule } = await import('three/addons/math/Capsule.js');
  const at = (x, feet, z) => V.collide(new Capsule(new THREE.Vector3(x, feet + 0.3, z), new THREE.Vector3(x, feet + 1.45, z), 0.3));
  const roof = at(0, 1.85, 2);
  expect(roof.normal.y).toBeGreaterThan(0.95);
  expect(roof.depth).toBeLessThan(0.1);
  expect(at(0, 1.95, 2)).toBe(false);
  expect(at(1.6, 0, 1).normal.x).toBeGreaterThan(0.9);
  expect(at(2.2, 0, 1)).toBe(false);
}, SLOW);

test('what it hit can go before the next step: the crash is still counted, the game goes on', async () => {
  const g = await drive(), { world, RAPIER } = g.physics, crashes = [];
  g.V.onCrash = (e) => crashes.push(e);
  const post = world.createCollider(RAPIER.ColliderDesc.cylinder(2, 0.35).setTranslation(0, 1.5, g.C.pos.z - 9).setCollisionGroups(g.physics.GROUP_STATIC));
  g.C.body.setLinvel({ x: 0, y: 0, z: -9 }, true);
  let gone = false;
  g.run(0, 3, {}, () => {
    if (gone || g.C.body.linvel().z < -5) return;
    world.removeCollider(post, false);      // a tree that falls: between two steps
    gone = true;
  });
  expect(gone).toBe(true);
  expect(crashes.length).toBe(1);
}, SLOW);
