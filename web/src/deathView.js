import * as THREE from 'three';

// The view after the own death, in the manner of GTA V: the camera leaves the body, looks down at it, goes up over the
// roofs, flies to the place of the respawn and comes down into the eyes of the new body. The server tells the place at
// the death (`next`); without it the camera waits over the body.

// s after the death: the camera is over the body; it is high; it starts to come down. The end is the respawn.
const OVER = 1.3, HIGH = 2.4, DOWN = 3.8;
const OVER_BODY = 3.2;                // m over the body, less under a ceiling
const HEIGHT = [55, 200];             // m over the higher of the two places: grows with the way
const STEEP = -1.5;                   // rad: the look down
const CUT = 0.18;                     // s: the light round the cut from a room to the air over the roof
const EYE = 1.63;                     // m: the eye of a player who stands

const smooth = (a, b, t) => { const k = THREE.MathUtils.clamp((t - a) / (b - a), 0, 1); return k * k * (3 - 2 * k); };

/**
 * The way of the camera. `eye` = the eye at the death, `yaw`, `pitch` = its view; `room` = free height over the body
 * (m); `roof` = the height (world y) over which the sky is free, or null = the body lies under the sky; `total` = s
 * from the death to the respawn.
 */
export function createFlight({ eye, yaw, pitch, room, roof, total }) {
  const from = eye.clone(), over = from.y + Math.max(0, Math.min(OVER_BODY, room - 0.3));
  let to = null, toYaw = yaw;
  const out = { pos: new THREE.Vector3(), yaw, pitch, gray: 0, flash: 0 };
  return {
    /** The place of the respawn (feet) and its view. */
    aim(p, spawnYaw) {
      to = new THREE.Vector3(p[0], p[1] + EYE, p[2]);
      toYaw = yaw + Math.atan2(Math.sin(spawnYaw - yaw), Math.cos(spawnYaw - yaw));
    },
    /** The camera `t` s after the death (the object is reused): { pos, yaw, pitch, gray (0..1), flash (0..1) }. */
    at(t) {
      const end = to ?? from, way = Math.hypot(end.x - from.x, end.z - from.z);
      const top = Math.max(from.y, end.y, roof ?? -Infinity) + THREE.MathUtils.clamp(HEIGHT[0] + 0.12 * way, ...HEIGHT);
      const go = to ? smooth(HIGH - 0.4, DOWN + 0.4, t) : 0, down = to ? smooth(DOWN, total, t) : 0;
      out.pos.set(THREE.MathUtils.lerp(from.x, end.x, go), 0, THREE.MathUtils.lerp(from.z, end.z, go));
      // the way up starts slowly at the body, or over the roof after the cut
      const start = roof === null ? over : roof + 2, up = smooth(OVER, HIGH + 0.3, t);
      out.pos.y = t < OVER ? THREE.MathUtils.lerp(from.y, over, smooth(0, OVER, t)) : THREE.MathUtils.lerp(start, top, up);
      if (down > 0) out.pos.y = THREE.MathUtils.lerp(out.pos.y, end.y, down);
      const level = to ? smooth(total - 0.8, total, t) : 0;
      out.pitch = THREE.MathUtils.lerp(THREE.MathUtils.lerp(pitch, STEEP, smooth(0, OVER * 0.8, t)), 0, level);
      out.yaw = THREE.MathUtils.lerp(yaw, toYaw, smooth(HIGH, total, t));
      out.gray = smooth(0, 0.5, t) * (1 - (to ? smooth(DOWN, total, t) : 0));
      out.flash = roof === null ? 0 : Math.max(0, 1 - Math.abs(t - OVER) / CUT);
      return out;
    },
  };
}
