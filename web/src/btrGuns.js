import * as THREE from 'three';
import { zeroAngle } from './ballistics.js';
import { P } from './fx.js';

/**
 * The guns of the BTR for its operator (vehicles.js `operator`): the aim, the shots, the belts, their effects. game.js owns
 * the bullets (`shoot` of `ctx` makes one) and the server connection; vehicles.js turns the turret.
 *
 * The camera gives the line of sight (`aim`): its first obstacle is the aim point. The turret turns to it at its own speed;
 * a shot goes to the point of the line of the barrels at the distance of the aim point, with the drop of the bullet taken
 * out. So the mark of the barrels (`mark`) shows where the shots go now, the middle of the picture where they will go.
 */
const FAR = 1500;                         // m of the line of sight
const TRACER = 3;                        // each 3rd round is a tracer
const row = (g) => ({ ...g, quiet: false, tracer: false, pierce: false, modes: ['auto'], auto: true });
/** The numbers of the guns 100 and 101 as `effective` of arsenal.js gives them; `wid` = the hand gun whose wounds they make. */
export const VGUNS = [
  row({ w: 100, id: 'kpvt', name: 'КПВТ', wid: 'svd', dmg: 200, cd: 0.11, mag: 50, reload: 7, range: 2000, v0: 1000, k: 0.0004, keep: 0.85, spread: 0.0009, flight: 3.5, kick: 1 }),
  row({ w: 101, id: 'pkt', name: 'ПКТ', wid: 'pkp', dmg: 34, cd: 0.08, mag: 250, reload: 6, range: 1000, v0: 850, k: 0.0007, keep: 0.8, spread: 0.0013, flight: 2.2, kick: 0.25 }),
];
export const isVgun = (w) => w === 100 || w === 101;
export const vgun = (w) => VGUNS[w - 100];
const lit = VGUNS.map((g) => ({ ...g, tracer: true }));
/** The numbers for the shot `s` of gun `w`: each 3rd one leaves a bright streak, the same on all pages. */
export const roundOf = (w, s) => (s % TRACER === 0 ? lit : VGUNS)[w - 100];

const drops = VGUNS.map(() => new Map());
/** The angle (rad) over the line to a point `dist` m away. */
function lift(k, dist) {
  const at = Math.max(20, Math.min(VGUNS[k].range, 1600, Math.round(dist / 20) * 20)), known = drops[k].get(at);
  if (known !== undefined) return known;
  const a = zeroAngle({ v0: VGUNS[k].v0, k: VGUNS[k].k, zero: at });
  drops[k].set(at, a);
  return a;
}

/**
 * @param {object} o
 * @param {object} o.V        vehicles.js
 * @param {() => object | null} o.seat   ctx.seatState
 * @param {(o, d, range, skip) => number} o.reach   the distance to the first obstacle or player, without vehicle `skip`
 * @param {(k, o, d, c) => void} o.shoot   game.js: the bullet of gun `k` from vehicle `c`, and `fire` to the server
 * @param {() => boolean} o.ready   the player can shoot now
 * @param {(msg) => boolean} o.send   to the server; false = there is none
 */
