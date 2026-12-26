import * as THREE from 'three';
import { ConvexHull } from 'three/addons/math/ConvexHull.js';
import { ConvexGeometry } from 'three/addons/geometries/ConvexGeometry.js';

/**
 * The BTR-80 as a kind of vehicles.js: its numbers (`btrKind`), its turret (`slew`), its model (`createBtrModel`).
 * web/public/btr.glb and btr_meta.json come from blender/build_btr.py; the meta has all places in the frame of the vehicle
 * (forward −Z, up +Y, right +X, the origin on the ground midway between the first and the last axle).
 * Seats: 0 driver, 1 commander, 2 gunner, 3..7 troops. Wheels: FL FR 2L 2R 3L 3R RL RR.
 */

const rad = THREE.MathUtils.degToRad, clamp = THREE.MathUtils.clamp;
const MASS = 13600, G = 9.81;
export const BTR_WHEELS = 8;

// ---------------------------------------------------------------- the engine
// The diesel V8 KamAZ-7403 (260 hp at 2600 rpm, 785 N m), its 5 gears, and the low range of the transfer case as a crawler
// gear (`first` = 2: it starts in the 1st gear and goes to the crawler only on a slope that the 1st cannot carry).
export const BTR_ENGINE = {
  torque: [[600, 480], [1000, 660], [1500, 785], [1900, 780], [2300, 740], [2600, 700]],
  idle: 650, cutoff: 2720,
  gears: [7.38, 14.1, 7.82, 4.03, 2.50, 1.53, 1.00],
  names: ['R', 'L', '1', '2', '3', '4', '5'], first: 2,
  final: 6.86, eff: 0.85, radius: 0.56,
  engineBrake: 190,
  reverseMax: 11 / 3.6,
  up: [null, null, [1900, 2450], [1750, 2450], [1700, 2450], [1700, 2450]],
  down: [null, null, null, [850, 1150], [950, 1350], [950, 1400], [1000, 1450]],
  kick: 2350,                        // rpm: it goes down early on a slope when the lower gear stays under this
  margin: 1.03, shift: 0.45, bite: 0.25, hold: 1.1, holdBraking: 0.5,
  clutch: 1000, mass: MASS,
  rev: [2600, 1700],
  foot: [3.2, 6],                    // the air brakes come on and let go with a delay
  wheelbase: 3.7,                    // from the first axle to the middle of the two rear ones: these do not steer
  lock: 0.38, turnGrip: 0.42,
  steerS: 0.65, steerBack: 1.5,
};

// ---------------------------------------------------------------- the turret
export const TURRET = { yawRate: rad(60), pitchRate: rad(45), min: rad(-4), max: rad(60) };
const turn = (a) => a - 2 * Math.PI * Math.round(a / (2 * Math.PI));
const step = (x, d, max) => x + clamp(d, -max, max);
/** One step of the turret `T` { yaw, pitch } (rad, against the hull) toward `yaw`, `pitch`: the short way, at its rates, in its limits. */
export function slew(T, yaw, pitch, dt) {
  T.yaw = turn(step(T.yaw, turn(yaw - T.yaw), TURRET.yawRate * dt));
  T.pitch = step(T.pitch, clamp(pitch, TURRET.min, TURRET.max) - T.pitch, TURRET.pitchRate * dt);
  return T;
}
const _qi = new THREE.Quaternion(), _d = new THREE.Vector3();
/** The world direction `dir` as { yaw, pitch } against a hull with the rotation `quat`. */
export function toHull(dir, quat, out) {
  _d.copy(dir).applyQuaternion(_qi.copy(quat).invert());
  out.yaw = Math.atan2(-_d.x, -_d.z);
  out.pitch = Math.atan2(_d.y, Math.hypot(_d.x, _d.z));
  return out;
}

// ---------------------------------------------------------------- the 4 suspension bytes of a frame
export const NIBBLE = 0.03;          // m of suspension length for 1
/** The 8 suspension lengths (m) as nibbles into 4 bytes: wheel i = the low (even) or the high (odd) half of byte i >> 1. */
export function packNibbles(susp, view, at) {
  const n = (i) => clamp(Math.round(susp[i] / NIBBLE), 0, 15);
  for (let b = 0; b < 4; b++) view.setUint8(at + b, n(2 * b) | n(2 * b + 1) << 4);
}
/** The lengths from the bytes `b` at `at`, each wheel moved toward its new value by `k` (a nibble is 3 cm: a jump). */
export function unpackNibbles(b, at, susp, k = 1) {
  for (let i = 0; i < BTR_WHEELS; i++) susp[i] += ((i & 1 ? b[at + (i >> 1)] >> 4 : b[at + (i >> 1)] & 15) * NIBBLE - susp[i]) * k;
  return susp;
}

