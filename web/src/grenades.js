import * as THREE from 'three';
import { P } from './fx.js';
import { SOFT, stepFlight } from './grenadeFlight.js';

// The hand grenades in the world: the flight with its bounces, the blast with its splinters, the smoke. The page of
// the thrower decides the way (`gmove` at each bounce, `gboom` at the end); the others fly the same rule from the same
// start and follow his bounces (grenadeFlight.js). The hands and the arms are throwView.js, the rules game/grenades.rs of the server.

export const KINDS = [
  { id: 'f1', name: 'Ф-1', node: 'gr_f1', r: 0.028, radius: 14, spin: 9, hard: 0.36 },
  { id: 'rgd5', name: 'РГД-5', node: 'gr_rgd5', r: 0.028, radius: 9, spin: 10, hard: 0.4 },
  { id: 'rdg2', name: 'РДГ-2', node: 'gr_rdg2', r: 0.023, radius: 0, spin: 6, hard: 0.25 },
];
export const SMOKE = 2;
/** `kill.w` of the server: 210 F-1, 211 RGD-5. */
export const W_GRENADE = 210;

const STEP = 1 / 120;
const TELL_V = 0.8;              // m/s: slower bounces are not told
const HOLD_S = 2.5;              // s: a grenade without an answer of the server goes
const SMOKE_S = 40, SMOKE_R = 4.6, PUFF_S = 0.085;
const RAYS = 26;                 // splinters that show

const _d = new THREE.Vector3(), _q = new THREE.Quaternion(), _up = new THREE.Vector3(0, 1, 0), _a = new THREE.Vector3();

/**
 * @param {object} o  scene, camera, fx, audio, lights, lods; `reach(o, d, len)` as in `stepFlight`;
 *   `through(o, d, len)` = a grenade of this page flies through glass: breaks it, true = it did;
 *   `tell(ev)` = to the server; `ended(g)` = the fuse of a grenade of this page burnt down.
 */
