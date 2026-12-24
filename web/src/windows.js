import * as THREE from 'three';
import { Capsule } from 'three/addons/math/Capsule.js';

// The windows a player can use on foot: a jump through the opening, and the sill as a rest for the gun. This file finds
// the window in front of the player and says what is possible there; main.js moves the player, game.js breaks the glass
// and has the numbers of the rested gun. The panes come from glass.js (the site) and detail.js (the houses of the
// territory); the glass of a door is not a window.

const REACH = 1.2;                    // m from the axis of the player to the glass
const FACING = 0.6;                   // cos of the largest angle between the view and the way out
const MIN_W = 0.4, MIN_H = 0.8;       // m: a smaller pane lets nobody through
const SIDE = 0.25;                    // m: half a player; he passes this far from the edge of the pane, and stands at most this far beside it
const SILL = [-0.1, 1.35];            // m above the feet: where a player gets over
const REST = [0.5, 1.25];             // m above the feet: where a gun can lie
const LAND = [0.55, 0.7, 0.85, 1];    // m behind the glass: the first place that is free
const LIFT = 0.04;                    // m: the feet pass this high over the sill
const FRAME = 0.07;                   // m from the glass: the bars of the window itself, they stop nobody
const ASIDE = [0, 0.15, -0.15, 0.3, -0.3];      // m: the ways beside a bar, so that the eye does not go through it

/**
 * How a player with the feet at `feet` and the view `yaw` stands at the pane `p` { c (centre), u (unit, along the
 * sill), n (unit), w, h }: { out (unit, the way through), dist, lat (his place along `u`, inside the pane), off (how
 * far he stands beside the middle), sill (m above the feet) }, or null = not at this window.
 */
export function approach(p, feet, yaw) {
  if (p.w < MIN_W || p.h < MIN_H || Math.abs(p.n.y) > 0.1) return null;
  const sill = p.c.y - p.h / 2 - feet.y;
  if (sill < SILL[0] || sill > SILL[1]) return null;
  const dx = feet.x - p.c.x, dz = feet.z - p.c.z;
  const d = dx * p.n.x + dz * p.n.z, along = dx * p.u.x + dz * p.u.z, dist = Math.abs(d);
  if (dist > REACH || Math.abs(along) > p.w / 2 + SIDE) return null;
  const s = d > 0 ? -1 : 1;
  if ((-Math.sin(yaw) * p.n.x - Math.cos(yaw) * p.n.z) * s < FACING) return null;
  const free = Math.max(0, p.w / 2 - SIDE);
  return { out: new THREE.Vector3(p.n.x * s, 0, p.n.z * s), dist, lat: THREE.MathUtils.clamp(along, -free, free), off: Math.abs(along), sill };
}

/**
 * @param {object} o
 * @param {object} o.glass            glass.js: near
 * @param {() => object} o.detail     detail.js or null: panesNear
 * @param {object} o.world            destruction.world: rayDistance, capsuleIntersect, sdf
 * @param {number} o.radius           of the player
 * @param {number} o.height           of a crouched player: so he goes through
 */
export function createWindows({ glass, detail, world, radius, height }) {
  const near = [];
  const ray = new THREE.Ray(), cap = new Capsule(new THREE.Vector3(), new THREE.Vector3(), radius);
  let last = null;

  /** A point of the opening: `out` m behind the glass, `lat` along the sill, `up` m over it. */
  const at = (w, out, lat, up, to) => to.set(w.c.x + w.u.x * lat + w.out.x * out, w.sill + up, w.c.z + w.u.z * lat + w.out.z * out);
  // Free way (m) from `from` m before (−) or behind (+) the glass toward it, at most to the other side of the frame.
  function free(w, from, lat, up) {
    at(w, from, lat, up, ray.origin);
    ray.direction.copy(w.out).multiplyScalar(from < 0 ? 1 : -1);
    return world.rayDistance(ray, Math.abs(from) + FRAME);
  }
  // Nothing but the frame stands in the opening from the player to `behind` m behind the glass: 9 rays from each side.
  function clear(w, behind) {
    for (const up of [0.15, 0.45, 0.75]) {
      for (const side of [-0.15, 0, 0.15]) {
        if (free(w, -w.dist, w.lat + side, up) < w.dist - FRAME || free(w, behind, w.lat + side, up) < behind - FRAME) return false;
      }
    }
    return true;
  }
  // The way nearest to the player where no bar of the frame is before his eye.
  function besideBars(w) {
    const most = Math.max(0, w.w / 2 - SIDE);
    for (const d of ASIDE) {
      const lat = w.lat + d;
      if (Math.abs(lat) <= most + 1e-6 && [0.4, 0.75].every((up) => free(w, -w.dist, lat, up) >= w.dist + FRAME - 0.01)) return lat;
    }
    return w.lat;
  }
  function landing(w) {
    for (const out of LAND) {
      at(w, out, w.lat, LIFT + radius, cap.start);
      cap.end.copy(cap.start).y += height - 2 * radius;
      if (!world.capsuleIntersect(cap) && clear(w, out)) return { x: cap.start.x, feet: cap.start.y - radius, z: cap.start.z };
    }
    return null;
  }
  const gone = (w) => world.sdf(w.c.x, w.c.y, w.c.z) < 0;

  return {
    /**
     * The window in front of a player on foot (`feet`, `yaw`), or null: { town, i (the pane: its index of glass.js, or
     * its key of detail.js), c, u, w, h, out, dist, lat, sill (world height), rest (a gun can lie on the sill), land
     * (where he comes out, or null = the way is not free) }.
     */
    find(feet, yaw) {
      near.length = 0;
      glass.near(feet, REACH + 1, near);
      detail()?.panesNear(feet, REACH + 1, near);
      let best = null, pane = null;
      for (const p of near) {
        const a = approach(p, feet, yaw);
        if (a && (!best || a.off + a.dist < best.off + best.dist)) { best = a; pane = p; }
      }
      if (!best) return (last = null);
      // the rays only after a step or a turn to another window
      const key = `${pane.town}|${pane.i}|${feet.x.toFixed(2)}|${feet.y.toFixed(2)}|${feet.z.toFixed(2)}`;
      const now = performance.now();
      if (last?.key === key && now < last.until) return last.win;
      const w = { town: pane.town, i: pane.i, c: pane.c, u: pane.u, w: pane.w, h: pane.h, out: best.out, dist: best.dist, lat: best.lat, sill: feet.y + best.sill, rest: false, land: null };
      if (!gone(w)) {
        w.lat = besideBars(w);
        w.rest = best.sill >= REST[0] && best.sill <= REST[1] && clear(w, 0.6);
        w.land = landing(w);
      }
      const win = w.rest || w.land ? w : null;
      last = { key, until: now + 300, win };
      return win;
    },
    at,
    gone,
    LIFT,
  };
}
