import RAPIER from '@dimforge/rapier3d-compat';
import * as THREE from 'three';

// Rigid-body physics (Rapier) for glass shards, ragdolls and dropped weapons.
// The static world comes from the collision octree, in 4 m cubic cells that are built on demand around a new body
// (ensureStatic) and dropped 30 s after their last use. Collision groups: 0x0001 static world, 0x0002 ragdoll parts,
// 0x0004 glass shards, 0x0008 balcony pieces, 0x0010 cars (vehicles.js); ragdolls and shards collide with the static
// world and the cars, balcony pieces also with each other. A filter (destruction.js) leaves out the parts of the triangles that blast holes, broken-off
// balconies and craters took, and adds the soil faces (terrain.js); `refresh` rebuilds the cells a new hole or crater
// touches, so that the bodies lying there fall.

const CELL = 4;
const STEP = 1 / 60;
const MAX_SUBSTEPS = 3;
const CELL_TTL = 30;
// 0x0080 = the static world without the boxes of the things of the streets (things.js): what falls there falls through them
export const GROUP_STATIC = 0x0001ffff;
const GROUP_WORLD = 0x0081ffff;
export const GROUP_CAR = 0x0010;

/** @param {import('three/addons/math/Octree.js').Octree} octree */
export async function createPhysics(octree) {
  await RAPIER.init();
  const world = new RAPIER.World({ x: 0, y: -9.81, z: 0 });
  world.timestep = STEP;
  const cells = new Map();      // "ix,iy,iz" -> { collider, used, bounds (of its triangles, which reach out of the cell) }
  const box = new THREE.Box3();
  let filter = null;            // (triangle, cell box, out) -> pushes the solid parts as [a, b, c] Vector3 triples
  let extra = null;             // (cell box, out) -> pushes more [a, b, c] triples (the soil)
  let onCell = null;            // fn(ix, iz, on): a cell in this column was built or dropped (things.js)
  const sources = [];           // more (cell box, out) functions: the streamed tiles of the territory (town.js)
  let acc = 0, clock = 0, sweep = 0;
  const before = [];            // fn(STEP) before each world.step (the car controllers, vehicles.js)

  function buildCell(ix, iy, iz, bounds) {
    bounds.makeEmpty();
    box.min.set(ix * CELL, iy * CELL, iz * CELL);
    box.max.set(box.min.x + CELL, box.min.y + CELL, box.min.z + CELL);
    const tris = [];
    octree.getBoxTriangles(box, tris);
    let keep = tris.filter((t) => box.intersectsTriangle(t));
    if (filter) {
      const parts = [];
      for (const t of keep) filter(t, box, parts);
      keep = parts;
    }
    extra?.(box, keep);
    for (const fn of sources) fn(box, keep);
    if (!keep.length) return null;
    const v = new Float32Array(keep.length * 9);
    const idx = new Uint32Array(keep.length * 3);
    keep.forEach((t, i) => {
      for (const [k, p] of [t.a ?? t[0], t.b ?? t[1], t.c ?? t[2]].entries()) {
        p.toArray(v, i * 9 + k * 3);
        bounds.expandByPoint(p);
      }
      idx[i * 3] = i * 3;
      idx[i * 3 + 1] = i * 3 + 1;
      idx[i * 3 + 2] = i * 3 + 2;
    });
    const desc = RAPIER.ColliderDesc.trimesh(v, idx)
      .setFriction(0.9)
      .setRestitution(0.05)
      .setCollisionGroups(GROUP_WORLD);
    return world.createCollider(desc);
  }

  const BUILD_BUDGET = 2;
  const pending = new Map();      // key -> [ix, iy, iz], first in, first built (step)
  function newCell(ix, iy, iz, key) {
    const c = { collider: null, used: clock, bounds: new THREE.Box3() };
    c.collider = buildCell(ix, iy, iz, c.bounds);
    cells.set(key, c);
    onCell?.(ix, iz, true);
    pending.delete(key);
    return c;
  }
  const tracked = new Map();      // RigidBody -> Float64Array(7): its pose before the last world.step
  let alpha = 1;                  // part of a step after the last step: the pose shown = prev + (now - prev) · alpha
  const _qa = new THREE.Quaternion(), _qb = new THREE.Quaternion();

  const _p = new THREE.Vector3();
  function rebuild(key, c) {
    if (c.collider) world.removeCollider(c.collider, true);
    const [ix, iy, iz] = key.split(',').map(Number);
    c.collider = buildCell(ix, iy, iz, c.bounds);
    // bodies at rest on the old triangles sleep: wake them, the floor under them may be gone
    world.bodies.forEach((b) => {
      if (b.isDynamic() && b.isSleeping() && c.bounds.distanceToPoint(_p.copy(b.translation())) < 1) b.wakeUp();
    });
  }

  return {
    RAPIER,
    world,
    /** Sets the triangle filter of the static world and the source of more static faces (see the file comment). */
    setFilter(fn, more = null) {
      filter = fn;
      extra = more;
    },
    /** Adds a source of static faces: `fn(cell box, out)` pushes [a, b, c] Vector3 triples (the territory tiles). */
    addSource(fn) {
      sources.push(fn);
    },
    GROUP_STATIC,
    /** `fn(ix, iz, on)` for each cell of 4 m that is there now and that comes (`on`) or goes: things.js puts its boxes only there. */
    onCells(fn) {
      onCell = fn;
      for (const key of cells.keys()) { const [ix, , iz] = key.split(',').map(Number); fn(ix, iz, true); }
    },
    /**
     * Marks the cells whose triangles reach within `radius` of `center` (all cells without arguments) for a rebuild;
     * `step` rebuilds two of them per frame, so that a blast near many bodies does not stall one frame.
     */
    refresh(center, radius) {
      for (const c of cells.values()) {
        if (center && !(c.bounds.distanceToPoint(center) <= radius)) continue;
        c.dirty = true;
      }
    },
    /** Makes sure the static world exists in every cell that the sphere (center, radius) touches. */
    ensureStatic(center, radius) {
      const cy = Math.floor(center.y / CELL);
      const later = [];
      const x0 = Math.floor((center.x - radius) / CELL), x1 = Math.floor((center.x + radius) / CELL);
      const y0 = Math.floor((center.y - radius) / CELL), y1 = Math.floor((center.y + radius) / CELL);
      const z0 = Math.floor((center.z - radius) / CELL), z1 = Math.floor((center.z + radius) / CELL);
      for (let ix = x0; ix <= x1; ix++) {
        for (let iy = y0; iy <= y1; iy++) {
          for (let iz = z0; iz <= z1; iz++) {
            const key = `${ix},${iy},${iz}`;
            const c = cells.get(key);
            if (c) { c.used = clock; continue; }
            // at once only the floor cells right at the body; the others in `step`, the nearest first
            const dx = Math.max(ix * CELL - center.x, 0, center.x - (ix + 1) * CELL);
            const dz = Math.max(iz * CELL - center.z, 0, center.z - (iz + 1) * CELL);
            if ((iy === cy || iy === cy - 1) && Math.hypot(dx, dz) <= 1) newCell(ix, iy, iz, key);
            else if (!pending.has(key)) later.push([(ix + 0.5) * CELL - center.x, (iy + 0.5) * CELL - center.y, (iz + 0.5) * CELL - center.z, ix, iy, iz, key]);
          }
        }
      }
      later.sort((a, b) => (a[0] ** 2 + a[1] ** 2 + a[2] ** 2) - (b[0] ** 2 + b[1] ** 2 + b[2] ** 2));
      for (const [, , , ix, iy, iz, key] of later) pending.set(key, [ix, iy, iz]);
    },
    /** The static world exists in every cell that the sphere (center, radius) touches (after `ensureStatic`). */
    built(center, radius) {
      const at = (v) => Math.floor(v / CELL);
      for (let ix = at(center.x - radius); ix <= at(center.x + radius); ix++) {
        for (let iy = at(center.y - radius); iy <= at(center.y + radius); iy++) {
          for (let iz = at(center.z - radius); iz <= at(center.z + radius); iz++) if (!cells.has(`${ix},${iy},${iz}`)) return false;
        }
      }
      return true;
    },
    /** Interpolates the drawn pose of `body` (pose); call after its creation. */
    track(body) {
      const t = body.translation(), q = body.rotation();
      tracked.set(body, Float64Array.of(t.x, t.y, t.z, q.x, q.y, q.z, q.w));
    },
    /** Removes a body from the world (and from the interpolation). */
    remove(body) {
      tracked.delete(body);
      world.removeRigidBody(body);
    },
    /** The pose to draw (interpolated between the last 2 steps); the logic keeps reading body.translation(). */
    pose(body, pos, quat) {
      const t = body.translation(), q = body.rotation(), s = tracked.get(body);
      if (!s) { pos.set(t.x, t.y, t.z); quat.set(q.x, q.y, q.z, q.w); return; }
      pos.set(s[0] + (t.x - s[0]) * alpha, s[1] + (t.y - s[1]) * alpha, s[2] + (t.z - s[2]) * alpha);
      quat.copy(_qa.set(s[3], s[4], s[5], s[6])).slerp(_qb.set(q.x, q.y, q.z, q.w), alpha);
    },
    get alpha() { return alpha; },
    /** Calls `fn(STEP)` before each fixed step of the world (forces, controllers). */
    beforeStep(fn) {
      before.push(fn);
    },
    /** Fixed 1/60 s steps; no step while no dynamic body exists. */
    step(dt) {
      clock += dt;
      let budget = 2;
      for (const [key, c] of cells) {
        if (!c.dirty) continue;
        c.dirty = false;
        rebuild(key, c);
        if (--budget === 0) break;
      }
      let build = BUILD_BUDGET;
      for (const [key, [ix, iy, iz]] of pending) {
        if (!cells.has(key)) newCell(ix, iy, iz, key); else pending.delete(key);
        if (--build === 0) break;
      }
      sweep -= dt;
      if (sweep <= 0) {
        sweep = 1;
        for (const [key, c] of cells) {
          if (clock - c.used < CELL_TTL) continue;
          if (c.collider) world.removeCollider(c.collider, false);
          cells.delete(key);
          const [ix, , iz] = key.split(',').map(Number);
          onCell?.(ix, iz, false);
        }
      }
      if (!world.bodies.len()) { acc = 0; alpha = 1; return; }
      acc = Math.min(acc + dt, STEP * MAX_SUBSTEPS);
      while (acc >= STEP) {
        for (const [b, s] of tracked) {
          const t = b.translation(), q = b.rotation();
          s[0] = t.x; s[1] = t.y; s[2] = t.z; s[3] = q.x; s[4] = q.y; s[5] = q.z; s[6] = q.w;
        }
        for (const fn of before) fn(STEP);
        world.step();
        acc -= STEP;
      }
      alpha = acc / STEP;
    },
    stats: () => ({ bodies: world.bodies.len(), staticCells: cells.size, pending: pending.size }),
  };
}
