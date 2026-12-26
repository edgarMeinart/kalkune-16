import * as THREE from 'three';
import { rng } from './noise.js';
import { t } from './i18n.js';

// The garages north of house 14 (house 6, `gar` of k16_meta.json, blender/build_garages.py). A box has 2 leaves (or one
// that swings up: kind `lift`), a lamp, a switch and mostly a place for a car.
//
// - The leaves of a gate move together: `toggle` for the own player; each leaf is a door of its own for the server.
// - The server opens and closes the boxes that nobody sees and moves their cars (`gates`, `cspawn`): `snap` puts the
//   leaves to their place without a turn and without a sound.
// - The light of the day in a box follows its gate (`lights.setSky`).
// - Each leaf has a Rapier collider: a car does not drive through a closed gate.
// - A car in a closed box is not drawn for an eye outside the box (`hides`).
// - Wall holes: destruction.js (plan 'G'). A hole does not cut a leaf: a leaf that it reaches flies off (`wreck`) as a
//   rigid body and stays where it lies; a later blast near it throws it again. Which leaves are gone follows from the list
//   of the holes alone (`torn`): all clients agree, also one that joins later (it sees the leaves in front of their
//   gates). The flight is each client's own. The server does not know it: it still turns the door, the client ignores it.

const SKY_CLOSED = 0.05, SKY_OPEN = 0.5;      // the sky factor of a box (lights.js)
const NEAR_CAR = 1.6;                         // m: a car this near to the place of a box stands in it
const TORN = 0.25;                            // the part of a leaf in the holes that tears it off
const LEAF_MASS = 45;                         // kg: sheet steel on a frame of angle steel
const LEAF_GROUP = 0x00080019;                // physics.js: as the pieces of a balcony (static world, pieces, cars)
const FLY_S = 10;                             // s: a leaf leaves the physics at rest or after this time
const THROW = 3;                              // m: a blast throws the leaves that lie this near to the edge of its hole

/**
 * @param {object} o
 * @param {object} o.meta          k16_meta.json
 * @param {object[]} o.doors       the doors of main.js, in the order of their numbers
 * @param {object} o.lights        lights.js
 * @param {object} o.physics       physics.js
 * @param {number} o.group         the collision group of the static world (physics.js GROUP_STATIC)
 * @param {THREE.Camera} o.camera
 * @param {(door: object) => void} o.turn   main.js turnDoor: the node and the batches of a leaf follow `door.angle`
 * @param {(door: object) => void} o.place  main.js placeDoor: the batches of a leaf follow its node (a leaf that flies)
 * @param {(door: object) => void} o.lies   a leaf came to rest at another place (`door.at`)
 * @param {object} o.holes         destruction.js `house(6)`: the holes of the garages
 * @param {(x: number, z: number) => number} o.ground   the height of the ground
 * @param {object} o.audio
 */
