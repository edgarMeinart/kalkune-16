import * as THREE from 'three';
import { Capsule } from 'three/addons/math/Capsule.js';
import { GUN } from './arsenal.js';
import { P, TILE } from './fx.js';
import { t } from './i18n.js';
import { Track } from './remote.js';
import { createSiegeHud } from './siegeHud.js';
import { createNav } from './zombieNav.js';
import { createZombieActors } from './zombieActors.js';
import { ATTACK, ATTACK_CLIPS, HOW, KINDS, LEGS, MODE, crawls, wirePart } from './zombieKinds.js';

// The zombies of the siege. The server has their health, the waves and the damage; it has no walls. So the page of the
// player that a zombie hunts moves it (`own`), as the page of a driver moves a car, and sends its pose 30 times a
// second (binary type 9); the other pages show it on the time line of the players (type 8, remote.js).
//
// One step of an own zombie (`think`): its state (MODE) -> where to go (the flow field of zombieNav.js; far away
// straight on) -> a move with collision -> the clip. An attack has a wind-up that the player can see and step out of:
// the hit counts only if he is still in reach at the moment of the contact.

const SEND_DT = 1 / 30, STEP = 1 / 30;
const NAV_MS = 1.6;              // ms of a frame for the search of the ways
const GRAVITY = 9.81;
const STEP_UP = 0.95;            // m over the feet: a floor up to here is a step of a stair
const STUCK_S = 1.4, STUCK_M = 0.35;
const HOP_H = 2.35, HOP_LEN = 2.4;
const SIGHT = 60;
const BASH_S = 0.75;             // s between two blows on a door
const BASHES = [4, 7];           // blows until a door gives way
const SPIT_T = 1.05, POOL_S = 6, POOL_R = 2.3;
const VOICES = 7;                // calls of zombies in a second, at most
export const BODY_ID = 1 << 20;  // the ids of the zombies among the bodies that a car can run over

const UP = new THREE.Vector3(0, 1, 0), DOWN = new THREE.Vector3(0, -1, 0);
const _a = new THREE.Vector3(), _b = new THREE.Vector3(), _d = new THREE.Vector3(), _n = new THREE.Vector3(), _v = new THREE.Vector3();
const _ray = new THREE.Ray(), _cap = new Capsule(), _next = {};
const wrap = (x) => x - 2 * Math.PI * Math.round(x / (2 * Math.PI));
const rand = (a, b) => a + Math.random() * (b - a);
const pick = (l) => l[Math.floor(Math.random() * l.length)];

/**
 * @param {object} o
 * @param {object} o.net                          net.js
 * @param {() => object} o.me                     the own player: { id, alive, feet (Vector3), yaw, seat }
 * @param {(id: number) => THREE.Vector3} o.playerAt   the feet of a player, or null
 * @param {(d: object) => void} o.openDoor        a door that a zombie broke open: opens it for all players
 */