// ---------------------------------------------------------------- the numbers
const vec = (a) => new THREE.Vector3().fromArray(a);
const boxOf = (points) => new THREE.Box3().setFromPoints(points);
/** The faces of a convex hull as planes, without the doubles. */
function planesOf(points) {
  const out = [];
  for (const f of new ConvexHull().setFromPoints(points).faces) {
    if (!out.some((p) => p.normal.dot(f.normal) > 0.9998 && Math.abs(p.constant + f.constant) < 2e-3)) out.push(new THREE.Plane(f.normal.clone(), -f.constant));
  }
  return out;
}

/** The kind of the BTR for vehicles.js from btr_meta.json. */
export function btrKind(meta) {
  const m = meta, R = m.wheel.radius, axles = m.wheel.positions;
  const REST = 0.42, RIDE = 8 * NIBBLE;                     // m: the hanging wheel; standing (the nibble 8)
  const hulls = m.hulls.map((h) => h.map(vec));
  const box = boxOf(hulls.flat());
  const size = box.getSize(new THREE.Vector3());
  // the players also stand against the wheels: a plate over the 4 wheels of each side
  const rows = [0, 1].map((side) => {
    const w = axles.filter((_, i) => i % 2 === side), x = w[0][0], z = w.map((p) => p[2]);
    return new THREE.Box3(new THREE.Vector3(x - m.wheel.width / 2, 0.12, Math.min(...z) - 0.8 * R), new THREE.Vector3(x + m.wheel.width / 2, 2 * R, Math.max(...z) + 0.8 * R));
  });
  const corners = (b) => [0, 1, 2, 3, 4, 5, 6, 7].map((i) => new THREE.Vector3(i & 1 ? b.max.x : b.min.x, i & 2 ? b.max.y : b.min.y, i & 4 ? b.max.z : b.min.z));
  const troop = (s) => (m.seats[s][0] < 0 ? 'L' : 'R');
  const ofAll = (x) => Array(BTR_WHEELS).fill(x);
  return {
    id: 1, hp: 1500, seats: 8, mags: [50, 250], meta,      // the rounds of the KPVT and the PKT (btrGuns.js)
    half: [size.x / 2, size.y / 2, size.z / 2], boxY: (box.min.y + box.max.y) / 2, boxZ: (box.min.z + box.max.z) / 2,
    wheels: axles.map((p) => [p[0], p[2]]), connectY: R + RIDE, rest: REST, radius: R, flatRadius: R - 0.07, wheelW: m.wheel.width,
    mass: MASS, com: [0, 0.80, 0], inertia: [68000, 75000, 14500],
    susp: { stiffness: 0.935 * G / (BTR_WHEELS * (REST - RIDE)), compression: 0.95, relaxation: 1.35, travel: 0.40, force: 68000 },
    antiRoll: 30000, leanH: 0.55,      // m: the turn tips the hull over with this arm (the wheels push without one in Rapier)
    axles: [[0, 1], [2, 3], [4, 5], [6, 7]],
    steerBy: [1, 1, 0.62, 0.62, 0, 0, 0, 0],
    drives: null,                                           // all wheels with contact, locked differentials
    driven: [0, 1, 2, 3, 4, 5, 6, 7],
    brakes: ofAll(9600), handbrake: 9000, hand: [0, 0, 0, 0, 1, 1, 1, 1], handSide: 0.45, parked: 13000, parks: ofAll(1),
    flatDrag: 1100, flatSlip: 0.8, flatSide: 0.85, flatPull: 0.0004,
    cdA: 3.3, slip: 1.1, wet: 0.88,
    // big lugged tyres with the air let down: more grip on the ground than a car
    grip: { asphalt: 1, tile: 0.9, plaster: 0.9, brick: 0.9, metal: 0.75, wood: 0.75, soft: 0.8, grass: 0.86 }, gripElse: 0.85, probe: 1.7,
    // the rolling resistance (part of the weight): 80 km/h on the road, about 60 off it
    roll: { asphalt: 0.022, tile: 0.022, plaster: 0.022, brick: 0.022, metal: 0.022, wood: 0.03, soft: 0.055, grass: 0.051 }, rollElse: 0.045,
    engine: BTR_ENGINE,
    near: 6.2, sphere: 4.6, ground: 5.5, built: 4.5, cabin: 0,
    // it swims: 6 points with the lift of the closed hull; no water comes in, the engine does not stall
    swims: true, cabinY: 1.25, cabinH: 1.55, lift: 1.62, liftFull: 1.62, nose: 1,
    floats: [-1.05, 1.05].flatMap((x) => [-2.9, 0, 2.9].map((z) => [x, z])), drag: [0.13, 0.03], sink: 1.1,
    jet: { force: MASS * 0.89, turn: 0.42, back: 0.6 },
    floorY: 0.56,
    doorsOf: [['hatch_driver'], ['hatch_commander'], ...[2, 3, 4, 5, 6, 7].map((s) => [`door_${troop(s)}_up`, `door_${troop(s)}_down`])],
    doorInfo: m.hinges,
    hitDv: 0.18,                                            // a car that it rams hardly slows it
    armour: true, flames: 2, push: 0.1, lifts: 1.2, wreckTurn: 5000,
    hulls: hulls.map((h) => Float32Array.from(h.flatMap((p) => p.toArray()))),
    boxes: [...hulls.map(boxOf), ...rows],
    // what a car meets: an upright box, only for cars. On the sloped nose it would ride up onto the roof
    bumper: new THREE.Box3(new THREE.Vector3(-1.36, 0.22, box.min.z + 0.25), new THREE.Vector3(1.36, 1.3, box.max.z - 0.15)),
    planes: [...hulls.map(planesOf), ...rows.map((b) => planesOf(corners(b)))],
    shell: () => {
      const g = hulls.map((h) => new ConvexGeometry(h).attributes.position.array);
      const pos = new Float32Array(g.reduce((n, a) => n + a.length, 0));
      let at = 0;
      for (const a of g) { pos.set(a, at); at += a.length; }
      const geo = new THREE.BufferGeometry().setAttribute('position', new THREE.BufferAttribute(pos, 3));
      geo.computeVertexNormals();
      geo.computeBoundingSphere();
      return geo;
    },
    seat: m.seats.map(vec), seatYaw: m.looks.map(([x, , z]) => Math.atan2(-x, -z)),
    // (the two at the front lean to their windows: they see more of the road)
    eye: m.eyes.map((e, i) => (i < 2 ? vec(e).setZ(e[2] - 0.2) : vec(e))), exits: m.exits.map(vec),
    // (the smoke and the fire come out of the engine deck)
    points: { engine: vec(m.points.engine).setY(1.95), fuel: vec(m.points.fuel), exhaust: m.points.exhaust.map(vec) },
    lampAt: new THREE.Vector3(0, 1.3, box.min.z - 7),
    turret: { at: vec(m.turret.origin), guns: vec(m.guns.origin), muzzles: [vec(m.guns.muzzle_kpvt), vec(m.guns.muzzle_pkt)], sight: vec(m.guns.sight), eject: vec(m.guns.eject), ejectDir: vec(m.guns.ejectDir) },
  };
}