export function createVehicleGuns({ V, world, camera, fx, audio, lights, clock, seat, reach, shoot, ready, send }) {
  let sel = 0, down = false, dry = false, dist = 300, blocked = false;
  const last = [0, 0], shake = { v: 0, p: new THREE.Vector3() };
  const mark = { x: 0, y: 0, on: false, blocked: false };
  const _m = new THREE.Vector3(), _g = new THREE.Vector3(), _p = new THREE.Vector3(), _q = new THREE.Vector3(), _d = new THREE.Vector3(), _s = new THREE.Vector3(), _ray = new THREE.Ray();
  const UP = new THREE.Vector3(0, 1, 0);

  /** The BTR whose guns the own player works, or null. */
  function mine() {
    const s = seat();
    return s && V.cars[s.c]?.kind && V.operator(s.c) === s.s ? V.cars[s.c] : null;
  }

  function flash(C, k, at, dir) {
    const big = k === 0, L = big ? 1.9 : 0.55, thin = camera.position.distanceToSquared(at) < 9 ? 0.3 : 1;      // the smoke does not close the sight
    const tile = (from, n) => from + Math.floor(Math.random() * n);
    fx.particles({ n: 1, p: _s.copy(at).addScaledVector(dir, L * 0.45), tile: tile(P.flashSide, 3), color: 0xffd9a0, alpha: 1.6, size: L * 0.55, axis: dir, axisLen: 2.1, life: 0.045, additive: true, sizeJitter: 0.25 });
    fx.particles({ n: 1, p: _s.copy(at).addScaledVector(dir, 0.05), tile: tile(P.flashFront, 4), color: 0xffd9a0, alpha: 1.5, size: big ? 0.8 : 0.24, life: 0.055, additive: true, sizeJitter: 0.25 });
    fx.particles({ n: 1, p: at, tile: P.glow, color: 0xffb060, alpha: big ? 0.9 : 0.45, size: big ? 1.5 : 0.5, life: 0.05, additive: true });
    fx.particles({ n: big ? 2 : 1, p: at, dir, cone: 0.5, speed: big ? [2, 7] : [1, 3], tile: P.smokeBook, color: 0xb4b0a8, alpha: (big ? 0.3 : 0.14) * thin, size: big ? [0.25, 1.5] : [0.1, 0.6], life: [0.5, 1.2], drag: 3.2, spin: 0.8 });
    if (big) fx.sparks(at, dir, 3, [8, 22], 0.02);
    lights.flash(big ? 'kpvt' : 'pkp', _s.copy(at).addScaledVector(dir, 0.4), [camera.position]);
    // the empty case and its link
    V.ejectPoint(C.c, _p);
    const floor = fx.floorUnder(_p, 5);
    _s.copy(C.K.turret.ejectDir).applyAxisAngle(UP, C.turret.yaw).applyQuaternion(C.quat).multiplyScalar(2.6).add(C.vel);
    fx.particles({ n: 1, p: _p, v: _s, spread: 0.7, tile: P.chip, color: 0xc79a4a, size: big ? 0.075 : 0.032, life: 2.2, gravity: 1, drag: 0.15, spin: 22, floor: floor + 0.02, hold: true, sizeJitter: 0.05 });
    V.recoil(C.c, k);
  }

  function fire(C, now) {
    const k = sel, G = VGUNS[k];
    last[k] = now;
    C.arms[k]--;
    V.gunPoint(C.c, k, _m);
    V.gunDir(C.c, _g);
    V.gunsAt(C.c, _p);
    _q.copy(_p).addScaledVector(_g, dist);
    // a wall between the turret and the muzzle: the barrel is in it
    const len = _d.subVectors(_m, _p).length();
    _ray.set(_p, _d.divideScalar(len));
    if (world.rayDistance(_ray, len) < len) _m.copy(_p);
    _d.subVectors(_q, _m).normalize();
    _s.crossVectors(_d, UP).normalize();
    _d.applyAxisAngle(_s, lift(k, dist));
    const r = G.spread * Math.sqrt(Math.random()), a = 2 * Math.PI * Math.random();
    _d.addScaledVector(_s, r * Math.cos(a)).addScaledVector(UP, r * Math.sin(a)).normalize();
    shoot(k, _m, _d, C.c);
    flash(C, k, _m, _g);
    audio.shot(G.w, null);
    shake.v = Math.min(1, shake.v + G.kick * 0.5);
    if (C.arms[k] <= 0) change(C, k);
  }

  /** A new belt for gun `k`. */
  function change(C, k) {
    if (C.armsEnd[k] || C.arms[k] >= VGUNS[k].mag) return;
    if (send({ t: 'reload', w: 100 + k })) return;      // the server answers with `carms`
    C.armsEnd[k] = clock() + VGUNS[k].reload;
    audio.beltChange(VGUNS[k].id, null, VGUNS[k].reload);
  }

  function select(k) {
    if (k === sel) return;
    sel = k;
    dry = false;
    audio.play('switch');
  }

  return {
    mine,
    get gun() { return sel; },
    get dist() { return dist; },
    mark,
    /** The picture jumps with each shot (m); a new offset for each call. */
    shake: () => shake.p.randomDirection().multiplyScalar(0.035 * shake.v * shake.v),
    /** The left mouse button. True = it belongs to the guns of the BTR. */
    trigger(on) {
      const C = mine();
      if (!C) { down = false; return false; }
      down = on;
      dry = false;
      return true;
    },
    next() { if (mine()) select(1 - sel); },
    /** Key R. True = it was for the belts. */
    reload() {
      const C = mine();
      if (!C) return false;
      change(C, sel);
      return true;
    },
    /** The line of sight of this frame: finds the aim point; returns where the guns must point, { yaw, pitch } (world). */
    aim(C, from, dir, way) {
      V.gunsAt(C.c, _p);
      _q.copy(from).addScaledVector(dir, Math.max(12, reach(from, dir, FAR, C.c))).sub(_p);
      dist = Math.max(12, _q.length());
      way.yaw = Math.atan2(-_q.x, -_q.z);
      way.pitch = Math.atan2(_q.y, Math.hypot(_q.x, _q.z));
      return way;
    },
    /** `carms` of the server: the rounds, the seconds to the end of each belt change. */
    belts(ev) {
      const C = V.cars[ev.c];
      if (!C?.arms) return;
      const now = clock();
      ev.ammo.forEach((n, k) => { C.arms[k] = n; });
      ev.left.forEach((s, k) => { C.armsEnd[k] = s > 0 ? now + s : 0; });
      const at = C.seats.includes(V.me) ? null : C.pos;
      ev.left.forEach((s, k) => { if (s > 0.8 * VGUNS[k].reload) audio.beltChange(VGUNS[k].id, at, s); });
    },
    /** A shot of another crew. */
    shot(C, k, at, dir) {
      C.arms[k] = Math.max(0, C.arms[k] - 1);
      flash(C, k, at, dir);
    },
    /** The light of the tracer `b` (a bullet of game.js) in this frame: it does not get thinner than a pixel far away. */
    glow(b) {
      const heavy = b.w === VGUNS[0].w, size = Math.max(heavy ? 0.1 : 0.05, 0.0028 * b.p.distanceTo(camera.position)), len = Math.min(heavy ? 9 : 6, b.flown - b.leg);
      if (len < 0.5) return;
      _s.copy(b.v).normalize();
      fx.particles({ n: 1, p: _p.copy(b.p).addScaledVector(_s, -len / 2), tile: P.spark, color: heavy ? 0xff5a30 : 0xff8a40, alpha: 2.4, size, axis: _s, axisLen: Math.max(1.01, len / size), life: 0.02, additive: true, hold: true, sizeJitter: 0 });
    },
    /** The heavy bullet strikes: dust, chips, a clang. */
    strike(info, dir) {
      const { point: p, normal: n, surface } = info, hard = surface === 'metal';
      audio.heavyImpact(surface, p);
      _s.copy(n).multiplyScalar(2.6);
      if (!hard) fx.particles({ n: 5, p, v: _s, spread: 1.4, tile: P.dustBook, color: surface === 'grass' || surface === 'soft' ? 0x6d5f4c : 0xa39c90, alpha: 0.62, size: [0.25, 1.5], life: [0.8, 1.9], drag: 2.4, spin: 0.6 });
      fx.particles({ n: 9, p, dir: n, cone: 0.9, speed: [2.5, 8], tiles: [P.chip, P.shard], color: hard ? 0xffc070 : 0x6e6558, size: 0.03, life: 1.1, gravity: 1, drag: 0.4, spin: 14, hold: !hard, sizeJitter: 0.6 });
      if (hard || Math.random() < 0.3) fx.sparks(p, _d.copy(dir).reflect(n), hard ? 14 : 4, [6, 16], 0.03);
    },
    update(dt, now) {
      const C = mine();
      shake.v *= Math.exp(-dt / 0.09);
      for (const X of V.cars) {
        if (!X.arms) continue;
        for (let k = 0; k < 2; k++) if (X.armsEnd[k] && now >= X.armsEnd[k] && V.offline) { X.arms[k] = VGUNS[k].mag; X.armsEnd[k] = 0; }
      }
      mark.on = false;
      if (!C) { down = false; return; }
      if (down && !ready()) down = false;
      if (down && !C.armsEnd[sel] && now - last[sel] >= VGUNS[sel].cd) {
        if (C.arms[sel] > 0) fire(C, now);
        else if (!dry) { dry = true; audio.dryGun(VGUNS[sel].id); change(C, sel); }
      }
      // where the shots go now, on the screen
      V.gunDir(C.c, _g);
      V.gunsAt(C.c, _p);
      const free = reach(_p, _g, dist, C.c);
      blocked = free < dist - 2.5 && free < 0.92 * dist;
      _q.copy(_p).addScaledVector(_g, blocked ? free : dist);
      camera.updateMatrixWorld();
      _q.project(camera);
      Object.assign(mark, { x: _q.x, y: _q.y, on: _q.z < 1 && Math.abs(_q.x) < 1.2 && Math.abs(_q.y) < 1.2, blocked });
    },
    /** The panel of the HUD: the rounds, the part of a running belt change (or null) of each gun. */
    belt(C) {
      const now = clock();
      return VGUNS.map((G, k) => ({ n: Math.max(0, C.arms[k]), max: G.mag, part: C.armsEnd[k] ? THREE.MathUtils.clamp(1 - (C.armsEnd[k] - now) / G.reload, 0, 1) : null }));
    },
  };
}