export function createGarages({ meta, doors, lights, physics, group, camera, turn, place: draw, lies, holes, ground, audio }) {
  const { RAPIER, world } = physics;
  const boxes = meta.gar.gates.map((g, id) => {
    const [a, b, , d] = g.q, ux = b[0] - a[0], uz = b[1] - a[1], wx = d[0] - a[0], wz = d[1] - a[1];
    return { id, num: g.num, lamp: g.lamp, a, ux, uz, wx, wz, uu: ux * ux + uz * uz, ww: wx * wx + wz * wz, y: g.y, n: g.n, car: g.car ?? null, holed: false,
      leaves: g.d.map((i, k) => ({ i, door: doors[i], open: g.a[k], collider: null, probes: null, body: null, t: 0, v: 0, rest: doors[i].node.position.clone(), at: doors[i].at.clone() })) };
  });
  const boxOf = new Map();      // door -> its box
  for (const b of boxes) for (const l of b.leaves) boxOf.set(l.door, b);

  /** The box at a game point below its ceiling, or null. */
  function at(x, y, z) {
    for (const b of boxes) {
      const px = x - b.a[0], pz = z - b.a[1];
      const u = (px * b.ux + pz * b.uz) / b.uu;
      if (u < 0 || u > 1) continue;
      const w = (px * b.wx + pz * b.wz) / b.ww;
      if (w >= 0 && w <= 1 && y > b.y[0] - 1 && y < b.y[1] + (b.y[2] - b.y[1]) * w) return b;
    }
    return null;
  }

  // the collider of a leaf: its box in the frame of its node
  const _c = new THREE.Vector3(), _s = new THREE.Vector3(), _q = new THREE.Quaternion(), _p = new THREE.Vector3();
  function place(l) {
    const n = l.door.node;
    n.updateMatrixWorld(true);      // the scene makes its matrices once a frame, after this call
    l.door.box.getCenter(_c).applyMatrix4(n.matrixWorld);
    n.matrixWorld.decompose(_p, _q, _s);
    l.collider.setTranslation(_c);
    l.collider.setRotation(_q);
  }
  for (const b of boxes) {
    for (const l of b.leaves) {
      l.door.box.getSize(_s);
      // 20 cm thick: a slow car stops in front of the thin leaf
      l.collider = world.createCollider(RAPIER.ColliderDesc.cuboid(_s.x / 2, _s.y / 2, Math.max(0.1, _s.z / 2)).setFriction(0.5).setCollisionGroups(group));
      place(l);
    }
  }

  /** A leaf turned (main.js turnDoor). */
  function moved(door) {
    const b = boxOf.get(door);
    if (!b) return;
    for (const l of b.leaves) if (l.door === door) place(l);
    daylight(b);
  }
  // the light of the day comes in through the gate and through the holes
  function daylight(b) {
    let open = b.holed ? 1 : 0;
    for (const l of b.leaves) open += (l.door.broken ? 1 : Math.min(1, Math.abs(l.door.angle / l.open))) / b.leaves.length;
    lights.setSky(b.lamp, SKY_CLOSED + (SKY_OPEN - SKY_CLOSED) * Math.min(1, open));
  }
  for (const b of boxes) lights.setSky(b.lamp, SKY_CLOSED);

  /** The own player uses a leaf: the whole gate opens (outward) or closes. Returns [[door number, angle], ...], or null for another door. */
  function toggle(door) {
    const b = boxOf.get(door);
    if (!b) return null;
    const leaves = b.leaves.filter((l) => !l.door.broken), open = leaves.some((l) => l.door.target !== 0);
    return leaves.map((l) => [l.i, l.door.target = open ? 0 : l.open]);
  }

  /** Leaves at a new place at once: `list` = [[door number, angle], ...], or null = all leaves go to their target. */
  function snap(list = null) {
    if (list) for (const [i, v] of list) if (doors[i] && !doors[i].broken) doors[i].target = v;
    for (const door of list ? list.map(([i]) => doors[i]).filter(Boolean) : boxOf.keys()) {
      if (door.angle === door.target) continue;
      door.angle = door.target;
      door.silent = true;      // audio.js: no sound
      turn(door);
    }
  }

  /** The car (its place) stands in a closed box, and the camera is outside this box. */
  function hides(pos) {
    for (const b of boxes) {
      if (!b.car || Math.abs(b.car[0] - pos.x) > NEAR_CAR || Math.abs(b.car[2] - pos.z) > NEAR_CAR || Math.abs(b.car[1] - pos.y) > 1) continue;
      if (b.holed || b.leaves.some((l) => l.door.broken || l.door.angle !== 0)) return false;
      return at(camera.position.x, camera.position.y, camera.position.z) !== b;
    }
    return false;
  }

  // ---------------------------------------------------------------- wall holes: the gates
  // The points of a leaf that a hole must take: 4 x 4 in the leaf at its place in the closed and in the open gate, and the
  // wall behind its hinges. Both places count: the server does not send the angle at the blast.
  const _o = new THREE.Object3D(), _v = new THREE.Vector3(), _w = new THREE.Vector3(), _q0 = new THREE.Quaternion();
  function probesOf(b, l) {
    const d = l.door, { min, max } = d.box, poses = [0, l.open].map((angle) => {
      _o.position.copy(l.rest);
      _o.rotation.set(d.pitch + (d.hatch ? angle : 0), d.yaw + (d.hatch ? 0 : angle), 0, 'YXZ');
      _o.updateMatrix();
      const out = [];
      for (let i = 0; i < 4; i++) for (let j = 0; j < 4; j++) {
        out.push(new THREE.Vector3(min.x + (max.x - min.x) * (i + 0.5) / 4, min.y + (max.y - min.y) * (j + 0.5) / 4, (min.z + max.z) / 2).applyMatrix4(_o.matrix));
      }
      return out;
    });
    // 15 cm into the jamb, away from the middle of the leaf
    const side = Math.sign(min.x + max.x) * -0.15;
    _o.rotation.set(d.pitch, d.yaw, 0, 'YXZ');
    _o.updateMatrix();
    const hinges = d.hatch ? [] : [0.28, max.y - min.y - 0.28].map((y) => new THREE.Vector3(side, min.y + y, 0).applyMatrix4(_o.matrix));
    return { poses, hinges };
  }
  function torn(b, l) {
    const { poses, hinges } = l.probes ??= probesOf(b, l);
    const cut = (p) => holes.sdfW(p.x, p.y, p.z) < 0;
    return hinges.some(cut) || poses.some((list) => list.reduce((n, p) => n + cut(p), 0) >= TORN * list.length);
  }
  // some hole reaches the room of the box
  function holed(b) {
    return holes.holesW.some(([x, y, z, r]) => {
      const px = x - b.a[0], pz = z - b.a[1], lu = Math.sqrt(b.uu), lw = Math.sqrt(b.ww);
      const u = (px * b.ux + pz * b.uz) / lu, w = (px * b.wx + pz * b.wz) / lw;
      return Math.hypot(Math.max(-u, 0, u - lu), Math.max(b.y[0] - y, 0, y - Math.max(b.y[1], b.y[2])), Math.max(-w, 0, w - lw)) < r - 0.15;
    });
  }

  // the node of a leaf that flies or lies follows (`_v`, `_q0`) = the middle of its box and its turn
  function follow(l) {
    const d = l.door, n = d.node;
    n.quaternion.copy(_q0);
    n.position.copy(_v).sub(d.box.getCenter(_w).applyQuaternion(_q0));
    n.updateMatrix();
    n.updateMatrixWorld(true);
    d.at.copy(n.position);
    draw(d);
  }
  // The leaf flies away from the blast at `p` (radius `r` of its hole), out of the gate more than into the box.
  function fly(b, l, p, r) {
    const d = l.door, n = d.node, { RigidBodyDesc, ColliderDesc } = RAPIER;
    if (l.body) physics.remove(l.body);
    n.updateMatrixWorld(true);
    d.box.getCenter(_v).applyMatrix4(n.matrixWorld);
    n.matrixWorld.decompose(_p, _q0, _s);
    _w.subVectors(_v, p);
    const speed = Math.min(12, 5 * Math.sqrt(r)) / (1 + 0.25 * Math.max(0, _w.length() - r));
    _w.normalize();
    _w.x += 0.5 * b.n[0];
    _w.z += 0.5 * b.n[1];
    _w.y = Math.max(_w.y, 0) + 0.35;
    _w.normalize().multiplyScalar(speed * (0.8 + 0.4 * Math.random()));
    const spin = () => (Math.random() - 0.5) * speed;
    l.body = world.createRigidBody(RigidBodyDesc.dynamic().setTranslation(_v.x, _v.y, _v.z).setRotation(_q0)
      .setLinvel(_w.x, _w.y, _w.z).setAngvel({ x: spin(), y: spin(), z: spin() }).setLinearDamping(0.1).setAngularDamping(0.5).setCcdEnabled(true));
    // a little smaller than the leaf: it does not stick between the jambs
    d.box.getSize(_s);
    world.createCollider(ColliderDesc.cuboid(_s.x * 0.47, _s.y * 0.47, 0.03).setMass(LEAF_MASS).setFriction(0.6).setRestitution(0.15).setCollisionGroups(LEAF_GROUP), l.body);
    physics.track(l.body);
    l.t = 0;
    l.v = _w.length();
    flying.add(l);
  }
  // The leaf lies flat in front of its gate (a client that joined after the blast).
  function lay(b, l) {
    const d = l.door, r = rng(l.i + 1);
    d.box.getCenter(_v);
    _o.position.copy(l.rest);
    _o.rotation.set(d.pitch, d.yaw, 0, 'YXZ');
    _o.updateMatrix();
    _v.applyMatrix4(_o.matrix);
    const out = 1.6 + 1.2 * r(), side = (r() - 0.5) * 0.8;
    _v.x += b.n[0] * out - b.n[1] * side;
    _v.z += b.n[1] * out + b.n[0] * side;
    d.box.getSize(_s);
    _v.y = ground(_v.x, _v.z) + _s.z / 2 + 0.01;
    // its top falls outward: a turn about the front of the row
    _q0.setFromAxisAngle(_w.set(b.n[1], 0, -b.n[0]), Math.PI / 2).multiply(_o.quaternion).premultiply(_q.setFromAxisAngle(_w.set(0, 1, 0), (r() - 0.5) * 0.9));
    follow(l);
    lies(d);
  }
  const flying = new Set();
  /**
   * The holes changed (destruction.js has them already). `p` (Vector3), `r` = the blast and the radius of its hole: the
   * leaves fly; without them (the holes of `welcome`) the leaves lie there.
   */
  function wreck(p = null, r = 0) {
    for (const b of boxes) {
      if (p && Math.hypot(b.a[0] - p.x, b.a[1] - p.z) > r + THROW + 12) continue;
      for (const l of b.leaves) {
        const d = l.door;
        if (d.broken) {
          if (p && d.box.getCenter(_v).applyMatrix4(d.node.matrixWorld).distanceTo(p) < r + THROW) fly(b, l, p, r);
          continue;
        }
        if (!holes.holes.length || !torn(b, l)) continue;
        d.broken = true;
        d.target = d.angle;
        l.collider.setEnabled(false);
        if (p) {
          fly(b, l, p, r);
          audio.play('car_crash', _v, 0.35);
        } else lay(b, l);
      }
      b.holed = holed(b);
      daylight(b);
    }
  }
  /** The garages are new: all leaves hang in their gates, closed or open as before. */
  function mend() {
    for (const b of boxes) {
      b.holed = false;
      for (const l of b.leaves) {
        const d = l.door;
        if (!d.broken) continue;
        if (l.body) physics.remove(l.body);
        l.body = null;
        d.broken = false;
        d.node.position.copy(l.rest);
        d.node.rotation.set(d.pitch, d.yaw, 0);
        d.at.copy(l.at);
        l.collider.setEnabled(true);
        turn(d);
      }
      daylight(b);
    }
    flying.clear();
  }
  /** Each frame: the leaves that fly. Returns true while one of them moves. */
  function update(dt) {
    for (const l of flying) {
      const t = l.body.translation(), v = l.body.linvel(), speed = Math.hypot(v.x, v.y, v.z);
      physics.ensureStatic(_v.set(t.x, t.y, t.z), 2);
      physics.pose(l.body, _v, _q0);
      follow(l);
      if (l.v - speed > 2.5) audio.play('hit_metal', _v, Math.min(1, (l.v - speed) / 6));
      l.v = speed;
      l.t += dt;
      if (!l.body.isSleeping() && l.t < FLY_S && t.y > -30) continue;
      physics.remove(l.body);
      l.body = null;
      flying.delete(l);
      lies(l.door);
    }
    return flying.size > 0;
  }

  /** The HUD text of a game point in or among the garages, else null. */
  function loc(x, z, feet) {
    const b = at(x, feet + 0.5, z);
    if (b) return `<b>${t('place.garages')}</b> · ${b.num ? t('place.garageNo', { n: b.num }) : t('place.garage')}`;
    let hit = false;
    const ring = meta.gar.area;
    for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
      const [ax, az] = ring[i], [bx, bz] = ring[j];
      if (az > z !== bz > z && x < ax + (z - az) / (bz - az) * (bx - ax)) hit = !hit;
    }
    if (!hit) return null;
    return `<b>${t('place.garages')}</b> · ${Math.hypot(x + 22.7, z + 101.5) < 8 ? t('place.ramp') : 'Kalkūni'}`;
  }

  return {
    boxes, at, moved, toggle, snap, hides, loc, wreck, mend, update,
    /** A game point under the roof of a box (the sound of a room, dry steps). */
    inside: (p) => !!at(p.x, p.y, p.z),
    state: () => ({
      boxes: boxes.length, open: boxes.filter((b) => b.leaves.some((l) => l.door.target !== 0)).map((b) => b.id),
      lit: boxes.filter((b) => lights.lamps[b.lamp].lit).map((b) => b.id),
      holed: boxes.filter((b) => b.holed).map((b) => b.id),
      torn: boxes.flatMap((b) => b.leaves.filter((l) => l.door.broken).map((l) => l.i)), flying: flying.size,
    }),
  };
}
