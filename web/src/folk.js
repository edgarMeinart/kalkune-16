// The survivors (AGENTS.md section 2ae): people in different parts of the map who are under attack, shoot back and call for
// help; the saved ones stand at house 16 and shoot in the next siege. The server owns their hp, their shots and their
// ways (they follow the trail of a player); this page draws them, their shots, their wounds and the signal rockets.
import * as THREE from 'three';
import { P } from './fx.js';
import { GUNS } from './arsenal.js';
import { t } from './i18n.js';

const FAR = 160, FOLK_FAR_DROP = 190;  // m: from here on a body is made, is dropped
const LIFT_S = 4, REACH = 2, SPEAK = 2.6;
const FLARE_UP = 2.7, FLARE_S = 13, FLARE_H = 70;
const TRACER = 0.09;                   // s
const wrap = (a) => a - 2 * Math.PI * Math.round(a / (2 * Math.PI));
const rand = (a, b) => a + Math.random() * (b - a);

/** `o`: scene, camera, actors, audio, fx, net, hud, lights, zombie(id) -> { draw, K } or null, leads(quest) -> its people
 * can be taken along now, needsBag(quest), seated(st, { c, s }) -> the pose of the seat. */
export function createFolk(o) {
  const { scene, camera, actors, audio, fx, net } = o;
  const all = new Map();
  const flares = [], shots = [];
  let clock = 0, farT = 3;
  const _o = new THREE.Vector3(), _d = new THREE.Vector3(), _p = new THREE.Vector3();
  const female = (n) => actors.looks[n.look]?.body === 'f';

  function put(e, first = false) {
    let n = all.get(e.id);
    if (!n) {
      audio.loadSiege().catch((err) => console.error('sounds of the calls', err));
      n = { id: e.id, pos: new THREE.Vector3().fromArray(e.p), to: new THREE.Vector3().fromArray(e.p), yaw: e.yaw ?? 0, yawTo: e.yaw ?? 0, actor: null, set: false,
        st: { pos: null, yaw: 0, pitch: 0, crouched: false, prone: false, vel: new THREE.Vector3(), onFloor: true }, aim: null, aimT: 0, voiceT: rand(4, 10), hp: e.hp };
      n.st.pos = n.pos;
      all.set(e.id, n);
    }
    const was = n.state;
    Object.assign(n, { name: e.name, look: e.look, w: e.w, state: e.st, hp: e.hp, max: e.max, quest: e.quest ?? 0, car: e.car ?? null });
    if (e.p) { n.to.fromArray(e.p); if (first || n.to.distanceTo(n.pos) > 8) { n.pos.copy(n.to); n.set = false; } }
    if (e.yaw !== undefined) n.yawTo = e.yaw;
    if (first || !was) return;
    if (n.state === 'down' && was !== 'down') { audio.play(female(n) ? 'call_pain_f' : 'call_pain_m', n.pos); if (near(n, 60)) o.hud.note([o.icon('skull')], t('call.down', { name: n.name })); }
    if (was === 'down' && n.state !== 'down' && n.state !== 'dead') audio.play(female(n) ? 'call_relief_f' : 'call_relief_m', n.pos);
  }
  const near = (n, r) => n.pos.distanceTo(camera.position) < r;
  function drop(n) {
    n.actor?.dispose();
    all.delete(n.id);
  }
  function shot(ev) {
    const n = all.get(ev.f), z = o.zombie(ev.z);
    if (!n || !z) return;
    const gun = GUNS[n.w];
    _p.copy(z.draw); _p.y += z.K.h * (z.K.low ? 0.3 : 0.62);
    if (ev.hit === 2) _p.y = z.draw.y + z.K.h * 0.93;
    if (!ev.hit) { _p.x += rand(-0.8, 0.8); _p.y += rand(-0.4, 0.7); _p.z += rand(-0.8, 0.8); }
    n.aim = z; n.aimT = 1.6;
    if (n.actor?.weapon) { n.actor.fireAnim(gun.id); n.actor.muzzleWorld(_o); } else _o.copy(n.pos).setY(n.pos.y + 1.4);
    _d.copy(_p).sub(_o).normalize();
    audio.shot(n.w, _o.clone());
    if (!near(n, 220)) return;
    if (n.actor) o.lights.flash(gun.id, _d.clone().multiplyScalar(0.25).add(_o), [_o.clone()]);
    // the light of the bullet on its way
    const line = new THREE.Line(new THREE.BufferGeometry().setFromPoints([_o, _p]), tracer.clone());
    line.frustumCulled = false;
    scene.add(line);
    shots.push({ line, t: TRACER });
    if (ev.hit) { fx.blood(_p, _d, gun.id); audio.impact('flesh', _p.clone()); }
  }
  const tracer = new THREE.LineBasicMaterial({ color: 0xffc66a, transparent: true, opacity: 0.6, blending: THREE.AdditiveBlending, depthWrite: false });

  // ---------------------------------------------------------------- the signal rockets
  const glow = (() => {
    const c = document.createElement('canvas');
    c.width = c.height = 64;
    const g = c.getContext('2d'), r = g.createRadialGradient(32, 32, 0, 32, 32, 32);
    r.addColorStop(0, 'rgba(255,240,225,1)'); r.addColorStop(0.12, 'rgba(255,90,60,1)'); r.addColorStop(0.4, 'rgba(255,40,20,.25)'); r.addColorStop(1, 'rgba(255,20,10,0)');
    g.fillStyle = r;
    g.fillRect(0, 0, 64, 64);
    return new THREE.CanvasTexture(c);
  })();
  function flare(p) {
    const sprite = new THREE.Sprite(new THREE.SpriteMaterial({ map: glow, blending: THREE.AdditiveBlending, depthWrite: false, fog: false, transparent: true }));
    sprite.position.fromArray(p);
    scene.add(sprite);
    flares.push({ sprite, p: sprite.position.clone(), t: 0, smoke: 0, lean: rand(0, 6.28), loop: null });
    // the pop comes later from far away
    audio.play('call_flare', sprite.position.clone(), 1, sprite.position.distanceTo(camera.position) / 340);
  }
  function burn(dt) {
    for (const f of [...flares]) {
      f.t += dt;
      if (f.t > FLARE_S) { scene.remove(f.sprite); f.sprite.material.dispose(); flares.splice(flares.indexOf(f), 1); continue; }
      const up = Math.min(1, f.t / FLARE_UP), fall = Math.max(0, f.t - FLARE_UP);
      f.sprite.position.set(f.p.x + Math.cos(f.lean) * (up * 6 + fall * 0.9), f.p.y + FLARE_H * (1 - (1 - up) ** 2) - fall * 3.6, f.p.z + Math.sin(f.lean) * (up * 6 + fall * 0.9));
      // it stays visible from a kilometre: never smaller than some pixels
      const d = f.sprite.position.distanceTo(camera.position);
      f.sprite.scale.setScalar(Math.max(3, d * 0.035) * (0.85 + 0.3 * Math.random()) * (up < 1 ? 0.5 : 1));
      f.sprite.material.opacity = Math.min(1, (FLARE_S - f.t) / 2);
      if ((f.smoke -= dt) < 0 && d < 500) { f.smoke = 0.09; fx.particles({ n: 1, p: f.sprite.position, spread: 0.2, tile: P.smokeBook, color: 0x8a5a55, alpha: 0.35, size: [0.4, 2.4], life: 4, drag: 0.5 }); }
    }
  }

  return {
    all,
    welcome(list) { this.clear(); for (const e of list ?? []) put(e, true); },
    /** The place of survivor `id` for the zombies, or null. */
    at(id) { const n = all.get(id); return n && n.state !== 'dead' && n.state !== 'ride' ? n.pos : null; },
    name: (id) => all.get(id)?.name ?? null,
    low: (id) => all.get(id)?.state === 'down',
    onEvent(ev) {
      switch (ev.t) {
        case 'folk': for (const e of ev.list) put(e); return true;
        case 'fmove':
          for (const [id, x, y, z, yaw] of ev.f) { const n = all.get(id); if (n) { n.to.set(x, y, z); n.yawTo = yaw; } }
          return true;
        case 'fshot': shot(ev); return true;
        case 'fhurt': {
          const n = all.get(ev.f);
          if (!n) return true;
          if (ev.hp < n.hp) { n.actor?.hitReact?.('chest', _d.set(rand(-1, 1), 0, rand(-1, 1)).normalize(), 'pm'); audio.play('z_claw', n.pos, 0.8); }
          n.hp = ev.hp;
          return true;
        }
        case 'fgone': {
          const n = all.get(ev.f);
          if (!n) return true;
          if (ev.why === 'dead' && n.actor) { n.state = 'dead'; n.gone = clock + 25; n.actor.die({}); } else drop(n);
          return true;
        }
        case 'flare': flare(ev.p); return true;
      }
      return false;
    },
    /** What key E does at a survivor: { key, text, hold, run } or null. */
    usable(M) {
      let best = null, bd = SPEAK;
      for (const n of all.values()) {
        if (n.state === 'dead' || n.state === 'ride' || Math.abs(n.pos.y - M.feet.y) > 1.8) continue;
        const d = Math.hypot(n.pos.x - M.feet.x, n.pos.z - M.feet.z) - (n.state === 'down' ? 1 : 0);
        if (d < bd && (n.state !== 'down' || d < REACH)) { best = n; bd = d; }
      }
      if (!best) return null;
      const f = best.id, name = best.name;
      if (best.state === 'down' && o.needsBag(best.quest)) return null;
      if (best.state === 'down') return { key: `f${f}`, text: t('call.lift', { name }), hold: LIFT_S, run: () => { net.send({ t: 'lift', f }); audio.play('call_bandage'); } };
      if (best.quest && best.state !== 'follow' && o.leads(best.quest)) return { key: `f${f}l`, text: t('call.lead', { name }), hold: 0, run: () => net.send({ t: 'lead', f }) };
      if (!best.quest) return { key: `f${f}g`, text: t('call.greet', { name }), hold: 0, run: () => net.send({ t: 'greet', f }) };
      return null;
    },
    /** Those who lie wounded near the player: marks on the screen. */
    wounded: () => [...all.values()].filter((n) => n.state === 'down' && near(n, 90)).map((n) => n.pos),
    clear() {
      for (const n of [...all.values()]) drop(n);
      for (const f of flares.splice(0)) { scene.remove(f.sprite); f.sprite.material.dispose(); }
      for (const s of shots.splice(0)) { scene.remove(s.line); s.line.geometry.dispose(); s.line.material.dispose(); }
    },
    update(dt) {
      clock += dt;
      burn(dt);
      // their fight is heard from far away, before anybody sees it
      if ((farT -= dt) < 0) {
        farT = rand(5, 11);
        const n = [...all.values()].find((x) => x.quest && x.state !== 'dead' && x.state !== 'follow' && x.state !== 'ride');
        if (n && !near(n, 150) && near(n, 1300)) audio.play('call_fight_far', n.pos.clone());
      }
      for (const s of [...shots]) {
        s.t -= dt;
        s.line.material.opacity = 0.6 * Math.max(0, s.t / TRACER);
        if (s.t <= 0) { scene.remove(s.line); s.line.geometry.dispose(); s.line.material.dispose(); shots.splice(shots.indexOf(s), 1); }
      }
      for (const n of [...all.values()]) {
        if (n.gone && clock > n.gone) { drop(n); continue; }
        const d = n.pos.distanceTo(camera.position);
        if (d > (n.actor ? FOLK_FAR_DROP : FAR)) { n.actor?.dispose(); n.actor = null; }
        if (!n.actor && d > FAR) { n.pos.copy(n.to); n.set = false; continue; }
        if (n.gone) { n.actor?.update(dt, n.st); continue; }
        if (!n.actor) {
          n.actor = actors.create(n.look);
          n.actor.setWeapon(n.w);
        }
        // in a car: the seat has him
        if (n.state === 'ride' && n.car && o.seated(n.st, { c: n.car[0], s: n.car[1] })) {
          n.pos.copy(n.st.pos);
          n.actor.setWeapon(-1);
          n.actor.update(dt, n.st);
          n.rode = true;
          continue;
        }
        if (n.rode) { n.rode = false; n.st.seat = undefined; n.st.pos = n.pos; n.pos.copy(n.to); n.set = false; n.actor.setWeapon(n.w); }
        // his feet: the ground of this page, once it is loaded
        const k = 1 - Math.exp(-9 * dt), x = n.pos.x, z = n.pos.z;
        n.pos.x += (n.to.x - n.pos.x) * k;
        n.pos.z += (n.to.z - n.pos.z) * k;
        const moved = Math.hypot(n.pos.x - x, n.pos.z - z);
        if (!n.set || moved > 1e-3) {
          const f = fx.floorUnder(_p.set(n.pos.x, n.to.y + 1.2, n.pos.z), 4);
          n.pos.y = f > -1e8 ? f : n.to.y;
          n.set = f > -1e8;
        }
        n.st.vel.set((n.pos.x - x) / Math.max(dt, 1e-3), 0, (n.pos.z - z) / Math.max(dt, 1e-3));
        n.st.prone = n.state === 'down';
        n.st.crouched = n.state === 'shoot' && n.id % 2 === 1;
        n.aimT -= dt;
        let to = n.yawTo, pitch = 0;
        if (n.aim && n.aimT > 0) {
          const q = n.aim.draw;
          to = Math.atan2(-(q.x - n.pos.x), -(q.z - n.pos.z));
          pitch = Math.atan2(q.y + 1.1 - n.pos.y - 1.45, Math.hypot(q.x - n.pos.x, q.z - n.pos.z));
        } else if (moved > 0.01) to = Math.atan2(-n.st.vel.x, -n.st.vel.z);
        n.yaw = wrap(n.yaw + wrap(to - n.yaw) * (1 - Math.exp(-8 * dt)));
        n.st.yaw = n.yaw;
        n.st.pitch += (pitch - n.st.pitch) * (1 - Math.exp(-8 * dt));
        n.actor.update(dt, n.st);
        if (n.state === 'shoot' && d < 90 && (n.voiceT -= dt) < 0) { n.voiceT = rand(6, 14); audio.play(female(n) ? 'call_shout_f' : 'call_shout_m', _p.copy(n.pos).setY(n.pos.y + 1.6).clone()); }
      }
    },
  };
}