export function createZombies(o) {
  const { scene, world, audio, fx, net, me, playerAt, destruction, trees, vehicles, glass, waterOver } = o;
  const bodies = createZombieActors(o);
  const hud = createSiegeHud({ beat: () => audio.play('siege_heart') });
  const all = new Map();          // id -> zombie
  const acids = [], pools = [];   // { p, v, t } the acid in the air; { p, t, at } on the ground
  let clock = 0, lastSend = 0, fullAt = 0, voices = VOICES, wants = false;
  let state = { st: 'idle', wave: 0, waves: 10, left: 0, total: 0, lives: 0, next: 0, boss: [] };
  const fed = { p: new THREE.Vector3(), t: 0 };       // where the own player died: they eat there
  let eating = null;
  let horde = null, music = null, musicName = '', weep = new Map(), acidAt = 0, kills = 0, heads = 0;
  const frame = new DataView(new ArrayBuffer(2 + 50 * 17));

  // ---------------------------------------------------------------- the world for the ways
  const rc = new THREE.Raycaster();
  rc.layers.enable(o.leafLayer);
  const ray = (p, d, max, n = null, hit = null) => world.rayDistance((_ray.origin.copy(p), _ray.direction.copy(d), _ray), max, n, hit);
  function floor(x, y, z, up = 1, down = 0.75) {
    const d = ray(_a.set(x, y + up, z), DOWN, up + down);
    return d < up + down ? y + up - d : null;
  }
  function doorBetween(a, b, h = 1) {
    _d.set(b.x - a.x, 0, b.z - a.z);
    const len = _d.length();
    if (len < 0.01) return null;
    _d.divideScalar(len);
    _a.set(a.x, a.y + h, a.z);
    const list = o.doorsOn(_a, _d, len);
    if (!list.length) return null;
    rc.set(_a, _d);
    rc.far = len;
    const hit = rc.intersectObjects(list, false).find((x) => x.object.userData.door && shut(x.object.userData.door));
    return hit ? hit.object.userData.door : null;
  }
  const shut = (d) => !d.broken && !d.hatch && !d.thing && d.target === 0 && Math.abs(d.angle) < 0.5;
  const nav = createNav({
    floor,
    stand(x, y, z, out) {
      for (let n = 0; n < 3; n++) {
        _cap.radius = 0.27;
        _cap.start.set(out[0], y + 0.7, out[1]);
        _cap.end.set(out[0], y + 1.35, out[1]);
        const r = world.capsuleIntersect(_cap) || trees.collide(_cap);
        if (!r || r.depth < 0.02) return true;
        if (n === 2 || r.depth > 0.24 || Math.abs(r.normal.y) > 0.6) return false;
        out[0] += r.normal.x * (r.depth + 0.01);
        out[1] += r.normal.z * (r.depth + 0.01);
      }
      return false;
    },
    open(a, b) {
      _d.set(b.x - a.x, b.y - a.y, b.z - a.z);
      const len = _d.length();
      return len < 0.01 || ray(_b.set(a.x, a.y + 0.85, a.z), _d.divideScalar(len), len) >= len - 1e-3;
    },
    door: doorBetween,
    shut,
  });

  // ---------------------------------------------------------------- the zombies
  function add(e) {
    if (all.has(e.id)) return;
    const K = KINDS[e.k], pos = new THREE.Vector3().fromArray(e.p);
    const z = {
      id: e.id, k: e.k, K, v: e.v, name: e.name ?? '', tag: null, deep: !!e.deep, pos, draw: pos.clone(), yaw: e.yaw, hp: e.hp, max: e.max, lost: e.lost ?? 0, own: e.own, tgt: e.tgt ?? 0, how: e.how,
      mode: e.how === HOW.dead ? MODE.dead : e.how === HOW.hide || e.how === HOW.stand ? MODE.hidden : e.how === HOW.dig ? MODE.rise : MODE.walk,
      actor: null, track: new Track(), vel: new THREE.Vector3(), t: 0, acc: Math.random() * STEP, vy: 0, cd: rand(0, 0.5), atk: null, sees: false, seeT: Math.random() * 0.2,
      stuck: { x: pos.x, z: pos.z, t: 0 }, side: 0, sideT: 0, bash: 0, bashT: 0, door: null, hop: null, dir: new THREE.Vector3(), voiceT: rand(0.5, 6), stepM: 0,
      walk: pick(K.walk), pace: rand(0.88, 1.12), landed: false, landT: 0, rage: false, special: rand(3, 7), roll: null, fresh: true, woke: false, limp: 0,
    };
    z.track.reset(pos.x, pos.y, pos.z, e.yaw);
    all.set(z.id, z);
    if (e.how === HOW.dig) z.t = digTime(z);
  }
  // An own page draws a body as soon as the models are here (they load in the background after the start).
  function body(z) {
    if (z.actor || !bodies.ready) return z.actor;
    const A = z.actor = bodies.create(z.k, z.v);
    if (z.lost) A.setLost(z.lost);
    if (z.fresh && z.how === HOW.dig && z.mode === MODE.rise) digOut(z);
    z.fresh = false;
    return A;
  }
  const digTime = (z) => (bodies.ready ? body(z)?.info('DigOut')?.dur : 0) || 2.4;
  function digOut(z) {
    z.actor.play('DigOut');
    const p = z.pos.clone();
    audio.play('z_dig', p);
    fx.particles({ n: 26, p, jitter: 0.4, dir: UP, cone: 0.8, speed: [1.5, 4], tile: P.chip, color: 0x3b2c1d, size: 0.05, life: 1.6, gravity: 1, drag: 0.4, hold: true, floor: p.y });
    fx.particles({ n: 10, p, jitter: 0.5, spread: 0.8, tile: P.smoke, color: 0x5a4a38, alpha: 0.5, size: [0.3, 1.4], life: 1.6, drag: 2 });
  }
  function drop(z) {
    if (z.tag) { o.scene.remove(z.tag); z.tag.material.map.dispose(); z.tag.material.dispose(); }
    all.delete(z.id);
    weep.get(z.id)?.stop(0.5);
    weep.delete(z.id);
  }
  const mine = (z) => z.own === me().id;

  // ---------------------------------------------------------------- one step of an own zombie
  const _goal = new THREE.Vector3(), _face = new THREE.Vector3();
  function think(z, h) {
    if (!z.landed) fall(z, h);
    const M = me(), K = z.K;
    // his victim: a survivor (folk.js), or the player of this page
    const other = z.tgt ? o.folk.at(z.tgt) : null;
    const at = other ?? (M.alive && z.own === M.id && !z.tgt ? M.feet : null);
    z.cd -= h;
    z.special -= h;
    z.t -= h;
    let d = Infinity, dy = 0;
    if (at) {
      _goal.copy(at);
      d = Math.hypot(at.x - z.pos.x, at.z - z.pos.z);
      dy = at.y - z.pos.y;
      if ((z.seeT -= h) <= 0) {
        z.seeT = (d > 25 ? 0.6 : 0.2) + Math.random() * 0.1;
        z.sees = d < SIGHT && sight(z, at);
      }
    } else z.sees = false;
    const flat = Math.abs(dy) < (other ? 1.8 : 1.1);

    switch (z.mode) {
      case MODE.hidden:
        if (z.deep) { if (z.woke) wake(z); return; }        // asleep in a nest: the server knows what wakes it
        // those who stand in the fog: the woman lets him come near, the others see him early
        if (z.how === HOW.stand) { if (z.woke || d < (z.k === 6 ? 6.8 : 13)) wake(z); return; }
        if (z.woke || (d < 6.5 && Math.abs(dy) < 1.6 && z.sees) || (d < 2.2 && flat)) wake(z);
        return;
      case MODE.dead: {
        if (z.deep && !z.woke) return;
        // it waits until the player turned away, or stands over it
        const behind = at && Math.cos(M.yaw - Math.atan2(M.feet.x - z.pos.x, M.feet.z - z.pos.z)) < 0.55;
        if (z.woke || (flat && (d < 1.9 || (d < 5.5 && behind)))) wake(z);
        return;
      }
      case MODE.rise:
        if (z.t <= 0) setMode(z, MODE.walk);
        return;
      case MODE.stagger:
        slide(z, h);
        if (z.t <= 0) setMode(z, MODE.walk);
        return;
      case MODE.air:
        hop(z, h, at, d);
        return;
      case MODE.charge:
        charge(z, h, at, d);
        return;
    }
    if (z.atk) { strike(z, h, at, d, dy); return; }
    if (!at) {
      // those near the dead player eat, the others wait
      const eats = fed.t > 0 && !K.boss && !crawls(z) && z.k !== 2 && Math.hypot(fed.p.x - z.pos.x, fed.p.z - z.pos.z) < 2.6;
      if (eats) turn(z, Math.atan2(-(fed.p.x - z.pos.x), -(fed.p.z - z.pos.z)), h, 3);
      setMode(z, eats ? MODE.eat : MODE.idle);
      z.vel.set(0, 0, 0);
      return;
    }

    // ---- what now
    const reach = K.reach * (crawls(z) && !K.low ? 0.85 : 1);
    if (z.sees && flat && d < reach * 0.88 && z.cd <= 0) { attack(z); return; }
    if (K.boss ? boss(z, at, d, flat) : special(z, at, d, flat)) return;

    // ---- where to
    let speed = K.speed * z.pace, to = null, run = !!K.run;
    if (z.rage && K.rage) { speed = K.rage; run = true; }
    if (crawls(z)) { speed = Math.min(1, K.speed) * z.pace; run = false; }
    // far away in the fields they hurry: the first contact comes in about 30 s
    if (d > 32 && !K.run && !K.boss) speed *= crawls(z) ? 2 : 2.1;
    if (z.sees && d < 7 && Math.abs(dy) < 0.8) to = _goal;
    else if (!other && nav.next(z.pos.x, z.pos.y, z.pos.z, _next)) {
      if (_next.door && shut(_next.door) && beat(z, h, _next.door)) return;
      to = _d.set(_next.x, _next.y, _next.z);
    }
    if (z.k === 8 && !z.rage) speed = d > 25 ? K.speed * 0.6 : 0.5;       // she weeps and comes slowly, until somebody disturbs her
    z.bash = 0;
    _face.copy(to ?? _goal).sub(z.pos).setY(0);
    if (!to) feel(z, _face, h);
    const len = _face.length();
    if (len > 1e-3) _face.divideScalar(len);
    // near the victim: not into him
    if (to === _goal && d < reach * 0.6) speed = 0;
    if (z.sideT > 0) {
      z.sideT -= h;
      _face.applyAxisAngle(UP, z.side * 1.1);
    }
    apart(z, _face);
    if (waterOver(z.pos.x, z.pos.z, z.pos.y) > 0.5) speed *= 0.55;
    turn(z, Math.atan2(-_face.x, -_face.z), h, run ? 7 : 4);
    // they walk where they look: a body does not slide sideways
    _d.set(-Math.sin(z.yaw), 0, -Math.cos(z.yaw));
    const along = Math.max(0.15, _d.dot(_face));
    z.vel.lerp(_d.multiplyScalar(speed * along), 1 - Math.exp(-(run ? 5 : 8) * h));
    setMode(z, speed < 0.05 ? MODE.idle : crawls(z) ? MODE.crawl : run ? MODE.run : MODE.walk);
    move(z, h);
    stuck(z, h, speed);
  }

  function sight(z, at) {
    const M = me(), top = z.tgt ? (o.folk.low(z.tgt) ? 0.3 : 1.3) : M.prone ? 0.3 : M.crouched ? 0.8 : 1.4;
    _b.set(z.pos.x, z.pos.y + (crawls(z) ? 0.4 : z.K.h * 0.85), z.pos.z);
    _d.set(at.x, at.y + top, at.z).sub(_b);
    const len = _d.length();
    _d.divideScalar(len || 1);
    if (ray(_b, _d, len) < len - 0.35) return false;
    return !doorBetween(z.pos, at, 1.1);
  }
  function turn(z, yaw, h, rate) {
    const w = wrap(yaw - z.yaw);
    z.yaw = wrap(z.yaw + THREE.MathUtils.clamp(w, -rate * h, rate * h));
  }
  // The others push: a crowd stays wide.
  function apart(z, dir) {
    let x = 0, k = 0;
    for (const o of all.values()) {
      if (o === z || o.mode === MODE.dead) continue;
      const dx = z.pos.x - o.pos.x, dz = z.pos.z - o.pos.z, r = z.K.r + o.K.r + 0.35;
      const s = dx * dx + dz * dz;
      if (s >= r * r || Math.abs(z.pos.y - o.pos.y) > 1.5) continue;
      const l = Math.sqrt(s) || 0.01, f = (r - l) / r;
      x += dx / l * f; k += dz / l * f;
    }
    if (x || k) {
      dir.x += x * 1.6; dir.z += k * 1.6;
      const l = Math.hypot(dir.x, dir.z);
      if (l > 1e-3) dir.set(dir.x / l, 0, dir.z / l);
    }
  }
  // Without a way (far away): straight on, and round what is in front. A side holds for some time: no zigzag.
  function feel(z, dir, h) {
    const l = Math.hypot(dir.x, dir.z) || 1;
    dir.set(dir.x / l, 0, dir.z / l);
    if (z.sideT > 0) return;
    // a horde comes as a front, not in one line
    dir.applyAxisAngle(UP, 0.22 * Math.sin(clock * 0.31 + z.id * 1.7));
    _b.set(z.pos.x, z.pos.y + 0.9, z.pos.z);
    if (ray(_b, dir, 1.8) >= 1.8) return;
    let best = 0, far = 0;
    for (const s of [0.6, -0.6, 1.2, -1.2, 1.7, -1.7]) {
      const free = ray(_b, _n.copy(dir).applyAxisAngle(UP, s), 5) - Math.abs(s);
      if (free > far) { far = free; best = s; }
    }
    z.side = best / 1.1;
    z.sideT = rand(0.6, 1.3);
  }

  function move(z, h) {
    const p = z.pos, r = Math.min(z.K.r, 0.34), low = crawls(z), top = low ? 0.75 : Math.min(z.K.h, 1.9);
    p.x += z.vel.x * h;
    p.z += z.vel.z * h;
    for (let n = 0; n < 2; n++) {
      _cap.radius = r;
      _cap.start.set(p.x, p.y + (low ? 0.2 : 0.4) + r, p.z);
      _cap.end.set(p.x, Math.max(p.y + top - r, _cap.start.y + 0.02), p.z);
      let hit = false;
      for (const c of [world.capsuleIntersect(_cap), glass.collide(_cap), trees.collide(_cap), vehicles?.collide(_cap, -1)]) {
        if (!c || c.normal.y > 0.7) continue;
        p.x += c.normal.x * c.depth;
        p.z += c.normal.z * c.depth;
        hit = true;
      }
      if (!hit) break;
    }
    fall(z, h);
  }
  function fall(z, h) {
    const p = z.pos;
    let f = floor(p.x, p.y, p.z, STEP_UP, 6);
    // away from its ground grid the server knows only the height of a player: find the ground above or far below
    if (f === null || !z.landed) {
      if (clock < z.landT) return;
      z.landT = clock + 0.5;
      for (const up of [1, 5, 14]) if ((f = floor(p.x, p.y, p.z, up, up + 25)) !== null) break;
      if (f === null) return;
      if (!z.landed) p.y = f;
      z.landed = true;
    }
    if (f > p.y - 0.45 && z.vy <= 0) {
      p.y += THREE.MathUtils.clamp(f - p.y, -5 * h, 4 * h);
      z.vy = 0;
      return;
    }
    z.vy -= GRAVITY * h;
    p.y = Math.max(f, p.y + z.vy * h);
    if (p.y === f) {
      if (z.vy < -5 && !z.K.boss) stagger(z, 0.9);
      z.vy = 0;
    }
  }
  function slide(z, h) {
    z.vel.multiplyScalar(Math.exp(-4 * h));
    move(z, h);
  }

  function stuck(z, h, speed) {
    const s = z.stuck;
    s.t += h;
    if (s.t < STUCK_S) return;
    const way = Math.hypot(z.pos.x - s.x, z.pos.z - s.z);
    s.x = z.pos.x; s.z = z.pos.z; s.t = 0;
    if (way > STUCK_M || speed < 0.3) return;
    // over a fence, a sill, the balustrade of a balcony
    _d.copy(_goal).sub(z.pos).setY(0).normalize();
    // a «Громила» goes through it first; what he cannot break he climbs over, as the others
    if (z.k === 7 && z.special < 14 && !z.rammed) { z.rammed = true; ram(z, _d, 1.6); return; }
    z.rammed = false;
    if (!crawls(z)) for (const turnBy of [0, 0.5, -0.5]) {
      _n.copy(_d).applyAxisAngle(UP, turnBy);
      _b.set(z.pos.x, z.pos.y + HOP_H, z.pos.z);
      if (ray(_b, UP, 0.4) < 0.4 || ray(_b, _n, HOP_LEN) < HOP_LEN) continue;
      const x = z.pos.x + _n.x * HOP_LEN, k = z.pos.z + _n.z * HOP_LEN, f = floor(x, z.pos.y, k, HOP_H, 2.5);
      if (f === null || f > z.pos.y + 1.9) continue;
      z.hop = { a: z.pos.clone(), b: new THREE.Vector3(x, f, k), t: 0, dur: 0.95, up: Math.max(1.5, f - z.pos.y + 0.6), hit: true };
      z.yaw = Math.atan2(-_n.x, -_n.z);
      setMode(z, MODE.air);
      return;
    }
    z.side = Math.random() < 0.5 ? 1 : -1;
    z.sideT = rand(0.7, 1.4);
  }

  // The leap: over a fence, or at the throat of the player (`hit` = false: it can still hit).
  function hop(z, h, at, d) {
    const j = z.hop;
    if (!j) { setMode(z, MODE.walk); return; }
    j.t += h / j.dur;
    const k = Math.min(1, j.t);
    z.pos.lerpVectors(j.a, j.b, k);
    z.pos.y += 4 * j.up * k * (1 - k);
    if (!j.hit && at && d < 1.25 && Math.abs(at.y - z.pos.y) < 1.4) {
      j.hit = true;
      net.send({ t: 'zhit', z: z.id, id: z.tgt || z.own, a: ATTACK.Leap });
    }
    if (k < 1) return;
    z.hop = null;
    z.vel.set(0, 0, 0);
    setMode(z, MODE.walk);
    if (z.actor?.has('LeapLand')) z.actor.play('LeapLand', { fade: 0.05 });
    z.cd = Math.max(z.cd, 0.5);
  }

  function beat(z, h, door) {
    const dx = door.mid?.x ?? door.at.x, dz = door.mid?.z ?? door.at.z;
    if (Math.hypot(dx - z.pos.x, dz - z.pos.z) > 1.15 + z.K.r) return false;
    z.door = door;
    z.vel.set(0, 0, 0);
    turn(z, Math.atan2(-(dx - z.pos.x), -(dz - z.pos.z)), h, 6);
    fall(z, h);
    setMode(z, MODE.bash);
    if ((z.bashT -= h) > 0) return true;
    z.bashT = BASH_S * rand(0.8, 1.3);
    if (z.bash === 0) z.need = Math.round(rand(...BASHES));
    z.bash += z.K.boss ? 9 : 1;
    door.beaten = (door.beaten ?? 0) + (z.K.boss ? 9 : 1);
    if (door.beaten < z.need) return true;
    door.beaten = 0;
    z.bash = 0;
    o.openDoor(door, z.pos);
    return true;
  }

  // ---------------------------------------------------------------- attacks
  function attack(z, clip = null) {
    clip ??= attackClip(z);
    const info = clipInfo(z, clip), rate = z.K.rate ?? 1;
    z.atk = { clip, a: ATTACK[clip], hit: (info.hit ?? 0.5) / rate, dur: (info.dur ?? 1) / rate, t: 0, done: false };
    z.cd = Math.max(z.K.cd, z.atk.dur);
    show(z, z.atk.a);
    net.send({ t: 'zatk', z: z.id, a: z.atk.a });
  }
  function attackClip(z) {
    if (crawls(z)) return 'CrawlAttack';
    const has = z.K.attacks.filter((c) => !(z.lost & 4 && (c === 'AttackR' || c === 'AttackBoth')) && !(z.lost & 2 && (c === 'AttackL' || c === 'AttackBoth')));
    return has.length ? pick(has) : 'Bite';
  }
  const clipInfo = (z, name) => (bodies.ready && body(z)?.info(name)) || { dur: 1.1, hit: 0.5 };
  function strike(z, h, at, d, dy) {
    const A = z.atk;
    A.t += h;
    if (at) {
      // until the blow it follows the player; then the way of the arm is fixed
      if (A.t < A.hit * 0.8) turn(z, Math.atan2(-(at.x - z.pos.x), -(at.z - z.pos.z)), h, z.K.boss ? 1.8 : 4);
      const go = A.t < A.hit && d > z.K.reach * 0.55 ? z.K.speed * (z.K.run ? 0.45 : 0.6) : 0;
      z.vel.set(-Math.sin(z.yaw) * go, 0, -Math.cos(z.yaw) * go);
    } else z.vel.set(0, 0, 0);
    move(z, h);
    if (!A.done && A.t >= A.hit) {
      A.done = true;
      if (at && A.a !== ATTACK.Scream && A.a !== ATTACK.Roar && A.a !== ATTACK.Spit) {
        const front = Math.cos(z.yaw - Math.atan2(-(at.x - z.pos.x), -(at.z - z.pos.z)));
        const wide = A.a === ATTACK.Slam;       // the ground shakes: the slam reaches all round
        if (d < z.K.reach + (wide ? 1.2 : 0.15) && Math.abs(dy) < (wide ? 1.2 : 1.6) && (wide || front > 0.45) && sight(z, at)) net.send({ t: 'zhit', z: z.id, id: z.tgt || z.own, a: A.a });
      }
      if (A.a === ATTACK.Spit && at) spit(z, at);
    }
    if (A.t >= A.dur) {
      z.atk = null;
      setMode(z, MODE.walk);
      if (A.then) A.then();
    }
  }
  function special(z, at, d, flat) {
    if (z.K.leap && z.sees && flat && d > 2.8 && d < 6.5 && z.special <= 0) {
      z.special = rand(4, 7);
      leap(z, at, d);
      return true;
    }
    if (z.K.scream && z.sees && d < 24 && z.special <= 0) {
      z.special = z.K.scream + rand(0, 3);
      attack(z, 'Scream');
      return true;
    }
    return false;
  }
  function leap(z, at, d) {
    const k = Math.max(0, (d - 0.7) / d);
    z.hop = { a: z.pos.clone(), b: new THREE.Vector3(z.pos.x + (at.x - z.pos.x) * k, at.y, z.pos.z + (at.z - z.pos.z) * k), t: 0, dur: 0.35 + d * 0.05, up: 0.55, hit: false };
    z.yaw = Math.atan2(-(at.x - z.pos.x), -(at.z - z.pos.z));
    show(z, ATTACK.Leap);
    net.send({ t: 'zatk', z: z.id, a: ATTACK.Leap });
    setMode(z, MODE.air);
  }

  // ---------------------------------------------------------------- the bosses
  const victim = (z) => (z.tgt && o.folk.at(z.tgt)) || me().feet;
  function boss(z, at, d, flat) {
    if (z.special > 0) return false;
    if (z.k === 7 && z.sees && d > 6 && d < 26 && Math.abs(at.y - z.pos.y) < 2.5) {       // «Громила»: the roar, then straight on
      z.special = rand(8, 12);
      attack(z, 'Roar');
      z.atk.then = () => {
        const p = victim(z);
        ram(z, _d.set(p.x - z.pos.x, 0, p.z - z.pos.z).normalize(), 2.6);
      };
      return true;
    }
    if (z.k === 7 && !z.sees && d < 14) {        // he hears the player behind a wall: he comes through it
      z.special = rand(9, 14);
      ram(z, _d.set(at.x - z.pos.x, 0, at.z - z.pos.z).normalize(), 1.6);
      return true;
    }
    if (z.k === 8) {
      if (!z.rage) { if (d < 9 && z.sees) rage(z); return z.rage; }
      if (z.sees && d < 28) {
        z.special = z.K.scream + rand(-3, 3);
        attack(z, 'Scream');
        return true;
      }
    }
    if (z.k === 9 && z.sees && d > 4 && d < 24) {
      z.special = z.K.spit + rand(0, 2.5);
      attack(z, 'Spit');
      return true;
    }
    return false;
  }
  function ram(z, dir, s) {
    z.dir.copy(dir);
    z.yaw = Math.atan2(-dir.x, -dir.z);
    z.t = s;
    z.hitOne = false;
    setMode(z, MODE.charge);
  }
  function rage(z) {
    z.rage = true;
    z.special = z.K.scream;
    attack(z, 'Scream');
  }
  function charge(z, h, at, d) {
    const p = z.pos;
    // he turns only a little: a step aside saves
    if (at) turn(z, Math.atan2(-(at.x - p.x), -(at.z - p.z)), h, 0.45);
    z.dir.set(-Math.sin(z.yaw), 0, -Math.cos(z.yaw));
    z.vel.copy(z.dir).multiplyScalar(z.K.charge);
    if (at && !z.hitOne && d < 1.9 && Math.abs(at.y - p.y) < 1.8) {
      z.hitOne = true;
      net.send({ t: 'zhit', z: z.id, id: z.tgt || z.own, a: ATTACK.Slam });
    }
    _b.set(p.x, p.y + 1.2, p.z);
    const wall = ray(_b, z.dir, 1.4, _n);
    if (wall < 1.4 && _n.y < 0.5) {
      const at = _b.addScaledVector(z.dir, wall);
      net.send({ t: 'zsmash', z: z.id, p: at.toArray().map((x) => Math.round(x * 100) / 100) });
      stagger(z, 1.7);
      return;
    }
    move(z, h);
    if (z.t <= 0) stagger(z, 0.8);
  }
  function spit(z, at) {
    const from = z.actor ? z.actor.headAt(new THREE.Vector3()) : z.pos.clone().setY(z.pos.y + 1.9);
    const v = new THREE.Vector3(at.x, at.y + 0.2, at.z).sub(from).divideScalar(SPIT_T);
    v.y += GRAVITY * SPIT_T / 2;
    const list = (x) => x.toArray().map((c) => Math.round(c * 100) / 100);
    net.send({ t: 'zspit', z: z.id, o: list(from), d: list(v) });
    acids.push({ p: from, v, t: 0 });
  }
  function moveAcid(dt) {
    for (let i = acids.length - 1; i >= 0; i--) {
      const a = acids[i], len = a.v.length() * dt;
      a.t += dt;
      _d.copy(a.v).normalize();
      const wall = ray(a.p, _d, len);
      a.p.addScaledVector(_d, Math.min(len, wall));
      a.v.y -= GRAVITY * dt;
      fx.particles({ n: 3, p: a.p, jitter: 0.12, spread: 0.5, tile: P.drop, color: 0x9db82a, size: 0.05, life: 0.5, gravity: 0.6, drag: 0.4, stretch: 0.03, hold: true });
      fx.particles({ n: 1, p: a.p, spread: 0.2, tile: P.smoke, color: 0x7d8f2c, alpha: 0.5, size: [0.15, 0.5], life: 0.5, drag: 2 });
      if (wall >= len && a.t < 5) continue;
      acids.splice(i, 1);
      const f = fx.floorUnder(_v.copy(a.p).addScaledVector(_d, -0.1), 6);
      const p = a.p.clone().setY(f > -1e8 ? f : a.p.y);
      pools.push({ p, t: POOL_S, at: 0 });
      audio.play('z_acid', p);
      for (let k = 0; k < 5; k++) {
        const w = Math.random() * 6.3, r = Math.random() * POOL_R * 0.6;
        fx.decal(_v.set(p.x + Math.cos(w) * r, p.y, p.z + Math.sin(w) * r), UP, TILE.scorch, rand(0.9, 1.7));
      }
      fx.particles({ n: 36, p, dir: UP, cone: 1.2, speed: [1.5, 5], tile: P.drop, color: 0xa4c22c, size: 0.03, life: 1.1, gravity: 1, drag: 0.4, stretch: 0.03, hold: true, floor: p.y });
    }
    const M = me();
    for (let i = pools.length - 1; i >= 0; i--) {
      const q = pools[i];
      if ((q.t -= dt) <= 0) { pools.splice(i, 1); continue; }
      if ((q.at -= dt) <= 0) {
        q.at = 0.12;
        const w = Math.random() * 6.3, r = Math.sqrt(Math.random()) * POOL_R;
        fx.particles({ n: 2, p: _v.set(q.p.x + Math.cos(w) * r, q.p.y + 0.05, q.p.z + Math.sin(w) * r), dir: UP, cone: 0.3, speed: [0.3, 0.9], tile: P.smoke, color: 0x8fa531, alpha: 0.35, size: [0.2, 0.9], life: 1.3, drag: 1 });
      }
      if (M.alive && !M.seat && clock >= acidAt && Math.abs(M.feet.y - q.p.y) < 1 && Math.hypot(M.feet.x - q.p.x, M.feet.z - q.p.z) < POOL_R) {
        acidAt = clock + 0.5;
        net.send({ t: 'zacid', p: M.feet.toArray() });
      }
    }
  }

  // ---------------------------------------------------------------- states
  function setMode(z, m) {
    if (z.mode === m) return;
    z.mode = m;
    if (m === MODE.walk || m === MODE.idle) z.atk = null;
  }
  function stagger(z, s) {
    z.atk = z.hop = null;
    z.t = s;
    z.vel.multiplyScalar(0.3);
    setMode(z, MODE.stagger);
  }
  function wake(z) {
    const from = z.mode;
    z.woke = false;
    net.send({ t: 'zwake', z: z.id });
    z.t = from === MODE.dead ? clipInfo(z, 'GetUpBack').dur : 0.35;
    z.special = 0;       // a lurker leaps at once
    setMode(z, MODE.rise);
    audio.play(from === MODE.dead ? 'z_alert' : 'z_leap', z.pos);
  }
  // The pictures and the sounds of an attack, on all pages.
  function show(z, a) {
    const A = body(z), name = crawls(z) && a === ATTACK.CrawlAttack ? 'CrawlAttack' : ATTACK_CLIPS[a];
    if (A && a !== ATTACK.Leap) A.play(A.has(name) ? name : 'AttackR', { rate: z.K.rate ?? 1, fade: 0.1 });
    const at = _v.copy(z.draw).setY(z.draw.y + z.K.h * 0.85).clone();
    if (a === ATTACK.Scream) {
      audio.play(z.k === 8 ? 'boss_siren_scream' : 'z_scream', at);
      const near = Math.max(0, 1 - at.distanceTo(o.camera.position) / 22);
      if (near > 0) {
        audio.deafen?.(near * (z.k === 8 ? 0.7 : 0.35));
        o.daze?.(near * (z.k === 8 ? 1 : 0.45));
      }
    } else if (a === ATTACK.Roar) {
      audio.play('boss_brute_roar', at);
      o.daze?.(Math.max(0, 0.4 - at.distanceTo(o.camera.position) / 60));
    } else if (a === ATTACK.Spit) audio.play('boss_glutton_spit', at);
    else if (a === ATTACK.Leap) audio.play('z_leap', at);
    else {
      audio.play(a === ATTACK.Bite ? 'z_bite' : z.K.cry, at);
      const hit = (clipInfo(z, name).hit ?? 0.5) / (z.K.rate ?? 1);
      audio.play('z_swing', at, 1, Math.max(0, hit - 0.1));
      if (a === ATTACK.Slam) {
        const p = z.draw.clone();
        setTimeout(() => {
          if (!all.has(z.id)) return;
          p.copy(z.draw).add(_v.set(-Math.sin(z.yaw), 0, -Math.cos(z.yaw)).multiplyScalar(1.4));
          audio.play('boss_brute_slam', p);
          destruction.quake(p, 0.55);
          fx.particles({ n: 26, p, jitter: 0.6, dir: UP, cone: 1.3, speed: [1, 4], tile: P.dust, color: 0x7a6a55, alpha: 0.6, size: [0.3, 1.5], life: 1.2, drag: 3 });
        }, hit * 1000);
      }
    }
  }

  // ---------------------------------------------------------------- the clips and the sounds of the moment
  function animate(z, dt) {
    const A = z.actor;
    if (!A) return;
    A.vel.copy(z.vel);
    const s = Math.hypot(z.vel.x, z.vel.z), low = crawls(z);
    const go = (name, k = 1) => {
      if (!A.has(name)) name = low ? 'Crawl' : z.K.walk[0];
      const sp = A.info(name)?.speed;
      A.loop(name, sp ? THREE.MathUtils.clamp(s / sp, 0.35, 2.4) * k : 1);
    };
    if (z.shown !== z.mode) enter(z, A);
    switch (z.mode) {
      case MODE.hidden: A.loop(z.how === HOW.stand ? (z.k === 6 && A.has('Weep') ? 'Weep' : 'Idle1') : A.has('Hide') ? 'Hide' : 'Idle1'); break;
      case MODE.dead: A.loop('LieBack', 1, 0); break;
      case MODE.bash: A.loop('Bash'); break;
      case MODE.air: A.loop('Leap', 1, 0.08); break;
      case MODE.charge: go('Charge'); break;
      case MODE.eat: A.loop('Eat'); break;
      case MODE.rise: case MODE.stagger: break;
      case MODE.idle: A.loop(low ? 'CrawlIdle' : z.k === 8 && !z.rage ? 'Weep' : z.v & 1 ? 'Idle1' : 'Idle2'); break;
      default:
        if (low) go('Crawl');
        else if (z.k === 8) go(z.mode === MODE.run ? 'SirenRun' : s < 0.8 ? 'Walk1' : 'Walk3');
        else go(z.walk);
    }
    A.update(dt, z.draw, z.yaw);
    sounds(z, dt, s, low);
  }
  function enter(z, A) {
    const from = z.shown;
    z.shown = z.mode;
    if (z.mode === MODE.charge) audio.play('boss_brute_charge', z.draw.clone());
    if (z.mode === MODE.stagger) A.play('Stagger', { fade: 0.06 });
    else if (z.mode === MODE.rise) {
      if (from === MODE.dead) A.play('GetUpBack', { fade: 0 });
      else if (from === undefined && z.how === HOW.dig) A.play('DigOut', { fade: 0 });
    }
  }
  function say(name, at, v = 1, rate = 1) {
    if (voices < 1) return;
    voices--;
    audio.play(name, at, v, 0, null, rate);
  }
  function sounds(z, dt, s, low) {
    const d = z.draw.distanceTo(o.camera.position);
    z.voiceT -= dt;
    if (z.voiceT <= 0) {
      const quiet = z.mode === MODE.hidden || z.mode === MODE.dead;
      z.voiceT = quiet ? rand(6, 13) : z.K.run ? rand(1.8, 4) : rand(3, 9);
      if (d < 70) {
        const at = _v.copy(z.draw).setY(z.draw.y + (low ? 0.3 : z.K.h * 0.9)).clone(), rate = 0.92 + (z.v % 16) / 100;
        if (quiet) say('z_lurk', at);
        else if (low) say('z_crawl', at, 1, rate);
        else if (z.K.voice) say(z.K.id === 'walker' && z.actor.look.rig === 'fem' ? 'z_idle_f' : z.K.voice, at, 1, rate);
      }
    }
    if (z.mode === MODE.bash && d < 45 && (z.knock = (z.knock ?? 0) - dt) <= 0) {
      z.knock = BASH_S * rand(0.8, 1.3);
      audio.play('z_door', _v.copy(z.draw).setY(z.draw.y + 1.2).clone());
    }
    // the steps: by the way, not by the time
    z.stepM += s * dt;
    const stride = z.k === 7 ? 1.25 : z.K.run ? 1.5 : 0.75;
    if (z.stepM > stride && z.mode !== MODE.air) {
      z.stepM = 0;
      if (z.k === 7) {
        audio.play('boss_brute_step', z.draw.clone());
        if (d < 25) destruction.quake(z.draw, z.mode === MODE.charge ? 0.2 : 0.08);
      } else if (d < 18 && !low) audio.play('z_step', z.draw.clone());
    }
    if (z.k === 8) {
      let w = weep.get(z.id);
      if (!w && !z.rage && d < 90) {
        w = audio.voice('boss_siren_weep_loop', z.draw, { loop: true, fade: 1.5 });
        if (w) weep.set(z.id, w);
      }
      if (w) {
        if (z.rage) { w.stop(0.4); weep.delete(z.id); } else w.move(z.draw, 0.1);
      }
    }
  }
  function feast(dt) {
    fed.t = Math.max(0, fed.t - dt);
    let on = false;
    for (const z of all.values()) on ||= z.mode === MODE.eat;
    if (on && !eating) eating = audio.voice('z_eat_loop', fed.p, { loop: true, fade: 0.4 });
    if (!on && eating) { eating.stop(0.4); eating = null; }
  }
  function ambience() {
    const active = state.st === 'wave' || state.st === 'prep' || state.st === 'rest';
    let far = 0;
    for (const z of all.values()) if (z.mode !== MODE.hidden && z.mode !== MODE.dead && z.draw.distanceToSquared(o.camera.position) > 900) far++;
    if (!horde && far > 3) horde = audio.voice('z_horde_loop', null, { loop: true, volume: 0, fade: 1 });
    horde?.set(Math.min(1, far / 18), 2600, 1.5);
    if (horde && !active && !far) { horde.stop(2); horde = null; }
    const want = !active ? '' : state.st === 'wave' ? 'siege_battle_loop' : 'siege_tension_loop';
    if (want !== musicName && (want === '' || audio.has(want))) {
      music?.stop(2.5);
      music = want ? audio.voice(want, null, { loop: true, fade: 3 }) : null;
      musicName = want && !music ? '' : want;
    }
  }

  // ---------------------------------------------------------------- hits
  function hurt(z, ev) {
    const A = body(z), own = ev.by === me().id;
    const loss = z.hp - ev.hp;
    z.hp = ev.hp;
    const cut = ev.lost & ~z.lost;
    if (z.k === 8 && !z.rage) { if (mine(z) && z.mode !== MODE.air) rage(z); else z.rage = true; }
    if (own) { o.hitMark(ev.part === 1); if (ev.part === 1) heads++; }
    if (z.mode === MODE.hidden || z.mode === MODE.dead) z.woke = true;
    if (A) {
      const part = ['chest', 'head', 'lowerarm_l', 'lowerarm_r', 'calf_l', 'calf_r'][ev.part] ?? 'chest';
      A.capsule(A.body.find((b) => b.part === part), _a, _b);
      const at = _a.lerp(_b, 0.5).clone(), shooter = own ? null : playerAt(ev.by);
      if (shooter) {
        const dir = _n.subVectors(at, shooter).setY(0).normalize();
        A.flinch(part, dir);
        A.wound(at, part);
        fx.blood(at, dir);
      }
      if (cut) {
        const dir = own ? _n.set(-Math.sin(me().yaw), 0, -Math.cos(me().yaw)) : shooter ? _n : UP;
        A.setLost(ev.lost, true, dir);
        audio.play('z_limb', at);
      }
    }
    z.lost = ev.lost;
    if (cut & LEGS && A && !z.K.low) A.play('FallCrawl', { fade: 0.08 });
    if (z.voiceT > 0.3 && Math.random() < (z.K.boss ? 0.25 : 0.6)) {
      z.voiceT = rand(1.5, 4);
      audio.play(z.K.hurt ?? 'z_hurt', _v.copy(z.draw).setY(z.draw.y + z.K.h * 0.8).clone());
    }
    if (mine(z) && !z.K.boss && z.mode !== MODE.air && (cut || loss > 0.42 * z.max)) stagger(z, cut & LEGS ? clipInfo(z, 'FallCrawl').dur : 0.75);
  }
  const lastHit = new Map();        // zombie id -> { part, dir, point, w, t }: the push of the ragdoll
  function die(z, ev) {
    const A = body(z), at = _v.copy(z.draw).setY(z.draw.y + z.K.h * 0.5).clone();
    if (ev.by === me().id) kills++;
    if (A) {
      A.update(0, z.draw, z.yaw);
      A.setLost(ev.part === 1 && !z.K.boss ? z.lost | 1 : z.lost, true, UP);
      if (ev.gib || z.k === 2) {
        bodies.burst(at, z.k === 2 ? 1.5 : 1, z.k === 2);
        audio.play(z.k === 2 ? 'z_fat_burst' : 'z_gore', at);
        if (z.k === 2) destruction.quake(at, 0.3);
        A.dispose();
      } else {
        const h = lastHit.get(z.id), b = o.lastBlast();
        A.die(h && clock - h.t < 0.6 ? h : b && b.age < 0.6 ? { blast: b.p } : {});
        audio.play(ev.part === 1 ? 'z_gore' : 'z_limb', at, 0.6);
      }
    }
    if (z.k !== 2) audio.play(z.K.die ?? (z.actor?.look.rig === 'fem' ? 'z_death_f' : 'z_death'), at, ev.part === 1 ? 0.35 : 1);
    if (z.K.boss) { destruction.quake(at, 0.5); hud.title(t('siege.down', { name: z.K.name }), 'win'); }
    lastHit.delete(z.id);
    drop(z);
  }

  const atMe = () => !state.at || Math.hypot(state.at[0] - o.camera.position.x, state.at[2] - o.camera.position.z) < (state.r ?? 250);
  function onSiege(ev, first = false) {
    const was = state;
    state = ev;
    hud.show(ev, KINDS, (id) => all.get(id));
    if (was.st === ev.st && was.wave === ev.wave || first || !atMe()) return;
    if (ev.st !== 'idle') bodies.load().catch((e) => console.error('zombies', e));
    if (ev.st === 'prep') {
      kills = heads = 0;
      o.lamp?.();
      hud.title(t('siege.warn'), 'bad', t('siege.warnSub'));
      audio.loadSiege().then(() => { if (state.st === 'prep') { audio.play('siege_warn'); audio.play('siege_start', null, 1, 3); } }, (e) => console.error('sounds of the siege', e));
    } else if (ev.st === 'wave') {
      const names = [...new Set((ev.boss ?? []).map((id) => all.get(id)?.K.name).filter(Boolean))];
      hud.title(t('siege.wave', { n: ev.wave }), 'bad', names.join(` ${t('siege.and')} `));
      howl(was.from ?? []);
      if (names.length) audio.play('siege_boss', null, 1, 2.5);
    } else if (ev.st === 'rest') {
      hud.title(t('siege.rest'), '', t('siege.score', { k: kills, h: heads }));
      audio.play('siege_wave');
    } else if (ev.st === 'won') { hud.title(t('siege.won'), 'win', t('siege.score', { k: kills, h: heads })); audio.play('siege_win'); }
    else if (ev.st === 'lost') { hud.title(t('siege.lost'), 'bad', t('siege.lostSub', { n: ev.wave, all: ev.waves })); audio.play('siege_lose'); }
  }
  // The countdown is over: the horde howls from where it stands, and the view trembles.
  function howl(from, near = false) {
    const ear = o.camera.position;
    for (const [i, p] of (from.length ? from : [[ear.x, ear.y, ear.z - 60]]).slice(0, 2).entries()) {
      // the far voice of the horde is heard from its side, but not weaker than from 55 m
      _v.fromArray(p).sub(ear);
      const at = _v.clampLength(0, near ? 20 : 55).add(ear).clone();
      audio.play(near ? 'siege_howl_near' : 'siege_howl', at, i ? 0.6 : 1, i * 0.7);
    }
    o.daze?.(near ? 0.15 : 0.3);
    if (!near) for (let k = 0; k < 8; k++) setTimeout(() => destruction.quake(ear, 0.06), 900 + k * 350);
  }

  return {
    get state() { return state; },
    get count() { return all.size; },
    nav, bodies, all, title: hud.title,
    /** The woman in the fog still weeps. */
    /** The horde of the siege is here, not at others far away. */
    here: () => atMe(),
    lured: () => [...all.values()].some((z) => z.k === 6 && z.mode === MODE.hidden),
    /** `welcome`: the siege as the server has it. */
    welcome(ev) {
      this.clear();
      for (const e of ev.zombies ?? []) add(e);
      if (ev.siege) onSiege(ev.siege, true);
      for (const r of ev.raids ?? []) hud.raid(r);
      if (ev.siege && ev.siege.st !== 'idle') {
        bodies.load().catch((e) => console.error('zombies', e));
        audio.loadSiege().catch((e) => console.error('sounds of the siege', e));
      }
    },
    /** The models load in the background once the game runs. */
    preload() {
      if (wants) return;
      wants = true;
      return bodies.load();
    },
    /** An event of the server; true = it was for the zombies. */
    onEvent(ev) {
      const z = all.get(ev.z);
      switch (ev.t) {
        case 'siege': onSiege(ev); return true;
        case 'raid':
          audio.loadSiege().catch((e) => console.error('sounds of the siege', e));
          bodies.load().catch((e) => console.error('zombies', e));
          hud.raid(ev);
          if (ev.left > 0) { hud.title(t('siege.raid'), 'bad', t('siege.raidSub')); audio.play('siege_warn'); o.lamp?.(); }
          else howl([ev.p], true);
          return true;
        case 'zspawn': for (const e of ev.z) add(e); return true;
        case 'zown':
          for (const [id, own] of ev.z) {
            const x = all.get(id);
            if (!x || x.own === own) continue;
            // the new page goes on from the place that it shows
            if (own === me().id) { x.pos.copy(x.draw); x.atk = x.hop = null; x.stuck.t = 0; if (x.mode === MODE.air || x.mode === MODE.charge) x.mode = MODE.walk; }
            else x.track.reset(x.draw.x, x.draw.y, x.draw.z, x.yaw);
            x.own = own;
          }
          return true;
        case 'ztgt': for (const [id, to] of ev.z) { const x = all.get(id); if (x) { x.tgt = to; x.seeT = 0; x.sideT = 0; } } return true;
        case 'zgone': for (const id of ev.z) { const x = all.get(id); if (x) { x.actor?.dispose(); drop(x); } } return true;
        case 'zatk': if (z && !mine(z)) show(z, ev.a); return true;
        case 'zwake': if (z) { z.woke = true; } return true;
        case 'zhurt': if (z) hurt(z, ev); return true;
        case 'zdie': if (z) die(z, ev); return true;
        case 'zspit': acids.push({ p: new THREE.Vector3().fromArray(ev.o), v: new THREE.Vector3().fromArray(ev.d), t: 0 }); return true;
      }
      return false;
    },
    /** Binary type 8: the poses of the zombies of the other pages. */
    onPoses(view) {
      const t = view.getFloat64(1, true), n = view.getUint8(9);
      if (view.byteLength < 10 + n * 18) return;
      for (let i = 0, b = 10; i < n; i++, b += 18) {
        const z = all.get(view.getUint16(b, true));
        if (!z || mine(z)) continue;
        z.track.push(t - view.getUint8(b + 17) / 1000, view.getInt32(b + 2, true) / 100, view.getInt32(b + 6, true) / 100, view.getInt32(b + 10, true) / 100, view.getInt16(b + 14, true) / 10000);
        z.mode = view.getUint8(b + 16);
        if (z.mode === MODE.run && z.k === 8) z.rage = true;
      }
    },
    /** The nearest zombie on the ray: { z, h: { dist, part, point } } or null (game.js `firstLiving`). */
    raycast(r, far) {
      let best = null;
      for (const z of all.values()) {
        const h = z.actor?.raycast(r, best ? best.h.dist : far);
        if (h) best = { z, h };
      }
      return best;
    },
    /** The own bullet hit: blood and flinch at once; the server answers with `zhurt`. Returns `land.z`. */
    shot(z, h, dir, w) {
      const A = z.actor, k = Math.min(1.8, (GUN[w]?.flinch ?? 1) || 1);
      A.wound(h.point, h.part, h.part === 'head' ? 0.045 : 0.055);
      A.flinch(h.part, dir, k);
      fx.blood(h.point, dir, w);
      audio.impact('flesh', h.point);
      if (h.part === 'head') audio.play('z_gore', h.point, 0.7);
      lastHit.set(z.id, { part: h.part, dir: dir.clone(), point: h.point.clone(), w, t: clock });
      return [z.id, wirePart(h.part)];
    },
    /** The bodies that a car can run over (vehicles.js `remoteBodies`). */
    carBodies(out) {
      for (const z of all.values()) if (z.actor) out.push({ id: BODY_ID + z.id, pos: z.draw, vel: z.vel, crouched: crawls(z) || z.mode === MODE.dead });
    },
    casters(out) {
      let n = 0;
      for (const z of all.values()) if (n < 8 && z.draw.distanceToSquared(o.camera.position) < 500) { out.push(z.draw); n++; }
    },
    /** The own player died at `p`, by a zombie or not. */
    ate(p) { fed.p.copy(p); fed.t = 12; },
    /** A zombie hit the own player. */
    clawed() { audio.play('z_claw'); },
    /** Walls or ground changed within `r` m of `p`. */
    worldChanged(p, r) { nav.forget(p.x, p.z, r); },
    clear() {
      for (const z of all.values()) z.actor?.dispose();
      for (const z of [...all.values()]) drop(z);
      bodies.clear();
      acids.length = pools.length = 0;
      state = { st: 'idle', wave: 0, waves: 10, left: 0, total: 0, lives: 0, next: 0, boss: [] };
      hud.show(state, KINDS, () => null);
      horde?.stop(0.5); music?.stop(0.5);
      horde = music = null;
      musicName = '';
      nav.clear();
    },
    /** `rt` = the server time to show (remote.js `peek`). */
    update(dt, now, rt) {
      clock = now;
      voices = Math.min(VOICES, voices + VOICES * dt);
      const M = me();
      ambience();
      feast(dt);
      hud.tick(dt, (id) => all.get(id), M.feet, M.yaw, atMe());
      if (!all.size && !acids.length && !pools.length) { bodies.begin(dt); return; }
      if (M.alive && all.size) nav.update(M.feet.x, M.feet.y, M.feet.z, NAV_MS);
      bodies.begin(dt);
      let built = 0;
      for (const z of all.values()) {
        if (mine(z)) {
          // far ones think 10 times in a second, near ones 30 times
          const step = z.mode !== MODE.air && z.mode !== MODE.charge && z.pos.distanceToSquared(o.camera.position) > 1600 ? 3 * STEP : STEP;
          z.acc = Math.min(z.acc + dt, 3 * STEP);
          while (z.acc >= step - 1e-6) { z.acc -= step; think(z, step); if (!all.has(z.id)) break; }
          z.draw.lerp(z.pos, 1 - Math.exp(-(step > STEP ? 9 : 20) * dt));
        } else {
          z.yaw = z.track.sample(rt, z.draw, _v);
          z.vel.lerp(_v, 1 - Math.exp(-10 * dt));
        }
        // at most one new body in a frame: a wave does not stall the game
        if (!z.actor && bodies.ready && built < 1) { body(z); built++; }
        animate(z, dt);
        // one with a name: somebody knew him
        if (z.name) {
          if (!z.tag) o.scene.add(z.tag = o.nameSprite(z.name));
          z.tag.visible = z.mode !== MODE.hidden && z.draw.distanceToSquared(o.camera.position) < 200;
          z.tag.position.set(z.draw.x, z.draw.y + z.K.h + 0.3, z.draw.z);
        }
      }
      moveAcid(dt);
      if (net.connected && now - lastSend >= SEND_DT) {
        lastSend = now - lastSend > 2 * SEND_DT ? now : lastSend + SEND_DT;
        send();
      }
    },
    /** The places of those that hide or play dead. */
    lurkers: () => [...all.values()].filter((z) => z.mode === MODE.hidden || z.mode === MODE.dead).map((z) => z.draw),
    stats: () => ({ zombies: all.size, own: [...all.values()].filter(mine).length, acids: acids.length, nav: nav.stats(), ...bodies.stats() }),
  };

  function send() {
    let n = 0;
    // all of them each 0.8 s, also those that stand: the server gives the zombies of a silent page to another one
    const full = clock >= fullAt;
    if (full) fullAt = clock + 0.8;
    for (const z of all.values()) {
      if (!mine(z) || n >= 50) continue;
      const x = Math.round(z.pos.x * 100), y = Math.round(z.pos.y * 100), k = Math.round(z.pos.z * 100), yaw = Math.round(wrap(z.yaw) * 10000);
      const sig = `${x},${y},${k},${yaw >> 5},${z.mode}`;
      if (sig === z.sent && !full) continue;
      z.sent = sig;
      const b = 2 + n * 17;
      frame.setUint16(b, z.id, true);
      frame.setInt32(b + 2, x, true);
      frame.setInt32(b + 6, y, true);
      frame.setInt32(b + 10, k, true);
      frame.setInt16(b + 14, yaw, true);
      frame.setUint8(b + 16, z.mode);
      n++;
    }
    if (!n) return;
    frame.setUint8(0, 9);
    frame.setUint8(1, n);
    net.sendBytes(new Uint8Array(frame.buffer, 0, 2 + n * 17));
  }
}
