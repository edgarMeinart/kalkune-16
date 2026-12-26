import * as THREE from 'three';
import { BTR, CAR, dirOf, meet } from './things.js';
import { groundOnly } from './thingKinds.js';
import { GROUP_STATIC } from './physics.js';

// The trees that vehicles press down and that bullets and blasts lean (AGENTS.md section 2bb). trees.js draws them and
// knows their places; this file knows when a tree leans, how far, and how it moves there.
//
// - The state of a tree is an angle `a` (steps of 1.5 degrees), a direction `d` (as a thing that falls) and the height `y` (dm) where
//   the trunk bends. 1..17 = it leans (30 after more rams), FELLED = it lies on its crown, FLAT = a vehicle went over the crown. The
//   angle only grows. The server keeps it (game/trees.rs, `welcome.town.trees`); the motion is each page's own.
// - What a vehicle can do comes from its mass, its speed, its push and the diameter of the trunk (`ram`). A tree that is too strong
//   stops it, leans a little, and is weaker for the next time. A bush (< BUSH) bows under each vehicle and comes up again, not all
//   the way.
// - The page that simulates the vehicle, or that fired the rocket, tells the server. Bullets: the page of the shooter tells which
//   trunks they went through (`land.tr`), the server adds up the damage and says how the tree leans.

export const STEP = Math.PI / 120, FELLED = 58, FLAT = 63, LEAN_MAX = 17, RAM_MAX = 30;
const DIRS = 64, LIST = 24;
const P = { chip: 4, shard: 6, dustBook: 18 };      // the particles of fx.js
export const BUSH = 0.06;                // m: the diameter below which a stem only bows
const BREAKS = 0.1;                      // m: a thicker trunk breaks, a thinner one bows
const STOPS = 0.12;                      // m: a thicker trunk is a wall for a vehicle
const LOG = 0.12, LOG_UP = 0.14;         // m: a thicker trunk on the ground is a bump, so high
const CAR_MIN = 0.4, CRAWL = 0.8;        // m/s
const AGAIN = 0.6;                       // s between two rams of one tree
const FAR = 200;                         // m: the motion shows up to here
const WITNESS = [0.4, 1.4];              // s: a page near a blast of another player tells the server what still stands
const V_BLAST = 9;
/** arm = the height at which it pushes (m); soft = how much its own body takes of the hit; pull = its push without speed (N); keep = the
 * part of the way to the ground that a bush stays down. */
export const PUSH = [{ arm: 0.5, soft: 5, pull: 5000, keep: 0.35 }, { arm: 1.0, soft: 1, pull: 80000, keep: 0.7 }];

/** The damage by bullets that fells a trunk of the diameter `D` (m). */
export const strength = (D) => Math.max(40, Math.round(6000 * D * D));
/** The moment (N m) that breaks it; a tree that leans is weaker. */
const moment = (D, a) => 1.6e6 * D ** 3 * (1 - Math.min(a, FELLED) / 70);

/**
 * A vehicle of the kind `kind` and `mass` kg hits a trunk of the diameter `D` at the angle `a` with `v` m/s: the speed that it keeps
 * (null = the tree stops it) and the new angle of the tree.
 */
export function ram(kind, mass, v, D, a = 0) {
  const K = PUSH[kind], M = moment(D, a), need = 0.5 * M * K.soft, have = 0.5 * mass * v * v;
  if (have > need || K.pull * K.arm >= M) return { left: Math.max(Math.sqrt(Math.max(0, v * v - 2 * need / mass)), Math.min(v, CRAWL)), a: FELLED };
  return { left: null, a: Math.min(RAM_MAX, Math.max(a, Math.round(a + LEAN_MAX * have / need))) };
}
/** The angle of a trunk of the diameter `D` at `dist` m from a blast of the radius `R`. */
export function blown(R, dist, D) {
  const k = 0.07 * R * Math.max(0, 1 - dist / (1.5 * R)) / D;
  return k >= 1 ? FELLED : Math.round(LEAN_MAX * k ** 1.5);
}
/** The new angle of a bush after a vehicle went over it. */
export const pressed = (kind, a) => Math.max(a, Math.round(a + (FELLED - a) * PUSH[kind].keep));

