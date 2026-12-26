import * as THREE from 'three';

// The flight of a hand grenade: gravity, a little drag, bounces. Pure functions, the same on all pages.

/** m/s: the throw over the shoulder and the toss from below; rad: both go higher than the view. */
export const THROW = { over: 18, under: 8.5, liftOver: 0.13, liftUnder: 0.3 };

const G = 9.81, DRAG = 0.012;
/** The surfaces (names of fx.js) that give way. */
export const SOFT = new Set(['grass', 'soft', 'sand']);
const REST_V = 0.45;             // m/s: slower on a floor = it lies

const _d = new THREE.Vector3();

/**
 * One step of the flight: `b` = { p, v, r, hard, rest }. `reach(o, d, len)` = the first surface: { dist, point, normal,
 * surface (null = none) }. Returns the surface of a bounce ({ speed, soft, normal }) or null.
 */
export function stepFlight(b, dt, reach) {
  if (b.rest) return null;
  b.v.y -= G * dt;
  const speed = b.v.length();
  b.v.multiplyScalar(1 - Math.min(0.5, DRAG * speed * dt));
  const len = speed * dt;
  if (len < 1e-6) return null;
  _d.copy(b.v).normalize();
  const hit = reach(b.p, _d, len + b.r);
  if (!hit?.surface) {
    b.p.addScaledVector(_d, len);
    return null;
  }
  b.p.copy(hit.point).addScaledVector(hit.normal, b.r);
  const vn = b.v.dot(hit.normal), soft = SOFT.has(hit.surface);
  if (vn >= 0) return null;
  // the part into the surface comes back weaker, the part along it loses speed by the friction
  b.v.addScaledVector(hit.normal, -vn);
  b.v.multiplyScalar(soft ? 0.55 : 0.8);
  const back = -vn * b.hard * (soft ? 0.35 : 1);
  b.v.addScaledVector(hit.normal, back);
  if (hit.normal.y > 0.7 && b.v.length() < REST_V) {
    b.v.set(0, 0, 0);
    b.rest = true;
  }
  return { speed: -vn, soft, normal: hit.normal };
}

/** The way of a throw for the arc on the screen: points each 1/30 s until the first surface or `time` s. */
export function arc(o, v, r, reach, time = 2.2) {
  const b = { p: o.clone(), v: v.clone(), r, hard: 0, rest: false }, out = [o.clone()];
  for (let t = 0; t < time; t += 1 / 30) {
    const hit = stepFlight(b, 1 / 30, reach);
    out.push(b.p.clone());
    if (hit) return { points: out, hit };
  }
  return { points: out, hit: null };
}
