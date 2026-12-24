// The way into a car and out of it (src/ride.js): the walk to the door, the phases, the cases without a way.
import { expect, test } from 'bun:test';
import * as THREE from 'three';
import { RIDE_IN, RIDE_OUT, driftFrom, rideIn, rideOut, stepDrift, stepRide } from '../src/ride.js';

const V = (x, y, z) => new THREE.Vector3(x, y, z);
const car = (x = 0, z = 0, yaw = 0) => ({ pos: V(x, 0, z), quat: new THREE.Quaternion().setFromAxisAngle(V(0, 1, 0), yaw) });
const LEFT = { x: -1.25, feet: 0, z: 0.09 }, RIGHT = { x: 1.25, feet: 0, z: 0.09 };
const out = () => ({ k: 0, at: null, right: false, pos: V(0, 0, 0), vel: V(0, 0, 0), yaw: 0 });

test('he walks to the door without a jump, then sits down', () => {
  const C = car(), feet = V(-2.4, 0, 1), r = rideIn(C, 0, 0, LEFT, feet, 0.3), o = out();
  let last = feet.clone(), k = 0, phase, t = 0;
  while ((phase = stepRide(r, 1 / 60, C, feet, o)) !== 'done') {
    t += 1 / 60;
    if (phase === 'walk') { expect(o.pos.distanceTo(last)).toBeLessThan(0.08); last = o.pos.clone(); }
    else { expect(o.k).toBeGreaterThanOrEqual(k); k = o.k; }
  }
  expect(last.distanceTo(V(-1.25, 0, 0.09))).toBeLessThan(0.08);
  expect(t).toBeCloseTo(r.walk + RIDE_IN, 1);
});

test('the door place goes with a car that drives and turns', () => {
  const C = car(), r = rideIn(C, 0, 1, RIGHT, V(1.25, 0, 0.09), 0), o = out();
  C.pos.set(5, 0, 5);
  C.quat.setFromAxisAngle(V(0, 1, 0), Math.PI);
  expect(stepRide(r, 0.1, C, V(0, 0, 0), o)).toBe('seat');
  expect(o.at.distanceTo(V(3.75, 0, 4.91))).toBeLessThan(1e-6);
  expect(o.right).toBe(true);
});

test('from the other side he starts at the door; from another seat, or with the door blocked, there is no way', () => {
  expect(rideIn(car(), 0, 0, LEFT, V(1.4, 0, 0), 0).walk).toBe(0);
  expect(rideIn(car(), 0, 0, LEFT, V(0.3, 0.4, 0.9), 0)).toBeNull();
  expect(rideOut(car(), 0, 0, RIGHT)).toBeNull();
  expect(rideOut(car(), 0, 4, { x: 0, feet: 0, z: 2.7 })).toBeNull();
});

test('out: a player who runs away has a faster clip, and the body comes to him', () => {
  const time = (away) => {
    const C = car(), r = rideOut(C, 0, 0, LEFT), o = out(), feet = V(-1.25, 0, 0.09);
    let t = 0;
    while (stepRide(r, 1 / 60, C, feet, o) !== 'done') { t += 1 / 60; feet.x -= away / 60; }
    return t;
  };
  expect(time(0)).toBeCloseTo(RIDE_OUT, 1);
  expect(time(5)).toBeLessThan(0.55);
  const feet = V(-3, 0, 0), d = driftFrom(V(-1.25, 0, 0), feet), a = feet.clone();
  stepDrift(d, 0.001, a);
  expect(a.x).toBeCloseTo(-1.25, 2);
  const b = feet.clone();
  expect(stepDrift(d, 1, b)).toBe(false);
  expect(b.x).toBe(-3);
});