/** The point of the trunk of `t` that is `y` m from its foot (`bent` of the shaders). */
export function trunkPoint(t, y, out) {
  const [fx, fz, y0, L] = t.fall ?? [0, 0, 0, 1], full = Math.hypot(fx, fz), lx = (t.leanX ?? 0) * y, lz = (t.leanZ ?? 0) * y;
  if (full < 1e-4 || y <= y0) return out.set(t.x + lx, t.y + y, t.z + lz);
  const dx = fx / full, dz = fz / full, k = full / Math.max(L, 0.01), a = Math.min(full, (y - y0) * k), over = Math.max(y - y0 - Math.max(L, 0.01), 0), q = lx * dx + lz * dz;
  const along = (1 - Math.cos(a)) / k + over * Math.sin(a) + q * (Math.cos(a) - 1);
  return out.set(t.x + lx + dx * along, t.y + y0 + Math.sin(a) / k + over * Math.cos(a) - q * Math.sin(a), t.z + lz + dz * along);
}

const _v = new THREE.Vector3(), _w = new THREE.Vector3(), _p = new THREE.Vector3(), _q = new THREE.Quaternion(), _m = new THREE.Matrix4();
const _ray = new THREE.Ray(), UP = new THREE.Vector3(0, 1, 0);
const angleOf = (d) => d / DIRS * 2 * Math.PI;
const clamp = THREE.MathUtils.clamp;

/** The pale wood where a trunk broke: a ring of splinters of the radius 1. */
function splinters() {
  const pos = [], N = 15, rand = (k) => { const s = Math.sin(k * 91.7 + 3.1) * 43758.5; return s - Math.floor(s); };
  const spike = (a, r, w, h, lean) => {
    const c = Math.cos(a), s = Math.sin(a), at = (u, v, y) => [c * v - s * u, y, s * v + c * u];
    const b = [at(-w, r, -0.6), at(w, r, -0.6), at(0, r - w, -0.6)], top = at(0, r * lean, h);
    for (let i = 0; i < 3; i++) pos.push(...b[i], ...top, ...b[(i + 1) % 3]);
  };
  for (let i = 0; i < N; i++) spike(i / N * 2 * Math.PI, 0.86, 0.2, 0.7 + 2.6 * rand(i) ** 2, 0.95);
  for (let i = 0; i < 7; i++) spike(i / 7 * 2 * Math.PI + 0.3, 0.45, 0.24, 0.5 + 1.6 * rand(i + 40), 0.8);
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
  g.computeVertexNormals();
  return g;
}