export function createGrenades({ scene, camera, fx, audio, lights, lods, reach, through, tell, ended }) {
  const flying = new Map();        // id -> { id, own, k, p, v, r, hard, rest, t, end, mesh, axis }
  const waiting = [];              // own grenades that the server has not numbered yet
  const clouds = [];               // { p, left, t, sound }
  let models = null;
  let shadows = false;

  function meshOf(k) {
    const src = models?.[k];
    if (!src) return new THREE.Group();
    const m = src.clone(true);
    // it flies without its ring, its lever and its cap
    for (const part of ['pin', 'lever', 'cap']) m.getObjectByName(`${KINDS[k].node}_${part}`)?.removeFromParent();
    m.traverse((x) => { if (x.isMesh) { x.castShadow = shadows; x.receiveShadow = true; } });
    return m;
  }

  function start(own, k, o, v, fuse) {
    const K = KINDS[k];
    const g = {
      id: 0, own, k, p: o.clone(), v: v.clone(), r: K.r, hard: K.hard, rest: false, t: 0, end: fuse, mesh: meshOf(k), left: 0, done: 0,
      axis: new THREE.Vector3(-v.z, 0, v.x).normalize().addScaledVector(new THREE.Vector3().randomDirection(), 0.35).normalize(), spin: K.spin,
    };
    if (!(g.axis.lengthSq() > 0.5)) g.axis.set(1, 0, 0);
    g.mesh.position.copy(o);
    scene.add(g.mesh);
    lods.add(g.mesh);
    return g;
  }
  /** The own throw, at once; its number comes with `add`. */
  function launch(k, o, v) {
    waiting.push(start(true, k, o, v, Infinity));
  }
  /** The `gren` event. `own` = this page threw it. */
  function add(ev, own) {
    let g = own ? waiting.find((x) => x.k === ev.k) : null;
    if (g) waiting.splice(waiting.indexOf(g), 1);
    else g = start(own, ev.k, new THREE.Vector3().fromArray(ev.o), new THREE.Vector3().fromArray(ev.v), ev.fuse);
    g.id = ev.id;
    g.end = g.t + ev.fuse;
    flying.set(ev.id, g);
  }
  function move(ev) {
    const g = flying.get(ev.id);
    if (!g || g.own) return;
    g.p.fromArray(ev.p);
    g.v.fromArray(ev.v);
    g.rest = g.v.lengthSq() === 0;
  }
  function remove(g) {
    scene.remove(g.mesh);
    flying.delete(g.id);
    const i = waiting.indexOf(g);
    if (i >= 0) waiting.splice(i, 1);
  }

  function fly(g, dt) {
    g.t += dt;
    g.left += Math.min(dt, 0.1);
    let hit = null;
    while (g.left >= STEP) {
      g.left -= STEP;
      if (g.own && !g.rest) {
        _d.copy(g.v).normalize();
        if (through(g.p, _d, g.v.length() * STEP + g.r)) g.v.multiplyScalar(0.7);
      }
      const h = stepFlight(g, STEP, reach);
      if (h && (!hit || h.speed > hit.speed)) hit = h;
      if (g.rest) break;
    }
    if (hit) {
      if (hit.speed > 0.5) audio.grenadeBounce(g.p, !hit.soft, Math.min(1, hit.speed / 7));
      // it tumbles about another axis, slower on earth
      g.spin = Math.min(g.spin * (hit.soft ? 0.35 : 0.75), g.v.length() / g.r * 0.5);
      if (g.own && g.id && (hit.speed > TELL_V || g.rest)) tell({ t: 'gmove', id: g.id, p: g.p.toArray().map(cm), v: g.v.toArray().map(cm) });
    }
    g.mesh.position.copy(g.p);
    if (!g.rest) g.mesh.quaternion.premultiply(_q.setFromAxisAngle(g.axis, g.spin * dt));
    else if (!g.laid) {
      // at rest the long axis lies on the floor
      g.laid = true;
      _a.set(0, 1, 0).applyQuaternion(g.mesh.quaternion).setY(0);
      if (_a.lengthSq() < 1e-4) _a.set(1, 0, 0);
      g.mesh.quaternion.setFromUnitVectors(_up, _a.normalize());
    }
    if (g.k === SMOKE && g.t > 0.6 && Math.random() < dt * 30) puff(g.p, 0.15, 0.7, 1.6);
  }
  const cm = (x) => Math.round(x * 100) / 100;

  // ---------------------------------------------------------------- the end
  function puff(p, from, to, life, alpha = 0.55) {
    fx.particles({ n: 1, p, v: _a.set(0, 0.5, 0), spread: 0.6, tile: P.smokeBook, color: 0xb9b7ae, alpha, size: [from, to], life, drag: 1.2, spin: 0.4 });
  }
  /** The splinters: sparks and holes where they hit, the flash, the earth that flies up. */
  function blast(k, at) {
    const p = at.clone();
    const ground = reach(_a.copy(p).setY(p.y + 0.15), _d.set(0, -1, 0), 0.8);
    const surface = ground?.surface ?? null, soft = SOFT.has(surface);
    lights.flash('frag', _a.copy(p).setY(p.y + 0.4));
    fx.blast(p, surface ? ground.normal.clone() : null, surface);
    const mud = soft ? 0x3f352a : 0x77726a, mid = _a.copy(p).setY(p.y + 0.35);
    // the flash: a white core in a yellow glow, over before the eye knows it
    fx.particles({ n: 2, p: mid, tile: P.glow, color: 0xffe9c0, alpha: 5, size: [1.6, 3.2], life: 0.07, additive: true, sizeJitter: 0.1 });
    fx.particles({ n: 3, p: mid, tile: P.fireBook, color: 0xffd9a8, alpha: 1.6, spread: 2, size: [0.7, 1.9], life: 0.16, additive: true });
    // the black breath of the TNT, the ring of dust along the ground, the fountain of earth
    fx.particles({ n: 9, p: mid, dir: _up, cone: 1.4, speed: [2, 6], tile: P.smokeBook, color: 0x2b2926, alpha: 0.85, size: [0.7, 2.6], life: [1.2, 2.4], drag: 3.2, spin: 0.6 });
    for (let i = 0; i < 14; i++) {
      const a = (i + Math.random()) / 14 * 2 * Math.PI;
      _d.set(Math.cos(a), 0.12, Math.sin(a));
      fx.particles({ n: 1, p, dir: _d, cone: 0.12, speed: [6, 11], tile: P.dustBook, color: mud, alpha: 0.65, size: [0.5, 2.8], life: [1.6, 3], drag: 3.6, spin: 0.4 });
    }
    for (let i = 0; i < 12; i++) fx.particles({ n: 1, p, dir: _up, cone: 0.42, speed: [5, 15], tile: P.dustBook, color: mud, alpha: 0.8, size: [0.45, 2.3], life: [1.1, 2.3], drag: 2.8, gravity: 0.25, spin: 0.5 });
    fx.particles({ n: soft ? 70 : 34, p, dir: _up, cone: 0.85, speed: [5, 17], tile: P.shard, color: soft ? 0x241d15 : 0x5d5851, size: 0.06, sizeJitter: 0.8, life: [1.1, 2.4], gravity: 1, drag: 0.3, spin: 12, hold: true, floor: p.y - 0.1 });
    fx.particles({ n: k === 0 ? 80 : 46, p: mid, dir: _up, cone: 1.5, speed: [18, 60], tile: P.spark, color: 0xffd9a0, alpha: 3, size: 0.03, life: [0.06, 0.24], gravity: 0.4, drag: 2.5, stretch: 0.05, additive: true });
    // a haze stays
    fx.particles({ n: 6, p: mid, spread: 1.2, tile: P.smoke, color: soft ? 0x6d6455 : 0x9a968e, alpha: 0.4, size: [1.6, 5], life: [4, 7], drag: 1, v: _d.set(0, 0.35, 0), spin: 0.15 });
    // the holes of the splinters near the eye only: nobody sees the others
    if (p.distanceToSquared(camera.position) < 60 * 60) {
      const from = p.clone().setY(p.y + 0.12), dir = new THREE.Vector3();
      for (let i = 0; i < RAYS * (k === 0 ? 1 : 0.6); i++) {
        dir.randomDirection();
        dir.y = Math.abs(dir.y) * 0.8 - 0.08;
        dir.normalize();
        const h = reach(from, dir, KINDS[k].radius * 0.7);
        if (h?.surface && h.dist > 0.5) fx.impact(h.point.clone(), h.normal.clone(), h.surface, dir, h.door?.node ?? h.carNode ?? null);
      }
    }
    audio.grenadeBlast(p);
  }
  function addCloud(p, left) {
    clouds.push({ p: p.clone(), left, t: 0, age: SMOKE_S - left, sound: audio.smoke?.(p) ?? null });
  }
  function moveClouds(dt) {
    for (let i = clouds.length - 1; i >= 0; i--) {
      const c = clouds[i];
      c.left -= dt;
      c.age += dt;
      if (c.left < 8 && c.sound) { c.sound.stop(); c.sound = null; }      // the pot is empty, the cloud stays
      if (c.left <= 0) { clouds.splice(i, 1); continue; }
      if (c.left < 5) continue;           // the last puffs fade by themselves
      c.t += dt;
      const r = SMOKE_R * Math.min(1, 0.15 + c.age / 5);
      while (c.t > PUFF_S) {
        c.t -= PUFF_S;
        const a = Math.random() * 2 * Math.PI, k = Math.sqrt(Math.random()) * r, book = Math.random() < 0.35;
        _d.set(c.p.x + Math.cos(a) * k, c.p.y + 0.4 + Math.random() * Math.min(2.4, r * 0.6), c.p.z + Math.sin(a) * k);
        // soft clouds hide, a few curls between them give the form
        fx.particles({ n: 1, p: _d, v: _a.set(Math.cos(a) * 0.2, 0.14, Math.sin(a) * 0.2), tile: book ? P.smokeBook : P.smoke, color: book ? 0xb4b2aa : 0xc6c4bc, alpha: book ? 0.6 : 0.95, size: book ? [0.8, 2.4] : [2.6, 5.4], life: [5, 7.5], drag: 0.7, spin: 0.2 });
      }
      if (Math.random() < dt * 14) puff(_d.copy(c.p).setY(c.p.y + 0.1), 0.12, 0.9, 1.3, 0.8);
    }
  }
  /** The `gblast` event. */
  function end(ev) {
    const g = flying.get(ev.id), p = new THREE.Vector3().fromArray(ev.p);
    if (g && ev.k !== SMOKE) remove(g);
    else if (g) {
      g.p.copy(p);
      g.done = Infinity;          // the pot lies in its cloud
      setTimeout(() => remove(g), SMOKE_S * 1000);
    }
    if (ev.k === SMOKE) addCloud(p, SMOKE_S);
    else blast(ev.k, p);
    return p;
  }

  return {
    /** The models of the 3 kinds (gear.glb), in the order of KINDS. */
    set models(list) { models = list; },
    get models() { return models; },
    set shadows(on) { shadows = on; },
    launch, add, move, end, blast, addCloud,
    update(dt) {
      if (dt <= 0) return;
      for (const g of waiting.slice()) {
        fly(g, dt);
        if (g.t > HOLD_S) remove(g);
      }
      for (const g of [...flying.values()]) {
        if (g.done) {
          if (g.done !== Infinity && (g.done += dt) > HOLD_S) remove(g);
          continue;
        }
        fly(g, dt);
        if (g.t < g.end) continue;
        g.done = 1e-3;
        if (g.own) ended(g);
      }
      moveClouds(dt);
    },
    clear() {
      for (const g of [...flying.values(), ...waiting]) remove(g);
      for (const c of clouds) c.sound?.stop();
      clouds.length = 0;
    },
    state: () => ({ flying: flying.size, waiting: waiting.length, clouds: clouds.map((c) => ({ p: c.p.toArray(), left: c.left })), list: [...flying.values()].map((g) => ({ id: g.id, k: g.k, p: g.p.toArray(), rest: g.rest })) }),
  };
}
