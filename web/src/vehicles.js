import * as THREE from 'three';
import { OBB } from 'three/addons/math/OBB.js';
import { Capsule } from 'three/addons/math/Capsule.js';
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js';
import { capLevels, CAPS, valuesOf } from './lod.js';
import { bend, bendArrays } from './dent.js';
import { GROUP_STATIC } from './physics.js';
import { PoseTrack } from './remote.js';
import { P } from './fx.js';
import { createTracks } from './tracks.js';
import { CAR_ENGINE, drive, newDrive, steer } from './drive.js';
import { btrKind, createBtrModel, gunLine, packNibbles, slew, toHull, turretPoint, unpackNibbles } from './btr.js';
import { BTR_SOUNDS } from './audio.js';
import { setupDash } from './dash.js';

// the cars from this id on live in the garages (cars.json has the ones of the yard); paints of the Soviet catalogue
const YARD_CARS = 5;
const BEIGE = 0.36;    // the red channel of the beige paint in the texture (linear)
const PAINTS = ['#c9c2ae', '#2f5d8a', '#5d6f4a', '#b9851f', '#d8d6cd', '#6f1d1b', '#7f96a3', '#3a4a3c'];

/**
 * The vehicles of the site: a beige Moskvich-2140 SL in the yard of each house (web/public/cars.json, blender/build_car.py)
 * and the BTR-80 (btr.js). A vehicle `C` has its kind `C.K`: the numbers that differ are there (CAR below, `btrKind`).
 *
 * Physics: a Rapier body with a raycast vehicle controller (wheels; drive.js has the engine, the automatic
 * gearbox and the steering). The client that has the authority of a car (`auth` of the server, or
 * each car offline) simulates it and sends its state 30 times a second (`packState`, binary type 6); the other clients
 * draw it from the type-7 frames on the time line of the players (`applyRemote`, PoseTrack of remote.js) and move it
 * as a kinematic body. The server owns the seats, the damage, the fire, the explosion and the respawn.
 *
 * Car frame: forward −Z, up +Y, right +X; the origin on the ground midway between the axles (as the player yaw:
 * forward = (−sin yaw, 0, −cos yaw)). Pane indices: 0 windshield, 1 rear window, 2..5 doors FL FR RL RR (6 and 7 of the
 * server: the sedan has no such panes). Wheels FL FR RL RR. Seats: 0 driver, 1 front right, 2 rear left, 3 rear middle,
 * 4 rear right. btr.js says the seats and the wheels of the BTR.
 *
 * `setupVehicles(...)` returns V:
 *   cars                    the cars ({ c, group, body, hp, flat, glass, st, seats, auth, ... })
 *   me, offline             the own id (0xffff offline: then each car is simulated here)
 *   onRun, onCrash, onWake, onRest   hooks (game.js sends `run`, `crash`, `cwake`, `crest`)
 *   crash(c, ev)            the `crash` event of the server: the dent (dent.js), the lost doors and the windshield
 *   cover(c, left)          the car lies overturned and explodes in `left` s (< 0 = it stands again)
 *   remoteBodies            () => [{ id, pos (feet), vel, crouched }] of the living unseated remote players
 *   create(list)            the cars of `welcome.cars` or of cars.json ({ home: [x, y|null, z, yaw], kind, ... })
 *   dressBtr(gltf)          btr.glb is here: the BTRs, which stood without a picture, get it
 *   lookOf                  (id) => the world { yaw, pitch } of player `id`: the turret turns there (game.js)
 *   operator(c)             the seat whose player works the turret (2, or 0 while 2 is free), −1 = none
 *   gunPoint(c, k, out), gunDir(c, out), sightPoint, ejectPoint     the muzzle of gun `k`, the direction of the barrels, ...
 *   setAuth, setSeat, setDamage, fire, boom, respawn, push, breakPane, lowerWindow
 *   setControls(c, {throttle, brake, foot, steer, handbrake}), setLights(c, on), setHorn(c, on)
 *                           brake = brake, then reverse (S); foot = brake only (Space)
 *   update(dt, rt)          after physics.step: the drawn poses, wheels, lamps, effects, sounds, contacts
 *   ray(o, d, max, skip)    the car parts on a ray (bullets): [{ t, c, kind, pane, wheel, part, point, normal }]
 *   collide(capsule, skip)  the deepest contact of a player capsule with a car (not car `skip`), or false
 *   aim(ray, max), near(feet, max), seatPose, eye, exitPoint, throwPoint, packState, applyRemote, hud(c)
 *   setFlood(c, v, deep)    the water in a car of another client; onFlood(c, v, deep) = that of a mine car
 *   locked(c)               the water holds the doors: deep water, the cabin not full yet
 *   headUnder(c, s, lean)   the eye of seat `s` is under water; footPoints(c, s, out) = the ankles on the car floor
 *   holdDoor(c, s, t)       the door of seat `s` closes only after `t` s
 *   state(), hide(on), shell(c)
 */

// the hulls of the body start this high above the ground: a bump of the road meets the wheels, not the sills
const HULL_FLOOR = 0.28;
const MASS = 1100;
/** The Moskvich: kind 0. The places of its model come with the file (setupVehicles). */
const CAR = {
  id: 0, hp: 600, seats: 5,
  half: [0.80, 0.78, 2.10], boxY: 0.78, boxZ: 0,                                         // the box (half extents), as the server
  wheels: [[-0.6235, -1.20], [0.6235, -1.20], [-0.6185, 1.20], [0.6185, 1.20]],      // x, z of FL FR RL RR
  connectY: 0.41, rest: 0.22, radius: 0.30, flatRadius: 0.24, wheelW: 0.17,
  // The raycast wheels push sideways at the ground (no roll influence in Rapier): the centre of mass is lower than the
  // real 0.50 m, and each axle has an anti-roll bar (N per m of the difference of the two suspension lengths); else a
  // camber change of a road of the territory at speed rolls the car over
  mass: MASS, com: [0, 0.32, -0.15], inertia: [1797, 1810, 426],
  antiRoll: 26000, axles: [[0, 1], [2, 3]],
  // The suspension: a step of the road compresses a raycast wheel at once; the force cap (about 4 × the static load of
  // a wheel) and the damping keep a bump at speed from launching the car
  susp: { stiffness: 22, compression: 3.0, relaxation: 4.5, travel: 0.18, force: 12000 },
  steerBy: [1, 1, 0, 0],                 // the part of the steering angle of each wheel
  drives: [0, 0, 0.5, 0.5], driven: [2, 3],
  // the brake force of a wheel in N (Rapier takes it as the largest impulse of a step: × dt)
  // on dry asphalt, less with less grip (Rapier limits only the side force well); about 37 m from 100 km/h
  brakes: [3700, 3700, 1900, 1900], handbrake: 3000, hand: [0, 0, 1, 1], parked: 2500, parks: [0, 0, 1, 1],
  handSide: 0.06,                        // the part of the side grip that the wheels keep with the handbrake: the tail slides
  flatDrag: 1200,                        // N: the rolling drag of a flat tyre (a brake on its wheel): the car pulls to its side
  flatSlip: 0.35, flatSide: 0.5,         // the parts of the grip that a flat tyre keeps
  flatPull: 0.0011,                      // rad of steering at 10 m/s and more: a few metres in 100 m hands-off
  cdA: 0.5 * 1.2 * 0.55 * 1.95, rollN: 162,
  slip: 1.2, wet: 0.8,                   // the grip of a tyre on dry asphalt (Rapier friction slip), its part on wet ground
  grip: { asphalt: 1, tile: 0.9, plaster: 0.9, brick: 0.9, metal: 0.7, wood: 0.7, soft: 0.6, grass: 0.55 }, gripElse: 0.9, probe: 1,
  engine: CAR_ENGINE,
  // The loops of the engine (tools/fetch_sounds.py FLAT): [name, the engine speed of the recording]. Two neighbours mix
  // only in a narrow band, away from the engine speeds of a steady drive: two loops at once beat against each other.
  loops: [['car_idle', 800], ['car_low', 2400], ['car_rev', 4800]], bands: [[1000, 1600], [2700, 3300]],
  sounds: { start: 'car_start', open: 'car_door_open', close: 'car_door_close', horn: 'car_horn', skid: 'car_skid', crash: 'car_crash' },
  near: 6, sphere: 2.4, ground: 3, built: 2.5,      // m: players look for a contact; the sphere round it; the static ground under it
  // Deep water (`water`): the cabin is cabinH high with its middle at cabinY. The closed car floats (lift × its weight
  // when it is all under water), the water fills it up to the level outside in about FLOOD_S, and then it sinks
  // (liftFull). The lift is always too small for a level at which the water stops: each deep car fills to the end.
  swims: false, cabinY: 0.82, cabinH: 1.10, lift: 2.2, liftFull: 0.5, nose: 0.88,      // the engine pulls the nose down
  floats: [[-0.6, -1.5], [0.6, -1.5], [-0.6, 1.5], [0.6, 1.5]],
  drag: [0.68, 1.5],                     // the drag of the water: 1/m of the speed, 1/s for 1 m of water
  floorY: 0.24,
  doorsOf: [['door_FL'], ['door_FR'], ['door_RL'], ['door_RL'], ['door_RR']],
  hitDv: 3,                              // m/s in one step: a crash (`impact`)
  armour: false, flames: 1, push: 1, lifts: 6, wreckTurn: 600,       // the parts of a blast; the wreck jumps with this speed (m/s)
};
const SEAT_REACH = 6;                            // m from the origin of a BTR to the feet: as the server
const SEND_DT = 1 / 30;
const RUN_MIN = 4.2, CRASH_MIN = 6;
// A crash (`impact`): the change of the velocity in one step that opens it is `hitDv` of the kind; the steps that it adds up (a contact
// can need more than one), the time between two crashes; the server has the other rules
const HIT_STEPS = 3, CRASH_GAP = 0.5, CRASH_MAX = 90;
const TOUCH = 0.12;                              // m: a contact this near counts
const MAX_DENTS = 8;                             // as the server
const SHOVE_S = 0.6;                             // s: a rammed car that this page gets in this time takes the push
// the water at the engine that stalls it; it starts again after DRY_S s with less than DRY water
const STALL_WATER = 0.30, DRY = 0.05, DRY_S = 3;
const FLOOD_S = 18, DRAIN_S = 10, DEEP = 1.7;             // DEEP: m of water over the ground that cover the roof
const SEAT_MOVE = 0.12;                          // s: a player who left a seat and has another one of the same BTR by then only moved
const TRUNK_MIN = 0.07, TRUNK_TICK = 0.1;        // m: a thinner trunk (a bush) does not stop a car
const BOOM_R = 7, ROCKET_R = 5, C4_R = 9;
const WINDOW_DROP = 0.45;
const SEAT_PANE = [2, 3, 4, -1, 5];               // the door pane of each seat
const DOORS = ['door_FL', 'door_FR', 'door_RL', 'door_RR'];      // the bits 0..3 of `lost`; pane 2 + i is in door i
const LOST_WINDSHIELD = 1 << 4;
const DOOR_SWING = 1.22;
const DOOR_LIFE = 10;                            // s: a door that flew off leaves the physics
// the parts of the body for a bullet (car frame): the engine bay and the fuel tank
const ENGINE_BOX = new THREE.Box3(new THREE.Vector3(-0.40, 0.30, -1.70), new THREE.Vector3(0.40, 0.85, -0.80));
const TANK_BOX = new THREE.Box3(new THREE.Vector3(-0.55, 0.20, 1.35), new THREE.Vector3(0.35, 0.45, 1.85));
const NO_KEYS = Object.freeze({ throttle: 0, brake: 0, foot: 0, steer: 0, handbrake: 0 });
const ME_OFFLINE = 0xffff;
const UP = new THREE.Vector3(0, 1, 0);