export function createTreeFall({ scene, camera, renderer, trees, physics, world, terrain, fx, audio, lights }) {
  const { RAPIER } = physics;
  const state = new Map();                 // the number of a tree -> [a, d, y], also of trees that are not loaded
  const moving = new Map();                // tree -> its motion
  const bowed = new Set();                 // bushes under a vehicle in this frame
  const late = [];                         // trees that wait for their angle on the ground (a page that comes later)
  let cars = null, clock = 0;

  // ---------------------------------------------------------------- where a tree comes to rest
  function groundY(x, z, y) {
    _ray.origin.set(x, y + 6, z);
    _ray.direction.set(0, -1, 0);
    const d = groundOnly(() => world.rayDistance(_ray, 14));
    return d < 14 ? y + 6 - d : terrain.baseY(x, z);
  }
  /** The angle (rad) of tree `t` that lies in the direction (dx, dz): on the ground, on its crown, or against a wall. */
  function restAngle(t, a, dx, dz, y0) {
    const reach = 0.7 * t.h, crown = trees.crown(t);
    const slope = Math.atan2(groundY(t.x + dx * reach, t.z + dz * reach, t.y) - t.y, reach);
    const prop = Math.atan2(Math.min(1.2, 0.3 * crown.r) * (a >= FLAT ? 0.3 : 1), crown.y);
    const lies = clamp(Math.PI / 2 - slope - prop, 0.7, 2);
    _ray.origin.set(t.x, t.y + y0 + 0.6, t.z);
    for (let k = 0.2; k < lies - 0.2; k += 0.1) {
      _ray.direction.set(dx * Math.sin(k), Math.cos(k), dz * Math.sin(k));
      if (groundOnly(() => world.rayDistance(_ray, reach)) < reach) return Math.max(0.1, k - 0.06);
    }
    return lies;
  }
  /** Where the state [a, d, y] brings tree `t`: the turn, the height and the length of the bow. */
  function goal(t, [a, d, y], exact = true) {
    const D = 2 * t.r, c = Math.cos(angleOf(d)), s = Math.sin(angleOf(d)), broken = D >= BREAKS;
    if (a < FELLED) {
      const L = broken ? 0.09 * t.h : 0.5 * t.h, k = a * STEP;
      return { x: c * k, z: s * k, y0: Math.max(0, y / 10 - 0.5 * L), L };
    }
    const y0 = broken ? Math.max(0.15 + 0.3 * t.hash, y / 10) : 0;
    const k = exact ? restAngle(t, a, c, s, y0) : 1.45;
    return { x: c * k, z: s * k, y0, L: broken ? 0.1 + 0.5 * D : (D < BUSH ? 0.5 : 0.25) * t.h };
  }

  // ---------------------------------------------------------------- the pale wood of the broken trunks
  const WOOD = 256;
  const wood = new THREE.InstancedMesh(splinters(), new THREE.MeshStandardMaterial({ name: 'k16_tree_wood', color: 0xb08d5e, roughness: 0.95, side: THREE.DoubleSide }), WOOD);
  wood.name = 'tree_splinters';
  wood.count = 0;
  wood.frustumCulled = false;
  wood.castShadow = false;
  wood.receiveShadow = true;
  lights?.patchTree(wood);
  scene.add(wood);
  const broken = new Set();
  function showWood() {
    let n = 0;
    for (const t of [...broken].slice(-WOOD)) {
      if (!t.shown) continue;
      const r = t.r * 0.97;
      _m.makeRotationY(6.28 * t.hash).scale(_v.set(r, Math.min(0.28, 1.4 * r), r)).setPosition(trees.trunkOver(t, t.fall[2], _p));
      wood.setMatrixAt(n++, _m);
    }
    wood.count = n;
    wood.instanceMatrix.needsUpdate = true;
  }

  // ---------------------------------------------------------------- the trunks in the physics, near the vehicles of this page
  const trunks = new Map();                // tree -> { col, turn }
  let trunkT = 0;
  function dropTrunk(t) {
    const k = trunks.get(t);
    if (!k) return;
    physics.world.removeCollider(k.col, false);
    trunks.delete(t);
  }
  function trunkShape(t) {
    const lies = state.get(t.id)?.[0] >= FELLED;
    if (lies) {      // a log: only its top stands out of the ground
      const len = 0.55 * t.h, l = Math.hypot(t.fall[0], t.fall[1]);
      if (2 * t.r < LOG || l < 1.1) return null;
      const dx = t.fall[0] / l, dz = t.fall[1] / l, x = t.x + dx * len, z = t.z + dz * len;
      _v.set(t.x + 0.5 * dx, groundY(t.x, t.z, t.y), t.z + 0.5 * dz);
      _w.set(x, groundY(x, z, t.y), z);
      const mid = _p.addVectors(_v, _w).multiplyScalar(0.5);
      mid.y += LOG_UP - t.r;
      _w.sub(_v);
      return { half: 0.5 * _w.length(), mid, dir: _w.normalize() };
    }
    trees.trunkOver(t, 0, _v);
    trees.trunkOver(t, 3, _w);
    const mid = _p.addVectors(_v, _w).multiplyScalar(0.5);
    _w.sub(_v);
    return { half: 0.5 * _w.length() + 0.1, mid, dir: _w.normalize() };
  }
  function moveTrunks(dt) {
    if ((trunkT -= dt) > 0) return;
    trunkT = 0.1;
    const wanted = new Set();
    for (const C of cars?.cars ?? []) {
      if (!C.body || !cars.isMine(C.c) || C.body.isSleeping()) continue;
      const r = 8 + 0.5 * C.vel.length();
      trees.near(C.pos.x, C.pos.z, r + 16, (t) => {
        if (2 * t.r < STOPS || moving.get(t)?.falls) return;
        if (t.down || Math.hypot(t.x - C.pos.x, t.z - C.pos.z) < r) wanted.add(t);
      });
    }
    for (const t of [...trunks.keys()]) if (!wanted.has(t)) dropTrunk(t);
    for (const t of wanted) {
      const old = trunks.get(t), turn = t.fall[0] + 7 * t.fall[1];
      if (old?.turn === turn) continue;
      const s = trunkShape(t);
      if (!s) { dropTrunk(t); continue; }
      // a tree that sways keeps its collider: a new one for each move would let the vehicle at it sink into the trunk
      const col = old?.col ?? physics.world.createCollider(RAPIER.ColliderDesc.cylinder(s.half, t.r).setFriction(0.6).setCollisionGroups(GROUP_STATIC));
      if (old) col.setHalfHeight(s.half);
      col.setTranslation(s.mid);
      col.setRotation(_q.setFromUnitVectors(UP, s.dir));
      trunks.set(t, { turn, col });
    }
  }

  // ---------------------------------------------------------------- the motion
  const seen = (t) => (t.x - camera.position.x) ** 2 + (t.z - camera.position.z) ** 2 < FAR * FAR;
  const leafOf = (t) => (trees.conifer(t) ? 0x39482a : [0xa9792c, 0x8f5a24, 0x7d6b2c][Math.floor(t.hash * 3)]);
  function leaves(t, n, speed) {
    const c = trees.crown(t);
    trees.trunkOver(t, 0, _v);
    const l = Math.hypot(t.fall[0], t.fall[1]), k = l > 1e-3 ? Math.sin(l) / l : 0;
    _v.x += t.fall[0] * k * c.y; _v.z += t.fall[1] * k * c.y; _v.y += Math.max(0.5, Math.cos(l) * c.y);
    fx.particles({ n: Math.round(n * Math.min(1, c.r / 3)), p: _v, jitter: 0.6 * c.r, v: _w.set(0, 0.2 * speed, 0), spread: speed, tile: P.chip, color: leafOf(t), size: 0.045, life: [1.5, 4], gravity: 0.16, drag: 1.8, spin: 6, hold: true, sizeJitter: 0.5 });
  }
  function chips(t, y, dx, dz, n) {
    trees.trunkOver(t, y, _p);
    fx.particles({ n, p: _p, jitter: t.r, dir: _w.set(dx, 0.7, dz).normalize(), cone: 0.9, speed: [1, 4.5], tile: P.shard, color: 0xb08d5e, size: [0.03, 0.025], life: [0.7, 1.5], gravity: 1, drag: 0.4, spin: 10, stretch: 0.12, hold: true });
  }
  const motion = (t) => {
    let m = moving.get(t);
    if (!m) moving.set(t, m = { x: t.fall[0], z: t.fall[1], y0: t.fall[2], L: t.fall[3], vx: 0, vz: 0, w: 0, falls: false, to: { x: t.fall[0], z: t.fall[1], y0: t.fall[2], L: t.fall[3] } });
    return m;
  };
  const put = (t, m) => trees.bend(t, m.x, m.z, m.y0, m.L);
  /** Tree `t` is at its place without a motion. */
  function snap(t, s, exact) {
    moving.delete(t);
    const g = s ? goal(t, s, exact) : { x: 0, z: 0, y0: 0, L: 1 };
    trees.bend(t, g.x, g.z, g.y0, g.L);
    settle(t, s);
  }
  function settle(t, s) {
    const down = !!s && s[0] >= FELLED;
    if (down !== t.down) { t.down = down; trees.recheck(); }
    if (down && 2 * t.r >= BREAKS) broken.add(t); else broken.delete(t);
    woodDue = true;
    shadowDue = true;
  }
  let woodDue = false, shadowDue = false, shadowT = 0;
  /** Tree `t` goes to the state `s`, pushed with `v` m/s at the height `arm`. */
  function go(t, s, was, v, arm = 1) {
    if (!seen(t)) { snap(t, s, true); return; }
    const m = motion(t), D = 2 * t.r, falls = s[0] >= FELLED && !(was >= FELLED);
    m.to = goal(t, s);
    const dx = m.to.x - m.x, dz = m.to.z - m.z, way = Math.hypot(dx, dz) || 1;
    if (falls) {
      m.falls = true;
      m.w = Math.max(m.w, clamp(v / Math.max(2, 2 * arm + 0.1 * t.h), 0.25, 2.5));
      // a trunk breaks at once; only the way down takes time
      if (D >= BREAKS) { m.y0 = m.to.y0; m.L = m.to.L; }
      trees.trunkOver(t, m.to.y0, _p);
      const loud = clamp(0.3 + 2.2 * D, 0.3, 1);
      audio.play(D >= BREAKS ? 'tree_crack' : 'tree_snap', _p, loud, 0, null, clamp(1.25 - 0.9 * D, 0.75, 1.2));
      if (D >= BREAKS) chips(t, m.to.y0, dx / way, dz / way, 26);
      leaves(t, 40, 1.2);
      settle(t, s);
      dropTrunk(t);
    } else {
      const kick = clamp(0.05 * v, 0.05, 0.8);
      m.vx += dx / way * kick;
      m.vz += dz / way * kick;
      if (s[0] >= FELLED) { leaves(t, 24, 1); audio.play('tree_snap', _p.set(t.x, t.y + 0.5, t.z), 0.7); }
      else if (D >= BREAKS && s[0] - was >= 2) { audio.play('tree_snap', _p.set(t.x, t.y + 1.5, t.z), clamp(0.3 + D, 0.3, 0.8), 0, null, 0.85); leaves(t, 12, 0.6); }
      settle(t, s);
    }
  }
  function land(t, m, l) {
    const D = 2 * t.r, dx = m.to.x / l, dz = m.to.z / l;
    if (l > 1.1) {
      for (const k of [0.35, 0.6, 0.85]) {
        const x = t.x + dx * k * t.h, z = t.z + dz * k * t.h;
        fx.particles({ n: D >= BREAKS ? 5 : 2, p: _p.set(x, groundY(x, z, t.y) + 0.2, z), jitter: 0.5, spread: 1.6, v: _w.set(0, 0.7, 0), tile: P.dustBook, color: 0x7a6a55, alpha: 0.4, size: [0.5, 1.9], life: [1, 2], drag: 1.8 });
      }
    }
    leaves(t, 60, 2.4);
    if (D < BUSH) return;
    _p.set(t.x + dx * 0.5 * t.h, t.y + 0.5, t.z + dz * 0.5 * t.h);
    audio.play(D >= BREAKS ? 'tree_fall' : 'tree_snap', _p, clamp(0.35 + 1.8 * D, 0.35, 1), 0, null, clamp(1.2 - 0.8 * D, 0.8, 1.15));
  }
  function move(t, m, dt) {
    const { to } = m, over = bowed.has(t), soft = 1 - Math.exp(-6 * dt);
    m.y0 += (to.y0 - m.y0) * soft;
    m.L += (to.L - m.L) * soft;
    if (over) { m.vx = m.vz = 0; m.w = Math.max(m.w, 0.6); put(t, m); return; }
    const dx = to.x - m.x, dz = to.z - m.z, way = Math.hypot(dx, dz);
    if (m.falls) {
      const now = Math.hypot(m.x, m.z);
      m.w = (m.w + 14.7 / t.h * Math.max(0.12, Math.sin(Math.min(now, Math.PI / 2))) * dt) * Math.exp(-0.25 * dt);
      const step = m.w * dt;
      if (step < way) {
        m.x += dx / way * step;
        m.z += dz / way * step;
      } else {
        m.x = to.x;
        m.z = to.z;
        m.falls = false;
        const l = Math.hypot(to.x, to.z) || 1, back = 0.12 * Math.min(m.w, 2.5);
        m.vx = -to.x / l * back;
        m.vz = -to.z / l * back;
        m.w = 0;
        shadowDue = true;
        land(t, m, l);
      }
    } else {
      const w = t.down ? 9 : clamp(9 / Math.sqrt(t.h), 1.8, 6), c = 2 * w * (t.down ? 0.4 : 0.14);
      m.vx += (dx * w * w - m.vx * c) * dt;
      m.vz += (dz * w * w - m.vz * c) * dt;
      m.x += m.vx * dt;
      m.z += m.vz * dt;
      if (way < 0.002 && Math.hypot(m.vx, m.vz) < 0.01) {
        Object.assign(m, to);
        moving.delete(t);
        shadowDue = true;
      }
    }
    put(t, m);
  }

  // ---------------------------------------------------------------- the state
  const told = [];
  let toldV = 0;
  /** This page saw it first: the server and the others get it. */
  function tell(t, a, d, y, v, arm) {
    if (!apply(t.id, a, d, y, v, arm)) return;
    told.push(t.id, a, d, y);
    toldV = Math.max(toldV, v);
  }
  function apply(id, a, d, y, v, arm) {
    const old = state.get(id);
    if (old && old[0] >= a) return false;
    const s = [a, d, y], t = trees.get(id);
    state.set(id, s);
    if (t) go(t, s, old?.[0] ?? 0, v, arm);
    return true;
  }

  // ---------------------------------------------------------------- the vehicles
  const rams = new Map();                  // tree -> the time of its last ram
  /** The trunk of `t` as a box of things.js `meet`, at the height at which the vehicle pushes. */
  const post = { c: new THREE.Vector3(), half: new THREE.Vector3(), q: new THREE.Quaternion() };
  physics.beforeStep((dt) => {
    for (const C of cars?.cars ?? []) {
      if (!C.body || !cars.isMine(C.c) || C.body.isSleeping()) continue;
      const v = C.body.linvel();
      if (Math.hypot(v.x, v.z) < CAR_MIN) continue;
      const p = C.body.translation(), r = C.body.rotation(), size = C.kind ? BTR : CAR, K = PUSH[C.kind];
      _v.set(1, 0, 0).applyQuaternion(_q.set(r.x, r.y, r.z, r.w));
      const l = Math.hypot(_v.x, _v.z);
      if (l < 0.3) continue;                 // it lies on its side
      const car = { x: p.x + v.x * dt * 2, z: p.z + v.z * dt * 2, ux: _v.x / l, uz: _v.z / l };
      trees.near(car.x, car.z, size.z + 2.5, (t) => {
        const D = 2 * t.r;
        if (D < BUSH || t.down || Math.abs(p.y - t.y) > 2.5) return;
        trees.trunkOver(t, K.arm, post.c);
        post.half.set(t.r + 0.05, 1, t.r + 0.05);
        const n = meet(car, post, size), vn = n ? v.x * n.x + v.z * n.z : 0;
        if (vn < CAR_MIN) return;
        const s = state.get(t.id), a = s?.[0] ?? 0, hit = ram(C.kind, C.body.mass(), vn, D, a);
        const speed = Math.hypot(v.x, v.z), d = dirOf(v.x || n.x, v.z || n.z);
        // the trunk is a wall: it stops the vehicle in the physics
        if (hit.left === null) {
          if (clock - (rams.get(t) ?? -9) < AGAIN) return;
          rams.set(t, clock);
          if (hit.a > a) tell(t, hit.a, a >= 6 ? s[1] : d, s?.[2] ?? 0, speed, K.arm);
          return;
        }
        v.x -= n.x * (vn - hit.left);
        v.z -= n.z * (vn - hit.left);
        C.body.setLinvel(v, true);
        dropTrunk(t);
        // it breaks where the vehicle pushes; a trunk that bullets broke low down breaks there
        tell(t, FELLED, d, s && s[2] <= 10 * K.arm ? s[2] : 0, speed, K.arm);
      });
    }
  });
  const under = new Set();                 // "vehicle tree" of the bushes and logs that a vehicle is on: they count once
  function pressDown() {
    bowed.clear();
    const now = new Set();
    for (const C of cars?.cars ?? []) {
      const speed = Math.hypot(C.vel.x, C.vel.z);
      if (speed < 0.3 || (C.pos.x - camera.position.x) ** 2 + (C.pos.z - camera.position.z) ** 2 > 150 * 150) continue;
      const K = PUSH[C.kind], size = C.kind ? BTR : CAR, own = cars.isMine(C.c);
      _v.set(1, 0, 0).applyQuaternion(C.quat);
      const l = Math.hypot(_v.x, _v.z);
      if (l < 0.3) continue;
      const ux = _v.x / l, uz = _v.z / l, ahead = C.vel.x * uz - C.vel.z * ux >= 0 ? 1 : -1;      // the front (-z of the vehicle) or the rear leads
      const fx_ = uz * ahead, fz_ = -ux * ahead;      // the way of the leading end
      trees.near(C.pos.x, C.pos.z, size.z + 18, (t) => {
        if (Math.abs(C.pos.y - t.y) > 3) return;
        const rx = t.x - C.pos.x, rz = t.z - C.pos.z, side = rx * ux + rz * uz, along = rx * fx_ + rz * fz_;
        const D = 2 * t.r, s = state.get(t.id), key = `${C.c} ${t.id}`;
        const inside = Math.abs(side) < size.x + t.r && Math.abs(along) < size.z + 0.1;
        if (inside && (D < BUSH || moving.get(t)?.falls)) {
          // the leading end is `push` m past the foot: the trunk has to lean at least so much
          const k = Math.min(1.4, Math.atan2(size.z - along + 0.1, K.arm)), m = motion(t);
          const have = m.x * fx_ + m.z * fz_;
          if (D < BUSH || k > have) {
            bowed.add(t);
            if (D < BUSH) { const e = 0.35; m.x += (fx_ * k - m.x) * e; m.z += (fz_ * k - m.z) * e; m.L += (0.4 * t.h - m.L) * e; }
            else { m.x += fx_ * (k - have); m.z += fz_ * (k - have); }
          }
          now.add(key);
          if (D < BUSH && D > 0.025 && !under.has(key)) {
            leaves(t, 14, 1);
            audio.play('tree_snap', _p.set(t.x, t.y + 0.4, t.z), 0.35, 0, null, 1.25);
            if (own) {
              const a = Math.min(FELLED - 1, pressed(C.kind, s?.[0] ?? 0));
              if (a > (s?.[0] ?? 0)) tell(t, a, dirOf(fx_, fz_), 0, speed, K.arm);
            }
          }
          return;
        }
        if (!own || !t.down || s?.[0] !== FELLED || moving.get(t)?.falls) return;
        // the crown of a tree that lies: the vehicle presses it flat
        const q = Math.hypot(t.fall[0], t.fall[1]) || 1, dx = t.fall[0] / q, dz = t.fall[1] / q;
        for (let k = 0.3; k <= 0.85; k += 0.11) {
          const x = rx + dx * k * t.h, z = rz + dz * k * t.h;
          if (Math.abs(x * ux + z * uz) > size.x || Math.abs(x * uz - z * ux) > size.z) continue;
          tell(t, FLAT, s[1], s[2], speed, K.arm);
          break;
        }
      });
    }
    under.clear();
    for (const k of now) under.add(k);
  }

  // ---------------------------------------------------------------- the blasts
  const waits = [];
  const since = new Map();                 // the number of a tree -> the time of its last change by a blast
  function blastNow(p, R, first) {
    trees.near(p.x, p.z, Math.min(1.5 * R, R + 1.8), (t) => {
      const s = state.get(t.id), D = 2 * t.r, dist = Math.hypot(t.x - p.x, t.z - p.z);
      if (t.down || p.y < t.y - 3 || p.y > t.y + 0.8 * t.h) return;
      if (!first && clock - (since.get(t.id) ?? -9) < 3) return;
      // the pressure goes through no wall
      _w.set(t.x - p.x, clamp(p.y, t.y + 0.5, t.y + 4) - p.y, t.z - p.z);
      const way = _w.length();
      if (way > 0.6) {
        _ray.origin.copy(p).addScaledVector(_w, 0.15 / way);
        _ray.direction.copy(_w).divideScalar(way);
        if (groundOnly(() => world.rayDistance(_ray, way)) < way - t.r - 0.3 && p.y > t.y + 0.4) return;
      }
      const add = blown(R, dist, D), a = Math.min(FELLED, add >= FELLED ? FELLED : (s?.[0] ?? 0) + add);
      if (a <= (s?.[0] ?? 0)) return;
      const high = p.y - t.y, y = dist < 1.2 && high > 0.3 && high < 0.6 * t.h ? high : 0.3 + 1.1 * t.hash;
      since.set(t.id, clock);
      tell(t, a, dist > 0.05 ? dirOf(t.x - p.x, t.z - p.z) : Math.floor(t.hash * DIRS), a >= FELLED && D >= BREAKS ? clamp(Math.round(10 * y), 0, 255) : s?.[2] ?? 0, V_BLAST, 1);
    });
  }

  function exact() {
    for (let n = 0; n < 6 && late.length; n++) {
      const t = late.pop(), s = state.get(t.id);
      if (s && trees.get(t.id) === t && !moving.has(t)) snap(t, s, true);
    }
  }
  /** The trees of a tile came, or all: they take their state. */
  function take(list) {
    for (const t of list) {
      const s = state.get(t.id);
      if (!s) continue;
      snap(t, s, false);
      if (s[0] >= FELLED) late.push(t);
    }
  }
  trees.onSet = take;

  return {
    /** vehicles.js: the vehicles that press them. */
    setCars(v) { cars = v; },
    /** The server (game.js): `onLean([number, angle, direction, height, ...], speed)`. */
    onLean() {},
    blast(p, radius, own) {
      if (own) blastNow(p, radius, true);
      else waits.push([clock + WITNESS[0] + Math.random() * (WITNESS[1] - WITNESS[0]), p.clone(), radius]);
    },
    /** An own bullet of `dmg` flies `len` m from `o` along `d`: the trunks on its way go to `out` as [number, the damage that fells it, dm]. */
    thru(o, d, len, dmg, out) {
      for (const h of trees.thru(o, d, len)) {
        if (out.length >= 8 || out.some(([i]) => i === h.t.id)) continue;
        out.push([h.t.id, strength(2 * h.t.r), clamp(Math.round(10 * h.y), 0, 255)]);
        this.hit(h, d, dmg);
      }
    },
    /** The look of a bullet in a trunk (trees.js `thru`). */
    hit({ t, y, r }, d, dmg) {
      trees.trunkOver(t, y, _p).addScaledVector(d, -r);
      fx.particles({ n: 7, p: _p, dir: _w.copy(d).multiplyScalar(-1).addScaledVector(UP, 0.3).normalize(), cone: 0.6, speed: [1.5, 4], tile: P.shard, color: 0xb08d5e, size: 0.016, life: 0.9, gravity: 1, drag: 0.6, stretch: 0.3, hold: true });
      audio.play('hit_wood', _p, 0.8);
      if (!seen(t) || t.down) return;
      const m = motion(t), k = clamp(0.0006 * dmg / t.r, 0.004, 0.35) * Math.min(1, 0.3 + y / 4);
      m.vx += d.x * k;
      m.vz += d.z * k;
      if (k > 0.05) leaves(t, 5, 0.4);
    },
    /** How far a rocket flies to the first trunk that stops it, or Infinity. */
    wall(o, d, len) {
      for (const h of trees.thru(o, d, len)) if (2 * h.r >= 0.07) return Math.max(0, h.s - h.r);
      return Infinity;
    },
    // ---- the server
    setServer({ trees: f = [] }) {
      const next = new Map();
      for (let k = 0; k < f.length; k += 4) next.set(f[k], [f[k + 1], f[k + 2], f[k + 3]]);
      for (const id of [...state.keys()]) {
        if (next.has(id)) continue;
        state.delete(id);
        const t = trees.get(id);
        if (t) snap(t, null);
      }
      for (const [id, s] of next) state.set(id, s);
      take([...next.keys()].map(trees.get).filter(Boolean));
      told.length = 0;
    },
    lean(f, v) {
      for (let k = 0; k < f.length; k += 4) {
        since.set(f[k], clock);
        apply(f[k], f[k + 1], f[k + 2], f[k + 3], v);
      }
    },
    /** These trees are exactly so. */
    set(f) {
      for (let k = 0; k < f.length; k += 4) {
        const s = f[k + 1] ? [f[k + 1], f[k + 2], f[k + 3]] : null, t = trees.get(f[k]);
        if (s) state.set(f[k], s); else state.delete(f[k]);
        if (t) snap(t, s, true);
      }
    },
    reset() { this.setServer({}); },
    update(dt) {
      clock += dt;
      for (let i = waits.length - 1; i >= 0; i--) if (waits[i][0] <= clock) { const [, p, r] = waits.splice(i, 1)[0]; blastNow(p, r, false); }
      if (dt > 0) pressDown();
      for (const [t, m] of [...moving]) if (trees.get(t.id) === t) move(t, m, Math.min(dt, 0.05)); else moving.delete(t);
      moveTrunks(dt);
      exact();
      while (told.length) this.onLean(told.splice(0, LIST * 4), Math.min(40, Math.round(toldV)));
      toldV = 0;
      for (const t of broken) if (trees.get(t.id) !== t) { broken.delete(t); woodDue = true; }
      if (woodDue) { woodDue = false; showWood(); }
      // the trees are casters of the static map: it is drawn again some times in a fall, and at its end
      shadowT -= dt;
      if (shadowT <= 0 && !shadowDue) for (const [t, m] of moving) if (m.falls && (t.x - camera.position.x) ** 2 + (t.z - camera.position.z) ** 2 < 3600) { shadowDue = true; break; }
      if (shadowDue && shadowT <= 0) { shadowDue = false; shadowT = 0.12; renderer.shadowMap.needsUpdate = true; }
    },
    state: (id) => (id === undefined ? { changed: state.size, moving: moving.size, trunks: trunks.size, wood: wood.count } : state.get(id) ?? null),
  };
}