// ---------------------------------------------------------------- the turret of one vehicle
const _qy = new THREE.Quaternion(), _qp = new THREE.Quaternion();
const X = new THREE.Vector3(1, 0, 0), Y = new THREE.Vector3(0, 1, 0);
/** The game point of the turret point `p` (frame of the vehicle, the turret at rest) for the vehicle C; `guns` = it goes up with the guns. */
export function turretPoint(C, p, guns, out) {
  const T = C.K.turret;
  out.copy(p);
  if (guns) out.sub(T.guns).applyQuaternion(_qp.setFromAxisAngle(X, C.turret.pitch)).add(T.guns);
  return out.sub(T.at).applyQuaternion(_qy.setFromAxisAngle(Y, C.turret.yaw)).add(T.at).applyQuaternion(C.quat).add(C.pos);
}
/** The direction of the barrels in the game frame. */
export const gunLine = (C, out) => out.set(0, Math.sin(C.turret.pitch), -Math.cos(C.turret.pitch)).applyQuaternion(_qy.setFromAxisAngle(Y, C.turret.yaw)).applyQuaternion(C.quat);

// ---------------------------------------------------------------- the model
const DOOR_NAMES = ['door_L_up', 'door_L_down', 'door_R_up', 'door_R_down', 'hatch_driver', 'hatch_commander'];
/**
 * btr.glb as a template. `dress(C)` puts a copy into the group of vehicle `C` (vehicles.js), which stood without a picture
 * until the file came. `levels(geometry)` makes the levels of detail (lod.js).
 */
