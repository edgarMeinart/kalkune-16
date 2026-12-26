import { expect, test } from 'bun:test';
import * as THREE from 'three';
import { THROW, arc, stepFlight } from '../src/grenadeFlight.js';
import { pushOut } from '../src/shops.js';
import { FREE_GUNS, GUN, GUNS, defaultKit, sanitizeKit } from '../src/arsenal.js';

// a floor at y = 0 and a wall at x = 10
const world = (surface) => (o, d, len) => {
  const floor = d.y < 0 ? o.y / -d.y : Infinity, wall = d.x > 0 ? (10 - o.x) / d.x : Infinity, dist = Math.min(floor, wall);
  if (dist > len) return { surface: null };
  return { dist, surface, point: o.clone().addScaledVector(d, dist), normal: floor < wall ? new THREE.Vector3(0, 1, 0) : new THREE.Vector3(-1, 0, 0) };
};
const thrown = (v, surface, s = 3.8) => {
  const b = { p: new THREE.Vector3(0, 1.7, 0), v: new THREE.Vector3(...v), r: 0.028, hard: 0.36, rest: false };
  let bounces = 0;
  for (let t = 0; t < s; t += 1 / 120) if (stepFlight(b, 1 / 120, world(surface))) bounces++;
  return { b, bounces };
};

test('a grenade never goes through the floor or the wall and comes to rest', () => {
  for (const surface of ['asphalt', 'grass']) {
    const { b, bounces } = thrown([12, 5, 0], surface, 12);
    expect(b.rest).toBe(true);
    expect(bounces).toBeGreaterThan(1);
    expect(b.p.x).toBeLessThan(10);
    expect(b.p.y).toBeCloseTo(0.028, 2);
  }
});
test('earth stops it sooner than asphalt', () => {
  expect(thrown([0, 4, 8], 'grass').b.p.z).toBeLessThan(thrown([0, 4, 8], 'asphalt').b.p.z - 1);
});
test('the arc ends where the grenade first lands; a throw goes 20 to 40 m, a toss 6 to 14 m', () => {
  const far = (speed, lift) => {
    const v = new THREE.Vector3(0, Math.sin(lift) * speed, Math.cos(lift) * speed), { points, hit } = arc(new THREE.Vector3(0, 1.7, 0), v, 0.028, world('grass'), 5);
    expect(hit).not.toBeNull();
    return points.at(-1).z;
  };
  const over = far(THROW.over, 0.35), under = far(THROW.under, THROW.liftUnder);
  expect(over).toBeGreaterThan(20);
  expect(over).toBeLessThan(40);
  expect(under).toBeGreaterThan(6);
  expect(under).toBeLessThan(14);
});
test('a counter pushes the player out sideways, and carries the one who stands on it', () => {
  const box = [[-1, 0, -0.4, 1, 0.9, 0.4]], out = {};
  expect(pushOut(box, 0, 0, 1.75, -0.6, 0.3, out)).toBe(true);
  expect([out.x, out.y, out.z]).toEqual([0, 0, -1]);
  expect(out.depth).toBeCloseTo(0.1);
  expect(pushOut(box, 0, 0.85, 2.6, 0, 0.3, out)).toBe(true);
  expect(out.y).toBe(1);
  expect(pushOut(box, 0, 0, 1.75, -0.8, 0.3, out)).toBe(false);
});
test('a gun that the player does not own leaves the kit', () => {
  const kit = { ...defaultKit(), k: [GUNS.indexOf(GUN.pkp), 1, 0] };
  expect(sanitizeKit(kit, FREE_GUNS).k).toEqual(defaultKit().k);
  expect(sanitizeKit(kit, FREE_GUNS | (1 << kit.k[0])).k).toEqual(kit.k);
  expect(defaultKit().k.every((w) => (FREE_GUNS >> w) & 1)).toBe(true);
});
