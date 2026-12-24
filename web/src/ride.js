import * as THREE from 'three';

// The way into a car seat and out of it, as the others see it. The server frees or gives a seat at once; here the body
// walks to the door and sits down, or gets up beside the car, while the player already has the seat or the ground.
// All places are in the frame of the car: it can drive meanwhile. The pose is in actors.js (`ride`).

export const RIDE_IN = 1.0, RIDE_OUT = 0.75;      // s
const HALF_X = 0.8, HALF_Z = 2.1;     // m: the box of the car
const WALK = 3.2, WALK_MAX = 0.6;     // m/s; s: the steps to the door
const WALK_FROM = 2.6;                // m: from farther away he starts at the door
const FACE = Math.PI / 4;             // rad: beside the door he turns to the car by this angle
const RUSH = 2, NEAR = 0.4;           // out: faster by RUSH for each m that the player is farther than NEAR from the door
const DRIFT = 0.25;                   // s: from the end of the clip to the place where the player is by then

const _q = new THREE.Quaternion();
const ease = (k) => k * k * (3 - 2 * k), wrap = (a) => a - 2 * Math.PI * Math.round(a / (2 * Math.PI));
const toCar = (C, p) => new THREE.Vector3(p.x, p.y ?? p.feet, p.z).sub(C.pos).applyQuaternion(_q.copy(C.quat).invert());
const toWorld = (C, p, out) => out.copy(p).applyQuaternion(C.quat).add(C.pos);
/** +1 = the right side of the car (the seats 1 and 4), −1 = the left one (also the middle seat). */
export const sideOf = (s) => (s === 1 || s === 4 ? 1 : -1);

function ride(C, c, s, door, dir) {
  const at = toCar(C, door), side = sideOf(s);
  // the free place is on another side, on the roof or behind the car: no clip for it
  if (at.x * side < HALF_X || Math.abs(at.z) > HALF_Z) return null;
  return { c, s, dir, door: at, right: side > 0, t: 0, walk: 0, from: null, yaw: 0, at: new THREE.Vector3() };
}

/** The player at `feet` with the view `yaw` takes seat `s` of car `C`; `door` = V.exitPoint. Null = at once in the seat. */
export function rideIn(C, c, s, door, feet, yaw) {
  const from = toCar(C, feet);
  if (Math.abs(from.x) < HALF_X && Math.abs(from.z) < HALF_Z) return null;      // from another seat
  const r = ride(C, c, s, door, 1);
  if (!r) return null;
  const d = Math.hypot(from.x - r.door.x, from.z - r.door.z);
  // the car stands between him and the door: he starts there
  if (from.x * sideOf(s) > HALF_X - 0.1 && d > 0.12 && d < WALK_FROM) {
    r.walk = Math.min(WALK_MAX, d / WALK);
    r.from = from;
    r.yaw = yaw;
  }
  return r;
}

/** The player leaves seat `s`; null = at once beside the car. */
export const rideOut = (C, c, s, door) => ride(C, c, s, door, -1);

/** s until the door can close. */
export const doorTime = (r) => (r.dir > 0 ? r.walk + 0.95 * RIDE_IN : 0.7 * RIDE_OUT);

/**
 * One step of the ride `r` with car `C`. Out: `feet` = the real place of the player. Writes `out` and returns the phase:
 * 'walk' (`pos`, `vel`, `yaw`), 'seat' (`k` = 0 beside the door .. 1 sits, `at` = the world place of the feet there) or
 * 'done'.
 */
export function stepRide(r, dt, C, feet, out) {
  toWorld(C, r.door, r.at);
  out.at = r.at;
  out.right = r.right;
  if (r.dir < 0) {
    r.t += dt * (1 + RUSH * Math.max(0, r.at.distanceTo(feet) - NEAR));
    out.k = Math.max(0, 1 - r.t / RIDE_OUT);
    return out.k > 0 ? 'seat' : 'done';
  }
  r.t += dt;
  if (r.t < r.walk) {
    const k = r.t / r.walk;
    toWorld(C, r.from, out.pos);
    out.vel.subVectors(r.at, out.pos).divideScalar(r.walk).setY(0);
    out.pos.lerp(r.at, k);
    const face = new THREE.Euler().setFromQuaternion(C.quat, 'YXZ').y + (r.right ? FACE : -FACE);
    out.yaw = r.yaw + wrap(face - r.yaw) * ease(k);
    return 'walk';
  }
  out.k = Math.min(1, (r.t - r.walk) / RIDE_IN);
  return out.k < 1 ? 'seat' : 'done';
}

/** The body goes from where the clip ended to the player: { off, t }; moves `pos`; false = there. */
export const driftFrom = (at, feet) => ({ off: new THREE.Vector3().subVectors(at, feet).clampLength(0, 2), t: 0 });
export function stepDrift(d, dt, pos) {
  d.t += dt;
  const k = Math.min(1, d.t / DRIFT);
  pos.addScaledVector(d.off, 1 - ease(k));
  return k < 1;
}