export async function createBtrModel({ gltf, autumn, lights, lods, levels }) {
  const tpl = gltf.scene, all = [];
  tpl.updateMatrixWorld(true);
  tpl.traverse((o) => { if (o.isMesh) all.push(o); });
  const inside = (o) => /_(enamel|gear|dash)$/.test(o.material.name);      // the materials of the cabin and of the inner turret
  // the burnt paint of the wreck
  const burnt = new Map();
  for (const o of all) {
    if (inside(o)) { o.castShadow = false; continue; }
    if (/glass|lamp/.test(o.material.name) || burnt.has(o.material)) continue;
    const m = o.material.clone();
    m.name = `${o.material.name}_burnt`;
    m.color.multiplyScalar(0.16);
    m.roughness = 1;
    m.metalness = Math.min(0.4, m.metalness);
    burnt.set(o.material, m);
  }
  const holder = new THREE.Group();
  for (const m of burnt.values()) holder.add(new THREE.Mesh(new THREE.BoxGeometry(0.01, 0.01, 0.01), m));
  autumn.patch(tpl);
  autumn.patch(holder);
  lights.patchTree(tpl);
  lights.patchTree(holder);
  await Promise.all([...new Set(all.map((o) => o.geometry))].map(levels));

  return {
    /** For the shader queue: each material in a scene of its own. */
    sample: () => { const g = tpl.clone(true); g.add(holder.clone(true)); return g; },
    dress(C) {
      const body = tpl.clone(true), node = (n) => body.getObjectByName(n) ?? null, own = new Map(), lamps = new THREE.Group();
      C.skins = [];
      C.inner = [];
      body.traverse((o) => {
        if (!o.isMesh) return;
        const n = o.material.name, lamp = /lamp/.test(n), glass = /glass/.test(n);
        o.castShadow = !lamp && !glass && !inside(o);
        o.receiveShadow = true;
        if (inside(o)) C.inner.push(o);
        if (glass) { o.renderOrder = 2; C.panesOf = [...(C.panesOf ?? []), o]; }
        if (lamp) {
          let m = own.get(n);
          if (!m) {
            own.set(n, m = o.material.clone());
            lamps.add(new THREE.Mesh(o.geometry, m));
          }
          o.material = m;
        } else if (burnt.has(o.material)) C.skins.push({ o, clean: o.material, burnt: burnt.get(o.material) });
      });
      autumn.patch(lamps);
      lights.patchTree(lamps);
      for (const [n, m] of own) {
        const front = !/rear|back|brake/.test(n);
        m.emissive.setHex(front ? 0xfff2dc : 0xff1e10);
        m.emissiveIntensity = 0;
        C[front ? 'lampFront' : 'lampRear'] = m;
      }
      for (let i = 0; i < BTR_WHEELS; i++) {
        const o = node(`btr_wheel_${i}`);
        if (o) Object.assign(C.wheels[i], { node: o, base: o.position.clone(), q0: o.quaternion.clone() });
      }
      C.steering = node('btr_steer');
      C.steerQ0 = C.steering?.quaternion.clone() ?? null;
      C.steerAxis = new THREE.Vector3(0, 0, 1);
      for (const n of DOOR_NAMES) {
        const o = node(n), D = C.doors[n];
        if (o && D) Object.assign(D, { node: o, q0: o.quaternion.clone() });
      }
      const turret = node('btr_turret'), guns = node('btr_guns');
      Object.assign(C.turret, { node: turret, guns, p0: turret.position.clone(), g0: guns.position.clone() });
      C.needles = ['needle_speed', 'needle_rpm'].map((n) => { const o = node(n); return o && { o, q0: o.quaternion.clone() }; });
      C.group.add(body);
      C.dressed = true;
      lods.add(C.group);
    },
  };
}