const clamp = THREE.MathUtils.clamp;
const smooth = (a, b, x) => { const t = clamp((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t); };

const _v = new THREE.Vector3(), _w = new THREE.Vector3(), _u = new THREE.Vector3(), _n = new THREE.Vector3();
const _q = new THREE.Quaternion(), _qi = new THREE.Quaternion(), _qs = new THREE.Quaternion();
const _m = new THREE.Matrix4(), _ray = new THREE.Ray(), _box = new THREE.Box3();
const _o = new THREE.Vector3(), _d = new THREE.Vector3(), _a = new THREE.Vector3(), _b = new THREE.Vector3();
const X = new THREE.Vector3(1, 0, 0), Y = new THREE.Vector3(0, 1, 0);

/** `btrMeta` = btr_meta.json; `spots` = cars.json: { cars, btrs }. */
export async function setupVehicles({ scene, physics, world, fx, audio, lights, lods, autumn, town, pond, trees, occlusion, gltf, btrMeta, spots, camera, destruction }) {
  const RAPIER = physics.RAPIER;
  const tracks = createTracks({ scene, world, lights, waterOver: (p) => waterDepth(p.x, p.z, p.y) });
  const tpl = gltf.scene.getObjectByName('car') ?? gltf.scene;
  tpl.updateMatrixWorld(true);
  const toCar = new THREE.Matrix4().copy(tpl.matrixWorld).invert();
  const local = (name, fallback) => {
    const o = tpl.getObjectByName(name);
    return o ? o.getWorldPosition(new THREE.Vector3()).applyMatrix4(toCar) : fallback.clone();
  };
  // the empties of the model (blender/build_car.py), with fallbacks from the real sizes
  const seat = [0, 1, 2, 3, 4].map((s) => local(`seat_${s}`, new THREE.Vector3([-0.36, 0.36, -0.40, 0, 0.40][s], 0.48, s < 2 ? -0.05 : 0.75)));
  const eyeOf = seat.map((p, s) => local(`eye_${s}`, new THREE.Vector3(p.x, p.y + 0.62, p.z + 0.08)));
  const leanOf = { 1: local('lean_1', new THREE.Vector3(0.92, seat[1].y + 0.70, seat[1].z + 0.05)),
    2: local('lean_2', new THREE.Vector3(-0.92, seat[2].y + 0.70, seat[2].z + 0.05)),
    4: local('lean_4', new THREE.Vector3(0.92, seat[4].y + 0.70, seat[4].z + 0.05)) };
  const exitL = local('exit_L', new THREE.Vector3(-1.25, 0.05, 0.25)), exitR = local('exit_R', new THREE.Vector3(1.25, 0.05, 0.25));
  const lightFront = local('light_front', new THREE.Vector3(0, 1, -9.1));
  const enginePt = local('engine', new THREE.Vector3(0, 0.75, -1.35));
  const fuelPt = local('fuel', new THREE.Vector3(-0.1, 0.32, 1.6));
  const exhaustPt = local('exhaust', new THREE.Vector3(0.45, 0.25, 2.1));

  // the ray shell: closed, windows open; the colliders and the bullet test use it
  const shellNode = tpl.getObjectByName('ray_shell');
  let shellGeo = null;
  if (shellNode?.isMesh) {
    shellGeo = shellNode.geometry.clone().applyMatrix4(_m.multiplyMatrices(toCar, shellNode.matrixWorld));
    shellGeo.computeBoundingSphere();
    shellNode.visible = false;
  }
  // three hulls of the shell above the wheels: nose, cabin, tail; and their boxes for the players
  const hulls = [[], [], []];
  if (shellGeo) {
    const pos = shellGeo.attributes.position;
    for (let i = 0; i < pos.count; i++) {
      const x = pos.getX(i), y = pos.getY(i), z = pos.getZ(i);
      if (y < HULL_FLOOR) continue;
      hulls[z < -0.9 ? 0 : z <= 1.4 ? 1 : 2].push(x, y, z);
    }
  }
  const boxes = hulls.map((h, k) => {
    const b = new THREE.Box3();
    for (let i = 0; i < h.length; i += 3) b.expandByPoint(_v.set(h[i], h[i + 1], h[i + 2]));
    if (b.isEmpty()) {
      const [hx, , hz] = CAR.half, z0 = [-hz, -0.9, 1.4][k], z1 = [-0.9, 1.4, hz][k];
      b.set(new THREE.Vector3(-hx, 0.25, z0), new THREE.Vector3(hx, k === 1 ? 2 * CAR.boxY : 0.95, z1));
    }
    return b;
  });
  const KINDS = [
    { ...CAR, hulls: hulls.map((h) => Float32Array.from(h)), boxes, planes: null, seat, seatYaw: seat.map(() => 0), eye: eyeOf, exits: null, lampAt: lightFront, points: { engine: enginePt, fuel: fuelPt } },
    { ...btrKind(btrMeta), ...BTR_SOUNDS },
  ];
  const btrShell = KINDS[1].shell();

  // the doors at rest in the car frame (with their mirrors)
  const doorBoxes = DOORS.map((n) => {
    const o = tpl.getObjectByName(n);
    return o ? new THREE.Box3().setFromObject(o).applyMatrix4(toCar) : null;
  });

  // Fewer draw calls: the tailgate (it does not open) goes into the body; the tyre and the rim of a wheel are one mesh
  // (`userData.rim` = the rim alone: a burnt wheel). The steering wheel casts no shadow (it is inside).
  const merged = (meshes, parent) => mergeGeometries(meshes.map((m) => {
    m.updateMatrix();
    const g = m.geometry.clone();
    g.applyMatrix4(m.parent === parent ? m.matrix : _m.copy(parent.matrixWorld).invert().multiply(m.matrixWorld));
    for (const k of Object.keys(g.attributes)) if (!['position', 'normal', 'uv', 'tangent'].includes(k)) g.deleteAttribute(k);
    return g;
  }), false);
  const bodyNode = tpl.getObjectByName('body'), tailNode = tpl.getObjectByName('tailgate');
  if (bodyNode?.isMesh && tailNode?.isMesh && tailNode.material === bodyNode.material) {
    const g = merged([bodyNode, tailNode], bodyNode.parent);
    if (g) {
      g.applyMatrix4(_m.copy(bodyNode.matrix).invert());
      bodyNode.geometry = g;
      tailNode.removeFromParent();
    }
  }
  const lodJobs = [];
  const wheelGeo = {};      // FL.. -> { full, rim } (not in userData: a clone copies userData as JSON)
  for (const w of ['FL', 'FR', 'RL', 'RR']) {
    const node = tpl.getObjectByName(`wheel_${w}`);
    const tyre = node?.getObjectByName(`tyre_${w}`), rim = node?.getObjectByName(`rim_${w}`);
    if (!tyre?.isMesh || !rim?.isMesh || tyre.parent !== node || rim.parent !== node) continue;
    const both = merged([tyre, rim], node), alone = merged([rim], node);
    if (!both || !alone) continue;
    const mesh = new THREE.Mesh(both, tyre.material);
    mesh.name = `wheelmesh_${w}`;
    wheelGeo[w] = { full: both, rim: alone };
    tyre.removeFromParent();
    rim.removeFromParent();
    node.add(mesh);
    lodJobs.push(capLevels(alone, CAPS.hard));
  }
  tpl.getObjectByName('steering')?.traverse((o) => { o.castShadow = false; });
  // the levels of detail of the body and the wheels; the burnt paint
  tpl.traverse((o) => {
    if (!o.isMesh || o === shellNode) return;
    if (o.name === 'body' || o.parent?.name === 'body' || /^door_/.test(o.name) || /^door_/.test(o.parent?.name ?? '') || /^wheel_/.test(o.name) || /^wheel_/.test(o.parent?.name ?? '')) lodJobs.push(capLevels(o.geometry, CAPS.hard));
  });
  let bodyMat = null;
  tpl.traverse((o) => { if (o.isMesh && o.material.name === 'k16_car_body') bodyMat = o.material; });
  bodyMat ??= new THREE.MeshStandardMaterial({ name: 'k16_car_body', color: 0xa61b16, roughness: 0.38 });
  const burnt = bodyMat.clone();
  burnt.name = 'k16_car_burnt';
  burnt.color.multiplyScalar(0.12);
  burnt.roughness = 0.95;
  burnt.metalness = 0.3;
  const burntHolder = new THREE.Mesh(new THREE.BoxGeometry(0.01, 0.01, 0.01), burnt);
  burntHolder.visible = false;
  tpl.add(burntHolder);
  const dash = setupDash(tpl);
  autumn.patch(tpl);
  lights.patchTree(tpl);
  await Promise.all(lodJobs);

  const V = {
    cars: [], me: ME_OFFLINE, offline: true,
    tracks,                       // the marks of the tyres (tracks.js)
    boxed: null,                  // (place of a car) => true: a closed garage hides it (garages.js `hides`)
    onRun: null, onCrash: null, onWake: null, onRest: null, remoteBodies: () => [],
    lookOf: () => null,
  };
  let rt = Infinity;              // the server time of the time line (the players)
  let hidden = false;

  // ---------------------------------------------------------------- one car
  // The paint is beige in the texture of the body, with grey parts (chrome, rubber, the cabin) beside it: the coloured
  // texels get the colour `hex` and keep their light and shade.
  function repaint(m, hex) {
    const prev = m.onBeforeCompile, key = `${m.customProgramCacheKey()}|paint`, colour = { value: new THREE.Color(hex) };
    m.onBeforeCompile = (shader, r) => {
      prev.call(m, shader, r);
      shader.uniforms.uK16Paint = colour;
      shader.fragmentShader = 'uniform vec3 uK16Paint;\n' + shader.fragmentShader.replace('#include <map_fragment>', `#include <map_fragment>
        {
          vec3 k16p = diffuseColor.rgb;
          float k16paint = smoothstep(0.4, 0.6, (k16p.r - k16p.b) / max(k16p.r, 1e-3));
          diffuseColor.rgb = mix(k16p, uK16Paint * min(k16p.r / ${BEIGE.toFixed(3)}, 1.6), k16paint);
        }`);
    };
    m.customProgramCacheKey = () => key;
  }
  // The picture of a Moskvich: { group, wheels, panes, doors, ... }, parts of the vehicle `C` (makeVehicle).
  function carLook(c) {
    const group = tpl.clone(true);
    group.name = `car_${c}`;
    group.position.set(0, 0, 0);
    group.quaternion.identity();
    const node = (n) => group.getObjectByName(n);
    const wheels = ['wheel_FL', 'wheel_FR', 'wheel_RL', 'wheel_RR'].map((n, i) => {
      const o = node(n) ?? new THREE.Group();
      if (!o.parent) { o.position.set(CAR.wheels[i][0], CAR.radius, CAR.wheels[i][1]); group.add(o); }
      // the wheel mesh (tyre and rim), or the separate tyre meshes of another model
      const key = ['FL', 'FR', 'RL', 'RR'][i];
      const mesh = o.getObjectByName(`wheelmesh_${key}`) ?? null;
      const tyres = [];
      if (!mesh) o.traverse((m) => { if (m.isMesh && /tyre|tire|rubber/i.test(m.material.name + m.name)) tyres.push(m); });
      return { node: o, base: o.position.clone(), q0: o.quaternion.clone(), mesh, geo: wheelGeo[key] ?? null, burnt: false, tyres };
    });
    const panes = [];
    for (let i = 0; i < 8; i++) {
      const o = node(`glass_${i}`);
      panes.push(o ? { i, node: o, p0: o.position.clone(), q0: o.quaternion.clone(), drop: 0, target: 0, broken: false, crack: false, first: 0, count: 0, index: null } : null);
    }
    // own copies of the glass and lamp materials: the lamps and the broken panes of each car; the cars of the
    // garages (the ids after those of the yard) have the paint of their owner
    const holder = new THREE.Group();
    const own = new Map();
    group.traverse((o) => {
      if (!o.isMesh) return;
      const n = o.material.name;
      const paint = c < YARD_CARS || n !== 'k16_car_body' ? null : PAINTS[(c - YARD_CARS) % PAINTS.length];
      if (n === 'k16_car_glass' || n === 'k16_car_lamp_front' || n === 'k16_car_lamp_rear' || paint) {
        let m = own.get(n);
        if (!m) {
          m = o.material.clone();
          own.set(n, m);
          holder.add(new THREE.Mesh(burntHolder.geometry, m));
        }
        o.material = m;
      }
      if (o.name === 'ray_shell' || o === group.getObjectByName('ray_shell')) o.visible = false;
      else if (o.isMesh) { o.castShadow = n !== 'k16_car_lamp_front' && n !== 'k16_car_lamp_rear'; o.receiveShadow = true; }
    });
    autumn.patch(holder);
    if (own.has('k16_car_body')) repaint(own.get('k16_car_body'), PAINTS[(c - YARD_CARS) % PAINTS.length]);
    lights.patchTree(holder);
    const glassMat = own.get('k16_car_glass');
    // a shot from inside meets the back of a pane: both sides
    if (glassMat) { glassMat.transparent = true; glassMat.opacity = 0.35; glassMat.depthWrite = false; glassMat.side = THREE.DoubleSide; }
    // the lamps glow by `emissiveIntensity` (draw): the file has the strength 0, thus a black emissive colour
    own.get('k16_car_lamp_front')?.emissive.setHex(0xfff2dc);
    own.get('k16_car_lamp_rear')?.emissive.setHex(0xff1e10);
    for (const m of [own.get('k16_car_lamp_front'), own.get('k16_car_lamp_rear')]) if (m) m.emissiveIntensity = 0;
    for (const p of panes) if (p) p.node.traverse((o) => { if (o.isMesh) { o.castShadow = false; o.renderOrder = 2; } });
    // all panes in one mesh (one draw call): a pane is a range of its vertices and of its index. The pane nodes stay,
    // invisible, for the rays of the bullets; a broken pane leaves the index, a lowered one moves its vertices down.
    let glassMesh = null;
    const paneMeshes = panes.filter((p) => p?.node.isMesh);
    if (glassMat && paneMeshes.length === panes.filter(Boolean).length && paneMeshes.length) {
      const g = merged(paneMeshes.map((p) => p.node), group);
      if (g) {
        let v = 0;
        for (const p of paneMeshes) {
          const pg = p.node.geometry;
          p.first = v;
          p.count = pg.attributes.position.count;
          const idx = pg.index ? pg.index.array : Array.from({ length: p.count }, (_, k) => k);
          p.index = Uint32Array.from(idx, (k) => k + v);
          v += p.count;
        }
        g.userData.base = g.attributes.position.array.slice();
        glassMesh = new THREE.Mesh(g, glassMat);
        glassMesh.name = 'glass';
        glassMesh.renderOrder = 2;
        glassMesh.castShadow = false;
        glassMesh.receiveShadow = true;
        group.add(glassMesh);
        for (const p of paneMeshes) p.node.visible = false;
      }
    }
    const bodyMeshes = [], paint = own.get('k16_car_body') ?? bodyMat;
    group.traverse((o) => { if (o.isMesh && o.material === paint) bodyMeshes.push(o); });
    const steering = node('steering');
    const axis = steering?.userData.axis ? new THREE.Vector3().fromArray(steering.userData.axis).normalize() : new THREE.Vector3(0, 0.45, 0.89).normalize();
    const doors = {};
    for (const n of DOORS) {
      const o = node(n);
      if (o) doors[n] = { node: o, lost: false, q0: o.quaternion.clone(), axis: new THREE.Vector3().fromArray(o.userData.hinge ?? [0, 1, 0]).normalize(), a: 0, target: 0, sign: n.endsWith('L') ? -1 : 1 };
    }
    return {
      group, wheels, panes, steering, steerAxis: axis, steerQ0: steering?.quaternion.clone() ?? null, doors,
      lampFront: own.get('k16_car_lamp_front') ?? null, lampRear: own.get('k16_car_lamp_rear') ?? null, glassMat, bodyMeshes, paint, dash: dash?.forCar(group) ?? null, glassMesh,
    };
  }

  // A BTR before its file came: empty nodes, which `btrModel.dress` replaces by those of the model.
  function btrLook(c, K) {
    const group = new THREE.Group(), doors = {};
    group.name = `btr_${c}`;
    for (const names of K.doorsOf) for (const n of names) {
      const d = K.doorInfo[n];
      doors[n] ??= { node: new THREE.Group(), lost: false, q0: new THREE.Quaternion(), axis: new THREE.Vector3().fromArray(d.axis).normalize(), a: 0, target: 0, sign: 1, swing: d.openRad };
    }
    return {
      group, doors, panes: [], steering: null, steerAxis: null, steerQ0: null, lampFront: null, lampRear: null, glassMat: null, bodyMeshes: [], paint: null, dash: null, glassMesh: null,
      wheels: K.wheels.map(([x, z]) => ({ node: new THREE.Group(), base: new THREE.Vector3(x, K.radius, z), q0: new THREE.Quaternion(), mesh: null, geo: null, burnt: false, tyres: [] })),
      turret: { yaw: 0, pitch: 0, recoil: [0, 0], moving: 0, node: null, guns: null }, arms: [...K.mags], armsEnd: [0, 0], skins: [], dressed: false,
    };
  }

  function makeVehicle(c, home, kind) {
    const K = KINDS[kind], n = K.wheels.length, look = kind ? btrLook(c, K) : carLook(c), { group } = look;
    scene.add(group);
    const C = {
      c, K, kind, home: home.slice(), ...look,
      body: null, ctl: null, colliders: [],
      auth: 0, seats: Array(K.seats).fill(0), moved: [], hp: K.hp, flat: 0, glass: 0, st: 0, left: 0,
      input: { ...NO_KEYS }, lights: false, horn: false,
      ...newDrive(K.engine), marks: K.wheels.map(() => tracks.wheel()), slow: 0, markV: 0, markYaw: 0, spin: Array(n).fill(0), susp: Array(n).fill(K.connectY - K.radius), suspTo: null, braking: false, reverse: false, handbrake: false, tone: 0,
      grip: Array(n).fill(1), gripT: 0, roll: K.rollN ?? 0, stalled: false,
      pos: new THREE.Vector3(), quat: new THREE.Quaternion(), vel: new THREE.Vector3(), hasPrev: false,
      // the velocity after the last step and before it, the part of the water; the open crash, the push of a car that rammed it
      now: new THREE.Vector3(), was: new THREE.Vector3(), waterDv: new THREE.Vector3(), hit: null, shove: null, wade: 0, dryT: 0,
      // the water: its level, the part of the cabin that is full, `filling` = it still rises; what the server knows
      waterT: 0, surface: -Infinity, flood: 0, deep: false, filling: false, floodT: 0, floodSent: 0, deepSent: false,
      // its sounds (`waterSounds`), on each page: m of water over the origin, the speed before, the last level heard, s left
      wetT: 0, wet: 0, wetV: 0, heard: 0, fillT: 0, airT: 0,
      dents: [], lost: 0, skin: null, boxes: K.boxes, over: 0,
      track: new PoseTrack(), bytes: new Uint8Array(34), asleep: true, restT: 0, restSent: false,
      runs: new Map(), crashAt: -1e9, wakeAt: new Map(), ensureAt: new THREE.Vector3(1e9, 0, 0), ensureT: 0,
      smokeT: 0, fireT: 0, burnUntil: 0, fireLight: null, headlight: null, sounds: {}, engineOn: false,
      shell: null, obb: new OBB(), time: 0,
    };
    // the bullet shell: invisible, in the group (its matrix follows the car)
    const shape = kind ? btrShell : shellGeo;
    if (shape) {
      C.shell = new THREE.Mesh(shape, new THREE.MeshBasicMaterial({ side: THREE.DoubleSide }));
      C.shell.visible = false;
      group.add(C.shell);
    }
    if (kind) btrModel?.dress(C);
    else lods.add(group);
    placeHome(C);
    makeBody(C);
    return C;
  }

  function groundAt(x, z, from) {
    _ray.origin.set(x, from, z);
    _ray.direction.set(0, -1, 0);
    const d = world.rayDistance(_ray, 80);
    return d < 80 ? from - d : destruction.terrain.surfaceY(x, z);
  }

  function placeHome(C) {
    const [x, y, z, yaw] = C.home;
    const gy = y ?? groundAt(x, z, 40);
    C.home[1] = gy;
    C.pos.set(x, gy + 0.02, z);
    C.quat.setFromAxisAngle(UP, yaw);
    C.vel.set(0, 0, 0);
    C.track.reset(C.pos.x, C.pos.y, C.pos.z, C.quat, C.vel, null);
    C.group.position.copy(C.pos);
    C.group.quaternion.copy(C.quat);
    C.group.updateMatrixWorld(true);
    C.ensureAt?.set(1e9, 0, 0);      // the static world at the new place at once (update)
    C.ensureT = 0;
    C.settling = true;
  }

  // The colliders of the body and the boxes for the players, with the dents of the car: a crushed nose leaves no
  // invisible front.
  function makeHulls(C) {
    const { hulls, boxes } = C.K;
    for (const col of C.colliders) physics.world.removeCollider(col, false);
    C.colliders.length = 0;
    C.boxes = C.dents.length ? [] : boxes;
    for (let k = 0; k < hulls.length; k++) {
      const h = Float32Array.from(hulls[k]);
      if (C.dents.length) {
        for (const d of C.dents) bendArrays(d, h, null);
        const b = new THREE.Box3();
        if (h.length) b.setFromArray(h); else b.copy(boxes[k]);
        C.boxes.push(b);
      }
      let d = h.length >= 12 ? RAPIER.ColliderDesc.convexHull(h) : null;
      if (!d) {
        const b = C.boxes[k];
        b.getCenter(_v);
        b.getSize(_w);
        d = RAPIER.ColliderDesc.cuboid(_w.x / 2, _w.y / 2, _w.z / 2).setTranslation(_v.x, _v.y, _v.z);
      }
      C.colliders.push(physics.world.createCollider(d.setDensity(0).setFriction(0.4).setRestitution(0.1).setCollisionGroups(0x0010001f), C.body));
    }
    if (C.K.bumper) {
      C.K.bumper.getCenter(_v);
      C.K.bumper.getSize(_w).multiplyScalar(0.5);
      C.colliders.push(physics.world.createCollider(RAPIER.ColliderDesc.cuboid(_w.x, _w.y, _w.z).setTranslation(_v.x, _v.y, _v.z)
        .setDensity(0).setFriction(0.15).setRestitution(0.1).setCollisionGroups(0x00100010), C.body));
    }
  }

  function makeBody(C) {
    const K = C.K, xyz = ([x, y, z]) => ({ x, y, z });
    const desc = RAPIER.RigidBodyDesc.dynamic().setTranslation(C.pos.x, C.pos.y, C.pos.z)
      .setRotation(C.quat).setCanSleep(true).setAngularDamping(0.3).setCcdEnabled(true);      // the air drag is in stepCar
    const body = physics.world.createRigidBody(desc);
    body.setAdditionalMassProperties(K.mass, xyz(K.com), xyz(K.inertia), { x: 0, y: 0, z: 0, w: 1 }, true);
    C.body = body;
    makeHulls(C);
    // Rapier gives a new body its mass only in the next step. The car controller runs before that step when the ground
    // is built already (a join): with the mass 0 the velocity gets NaN, and Rapier disables the body for good.
    body.recomputeMassPropertiesFromColliders();
    const ctl = physics.world.createVehicleController(body);
    ctl.indexUpAxis = 1;
    ctl.setIndexForwardAxis = 2;
    for (let i = 0; i < K.wheels.length; i++) {
      // the axle +X: the forward of a wheel (contact normal × axle) is then −Z, the front of the car
      ctl.addWheel({ x: K.wheels[i][0], y: K.connectY, z: K.wheels[i][1] }, { x: 0, y: -1, z: 0 }, { x: 1, y: 0, z: 0 }, K.rest, K.radius);
      ctl.setWheelSuspensionStiffness(i, K.susp.stiffness);
      ctl.setWheelSuspensionCompression(i, K.susp.compression);
      ctl.setWheelSuspensionRelaxation(i, K.susp.relaxation);
      ctl.setWheelMaxSuspensionTravel(i, K.susp.travel);
      ctl.setWheelMaxSuspensionForce(i, K.susp.force);
      ctl.setWheelFrictionSlip(i, K.slip);
      ctl.setWheelSideFrictionStiffness(i, 1);
    }
    C.ctl = ctl;
    physics.track(body);
    setKind(C);
  }

  const mine = (C) => V.offline || (C.auth !== 0 && C.auth === V.me);
  const driverMe = (C) => C.seats[0] !== 0 && C.seats[0] === V.me;

  function setKind(C) {
    const dyn = mine(C);
    const type = dyn ? RAPIER.RigidBodyType.Dynamic : RAPIER.RigidBodyType.KinematicPositionBased;
    if (C.body.bodyType() === type) return;
    C.body.setBodyType(type, true);
    if (dyn) {
      C.body.setLinvel(C.vel, true);
      C.ensureAt.set(1e9, 0, 0);
      physics.ensureStatic(C.pos, C.kind ? 9 : 6);
      if (C.vel.lengthSq() < 0.01) C.settling = true;
    }
  }

  // ---------------------------------------------------------------- simulation (mine cars), before each Rapier step
  function stepCar(C, dt) {
    const { body, ctl, K } = C, n = K.wheels.length;
    if (C.st === 2) {         // a wreck rolls and stops; no drive
      for (let i = 0; i < n; i++) { ctl.setWheelEngineForce(i, 0); ctl.setWheelBrake(i, K.parked * dt); }
      ctl.updateVehicle(dt, undefined, 0x00100011, (col) => col.parent() !== body);
      C.hasPrev = false;
      return;
    }
    const lv = body.linvel();
    _v.set(lv.x, lv.y, lv.z);
    const r = body.rotation();
    _q.set(r.x, r.y, r.z, r.w);
    const fwd = _w.set(0, 0, -1).applyQuaternion(_q);
    const vf = _v.dot(fwd), speed = _v.length();
    const driven = driverMe(C) && C.st === 0;
    const inp = driven ? C.input : NO_KEYS;
    const engineOn = driven && !C.stalled;
    // (the soft hull of the BTR lifts its nose under load: its way tells the slope)
    const rise = C.kind && Math.abs(vf) > 2 ? _v.y / vf : fwd.y;
    const load = K.cdA * vf * vf + C.roll + K.mass * 9.81 * rise;
    let grips = 0;            // driven wheels on the ground
    for (const i of K.driven) if (ctl.wheelIsInContact(i)) grips++;
    const { force, brake: brakeIn } = drive(C, inp, vf, load, engineOn, grips > 0, dt, K.engine);
    C.engineOn = engineOn;
    // a car without a driver stands; with a driver it does not roll away while he presses nothing
    const parked = driven ? speed < 0.4 && !inp.throttle && !inp.brake : speed < 2;
    const hand = inp.handbrake;
    C.braking = brakeIn > 0;
    C.handbrake = hand > 0;
    C.reverse = C.gear === 0 && engineOn;
    // + = to the left: the flat front left tyre (bit 0) pulls left, the flat front right (bit 1) right
    const pull = (((C.flat & 1) ? 1 : 0) - ((C.flat & 2) ? 1 : 0)) * K.flatPull * Math.min(1, Math.max(0, vf) / 10);
    // the surface under each wheel, each 0.1 s
    C.gripT -= dt;
    const wet = autumn.state().wet > 0.5 ? K.wet : 1;
    if (C.gripT <= 0) {
      C.gripT = 0.1;
      let roll = 0;
      for (let i = 0; i < n; i++) {
        _a.set(K.wheels[i][0], K.connectY, K.wheels[i][1]).applyQuaternion(_q);
        const t = body.translation();
        _ray.origin.set(t.x + _a.x, t.y + _a.y, t.z + _a.z);
        _ray.direction.set(0, -1, 0);
        const hit = { tri: null };
        world.rayDistance(_ray, K.probe, null, hit);
        C.grip[i] = hit.tri ? K.grip[hit.tri.surface] ?? K.gripElse : K.grip.grass;
        if (K.roll && hit.tri) roll += K.roll[hit.tri.surface] ?? K.rollElse;
      }
      if (K.roll) C.roll = roll / n * K.mass * 9.81;
    }
    const left = -_v.dot(_a.set(1, 0, 0).applyQuaternion(_q));
    steer(C, inp.steer, vf, vf > 4 ? Math.atan2(left, vf) : 0, K.slip * wet * (C.grip[0] + C.grip[1]) / 2, dt, K.engine);
    for (let i = 0; i < n; i++) {
      const flat = (C.flat >> i) & 1, held = K.hand[i] && hand;
      ctl.setWheelRadius(i, flat ? K.flatRadius : K.radius);
      ctl.setWheelFrictionSlip(i, K.slip * C.grip[i] * wet * (flat ? K.flatSlip : 1));
      ctl.setWheelSideFrictionStiffness(i, (flat ? K.flatSide : 1) * (held ? K.handSide : 1));
      let brake = brakeIn * K.brakes[i];
      if (held) brake = Math.max(brake, K.handbrake);
      brake *= Math.min(1, C.grip[i] * wet);
      if (K.parks[i] && parked) brake = Math.max(brake, K.parked);
      if (flat) brake = Math.max(brake, K.flatDrag);
      // Rapier ignores the brake of a wheel with an engine force, also a small one: the engine brake would switch the
      // rear brakes and the handbrake off. A driven wheel gets the larger of the two; the engine brake is a brake.
      let drives = K.drives ? K.drives[i] * force : ctl.wheelIsInContact(i) ? force / grips : 0;
      if (drives * vf < 0 && C.pedal === 0) { brake += Math.abs(drives); drives = 0; }
      if (Math.abs(drives) > brake) { drives -= Math.sign(drives) * brake; brake = 0; } else drives = 0;
      ctl.setWheelEngineForce(i, drives);
      ctl.setWheelBrake(i, brake * dt);
      if (K.steerBy[i]) ctl.setWheelSteering(i, K.steerBy[i] * C.steer + pull);
    }
    // air drag and rolling resistance
    let contact = false;
    for (let i = 0; i < n; i++) contact ||= ctl.wheelIsInContact(i);
    if (speed > 0.05) {
      const drag = (K.cdA * speed * speed + (contact ? C.roll : 0)) * dt / speed;
      body.applyImpulse({ x: -_v.x * drag, y: -_v.y * drag, z: -_v.z * drag }, true);
    }
    ctl.updateVehicle(dt, undefined, 0x00100011, (col) => col.parent() !== body);
    antiRoll(C, dt);
    if (K.leanH && contact) {      // a high hull leans out of the turn
      const j = K.leanH * K.mass * body.angvel().y * vf * dt;
      body.applyTorqueImpulse({ x: fwd.x * j, y: fwd.y * j, z: fwd.z * j }, true);
    }
    C.hasPrev = true;
  }

  // The water at a mine car, before `stepCar`: the engine that stalls, the water in the cabin, the lift and the drag.
  function water(C, dt) {
    const { body, K } = C, t = body.translation(), r = body.rotation();
    _q.set(r.x, r.y, r.z, r.w);
    const up = 1 - 2 * (r.x * r.x + r.z * r.z);
    C.waterT -= dt;
    if (C.waterT <= 0) {
      C.waterT = 0.1;
      // (the roof of an overturned car is below its origin)
      const low = t.y + Math.min(0, 1.5 * up);
      let d = waterDepth(t.x, t.z, low);
      if (K.swims) {      // a long hull: its nose is in the water before its middle
        for (const [x, z] of K.floats) {
          _a.set(x, 0, z).applyQuaternion(_q).add(t);
          const at = waterDepth(_a.x, _a.z, _a.y);
          if (at > 0) d = Math.max(d, _a.y + at - low);
        }
      }
      C.surface = d > 0 ? low + d : -Infinity;
      C.wade = Math.max(0, C.surface - t.y);
      body.setAngularDamping(C.wade > 0.5 ? 2.5 : 0.3);
      if (!K.swims) {
        C.deep = d > STALL_WATER && C.surface - groundAt(t.x, t.z, t.y + 0.5) > DEEP;
        // water over the bottom of the engine: it stalls, and starts again when it stood dry for some time
        _a.set(enginePt.x, 0, enginePt.z).applyQuaternion(_q);
        const eng = waterDepth(t.x + _a.x, t.z + _a.z, t.y + _a.y);
        if (eng > STALL_WATER) C.stalled = true;
        C.dryT = eng < DRY ? C.dryT + 0.1 : 0;
        if (C.stalled && C.dryT >= DRY_S) {
          C.stalled = false;
          if (driverMe(C) && C.st === 0) audio.play(K.sounds.start, C.pos);
        }
      }
    }
    // the cabin fills to the level outside, faster through an open side
    const max = K.swims ? 0 : clamp((C.surface - (t.y + K.cabinY * up - K.cabinH / 2)) / K.cabinH, 0, 1);
    if (C.flood < max) {
      const open = C.lost || C.glass || C.st === 2 || C.panes.some((p) => p && p.drop > 0.5);
      C.flood = Math.min(max, C.flood + dt / FLOOD_S * (open ? 2 : 1) * (max === 1 ? 1.5 : 1));
    } else C.flood = Math.max(max, C.flood - dt / DRAIN_S);
    C.filling = C.flood < max;
    C.waterDv.set(0, 0, 0);
    if (C.surface === -Infinity) return;
    // the drag (not a crash: `impact` takes the water out)
    if (C.wade > 0) {
      const lv = body.linvel();
      _v.set(lv.x, lv.y, lv.z);
      const k = (K.drag[0] * Math.min(C.wade, 1) * _v.length() + K.drag[1] * Math.min(C.wade, 1.5)) * dt;
      C.waterDv.copy(_v).multiplyScalar(-k / (1 + k));
      if (K.swims) C.waterDv.y -= _v.y * Math.min(C.wade, 1.5) * 1.6 * dt;      // the hull does not bob for long
      body.applyImpulse(_a.copy(C.waterDv).multiplyScalar(K.mass), true);
    }
    // the shot hull of a wreck does not swim
    const lift = (K.lift + (K.liftFull - K.lift) * (K.swims ? (C.st === 2 ? 1 : 0) : C.flood)) * 9.81 * dt / K.floats.length;
    for (const [x, z] of K.floats) {
      _a.set(x, K.cabinY, z).applyQuaternion(_q).add(t);
      const part = clamp((C.surface - _a.y + K.cabinH / 2) / K.cabinH, 0, 1);
      if (part === 0) continue;
      const dv = lift * part * (z < 0 ? K.nose : 1);
      C.waterDv.y += dv;
      body.applyImpulseAtPoint({ x: 0, y: dv * K.mass, z: 0 }, _a, true);
    }
    // the water jet at the stern, with its flaps for the steering
    if (K.jet && C.wade > 1 && driverMe(C) && C.st === 0) {
      const push = C.input.throttle ? 1 : -K.jet.back * C.input.brake;
      _a.set(0, 0, -1).applyQuaternion(_q).setY(0).normalize().multiplyScalar(push * K.jet.force * dt);
      C.waterDv.addScaledVector(_a, 1 / K.mass);
      body.applyImpulse(_a, true);
      body.applyTorqueImpulse({ x: 0, y: C.input.steer * (push < 0 ? -1 : 1) * K.jet.turn * K.inertia[1] * dt, z: 0 }, true);
    }
  }

  const waterDepth = (x, z, feet) => Math.max(pond.depth(x, z, feet), town ? town.waterDepth(x, z, feet) : 0);

  // ---------------------------------------------------------------- crashes (mine cars)
  // A sudden change of the velocity opens a crash; after HIT_STEPS steps it is complete and goes to the server.
  function impact(C, dt) {
    if (!C.hasPrev) { C.hit = null; return; }
    let H = C.hit;
    if (!H) {
      _a.subVectors(C.now, C.was).sub(C.waterDv).y += 9.81 * dt;
      if (C.K.armour) _a.y = 0;
      if (_a.length() <= C.K.hitDv || C.time - C.crashAt <= CRASH_GAP) return;
      H = C.hit = { n: 0, u: C.was.clone(), water: new THREE.Vector3(), pts: [], other: null, ou: null };
    }
    H.n++;
    H.water.add(C.waterDv);
    if (!H.pts.length) touch(C, H);
    if (H.n < HIT_STEPS) return;
    C.hit = null;
    report(C, H, dt);
  }

  const toLocal = (C, p, out) => {      // a game point in the frame of the body as it is now in the physics
    const t = C.body.translation(), r = C.body.rotation();
    return out.set(p.x - t.x, p.y - t.y, p.z - t.z).applyQuaternion(_qi.set(-r.x, -r.y, -r.z, r.w));
  };
  // the contact points of car C with the world and the other cars (car frame), and the other car
  function touch(C, H) {
    for (const col of C.colliders) {
      const near = [];
      physics.world.contactPairsWith(col, (c2) => { near.push(c2); });
      for (const c2 of near) {
        const body = c2.parent();
        const D = body && V.cars.find((o) => o.body?.handle === body.handle);
        if (body && !D && !body.isFixed()) continue;      // a shard, a ragdoll, a piece
        // (the step that stopped the car leaves the contacts of the shapes, not always those of the solver)
        physics.world.contactPair(col, c2, (m, flipped) => {
          if (Math.abs(m.normal().y) > 0.7) return;       // the ground
          for (let i = 0; i < m.numContacts(); i++) {
            if (m.contactDist(i) > TOUCH) continue;
            const p = flipped ? m.localContactPoint2(i) : m.localContactPoint1(i);      // the hulls are in the car frame
            if (!p) continue;
            H.pts.push(new THREE.Vector3(p.x, p.y, p.z));
            if (D && !H.other) { H.other = D; H.ou = (D.hit?.u ?? D.was).clone(); }
          }
        });
      }
    }
  }

  const round = (v, n) => { const k = 10 ** n; return [v.x, v.y, v.z].map((x) => Math.round(x * k) / k); };
  const inBox = (K, p) => p.set(clamp(p.x, -K.half[0], K.half[0]), clamp(p.y, 0, 2 * K.boxY), clamp(p.z, K.boxZ - K.half[2], K.boxZ + K.half[2]));
  function report(C, H, dt) {
    const dv = new THREE.Vector3().subVectors(C.now, H.u).sub(H.water);
    dv.y += 9.81 * HIT_STEPS * dt;
    if (C.K.armour) dv.y = 0;      // the push of its springs is larger than that of a car it rams: only the way ahead counts
    const size = dv.length();
    if (size < 1e-3) return;
    const dir = dv.clone().divideScalar(size), D = H.other;
    const v = Math.min(CRASH_MAX, D ? Math.abs(_a.subVectors(H.u, H.ou).dot(dir)) : Math.min(size, H.u.length()));
    if (v <= CRASH_MIN) return;
    const turnOf = (o) => { const r = o.body.rotation(); return _q.set(r.x, r.y, r.z, r.w); };
    const d = dir.clone().applyQuaternion(turnOf(C).invert());
    const p = new THREE.Vector3();
    let w = 0.5;
    if (H.pts.length) {
      for (const x of H.pts) p.add(x);
      p.divideScalar(H.pts.length);
      const len = Math.hypot(d.x, d.z) || 1;
      w = 0;
      for (const x of H.pts) w = Math.max(w, Math.abs((x.x - p.x) * d.z - (x.z - p.z) * d.x) / len);
      w = clamp(w + 0.25, 0.3, 1.1);
    } else p.set(-C.K.half[0] * d.x, 0.6, C.K.boxZ - C.K.half[2] * d.z);
    inBox(C.K, p);
    C.crashAt = C.time;
    let o;
    if (D) {
      const at = p.clone().applyQuaternion(turnOf(C)).add(C.body.translation());
      o = {
        c: D.c, p: round(inBox(D.K, toLocal(D, at, new THREE.Vector3())), 3),
        d: round(dir.clone().negate().applyQuaternion(turnOf(D).invert()), 4), u: round(H.ou, 2),
      };
      D.crashAt = D.time;      // one report for one collision
      D.hit = null;
      if (!mine(D) && D.auth === 0) {
        // a resting car without a client is kinematic: this page takes it and gives it the push then (setAuth)
        D.shove = { j: dir.clone().multiplyScalar(-v * C.K.mass * D.K.mass / (C.K.mass + D.K.mass)), at, t: performance.now() / 1000 };
        V.onWake?.(D.c);
      }
    }
    V.onCrash?.({ c: C.c, v: Math.round(v * 100) / 100, p: round(p, 3), d: round(d, 4), w: Math.round(w * 100) / 100, u: round(H.u, 2), o });
  }

  // ---------------------------------------------------------------- the trunks of the trees near the mine cars
  const trunks = new Map();      // tree (trees.js) -> its collider
  let trunkT = 0;
  function moveTrunks(dt) {
    trunkT -= dt;
    if (trunkT > 0) return;
    trunkT = TRUNK_TICK;
    const wanted = new Set();
    for (const C of V.cars) {
      if (!C.body || !mine(C) || C.body.isSleeping()) continue;
      trees.near(C.pos.x, C.pos.z, 8 + 0.5 * C.vel.length(), (t) => { if (t.r >= TRUNK_MIN) wanted.add(t); });
    }
    for (const [t, col] of trunks) {
      if (wanted.has(t)) continue;
      physics.world.removeCollider(col, false);
      trunks.delete(t);
    }
    for (const t of wanted) {
      if (trunks.has(t)) continue;
      // Follow the surveyed tilt of a landmark trunk at vehicle height. Ordinary trees have zero lean.
      const dx = t.leanX || 0, dz = t.leanZ || 0;
      const tilt = new THREE.Quaternion().setFromUnitVectors(new THREE.Vector3(0, 1, 0), new THREE.Vector3(dx, 1, dz).normalize());
      trunks.set(t, physics.world.createCollider(RAPIER.ColliderDesc.cylinder(1.6 * Math.hypot(dx, 1, dz), t.r)
        .setTranslation(t.x + 1.4 * dx, t.y + 1.4, t.z + 1.4 * dz).setRotation(tilt)
        .setFriction(0.6).setCollisionGroups(GROUP_STATIC)));
    }
  }

  // The anti-roll bars: the body over the more compressed wheel of an axle is pushed up, over the other wheel down
  // (at their hard points). `_q` = the rotation of the body (stepCar).
  function antiRoll(C, dt) {
    const { ctl, body, K } = C;
    for (const [l, r] of K.axles) {
      if (!ctl.wheelIsInContact(l) || !ctl.wheelIsInContact(r)) continue;
      const diff = (ctl.wheelSuspensionLength(r) ?? K.rest) - (ctl.wheelSuspensionLength(l) ?? K.rest);      // + = l compressed more
      const j = K.antiRoll * diff * dt;
      if (Math.abs(j) < 1e-3) continue;
      _u.set(0, 1, 0).applyQuaternion(_q);
      const hl = ctl.wheelHardPoint(l), hr = ctl.wheelHardPoint(r);
      body.applyImpulseAtPoint({ x: _u.x * j, y: _u.y * j, z: _u.z * j }, hl, true);
      body.applyImpulseAtPoint({ x: -_u.x * j, y: -_u.y * j, z: -_u.z * j }, hr, true);
    }
  }

  physics.beforeStep((dt) => {
    for (const C of V.cars) {
      C.time += dt;
      if (!C.body) continue;
      C.was.copy(C.now);
      C.now.copy(mine(C) ? C.body.linvel() : C.vel);
    }
    for (const C of V.cars) {
      if (!C.body) continue;
      if (mine(C)) {
        // a car that was just put at its place waits for the ground under all its wheels
        if (C.settling && physics.built(C.pos, C.K.built)) C.settling = false;
        if (C.settling || (town && !town.ready(C.pos.x, C.pos.z))) {
          // outside the site the tile under the car is still loading: it waits, without gravity; the stop is no crash
          C.body.setLinvel({ x: 0, y: 0, z: 0 }, false);
          C.body.setAngvel({ x: 0, y: 0, z: 0 }, false);
          if (C.body.gravityScale() !== 0) C.body.setGravityScale(0, false);
          C.hasPrev = false;
          continue;
        }
        if (C.body.gravityScale() !== 1) {
          C.body.setGravityScale(1, true);
          C.body.wakeUp();      // it slept while it hung there: the flag above does not wake it
        }
        if (C.filling) C.body.wakeUp();
        if (C.body.isSleeping() && !driverMe(C)) { C.hasPrev = false; continue; }
        impact(C, dt);
        water(C, dt);
        stepCar(C, dt);
      } else {
        C.body.setNextKinematicTranslation(C.pos);
        C.body.setNextKinematicRotation(C.quat);
      }
    }
  });

  // ---------------------------------------------------------------- authority, seats, controls
  function setAuth(c, id) {
    const C = V.cars[c];
    if (!C) return;
    // `was` = the body is simulated here now (also when `offline` changed before this call)
    const was = C.body.bodyType() === RAPIER.RigidBodyType.Dynamic;
    C.auth = id;
    const now = mine(C);
    if (now && !was) {
      // the velocity of the time line goes on in the simulation
      C.body.setTranslation(C.pos, true);
      C.body.setRotation(C.quat, true);
      physics.track(C.body);
    }
    // another client simulates it from here: the time line starts at the pose of this page (no snap back)
    if (!now && was) C.track.reset(C.pos.x, C.pos.y, C.pos.z, C.quat, C.vel, null);
    setKind(C);
    if (now !== was) {
      C.hasPrev = false;
      C.restT = 0;
      C.restSent = false;
      if (mine(C)) {
        const now = performance.now() / 1000;
        for (const b of recent) if (now - b.t < 0.5) push(b.p, b.kind, C);
        if (C.shove && now - C.shove.t < SHOVE_S) C.body.applyImpulseAtPoint(C.shove.j, C.shove.at, true);
        C.shove = null;
      }
    }
  }

  /** `quiet` = no door opens (the player flew out). */
  function setSeat(c, s, id, quiet = false) {
    const C = V.cars[c];
    if (!C || s < 0 || s >= C.seats.length) return;
    const was = C.seats[s];
    C.seats[s] = id;
    if (s === 0) {
      if (id) { C.restT = 0; C.restSent = false; C.body?.wakeUp(); }
      if (id && id === V.me && C.st === 0) audio.play(C.K.sounds.start, C.pos);
      if (!id) {
        if (C.K.sounds.stop && was && C.st === 0) audio.play(C.K.sounds.stop, C.pos);
        Object.assign(C.input, NO_KEYS);
        C.horn = false;
      }
    }
    if (quiet || was === id) return;
    if (!C.kind) { openDoor(C, s, 0.35); return; }
    // in the BTR a player goes from seat to seat inside: only one who does not come to another seat used the hatch
    if (!id) C.moved.push({ id: was, s, t: SEAT_MOVE });
    else {
      const k = C.moved.findIndex((m) => m.id === id);
      if (k >= 0) C.moved.splice(k, 1); else openDoor(C, s, 1.1);
    }
  }
  function openDoor(C, s, hold) {
    let opened = false;
    for (const n of C.K.doorsOf[s]) {
      const door = C.doors[n];
      if (!door || door.lost) continue;
      door.target = 1;
      door.close = hold;
      opened = true;
    }
    if (opened) audio.play(C.K.sounds.open, C.pos);
  }

  /** The door of seat `s`, which just opened, stays open for `t` s. */
  function holdDoor(c, s, t) {
    const C = V.cars[c];
    for (const n of C?.K.doorsOf[s] ?? []) if (C.doors[n]?.close !== undefined) C.doors[n].close = t;
  }

  // ---------------------------------------------------------------- damage
  const paneMid = (p) => {
    if (!p.node.isMesh) return p.node.getWorldPosition(new THREE.Vector3());
    if (!p.node.geometry.boundingBox) p.node.geometry.computeBoundingBox();
    return p.node.geometry.boundingBox.getCenter(new THREE.Vector3()).applyMatrix4(p.node.matrixWorld);
  };
  // the glass of a pane falls out at the game point `at`
  function shatter(C, p, at, dir = null) {
    p.broken = true;
    glassIndex(C);
    fx.particles({ n: 26, p: at, v: dir ? _v.copy(dir).multiplyScalar(1.5) : null, spread: 2.2, tile: P.glitter, color: 0xdde8e4, size: [0.02, 0.03], life: [1.5, 3], gravity: 1, drag: 0.4, spin: 10, floor: at.y - 1.2, hold: true });
    audio.play('glass_break', at);
    audio.play('glass_shards', at, 1, 0.25);
  }
  function breakPane(c, i, point = null, dir = null) {
    const C = V.cars[c];
    const p = C?.panes[i];
    if (!p || p.broken) return;
    C.group.updateMatrixWorld(true);
    const at = point ? point.clone() : paneMid(p);
    if (i === 0) {
      // the laminated windshield cracks and stays; bullets pass through
      if (point) {
        _n.copy(dir ?? _v.set(0, 0, -1)).negate();
        fx.decalOnDoor(C.group, at, _n, 6, p.crack ? 0.25 : 0.35);
      }
      p.crack = true;
      audio.play('glass_break', at, 0.6);
      return;
    }
    shatter(C, p, at, dir);
  }

  function setDamage(c, { hp, flat, glass }) {
    const C = V.cars[c];
    if (!C) return;
    if (hp !== undefined) C.hp = hp;
    if (glass !== undefined) {
      for (let i = 0; i < 8; i++) if ((glass >> i) & 1 && !((C.glass >> i) & 1)) breakPane(c, i);
      C.glass = glass;
    }
    if (flat !== undefined) {
      for (let i = 0; i < C.wheels.length; i++) {
        if ((flat >> i) & 1 && !((C.flat >> i) & 1)) {
          C.group.updateMatrixWorld(true);
          audio.play('tire_burst', C.wheels[i].node.getWorldPosition(_v));
        }
      }
      C.flat = flat;
      squash(C);
    }
  }

  // a flat tyre: lower at its bottom; a burnt one is gone (the rims stay)
  function squash(C) {
    let swapped = false;
    for (let i = 0; i < C.wheels.length; i++) {
      const flat = (C.flat >> i) & 1, W = C.wheels[i];
      if (W.mesh && W.geo) {
        const burnt = C.st === 2;
        if (W.burnt !== burnt) { W.burnt = burnt; W.mesh.geometry = burnt ? W.geo.rim : W.geo.full; swapped = true; }
        W.mesh.scale.y = !burnt && flat ? 0.85 : 1;
      }
      for (const t of W.tyres) t.scale.set(1, C.st === 2 ? 0 : flat ? 0.85 : 1, C.st === 2 ? 0 : 1);
    }
    if (swapped) lods.add(C.group);      // the levels of the new wheel geometry
  }

  // The panes in the one glass mesh: the index of the whole panes, and the vertices of the lowered ones. Without the
  // merged mesh (another model) each pane node is drawn by itself.
  function glassIndex(C) {
    if (!C.glassMesh) {
      for (const p of C.panes) if (p) p.node.visible = !p.broken;
      return;
    }
    let n = 0;
    for (const p of C.panes) if (p && !p.broken) n += p.index.length;
    const idx = new Uint32Array(n);
    n = 0;
    for (const p of C.panes) if (p && !p.broken) { idx.set(p.index, n); n += p.index.length; }
    C.glassMesh.geometry.setIndex(new THREE.BufferAttribute(idx, 1));
  }
  // (a pane of a door turns with it about its hinge)
  function glassDrop(C, p) {
    const dy = -WINDOW_DROP * p.drop;
    const D = p.i >= 2 && p.i <= 5 ? C.doors[DOORS[p.i - 2]] : null;
    const turned = !!D && D.a > 0;
    p.node.position.copy(p.p0).y += dy;
    p.node.quaternion.copy(p.q0);
    if (turned) {
      _qs.setFromAxisAngle(D.axis, D.sign * D.a * DOOR_SWING);
      p.node.position.sub(D.node.position).applyQuaternion(_qs).add(D.node.position);
      p.node.quaternion.premultiply(_qs);
    }
    if (!C.glassMesh) return;
    const a = C.glassMesh.geometry.attributes.position, base = C.glassMesh.geometry.userData.base;
    for (let k = p.first * 3, end = (p.first + p.count) * 3; k < end; k += 3) {
      _u.set(base[k], base[k + 1] + dy, base[k + 2]);
      if (turned) _u.sub(D.node.position).applyQuaternion(_qs).add(D.node.position);
      _u.toArray(a.array, k);
    }
    a.needsUpdate = true;
  }

  // ---------------------------------------------------------------- dents, lost doors
  // The meshes that bend, with their own vertices (the cars share the geometry of the model until their first dent):
  // [{ pos, nor (attributes), pos0, nor0 (at rest), m (mesh → car frame, the doors closed), door }]. The other
  // attributes and the indices of the levels of detail stay shared: never dispose these geometries.
  function skinOf(C) {
    if (C.skin) return C.skin;
    C.skin = [];
    C.group.traverse((o) => {
      if (!o.isMesh) return;
      let part = null;
      const m = new THREE.Matrix4();
      for (let n = o; n && n !== C.group; n = n.parent) {
        if (/^(body|tailgate|door_..|lamp_front|lamp_rear|dash_face)$/.test(n.name)) part = n.name;
        const D = C.doors[n.name];
        m.premultiply(_m.compose(n.position, D ? D.q0 : n.quaternion, n.scale));
      }
      if (!part) return;
      const levels = o.geometry.userData.lod ?? [o.geometry], src = levels[0];
      const own = (a) => (a ? new THREE.BufferAttribute(Float32Array.from(valuesOf(a)), 3) : null);
      const pos = own(src.attributes.position), nor = own(src.attributes.normal);
      const fresh = levels.map((l) => {
        const g = new THREE.BufferGeometry();
        for (const name in l.attributes) g.setAttribute(name, l.attributes[name]);
        g.setAttribute('position', pos);
        if (nor) g.setAttribute('normal', nor);
        g.setIndex(l.index);
        g.boundingBox = src.boundingBox;
        g.boundingSphere = src.boundingSphere;
        return g;
      });
      if (o.geometry.userData.lod) for (const g of fresh) g.userData.lod = fresh;
      o.geometry = fresh[0];
      C.skin.push({ pos, nor, pos0: pos.array.slice(), nor0: nor?.array.slice() ?? null, m: m.elements, door: DOORS.indexOf(part) });
    });
    lods.add(C.group);
    return C.skin;
  }

  const _bent = { x: 0, y: 0, z: 0 };
  function addDent(C, dent) {
    if (C.dents.length >= MAX_DENTS) return;
    C.dents.push(dent);
    for (const k of skinOf(C)) {
      if (k.door >= 0 && (C.lost >> k.door) & 1) continue;      // its copy lies on the ground
      if (!bendArrays(dent, k.pos.array, k.nor?.array ?? null, k.m)) continue;
      k.pos.needsUpdate = true;
      if (k.nor) k.nor.needsUpdate = true;
    }
    const g = C.glassMesh?.geometry;
    if (g) {
      const U = g.userData, nor = g.attributes.normal;
      U.base0 ??= U.base.slice();
      U.nor0 ??= nor.array.slice();
      bendArrays(dent, U.base, nor.array);
      nor.needsUpdate = true;
      for (const p of C.panes) if (p) glassDrop(C, p);
    }
    for (const W of C.wheels) {
      W.base0 ??= W.base.clone();
      bend(dent, W.base.x, CAR.radius, W.base.z, _bent);
      W.base.x += 0.6 * (_bent.x - W.base.x);
      W.base.z += 0.6 * (_bent.z - W.base.z);
    }
    makeHulls(C);
    reshell(C);
    dropDecals(C);
  }

  // the bullet holes would hang in the air over the bent body
  function dropDecals(C) {
    C.group.userData.fxDecals?.parent?.remove(C.group.userData.fxDecals);
    C.group.userData.fxDecals = null;
  }

  // the bullet shell with the dents, without the doors that are gone
  function reshell(C) {
    if (!C.shell) return;
    if (!C.dents.length && !(C.lost & 15)) { C.shell.geometry = shellGeo; return; }
    const rest = valuesOf(shellGeo.attributes.position), pos = Float32Array.from(rest);
    for (const d of C.dents) bendArrays(d, pos, null);
    const src = shellGeo.index ? shellGeo.index.array : Array.from({ length: rest.length / 3 }, (_, i) => i);
    const gone = doorBoxes.filter((b, i) => b && (C.lost >> i) & 1).map((b) => b.clone().expandByScalar(0.03));
    const idx = [];
    for (let t = 0; t < src.length; t += 3) {
      _u.set(0, 0, 0);
      for (let j = 0; j < 3; j++) _u.add(_n.fromArray(rest, 3 * src[t + j]));
      _u.divideScalar(3);
      if (Math.abs(_u.x) > 0.5 && gone.some((b) => b.containsPoint(_u))) continue;
      idx.push(src[t], src[t + 1], src[t + 2]);
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.BufferAttribute(pos, 3));
    g.setIndex(idx);
    g.computeBoundingSphere();
    C.shell.geometry = g;
  }

  const flying = [];      // the doors that flew off: { C, obj, body (null = at rest), t }
  /** The parts of `mask` are gone (bits 0..3 the doors, 4 the windshield); `fly` = they go now, with the speed of `ev`. */
  function setLost(c, mask, fly, ev = null) {
    const C = V.cars[c], fresh = C ? mask & ~C.lost : 0;
    if (!fresh) return;
    C.group.updateMatrixWorld(true);
    C.lost |= mask;
    const front = C.panes[0];
    if (fresh & LOST_WINDSHIELD && front && !front.broken) {
      if (fly) shatter(C, front, paneMid(front), _d.set(0, 0.5, -2).applyQuaternion(C.quat));
      front.broken = true;
      dropDecals(C);
    }
    for (let i = 0; i < 4; i++) {
      if (!((fresh >> i) & 1)) continue;
      if (fly) breakPane(c, i + 2);
      if (C.panes[i + 2]) C.panes[i + 2].broken = true;
      const D = C.doors[DOORS[i]];
      if (!D) continue;
      if (fly) flyDoor(C, D, i, ev?.v ?? 17);
      D.lost = true;
      D.node.visible = false;
    }
    glassIndex(C);
    if (fresh & 15) reshell(C);
  }

  function flyDoor(C, D, i, v) {
    const obj = D.node.clone(true), out = _d.set(D.sign, 0, 0).applyQuaternion(C.quat);
    D.node.matrixWorld.decompose(obj.position, obj.quaternion, obj.scale);
    obj.position.addScaledVector(out, 0.3);
    obj.visible = true;
    scene.add(obj);
    lods.add(obj);
    const r = () => (Math.random() * 2 - 1) * 6;
    const body = physics.world.createRigidBody(RAPIER.RigidBodyDesc.dynamic().setTranslation(obj.position.x, obj.position.y, obj.position.z)
      .setRotation(obj.quaternion).setAngvel({ x: r(), y: r(), z: r() })
      .setLinvel(C.vel.x + out.x * (3 + 0.25 * v), C.vel.y + out.y * (3 + 0.25 * v) + 2, C.vel.z + out.z * (3 + 0.25 * v))
      .setLinearDamping(0.05).setAngularDamping(0.4).setCcdEnabled(true));
    doorBoxes[i].getSize(_u);
    doorBoxes[i].getCenter(_w).sub(D.node.position);
    physics.world.createCollider(RAPIER.ColliderDesc.cuboid(_u.x / 2, _u.y / 2, _u.z / 2).setTranslation(_w.x, _w.y, _w.z)
      .setMass(22).setFriction(0.7).setRestitution(0.1).setCollisionGroups(0x00040011), body);
    physics.track(body);
    flying.push({ C, obj, body, t: 0 });
  }
  function moveDoors(dt) {
    for (const F of flying) {
      if (!F.body) continue;
      F.t += dt;
      physics.ensureStatic(F.obj.position, 2);
      physics.pose(F.body, F.obj.position, F.obj.quaternion);
      if (F.body.isSleeping() || F.t > DOOR_LIFE) {
        physics.remove(F.body);
        F.body = null;
      }
    }
  }

  // The car without dents, with all its parts.
  function mend(C) {
    for (let i = flying.length - 1; i >= 0; i--) {
      const F = flying[i];
      if (F.C !== C) continue;
      if (F.body) physics.remove(F.body);
      scene.remove(F.obj);
      flying.splice(i, 1);
    }
    const bent = C.dents.length > 0, open = C.lost !== 0;
    C.dents = [];
    C.lost = 0;
    for (const D of Object.values(C.doors)) {
      D.lost = false;
      D.a = D.target = 0;
      D.close = undefined;
      D.node.quaternion.copy(D.q0);
      D.node.visible = true;
    }
    if (bent) {
      for (const k of C.skin) {
        k.pos.array.set(k.pos0);
        k.pos.needsUpdate = true;
        if (k.nor) { k.nor.array.set(k.nor0); k.nor.needsUpdate = true; }
      }
      const g = C.glassMesh?.geometry;
      if (g) {
        g.userData.base.set(g.userData.base0);
        g.attributes.normal.array.set(g.userData.nor0);
        g.attributes.normal.needsUpdate = true;
      }
      for (const W of C.wheels) W.base.copy(W.base0);
      makeHulls(C);
    }
    if (bent || open) reshell(C);
    C.over = C.wade = C.dryT = C.waterT = C.flood = C.floodSent = 0;
    C.surface = -Infinity;
    C.deep = C.deepSent = C.filling = false;
    C.stalled = false;
    C.hit = C.shove = null;
  }

  /** The `crash` event of the server: { v, p, d, w (as V.onCrash), lost, dent }. */
  function crash(c, ev) {
    const C = V.cars[c];
    if (!C) return;
    audio.play(C.K.sounds.crash, C.pos, clamp(ev.v / 14, 0.4, 1));
    if (C.K.armour) {      // it has no dents: the paint and the dust fly off
      _a.fromArray(ev.p).applyQuaternion(C.quat).add(C.pos);
      fx.sparks(_a, _d.set(0, 1, 0), Math.min(24, Math.round(2 * ev.v)));
      return;
    }
    if (ev.dent) addDent(C, [...ev.p, ...ev.d, ev.w, ev.v]);
    setLost(c, ev.lost, true, ev);
  }

  /** The car lies overturned: it explodes in `left` s; `left` < 0 = it stands again. */
  function cover(c, left) {
    const C = V.cars[c];
    if (C) C.over = left >= 0 ? performance.now() / 1000 + left : 0;
  }

  /** The water in car `c`, simulated by another client (the server sends it to all). */
  function setFlood(c, v, deep) {
    const C = V.cars[c];
    if (!C || mine(C)) return;
    C.flood = C.floodSent = v;
    C.deep = C.deepSent = deep;
  }
  const locked = (c) => { const C = V.cars[c]; return !!C && !C.K.swims && C.deep && C.flood < 1 && (V.offline || C.auth !== 0); };
  /** The eye of seat `s` is under water: in the cabin the level inside counts, out of the window the one outside. */
  function headUnder(c, s, lean) {
    const C = V.cars[c];
    eye(c, s, lean, _u);
    if (waterDepth(_u.x, _u.z, _u.y) <= 0) return false;
    if (C.K.swims) return C.st === 2;
    if (C.flood >= 1 || (lean && leanOf[s])) return true;
    const up = _n.set(0, 1, 0).applyQuaternion(C.quat).y;
    return _u.y < C.pos.y + C.K.cabinY * up + C.K.cabinH * (C.flood - 0.5);
  }
  function tellFlood(C, dt) {
    C.floodT -= dt;
    const v = C.flood === 1 ? 1 : Math.min(0.99, Math.round(C.flood * 100) / 100);
    if ((v === C.floodSent && C.deep === C.deepSent) || (C.floodT > 0 && v !== 1)) return;
    C.floodT = 0.25;
    C.floodSent = v;
    C.deepSent = C.deep;
    V.onFlood?.(C.c, v, C.deep);
  }

  function fire(c, left) {
    const C = V.cars[c];
    if (!C || C.st === 2) return;
    C.st = 1;
    C.over = 0;
    C.burnUntil = performance.now() / 1000 + left;
    C.fireLight ??= lights.flash('carfire', C.pos);
    C.sounds.fire ??= audio.loop('car_fire_loop', C.pos);
  }

  function endFire(C) {
    C.fireLight?.end();
    C.fireLight = null;
    C.sounds.fire?.stop();
    C.sounds.fire = null;
  }

  function burntLook(C, on) {
    for (const m of C.bodyMeshes) m.material = on ? burnt : C.paint;
    if (C.kind) {
      C.burnt = on;
      for (const s of C.skins) s.o.material = on ? s.burnt : s.clean;
      for (const o of C.panesOf ?? []) o.visible = !on;
    }
    for (const p of C.panes) if (p && on) p.broken = true;
    glassIndex(C);
    squash(C);
    if (on) setLights(C.c, false);
  }

  function boom(c, p) {
    const C = V.cars[c];
    if (!C) return;
    endFire(C);
    C.st = 2;
    C.hp = 0;
    C.glass = 0xff;
    C.flat = (1 << C.wheels.length) - 1;
    C.over = 0;
    C.smokeUntil = performance.now() / 1000 + 60;
    destruction.blast(p, 2, 0, 0);
    audio.blast('c4', _v.fromArray(p));
    lights.flash('c4', _v.fromArray(p));
    burntLook(C, true);
    stopEngine(C);
    if (mine(C)) {
      setKind(C);
      C.body.wakeUp();
      const { K } = C, spin = () => (Math.random() * 2 - 1) * K.wreckTurn;
      _a.copy(K.points.fuel).applyQuaternion(C.quat).add(C.pos);
      C.body.applyImpulseAtPoint({ x: 0, y: K.mass * K.lifts, z: 0 }, _a, true);
      C.body.applyTorqueImpulse({ x: spin(), y: spin(), z: spin() }, true);
    }
  }

  function respawn(c, home = null) {
    const C = V.cars[c];
    if (!C) return;
    endFire(C);
    if (home) C.home = home.slice();
    C.st = 0;
    C.hp = C.K.hp;
    C.flat = C.glass = 0;
    C.smokeUntil = 0;
    C.seats.fill(0);
    C.moved.length = 0;
    if (C.turret) {
      C.turret.yaw = C.turret.pitch = 0;
      C.arms = [...C.K.mags];
      C.armsEnd = [0, 0];
    }
    mend(C);
    for (const p of C.panes) if (p) { p.broken = p.crack = false; p.drop = p.target = 0; glassDrop(C, p); }
    glassIndex(C);
    dropDecals(C);
    burntLook(C, false);
    setLights(c, false);
    stopEngine(C);
    placeHome(C);
    C.body.setTranslation(C.pos, true);
    C.body.setRotation(C.quat, true);
    C.body.setLinvel({ x: 0, y: 0, z: 0 }, true);
    C.body.setAngvel({ x: 0, y: 0, z: 0 }, true);
    physics.track(C.body);
    Object.assign(C, newDrive(C.K.engine));
    C.restT = 0;
    C.restSent = false;
    C.hasPrev = false;
  }

  // The blasts of the last 0.5 s: the server can give the authority of a resting car after its blast (`cauth` after
  // `boom`); the car then takes the push at once (setAuth).
  const recent = [];
  /** A blast at `p` pushes the mine cars near it. `kind` = 'rocket' | 'c4' | 'car'. */
  function push(p, kind, only = null) {
    const now = performance.now() / 1000;
    if (!only) {
      while (recent.length && now - recent[0].t > 0.5) recent.shift();
      recent.push({ p: [...p], kind, t: now });
    }
    const R = kind === 'c4' ? C4_R : kind === 'car' ? BOOM_R : ROCKET_R;
    const strength = kind === 'rocket' ? 3 : 8;
    _o.fromArray(p);
    for (const C of only ? [only] : V.cars) {
      if (!mine(C)) continue;
      const centre = _a.set(0, C.K.boxY, C.K.boxZ).applyQuaternion(C.quat).add(C.pos);
      const d = centre.distanceTo(_o);
      if (d >= R) continue;
      const k = (1 - d / R) * C.K.push, m = C.K.mass;
      _d.subVectors(centre, _o).normalize();
      const pt = nearestBoxPoint(C, _o, _b);
      C.body.wakeUp();
      C.body.applyImpulseAtPoint({ x: _d.x * m * strength * k, y: _d.y * m * strength * k + m * 2 * k, z: _d.z * m * strength * k }, pt, true);
    }
  }

  // the point of the car box nearest to the world point `p` (world)
  function nearestBoxPoint(C, p, out) {
    _qi.copy(C.quat).invert();
    const { half, boxY, boxZ } = C.K;
    out.subVectors(p, C.pos).applyQuaternion(_qi);
    out.set(clamp(out.x, -half[0], half[0]), clamp(out.y, boxY - half[1], boxY + half[1]), clamp(out.z, boxZ - half[2], boxZ + half[2]));
    return out.applyQuaternion(C.quat).add(C.pos);
  }

  // ---------------------------------------------------------------- lamps, sounds
  function setLights(c, on) {
    const C = V.cars[c];
    if (!C) return;
    C.lights = on;
    if (on && !C.headlight) C.headlight = lights.flash('headlight', _v.copy(C.K.lampAt).applyQuaternion(C.quat).add(C.pos));
    if (!on && C.headlight) { C.headlight.end(); C.headlight = null; }
  }
  function setHorn(c, on) {
    const C = V.cars[c];
    if (C) C.horn = on;
  }
  function stopEngine(C) {
    for (const k of Object.keys(C.sounds)) if (k !== 'fire') { C.sounds[k]?.stop(); C.sounds[k] = null; }
    C.rpm = 0;
    C.engineOn = false;
  }

  function sounds(C, dt, throttle) {
    const d = C.pos.distanceTo(camera.position);
    const S = C.sounds, { loops, bands } = C.K;
    // the engine: the loops by its speed, louder under load (with the pedal, not at once)
    const rpm = d < 250 ? Math.min(C.rpm, C.K.engine.cutoff) : 0;
    C.tone += (throttle - C.tone) * Math.min(1, 6 * dt);
    loops.forEach(([name, ref], i) => {
      const from = i > 0 ? smooth(...bands[i - 1], rpm) : 1, to = i < bands.length ? 1 - smooth(...bands[i], rpm) : 1;
      const g = rpm > 0 ? Math.sqrt(from * to) : 0;
      if (g === 0) { S[name]?.stop(); S[name] = null; return; }
      S[name] ??= audio.loop(name, C.pos);
      S[name]?.move(C.pos);
      S[name]?.rate(rpm / ref);
      S[name]?.gain(g * (i > 0 ? 0.45 + 0.55 * C.tone : 1));
    });
    // the skid: the side slip of the fastest-sliding wheel
    let slip = 0;
    if (mine(C) && C.body.bodyType() === RAPIER.RigidBodyType.Dynamic) {
      const lv = C.body.linvel();
      _v.set(lv.x, lv.y, lv.z);
      _w.set(1, 0, 0).applyQuaternion(C.quat);
      slip = Math.abs(_v.dot(_w));
      if (C.handbrake) slip += 0.4 * _v.length();
      else if (C.foot > 0.9 && _v.length() > 6) slip += 0.15 * _v.length();
    }
    const g = clamp((slip - 2) / 4, 0, 1);
    if (g > 0.02 && d < 150) {
      S.skid ??= audio.loop(C.K.sounds.skid, C.pos);
      S.skid?.move(C.pos);
      S.skid?.gain?.(g);
    } else if (S.skid) { S.skid.stop(); S.skid = null; }
    if (C.horn && C.st === 0 && d < 400) {
      S.horn ??= audio.loop(C.K.sounds.horn, C.pos);
      S.horn?.move(C.pos);
    } else if (S.horn) { S.horn.stop(); S.horn = null; }
    if (C.kind) audio.btrLoops(S, C.pos, { speed: C.vel.length(), turn: C.turret.moving, rpm: C.rpm, inside: C.seats.includes(V.me) });
    S.fire?.move(C.pos);
    waterSounds(C, dt, d);
  }

  // The car in the water, for the mine cars and those of the others: the splash when it falls or drives in, the spray of
  // the wheels, the water that runs into the cabin, the hull that sinks and its air that comes up to the surface.
  const AIR_UP = 12;      // s: the air comes up this long after the cabin is full
  function waterSounds(C, dt, d) {
    C.wetT -= dt;
    if (C.wetT <= 0) {
      C.wetT = 0.1;
      const was = C.wet, v = Math.max(C.wetV, C.vel.length());
      C.wet = d < 250 ? waterDepth(C.pos.x, C.pos.z, C.pos.y) : 0;
      C.wetV = C.vel.length();
      if (was < 0.3 && C.wet >= 0.3 && v > 2.5) audio.play('car_splash', C.pos, clamp(v / 12, 0.35, 1), 0, null, 0.8);
    }
    C.fillT = C.flood > C.heard ? 0.8 : C.fillT - dt;
    C.airT = C.flood > C.heard && C.flood > 0.6 ? AIR_UP : C.airT - dt;
    C.heard = C.flood;
    const speed = C.vel.length();
    waterLoop(C, 'wade', 'car_wade_loop', C.wet > 0.04 && C.wet < 1.2 && speed > 1, C.pos, clamp(speed / 10, 0.1, 1));
    waterLoop(C, 'fill', 'car_fill_loop', C.fillT > 0 && C.flood < 1, C.pos, 0.9);
    const airs = C.airT > 0 && C.wet > 1, left = clamp(C.airT / AIR_UP, 0, 1);
    waterLoop(C, 'sink', 'car_sink_loop', airs, C.pos, left);
    waterLoop(C, 'air', 'air_up_loop', airs, _u.copy(C.pos).setY(C.pos.y + C.wet), left);
  }
  function waterLoop(C, key, name, on, at, level) {
    const S = C.sounds;
    if (!on) {
      S[key]?.stop();
      S[key] = null;
      return;
    }
    S[key] ??= audio.loop(name, at);
    S[key]?.move(at);
    S[key]?.gain(level);
  }

  // ---------------------------------------------------------------- the frame
  const _feet = new THREE.Vector3(), _cap = new THREE.Vector3();
  function update(dt, time) {
    rt = time;
    const now = performance.now() / 1000;
    for (const C of V.cars) {
      let throttle = C.pedal;
      if (C.body && mine(C) && C.body.bodyType() === RAPIER.RigidBodyType.Dynamic) {
        physics.pose(C.body, C.pos, C.quat);
        const lv = C.body.linvel();
        C.vel.set(lv.x, lv.y, lv.z);
        for (let i = 0; i < C.susp.length; i++) C.susp[i] = C.ctl.wheelSuspensionLength(i) ?? C.K.rest;
        // the static world under the car and on the way ahead: small blocks, so that the queue of the cells to build
        // (2 a step) keeps up at speed; the floor cells at each centre are built at once
        // (also each 5 s at rest: physics.js drops a cell 30 s after its last use, and a car on its springs never sleeps)
        C.ensureT -= dt;
        if (C.pos.distanceToSquared(C.ensureAt) > 1 || C.ensureT <= 0) {
          physics.ensureStatic(C.pos, C.K.ground);
          for (const k of [0.3, 0.6]) physics.ensureStatic(_a.copy(C.vel).multiplyScalar(k).add(C.pos), C.kind ? 4.5 : 2.5);
          C.ensureAt.copy(C.pos);
          C.ensureT = 5;
        }
        // at rest without a driver: the last frame with the asleep flag, then `crest`
        const av = C.body.angvel();
        // (a car on its springs keeps a small vertical velocity of the step: gravity against the suspension impulse)
        const still = Math.hypot(C.vel.x, C.vel.z) < 0.05 && Math.abs(C.vel.y) < 0.12 && Math.hypot(av.x, av.y, av.z) < 0.05;
        if (!V.offline) tellFlood(C, dt);
        if (C.seats[0] === 0 && still && !C.filling) {
          C.restT += dt;
          if (C.restT > 1 && !C.restSent && !V.offline) {
            C.restSent = true;
            C.asleep = true;
            V.sendNow?.(C.c);
            V.onRest?.(C.c);
          }
        } else { C.restT = 0; C.restSent = false; C.asleep = false; }
        if (C.body.isSleeping() && C.seats[0] === 0) C.asleep = true;
        if (C.pos.y < -60) respawn(C.c);
      } else if (C.body) {
        // a car of another client: its time line
        const bytes = C.track.sample(rt === Infinity ? 1e12 : rt, C.pos, C.quat, C.vel);
        if (bytes) readBytes(C, bytes, dt);
        throttle = C.remoteThrottle ?? 0;
      }
      if (C.kind) { moveTurret(C, dt); insideMoves(C, dt); }
      draw(C, dt, now, throttle);
      if (C.kind) drawBtr(C, dt, throttle);
      marks(C, dt, throttle);
      if (C.vel.lengthSq() > 0.25 && C.pos.distanceToSquared(camera.position) < 900) occlusion.hold();
    }
    tracks.update(dt);
    moveTrunks(dt);
    moveDoors(dt);
    if (V.cars.length) contacts(dt);
  }

  // ---------------------------------------------------------------- the BTR: turret, guns, hatches, exhaust
  const operator = (c) => { const C = V.cars[c]; return !C?.turret || C.st !== 0 ? -1 : C.seats[2] ? 2 : C.seats[0] ? 0 : -1; };
  const _look = { yaw: 0, pitch: 0 };
  function moveTurret(C, dt) {
    const T = C.turret, s = operator(C.c), L = s < 0 ? null : V.lookOf(C.seats[s]), { yaw, pitch } = T;
    if (L && dt > 0) {
      const c = Math.cos(L.pitch);
      toHull(_d.set(-Math.sin(L.yaw) * c, Math.sin(L.pitch), -Math.cos(L.yaw) * c), C.quat, _look);
      slew(T, _look.yaw, _look.pitch, dt);
    }
    const moved = dt > 0 ? Math.abs(Math.sin(T.yaw - yaw)) / dt : 0;      // rad/s
    T.moving += ((moved > 0.02 ? Math.min(1, 0.35 + moved) : 0) - T.moving) * Math.min(1, 12 * dt);
    for (let k = 0; k < 2; k++) T.recoil[k] *= Math.exp(-dt / (k ? 0.03 : 0.055));
  }
  // A player who left a seat of the BTR and did not come to another one went out through its hatch or door.
  function insideMoves(C, dt) {
    for (let i = C.moved.length - 1; i >= 0; i--) {
      const m = C.moved[i];
      if ((m.t -= dt) > 0) continue;
      C.moved.splice(i, 1);
      openDoor(C, m.s, 1.1);
    }
  }
  function drawBtr(C, dt, throttle) {
    const T = C.turret, far = C.pos.distanceTo(camera.position);
    if (T.node) {
      T.node.quaternion.setFromAxisAngle(Y, T.yaw);
      T.node.position.copy(T.p0);
      if (C.st === 2) {      // the explosion lifted the turret out of its ring
        T.node.position.y += 0.08;
        T.node.quaternion.multiply(_qs.setFromAxisAngle(_u.set(0.8, 0, 0.6), 0.13));
      }
      T.guns.quaternion.setFromAxisAngle(X, C.st === 2 ? -0.05 : T.pitch);
      T.guns.position.copy(T.g0).add(_u.set(0, 0, 0.05 * T.recoil[0] + 0.012 * T.recoil[1]).applyQuaternion(T.guns.quaternion));
      if (C.innerOn !== far < 25) { C.innerOn = far < 25; for (const o of C.inner) o.visible = C.innerOn; }      // the cabin behind the small windows
      T.node.updateMatrixWorld(true);
    }
    if (C.needles && far < 6) {
      const at = [Math.abs(C.vel.dot(_w.set(0, 0, -1).applyQuaternion(C.quat))) * 3.6, C.rpm];
      C.needles.forEach((n, i) => {
        if (!n) return;
        const d = C.K.meta.dials[i ? 'rpm' : 'speed'], a = d.sweep * clamp(at[i] / d.max, 0, 1);
        n.o.quaternion.setFromAxisAngle(_u.set(0, 0, 1), a).premultiply(n.q0);
        n.o.updateMatrixWorld(true);
      });
    }
    if (dt <= 0 || far > 160 || C.st === 2) return;
    // the diesel smokes under load, most of all when it gets the pedal
    if (C.rpm > 0) {
      C.smokeT2 = (C.smokeT2 ?? 0) - dt;
      if (C.smokeT2 <= 0) {
        const puff = Math.max(0, throttle - (C.tone2 ?? 0));
        C.tone2 = (C.tone2 ?? 0) + (throttle - (C.tone2 ?? 0)) * 0.12;
        C.smokeT2 = throttle > 0.1 ? 0.06 : 0.22;
        for (const p of C.K.points.exhaust) {
          _a.copy(p).applyQuaternion(C.quat).add(C.pos);
          _v.set(Math.sign(p.x) * 1.2, 1.1, 0.8).applyQuaternion(C.quat).multiplyScalar(0.6 + throttle).addScaledVector(C.vel, 0.6);
          fx.particles({ n: 1, p: _a, v: _v, spread: 0.35, tile: P.smokeBook, color: 0x34312d, alpha: 0.10 + 0.14 * throttle + 0.4 * puff, size: [0.16, 0.9 + puff], life: [0.7, 1.5], drag: 1.6, spin: 0.6 });
        }
      }
    }
    // the wheels throw up the ground
    const v = C.vel.length();
    if (v > 3 && C.wade < 0.05) {
      C.dustT = (C.dustT ?? 0) - dt * v;
      if (C.dustT <= 0) {
        C.dustT = 1.6;
        const i = 4 + Math.floor(Math.random() * 4), soft = C.marks[i].earth > 0.5, wet = autumn.state().wet;
        _a.set(C.K.wheels[i][0], 0.15, C.K.wheels[i][1] + 0.5).applyQuaternion(C.quat).add(C.pos);
        if (wet > 0.4) fx.particles({ n: 2, p: _a, v: _v.copy(C.vel).multiplyScalar(0.35).setY(1.2), spread: 0.9, tile: P.smoke, color: 0xb9c0c2, alpha: 0.16, size: [0.25, 1.1], life: [0.4, 0.8], drag: 2.2 });
        else fx.particles({ n: 2, p: _a, v: _v.copy(C.vel).multiplyScalar(0.25).setY(0.7), spread: 0.8, tile: P.dustBook, color: soft ? 0x7a6a52 : 0x8d877c, alpha: soft ? 0.4 : 0.16, size: [0.3, 2.0], life: [0.8, 1.9], drag: 1.6 });
        if (soft && v > 5) fx.particles({ n: 2, p: _a, v: _v.copy(C.vel).multiplyScalar(0.2).setY(2.6), spread: 1.6, tile: P.chip, color: 0x3a2e22, size: 0.035, life: 0.9, gravity: 1, drag: 0.5, spin: 10, hold: true });
      }
    }
  }
  /** Gun `k` of BTR `c` fired: its barrel runs back. */
  function recoil(c, k) { const T = V.cars[c]?.turret; if (T) T.recoil[k] = 1; }

  // The marks of the tyres, for the mine cars and those of the others: all from the drawn motion of the car.
  const _hub = new THREE.Vector3(), _go = new THREE.Vector3();
  function marks(C, dt, throttle) {
    if (dt <= 0 || C.pos.distanceToSquared(camera.position) > 250 * 250) { for (const W of C.marks) W.end = null; return; }
    _w.set(0, 0, -1).applyQuaternion(C.quat);
    const vf = C.vel.dot(_w), yaw = Math.atan2(-_w.x, -_w.z);
    let turn = yaw - C.markYaw;
    turn = (turn - 2 * Math.PI * Math.round(turn / (2 * Math.PI))) / dt;
    const slower = C.braking ? (Math.abs(C.markV) - Math.abs(vf)) / dt : 0;
    C.slow += (clamp(slower, 0, 12) - C.slow) * Math.min(1, 8 * dt);
    C.markV = vf;
    C.markYaw = yaw;
    if (C.asleep || (C.vel.lengthSq() < 0.09 && !throttle) || Math.abs(turn) > 12) { for (const W of C.marks) W.end = null; return; }
    // the clutch bites at a start with the full pedal: the driven wheels spin
    const spin = !C.kind && C.st === 0 && throttle > 0.85 && C.rpm > 2200 && C.gear <= 1 && Math.abs(vf) < 3.5 && Math.abs(vf) > 0.2;
    const wet = autumn.state().wet, { K } = C;
    for (let i = 0; i < K.wheels.length; i++) {
      _hub.set(K.wheels[i][0], K.connectY - C.susp[i], K.wheels[i][1]).applyQuaternion(C.quat);
      // the velocity of the wheel: that of the car and its turn about the vertical axis
      _go.set(C.vel.x + turn * _hub.z, 0, C.vel.z - turn * _hub.x);
      _hub.add(C.pos);
      const speed = _go.length(), h = yaw + K.steerBy[i] * C.steer;
      const side = _go.x * Math.cos(h) - _go.z * Math.sin(h);
      if (speed > 0.05) _go.divideScalar(speed); else _go.copy(_w).setY(0).normalize();
      const flat = !!((C.flat >> i) & 1);
      tracks.roll(C.marks[i], _hub, _go, { speed, side, brake: C.slow, locked: !!K.hand[i] && C.handbrake, spin: i > 1 && spin, flat, wet }, flat ? K.flatRadius : K.radius, 0.95 * K.wheelW);
    }
  }

  // the bytes of a frame (34, as `packState` from byte 2) that the drawing needs: steer, rpm, lamps, gear, suspension
  function readBytes(C, b, dt) {
    C.steer = ((b[26] << 24) >> 24) / 100;
    C.rpm = b[27] * 40;
    const f = b[28];
    C.braking = !!(f & 1);
    if (!!(f & 2) !== C.lights && C.st !== 2) setLights(C.c, !!(f & 2));
    C.horn = !!(f & 4);
    C.reverse = !!(f & 8);
    C.remoteThrottle = f & 16 ? 1 : 0;
    C.asleep = !!(f & 32);
    C.handbrake = !!(f & 64);
    C.stalled = !!(f & 128);
    C.gear = b[29] === 255 ? C.K.engine.first : b[29];
    if (C.kind) unpackNibbles(b, 30, C.susp, 1 - Math.exp(-14 * dt));
    else for (let i = 0; i < 4; i++) C.susp[i] = b[30 + i] / 100;
  }

  function draw(C, dt, now, throttle) {
    const g = C.group;
    g.visible = !hidden && !V.boxed?.(C.pos);
    g.position.copy(C.pos);
    g.quaternion.copy(C.quat);
    // the wheels: spin, steer, suspension
    _w.set(0, 0, -1).applyQuaternion(C.quat);
    const vf = C.vel.dot(_w), { K } = C;
    for (let i = 0; i < C.wheels.length; i++) {
      const W = C.wheels[i];
      const r = (C.flat >> i) & 1 ? K.flatRadius : K.radius;
      C.spin[i] += vf / r * dt;
      // (the ray finds the ground under a flat wheel at the same place: the smaller wheel is lower)
      W.node.position.set(W.base.x, K.connectY - C.susp[i] + (r - K.radius), W.base.z);
      _qs.setFromAxisAngle(X, -C.spin[i]);
      W.node.quaternion.setFromAxisAngle(Y, K.steerBy[i] * C.steer).multiply(_qs).multiply(W.q0);
    }
    // the steering wheel turns about its axis: of the car in its frame, of the BTR in its own
    if (C.steering) {
      C.steering.quaternion.setFromAxisAngle(C.steerAxis, C.steer * 8);
      if (C.kind) C.steering.quaternion.premultiply(C.steerQ0); else C.steering.quaternion.multiply(C.steerQ0);
    }
    if (C.dash) {
      const mineHere = C.seats.includes(V.me), env = mineHere ? autumn.state() : null;
      dash.update(C.dash, C, Math.abs(vf) * 3.6, camera.position.distanceTo(C.pos), env && {
        lights: C.lights, brake: C.handbrake || C.braking, reverse: C.reverse, off: C.rpm === 0, night: env.day < 0.5, clock: env.clock,
      }, dt);
    }
    // the lamps
    if (C.lampFront) C.lampFront.emissiveIntensity = C.lights ? 1.6 : 0;
    if (C.lampRear) C.lampRear.emissiveIntensity = C.braking ? 2.0 : C.lights ? 0.6 : 0;
    if (C.headlight) C.headlight.pos.copy(K.lampAt).applyQuaternion(C.quat).add(C.pos);
    // the windows that go down
    for (const p of C.panes) {
      if (!p || p.drop === p.target) continue;
      const s = dt / 0.5;
      p.drop = Math.abs(p.target - p.drop) <= s ? p.target : p.drop + Math.sign(p.target - p.drop) * s;
      glassDrop(C, p);
    }
    // the doors of a seat that changed
    for (const D of Object.values(C.doors)) {
      if (D.lost) continue;
      if (D.close !== undefined && D.target === 1 && (D.close -= dt) <= 0 && D.a >= 1) { D.target = 0; D.close = undefined; audio.play(K.sounds.close, C.pos); }
      if (D.a !== D.target) {
        const s = dt / (C.kind ? 0.5 : 0.35);
        D.a = Math.abs(D.target - D.a) <= s ? D.target : D.a + Math.sign(D.target - D.a) * s;
        const a = C.kind ? D.a * D.a * (3 - 2 * D.a) * D.swing : D.sign * D.a * DOOR_SWING;
        D.node.quaternion.setFromAxisAngle(D.axis, a).multiply(D.q0);
        const p = C.panes[2 + DOORS.indexOf(D.node.name)];
        if (p) glassDrop(C, p);
      }
    }
    g.updateMatrixWorld(true);
    // smoke and fire at the engine
    if (C.st === 1 || C.hp < 0.4 * K.hp || C.over || (C.st === 2 && now < (C.smokeUntil ?? 0))) {
      _a.copy(K.points.engine).applyQuaternion(C.quat).add(C.pos);
      C.smokeT -= dt;
      if (C.smokeT <= 0) {
        C.smokeT = C.st === 1 ? 0.08 : 0.15;
        const black = C.st !== 0 || C.hp < 0.2 * K.hp || C.over > 0;
        fx.particles({ n: 1, p: _a, v: _v.set(0, 1.4, 0), spread: 0.4, tile: P.smokeBook, color: black ? 0x2a2622 : 0x9a968e, alpha: black ? 0.7 : 0.45, size: [0.4 * K.flames, 2.2 * K.flames], life: [1.8, 3.2], drag: 0.6, spin: 0.6 });
        if (C.st === 1) fx.particles({ n: 1, p: _a, v: _v.set(0, 1.0, 0), spread: 0.3, jitter: 0.6 * (K.flames - 1), tile: P.fireBook, color: 0xffffff, size: [0.5 * K.flames, 1.1 * K.flames], life: [0.5, 0.8], drag: 1, additive: true });
      }
      if (C.fireLight) C.fireLight.pos.copy(_a).y += 0.4;
    }
    sounds(C, dt, throttle);
  }

  // ---------------------------------------------------------------- contacts of the mine cars: players, other cars
  function contacts() {
    const bodies = V.remoteBodies();
    for (const C of V.cars) {
      if (!mine(C) || C.st === 2 && C.vel.lengthSq() < 1) continue;
      if (C.vel.lengthSq() < 0.5) continue;
      for (const pl of bodies) {
        if (pl.pos.distanceToSquared(C.pos) > C.K.near ** 2) continue;
        _cap.copy(pl.pos);
        const top = pl.crouched ? 0.88 : 1.75;
        const hit = capsuleBoxes(C, _cap.x, _cap.y + 0.3, _cap.y + top - 0.3, _cap.z, 0.3);
        if (!hit) continue;
        const vr = _v.copy(C.vel).sub(pl.vel ?? _w.set(0, 0, 0)).dot(hit.normal);
        if (vr <= RUN_MIN) continue;
        const last = C.runs.get(pl.id) ?? -1e9;
        if (C.time - last < 1) continue;
        C.runs.set(pl.id, C.time);
        V.onRun?.(C.c, pl.id, vr);
        C.body.applyImpulseAtPoint({ x: -hit.normal.x * 80 * vr * 0.5, y: 0, z: -hit.normal.z * 80 * vr * 0.5 }, hit.point, true);
      }
      // another car at rest without a client: it wakes (the server gives this page its authority)
      for (const D of V.cars) {
        const wide = C.kind || D.kind;      // the BTR is long, and a car without a client would stop it like a wall
        if (D === C || D.auth !== 0 || D.pos.distanceToSquared(C.pos) > (wide ? 150 : 49)) continue;
        if (!obbOf(C, C.kind ? 0.3 + 0.2 * C.vel.length() : 0.3).intersectsOBB(obbOf(D, 0, _obb2))) continue;
        const at = C.wakeAt.get(D.c) ?? -1e9;
        if (C.time - at < 2) continue;
        C.wakeAt.set(D.c, C.time);
        V.onWake?.(D.c);
      }
    }
  }
  const _obb2 = new OBB();
  function obbOf(C, grow, out = C.obb) {
    const { half, boxY, boxZ } = C.K;
    out.center.set(0, boxY, boxZ).applyQuaternion(C.quat).add(C.pos);
    out.halfSize.set(half[0] + grow, half[1] + grow, half[2] + grow);
    out.rotation.setFromMatrix4(_m.makeRotationFromQuaternion(C.quat));
    return out;
  }

  // The deepest contact of a vertical capsule (x, z; sphere centres from y0 to y1, radius r) with the boxes of car
  // C, or with the hulls of a BTR (its sides slope): { normal (world, from the car out), depth, point } or null.
  const _hit = { normal: new THREE.Vector3(), depth: 0, point: new THREE.Vector3() };
  const _seg = [new THREE.Vector3(), new THREE.Vector3(), new THREE.Vector3(), new THREE.Vector3(), new THREE.Vector3()];
  function capsuleBoxes(C, x, y0, y1, z, r) {
    _qi.copy(C.quat).invert();
    let best = 0;
    for (let k = 0; k < 5; k++) _seg[k].set(x, y0 + (y1 - y0) * k / 4, z).sub(C.pos).applyQuaternion(_qi);
    if (C.K.planes) {
      for (const hull of C.K.planes) {
        for (const p of _seg) {
          let near = null, d = -Infinity;
          for (const f of hull) { const x = f.distanceToPoint(p); if (x > d) { d = x; near = f; if (d >= r) break; } }
          const depth = r - d;
          if (depth <= best) continue;
          best = depth;
          _hit.depth = depth;
          _hit.normal.copy(near.normal).applyQuaternion(C.quat);
          _hit.point.copy(p).addScaledVector(near.normal, -d).applyQuaternion(C.quat).add(C.pos);
        }
      }
      return best > 0 ? _hit : null;
    }
    for (const b of C.boxes) {
      for (const p of _seg) {
        _u.copy(p).clamp(b.min, b.max);
        _d.subVectors(p, _u);
        const dist = _d.length();
        let depth, nx, ny, nz;
        if (dist > 1e-6) {
          if (dist >= r) continue;
          depth = r - dist;
          nx = _d.x / dist; ny = _d.y / dist; nz = _d.z / dist;
        } else {
          // the centre inside the box: out along the nearest face
          const faces = [p.x - b.min.x, b.max.x - p.x, p.y - b.min.y, b.max.y - p.y, p.z - b.min.z, b.max.z - p.z];
          let f = 0;
          for (let i = 1; i < 6; i++) if (faces[i] < faces[f]) f = i;
          depth = faces[f] + r;
          nx = f === 0 ? -1 : f === 1 ? 1 : 0; ny = f === 2 ? -1 : f === 3 ? 1 : 0; nz = f === 4 ? -1 : f === 5 ? 1 : 0;
        }
        if (depth <= best) continue;
        best = depth;
        _hit.depth = depth;
        _hit.normal.set(nx, ny, nz).applyQuaternion(C.quat);
        _hit.point.copy(_u).applyQuaternion(C.quat).add(C.pos);
      }
    }
    return best > 0 ? _hit : null;
  }

  /** The deepest contact of the player capsule with a car (not car `skip`): { normal, depth } (reused) or false. */
  const _res = { normal: new THREE.Vector3(), depth: 0, c: -1 };
  function collide(capsule, skip = -1) {
    let best = null;
    for (const C of V.cars) {
      if (hidden || C.c === skip || C.pos.distanceToSquared(capsule.start) > C.K.near ** 2) continue;
      const h = capsuleBoxes(C, capsule.start.x, capsule.start.y, capsule.end.y, capsule.start.z, capsule.radius);
      if (h && (!best || h.depth > best.depth)) {
        best = _res;
        _res.normal.copy(h.normal);
        _res.depth = h.depth;
        _res.c = C.c;
      }
    }
    return best ?? false;
  }

  // ---------------------------------------------------------------- rays (bullets, rockets, the aim)
  const rc = new THREE.Raycaster();
  const _hits = [];
  /**
   * The car parts on the ray (origin `o`, unit `d`, length `max`), except car `skip`: the panes up to the first solid
   * part (body or wheel), and that part; nearest first. A hit: { t, c, kind ('pane'|'body'|'wheel'), pane, wheel,
   * part (0 body, 1 engine, 2 tank, 3 + w tyre), point, normal (against the ray) }.
   */
  function ray(o, d, max, skip = -1) {
    const out = [];
    for (const C of V.cars) {
      if (C.c === skip || hidden || !C.shell) continue;
      // the sphere round the car
      const { K } = C, R = K.sphere;
      _a.set(0, K.boxY, 0).applyQuaternion(C.quat).add(C.pos);
      _ray.set(o, d);
      if (_ray.distanceSqToPoint(_a) > R * R) continue;
      const tc = _a.sub(o).dot(d);
      if (tc < -R || tc > max + R) continue;
      rc.set(o, d);
      rc.near = 0;
      rc.far = max;
      let solid = null;
      _hits.length = 0;
      C.shell.raycast(rc, _hits);
      for (const h of _hits) {
        if (!solid || h.distance < solid.t) {
          _n.copy(h.face.normal).transformDirection(C.shell.matrixWorld);
          if (_n.dot(d) > 0) _n.negate();
          solid = { t: h.distance, c: C.c, kind: 'body', pane: -1, wheel: -1, part: 0, point: h.point.clone(), normal: _n.clone() };
        }
      }
      // the wheels: cylinders across the car
      _qi.copy(C.quat).invert();
      const lo = _o.copy(o).sub(C.pos).applyQuaternion(_qi), ld = _d.copy(d).applyQuaternion(_qi);
      for (let w = 0; w < C.wheels.length; w++) {
        const W = C.wheels[w], WHEEL_W = K.wheelW;
        const r = (C.flat >> w) & 1 ? K.flatRadius : K.radius;
        const cy = W.node.position.y, cz = W.node.position.z, cx = W.node.position.x;
        const oy = lo.y - cy, oz = lo.z - cz;
        // the tread (the side of the cylinder), then the two flat sides (a shot from the side of the car)
        let t = Infinity;
        const A = ld.y * ld.y + ld.z * ld.z, B = 2 * (oy * ld.y + oz * ld.z), Q = oy * oy + oz * oz - r * r;
        const disc = B * B - 4 * A * Q;
        if (A > 1e-9 && disc >= 0) {
          const tt = (-B - Math.sqrt(disc)) / (2 * A);
          if (tt >= 0 && Math.abs(lo.x + tt * ld.x - cx) <= WHEEL_W / 2) t = tt;
        }
        let cap = false;
        if (Math.abs(ld.x) > 1e-6) {
          for (const side of [-1, 1]) {
            const tt = (cx + side * WHEEL_W / 2 - lo.x) / ld.x;
            if (tt < 0 || tt >= t) continue;
            const y = oy + tt * ld.y, z = oz + tt * ld.z;
            if (y * y + z * z <= r * r) { t = tt; cap = true; }
          }
        }
        if (t > max || (solid && t >= solid.t)) continue;
        if (cap) _n.set(-Math.sign(ld.x), 0, 0).applyQuaternion(C.quat);
        else _n.set(0, oy + t * ld.y, oz + t * ld.z).normalize().applyQuaternion(C.quat);
        solid = { t, c: C.c, kind: 'wheel', pane: -1, wheel: w, part: 3 + w, point: _v.copy(o).addScaledVector(d, t).clone(), normal: _n.clone() };
      }
      if (solid?.kind === 'body' && C.kind) onSkin(C, solid);
      else if (solid?.kind === 'body') {
        // the engine bay and the fuel tank behind the panel, within 1 m
        const lp = _u.copy(solid.point).sub(C.pos).applyQuaternion(_qi);
        _ray.set(lp, ld);
        const e = _ray.intersectBox(ENGINE_BOX, _b);
        if (e && e.distanceTo(lp) < 1 || ENGINE_BOX.containsPoint(lp)) solid.part = 1;
        else {
          const f = _ray.intersectBox(TANK_BOX, _b);
          if (f && f.distanceTo(lp) < 1 || TANK_BOX.containsPoint(lp)) solid.part = 2;
        }
      }
      // the panes before the solid part
      for (let i = 0; i < 8; i++) {
        const p = C.panes[i];
        if (!p || p.broken || p.drop > 0.5) continue;
        _hits.length = 0;
        p.node.traverse((m) => { if (m.isMesh) m.raycast(rc, _hits); });
        let h = null;
        for (const x of _hits) if (!h || x.distance < h.distance) h = x;
        if (!h || (solid && h.distance > solid.t + 0.02)) continue;
        _n.copy(h.face.normal).transformDirection(h.object.matrixWorld);
        if (_n.dot(d) > 0) _n.negate();
        out.push({ t: h.distance, c: C.c, kind: 'pane', pane: i, wheel: -1, part: -1, point: h.point.clone(), normal: _n.clone() });
      }
      if (solid) out.push(solid);
    }
    out.sort((a, b) => a.t - b.t);
    // the panes and the first solid part of all cars
    const first = out.findIndex((h) => h.kind !== 'pane');
    if (first >= 0) out.length = first + 1;
    return out;
  }

  // The hulls lie some cm over the plates of the model: the mark of a bullet goes onto the plate.
  function onSkin(C, h) {
    if (!C.dressed || h.point.distanceToSquared(camera.position) > 60 * 60) return;
    const { near, far } = rc;
    rc.near = Math.max(0, h.t - 0.05);
    rc.far = h.t + 0.4;
    _hits.length = 0;
    for (const s of C.skins) if (!/wheel/.test(s.o.name) && !/wheel/.test(s.o.parent?.name)) s.o.raycast(rc, _hits);
    let best = null;
    for (const x of _hits) if (!best || x.distance < best.distance) best = x;
    rc.near = near;
    rc.far = far;
    if (!best) return;
    _n.copy(best.face.normal).transformDirection(best.object.matrixWorld);
    if (_n.dot(rc.ray.direction) > 0) _n.negate();
    h.t = best.distance;
    h.point.copy(best.point);
    h.normal.copy(_n);
  }

  /** The car on the view ray within `max`, or −1. */
  function aim(r, max) {
    const hits = ray(r.origin, r.direction, max);
    const h = hits.find((x) => x.kind !== 'pane') ?? hits[0];
    return h ? h.c : -1;
  }

  /** The nearest car whose box is within `max` of the feet, or −1. */
  function near(feet, max) {
    let best = -1, bd = max;
    for (const C of V.cars) {
      if (C.pos.distanceToSquared(feet) > (C.kind ? SEAT_REACH : 6) ** 2) continue;
      const { half, boxZ } = C.K;
      _qi.copy(C.quat).invert();
      _v.copy(feet).sub(C.pos).applyQuaternion(_qi);
      _v.y = clamp(_v.y, 0, C.kind ? 2.4 : 1.5);
      _u.copy(_v).clamp(_a.set(-half[0], 0, boxZ - half[2]), _b.set(half[0], C.kind ? 2.4 : 1.5, boxZ + half[2]));
      const dist = _u.distanceTo(_v);
      if (dist < bd) { bd = dist; best = C.c; }
    }
    return best;
  }

  // ---------------------------------------------------------------- seats and views
  /** The seat point (H-point; leaning: the lean point − 0.70 m) and the car rotation. */
  function seatPose(c, s, lean, pos, quat) {
    const C = V.cars[c];
    if (C.kind) {
      if (s === 2) turretPoint(C, C.K.seat[2], false, pos);
      else pos.copy(C.K.seat[s]).applyQuaternion(C.quat).add(C.pos);
      quat.copy(C.quat).multiply(_qs.setFromAxisAngle(Y, facing(C, s)));
      return pos;
    }
    if (lean && leanOf[s]) pos.copy(leanOf[s]).y -= 0.70;
    else pos.copy(seat[s]);
    pos.applyQuaternion(C.quat).add(C.pos);
    quat.copy(C.quat);
    return pos;
  }
  /** The eye of seat `s` (game point). */
  function eye(c, s, lean, out) {
    const C = V.cars[c];
    if (C.kind) return s === 2 ? turretPoint(C, C.K.eye[2], false, out) : out.copy(C.K.eye[s]).applyQuaternion(C.quat).add(C.pos);
    return out.copy(lean && leanOf[s] ? leanOf[s] : eyeOf[s]).applyQuaternion(C.quat).add(C.pos);
  }
  /** Where seat `s` looks against the hull (rad, + = left); the gunner sits in the turret and turns with it. */
  const facing = (C, s) => C.K.seatYaw[s] + (C.kind && s === 2 ? C.turret.yaw : 0);
  /** The two ankles (left, right) of the player of seat `s` with the soles on the floor of the car (game points). */
  function footPoints(c, s, out) {
    const C = V.cars[c];
    if (C.kind) {
      for (let k = 0; k < 2; k++) {
        out[k].set(k ? 0.12 : -0.12, 0, s === 0 ? -0.62 : -0.42).applyAxisAngle(Y, C.K.seatYaw[s]).add(C.K.seat[s]).y = C.K.floorY + 0.10;
        if (s === 2) { _u.copy(out[k]); turretPoint(C, _u, false, out[k]); }
        else out[k].applyQuaternion(C.quat).add(C.pos);
      }
      return out;
    }
    for (let k = 0; k < 2; k++) {
      out[k].set(seat[s].x + (k ? 0.1 : -0.1), C.K.floorY + 0.10, s < 2 ? -0.55 : 0.43).applyQuaternion(C.quat).add(C.pos);
    }
    return out;
  }
  /** A free place to stand beside the car for the player of seat `s`: { x, feet, z }. */
  const _capsule = new Capsule(new THREE.Vector3(), new THREE.Vector3(), 0.3);
  function exitPoint(c, s) {
    const C = V.cars[c], { K } = C;
    const left = s === 0 || s === 2 || s === 3;
    const sz = K.seat[s].z;
    const cands = K.exits
      ? [...[1, -1].map((k) => [k * K.exits[s].x, K.exits[s].z]), ...[1, -1].map((k) => [k * K.exits[s].x, 0]), [0, K.boxZ + K.half[2] + 0.7], [0, K.boxZ - K.half[2] - 0.7]]
      : [[left ? exitL.x : exitR.x, sz], [left ? exitR.x : exitL.x, sz], [0, K.half[2] + 0.6]];
    // a car on its side or its roof: its frame is far above the ground
    const reach = _u.set(0, 1, 0).applyQuaternion(C.quat).y > 0.5 ? 2.4 : 3.6;
    for (const [x, z] of cands) {
      _v.set(x, 0.05, z).applyQuaternion(C.quat).add(C.pos);
      // out of a sunk car: he swims beside the door, with no ground under him
      if (C.flood >= 1) {
        _capsule.start.set(_v.x, _v.y + 0.35, _v.z);
        _capsule.end.set(_v.x, _v.y + 1.45, _v.z);
        const r = world.capsuleIntersect(_capsule);
        if (!(r && r.depth > 0.02) && !collide(_capsule)) return { x: _v.x, feet: _v.y, z: _v.z };
        continue;
      }
      _ray.origin.set(_v.x, _v.y + 1.2, _v.z);
      _ray.direction.set(0, -1, 0);
      const dist = world.rayDistance(_ray, reach);
      if (dist >= reach) continue;
      const feet = _ray.origin.y - dist;
      _capsule.start.set(_v.x, feet + 0.35, _v.z);
      _capsule.end.set(_v.x, feet + 1.75 - 0.3, _v.z);
      const r = world.capsuleIntersect(_capsule);
      if (!(r && r.depth > 0.02) && !collide(_capsule)) return { x: _v.x, feet, z: _v.z };
    }
    return { x: C.pos.x, feet: C.pos.y + (C.kind ? 2.5 : 1.6), z: C.pos.z };
  }
  /**
   * Where the player of seat `s` leaves a crashing car: { x, feet, z, v }. `way` 0 = through the windshield, 1 = left,
   * 2 = right; `v` = the velocity of the server. No room there: a place beside the car, almost without speed.
   */
  function throwPoint(c, s, way, v) {
    const C = V.cars[c];
    if (way === 0) _v.set(seat[s].x, 1.45, -1.6);
    else _v.set(way === 1 ? -1.75 : 1.75, 1.25, seat[s].z);
    _v.applyQuaternion(C.quat).add(C.pos);
    const feet = _v.y - 0.9;
    // the tree that the car hit is in the way: the body goes past its trunk, not into it
    const len = Math.hypot(v[0], v[2]);
    if (len > 1) {
      const rx = -v[2] / len, rz = v[0] / len;      // to the right of the flight
      trees.near(_v.x, _v.z, 2, (t) => {
        const height = Math.max(0, _v.y - t.y), tx = t.x + (t.leanX || 0) * height, tz = t.z + (t.leanZ || 0) * height;
        if ((tx - _v.x) * v[0] + (tz - _v.z) * v[2] < 0) return;
        const off = (_v.x - tx) * rx + (_v.z - tz) * rz, need = t.r + 0.35 - Math.abs(off);
        if (need <= 0) return;
        const shift = off < 0 ? -need : need;
        _v.x += rx * shift;
        _v.z += rz * shift;
      });
    }
    _capsule.start.set(_v.x, feet + 0.32, _v.z);
    _capsule.end.set(_v.x, feet + 0.6, _v.z);
    const r = world.capsuleIntersect(_capsule);
    if (r && r.depth > 0.02) return { ...exitPoint(c, s), v: new THREE.Vector3(0, 2, 0) };
    return { x: _v.x, feet, z: _v.z, v: new THREE.Vector3().fromArray(v) };
  }

  /** Lowers (`on`) or raises pane `pane` of car `c` (0.5 s). */
  function lowerWindow(c, pane, on) {
    const p = V.cars[c]?.panes[pane];
    if (p) p.target = on ? 1 : 0;
  }

  // ---------------------------------------------------------------- the wire format (36 B, type 6)
  function packState(c, out) {
    const C = V.cars[c];
    const dv = new DataView(out.buffer, out.byteOffset, 36);
    const t = C.body.translation(), r = C.body.rotation(), lv = C.body.linvel();
    dv.setUint8(0, 6);
    dv.setUint8(1, c);
    dv.setInt32(2, Math.round(t.x * 100), true);
    dv.setInt32(6, Math.round(t.y * 100), true);
    dv.setInt32(10, Math.round(t.z * 100), true);
    const sq = r.w < 0 ? -1 : 1;      // one sign of the quaternion: the bytes do not change at rest
    dv.setInt16(14, Math.round(clamp(sq * r.x, -1, 1) * 32767), true);
    dv.setInt16(16, Math.round(clamp(sq * r.y, -1, 1) * 32767), true);
    dv.setInt16(18, Math.round(clamp(sq * r.z, -1, 1) * 32767), true);
    dv.setInt16(20, Math.round(clamp(sq * r.w, -1, 1) * 32767), true);
    const asleep = C.asleep || C.body.isSleeping();
    dv.setInt16(22, asleep ? 0 : clamp(Math.round(lv.x * 100), -32767, 32767), true);
    dv.setInt16(24, asleep ? 0 : clamp(Math.round(lv.y * 100), -32767, 32767), true);
    dv.setInt16(26, asleep ? 0 : clamp(Math.round(lv.z * 100), -32767, 32767), true);
    dv.setInt8(28, clamp(Math.round(C.steer * 100), -127, 127));
    dv.setUint8(29, clamp(Math.round(C.rpm / 40), 0, 255));
    const f = (C.braking ? 1 : 0) | (C.lights ? 2 : 0) | (C.horn ? 4 : 0) | (C.reverse ? 8 : 0)
      | (C.pedal > 0.05 ? 16 : 0) | (asleep ? 32 : 0) | (C.handbrake ? 64 : 0) | (C.stalled ? 128 : 0);
    dv.setUint8(30, f);
    dv.setUint8(31, C.engineOn ? C.gear : 255);
    if (C.kind) packNibbles(C.susp, dv, 32);
    else for (let i = 0; i < 4; i++) dv.setUint8(32 + i, clamp(Math.round(C.susp[i] * 100), 0, 255));
    return out;
  }

  const _qr = new THREE.Quaternion(), _vr = new THREE.Vector3(), _body = new Uint8Array(34);
  /** A car of a type-7 frame: server time `t`, the 34 body bytes at `off` of `view`. */
  function applyRemote(c, t, view, off) {
    const C = V.cars[c];
    if (!C || mine(C)) return;
    const x = view.getInt32(off, true) / 100, y = view.getInt32(off + 4, true) / 100, z = view.getInt32(off + 8, true) / 100;
    _qr.set(view.getInt16(off + 12, true), view.getInt16(off + 14, true), view.getInt16(off + 16, true), view.getInt16(off + 18, true)).normalize();
    _vr.set(view.getInt16(off + 20, true) / 100, view.getInt16(off + 22, true) / 100, view.getInt16(off + 24, true) / 100);
    for (let i = 0; i < 34; i++) _body[i] = view.getUint8(off + i);
    C.track.push(t, x, y, z, _qr, _vr, _body);
  }

  // ---------------------------------------------------------------- the list of cars
  function create(list) {
    for (const C of V.cars) removeCar(C);
    V.cars.length = 0;
    list.forEach((e, c) => V.cars.push(makeVehicle(c, e.home, e.kind ?? 0)));
    return V.cars;
  }
  let btrModel = null;
  /**
   * The file of the BTR is here. Returns { root (a group with all its materials, for the shader queue), use() (the BTRs on
   * the site and those that come get their picture) }.
   */
  async function dressBtr(file) {
    const model = await createBtrModel({ gltf: file, autumn, lights, lods, levels: (g) => capLevels(g, CAPS.hard) });
    return {
      root: model.sample(),
      use() {
        btrModel = model;
        for (const C of V.cars) if (C.kind) { model.dress(C); if (C.st === 2) burntLook(C, true); }
      },
    };
  }
  function removeCar(C) {
    mend(C);
    endFire(C);
    stopEngine(C);
    setLights(C.c, false);
    scene.remove(C.group);
    if (C.body) physics.remove(C.body);
    if (C.ctl) physics.world.removeVehicleController(C.ctl);
  }

  /** The state of `welcome.cars` (CarInfo of the server). */
  function fromWelcome(list) {
    if (list.length !== V.cars.length || list.some((e, i) => (e.kind ?? 0) !== V.cars[i].kind)) create(list.map((e) => ({ home: e.home, kind: e.kind })));
    V.offline = false;
    for (const e of list) {
      const C = V.cars[e.c];
      C.home = e.home.slice();
      respawn(e.c);
      C.pos.fromArray(e.p);
      C.quat.fromArray(e.q).normalize();
      C.track.reset(C.pos.x, C.pos.y, C.pos.z, C.quat, _v.set(0, 0, 0), null);
      C.body.setTranslation(C.pos, true);
      C.body.setRotation(C.quat, true);
      physics.track(C.body);
      C.auth = -1;
      setAuth(e.c, e.auth);
      setKind(C);
      e.seats.forEach((id, s) => { C.seats[s] = id; });
      C.hp = e.hp;
      setDamage(e.c, { flat: e.flat, glass: e.glass });
      for (const d of e.dents ?? []) addDent(C, d);
      setLost(e.c, e.lost ?? 0, false);
      if (e.over >= 0) cover(e.c, e.over);
      if (!C.kind) {
        C.flood = C.floodSent = e.flood;
        C.deep = C.deepSent = e.deep;
      } else C.arms = [...e.arms];
      if (e.st === 1) fire(e.c, e.left);
      if (e.st === 2) { C.st = 2; burntLook(C, true); setKind(C); }
    }
  }

  /** The HUD of car `c`: km/h, gear text, engine %, flat tyres, the brakes, `boom` = s to the explosion (burning, overturned) or null. */
  function hud(c) {
    const C = V.cars[c];
    _w.set(0, 0, -1).applyQuaternion(C.quat);
    const kmh = Math.abs(C.vel.dot(_w)) * 3.6;
    const gear = !C.engineOn && C.rpm === 0 ? 'N' : C.K.engine.names[C.gear];
    const until = C.st === 1 ? C.burnUntil : C.over;
    return { kmh, gear, engine: Math.max(0, Math.round(C.hp / C.K.hp * 100)), braking: C.braking, handbrake: C.handbrake, flat: C.flat, st: C.st, stalled: C.stalled, flood: C.flood, over: C.over > 0, boom: until ? Math.max(0, until - performance.now() / 1000) : null };
  }

  function state() {
    return V.cars.map((C) => {
      const h = hud(C.c);
      return {
        c: C.c, pos: C.pos.toArray().map((v) => +v.toFixed(2)), kmh: +h.kmh.toFixed(1), gear: h.gear, rpm: Math.round(C.rpm), hp: C.hp,
        flat: C.flat, glass: C.glass, st: C.st, seats: [...C.seats], auth: C.auth, mine: mine(C), asleep: C.asleep || C.body.isSleeping(),
        dents: C.dents.length, lost: C.lost, stalled: h.stalled, boom: h.boom === null ? null : +h.boom.toFixed(1), wade: +C.wade.toFixed(2),
        flood: +C.flood.toFixed(2), deep: C.deep, kind: C.kind, ...(C.turret && { turret: [C.turret.yaw, C.turret.pitch].map((v) => +v.toFixed(3)), arms: [...C.arms], dressed: C.dressed }),
      };
    });
  }

  Object.assign(V, {
    create, fromWelcome, setAuth, setSeat, setDamage, crash, cover, fire, boom, respawn, push, breakPane, lowerWindow,
    setControls(c, ctl) { const C = V.cars[c]; if (C) Object.assign(C.input, ctl); if (C && (ctl.throttle || ctl.steer || ctl.brake || ctl.foot)) C.body.wakeUp(); },
    setLights, setHorn, update, ray, collide, aim, near, seatPose, eye, exitPoint, throwPoint, packState, applyRemote, hud, state,
    setFlood, locked, headUnder, footPoints, holdDoor,
    isMine: (c) => !!V.cars[c] && mine(V.cars[c]),
    yaw(c) { _w.set(0, 0, -1).applyQuaternion(V.cars[c].quat); return Math.atan2(-_w.x, -_w.z); },
    seatPane: (s) => SEAT_PANE[s],
    dressBtr, operator, recoil,
    facing: (c, s) => facing(V.cars[c], s),
    gunPoint: (c, k, out) => turretPoint(V.cars[c], V.cars[c].K.turret.muzzles[k], true, out),
    gunDir: (c, out) => gunLine(V.cars[c], out),
    /** The trunnions of the guns: the aim is taken from here. */
    gunsAt: (c, out) => turretPoint(V.cars[c], V.cars[c].K.turret.guns, false, out),
    sightPoint: (c, out) => turretPoint(V.cars[c], V.cars[c].K.turret.sight, true, out),
    /** Where the player of seat `s` goes through the hull of a BTR (frame of the vehicle): over his hatch, or at the side door. */
    doorPoint(c, s, out) {
      const { K } = V.cars[c];
      if (s < 2) return out.copy(K.eye[s]).setY(K.eye[s].y + 0.95);
      return out.copy(K.exits[s]).setX(0.72 * K.exits[s].x).setY(1.55);
    },
    ejectPoint: (c, out) => turretPoint(V.cars[c], V.cars[c].K.turret.eject, true, out),
    boxes,
    hide(on) { hidden = !!on; for (const C of V.cars) C.group.visible = !hidden; },
    shell: (c) => V.cars[c] ? V.cars[c].boxes.map((b) => new OBB().fromBox3(b).applyMatrix4(_m.compose(V.cars[c].pos, V.cars[c].quat, _v.set(1, 1, 1)))) : null,
  });
  if (spots) {
    const home = (kind) => (s) => ({ home: [s.x, s.y ?? null, s.z, s.yaw], kind });
    create([...spots.cars.map(home(0)), ...spots.btrs.map(home(1))]);
  }
  return V;
}
