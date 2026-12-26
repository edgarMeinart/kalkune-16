// Ambushes on the road (AGENTS.md section 2ae). The server decides where, when and what comes; this page shows it: a bank
// of fog that grows on the way, the air that dies, somebody who breathes, figures that are gone at the second look, a
// howl from one side and an answer from the other. The dead themselves are zombies as all others (zombies.js).
import * as THREE from 'three';
import { FOG } from './autumn.js';
import { P } from './fx.js';
import { t } from './i18n.js';

const THICK = 0.17;                    // density in its middle, 1/m: about 15 m of view
const GROW = { omen: 1 / 9, howl: 1, fight: 0.5, end: -1 / 7 };      // of the density in a second
const FIGURES = 3, FIGURE_NEAR = 12, FIGURE_S = [1.6, 3.4];
const rand = (a, b) => a + Math.random() * (b - a);

/** `o`: scene, camera, audio, fx, hud (note), Z (zombies.js), siege HUD title, me(), daze, lamp, autumn. */
export function createAmbush(o) {
  const { scene, camera, audio, fx } = o;
  const all = new Map();               // id -> { id, k, p, r, phase, left, dense, from, answered }
  const figures = [];                  // { actor, pos, yaw, t }
  let chokeT = 3, choke = false;       // the engine of the own car misses
  let near = null, sounds = 0, wisps = 0, loop = null, weep = null, nextFigure = 0, clock = 0;
  const _p = new THREE.Vector3(), _v = new THREE.Vector3(), _c = new THREE.Color();

  const inside = (a, k = 1) => Math.hypot(camera.position.x - a.p.x, camera.position.z - a.p.z) < a.r * k;
  function load() {
    audio.loadSiege().catch((e) => console.error('sounds of the siege', e));
    o.Z.bodies.load().catch((e) => console.error('zombies', e));
  }
  function set(e, first = false) {
    let a = all.get(e.id);
    const was = a?.phase;
    if (!a) {
      if (e.phase === 'end') return;
      a = { id: e.id, dense: first && e.phase !== 'omen' ? 1 : 0, p: new THREE.Vector3() };
      all.set(e.id, a);
      load();
    }
    a.p.fromArray(e.p);
    Object.assign(a, { k: e.k, r: e.r, phase: e.phase, left: e.left ?? null, from: e.from ?? null, won: e.won });
    if (first || was === e.phase || !inside(a, 1.6)) return;
    if (e.phase === 'omen') { audio.play('amb_crows', at(a, 0.5)); o.lamp?.(); }
    else if (e.phase === 'howl') howl(a);
    else if (e.phase === 'fight') {
      dropFigures();
      o.title(t('amb.title'), 'bad', t(`amb.k${e.k}`));
      audio.play('amb_sting');
      o.daze?.(0.12);
    } else if (e.phase === 'end') {
      dropFigures();
      if (e.won) { o.title(t('amb.won'), 'win'); audio.play('amb_lift'); }
    }
  }
  // A point in the bank, `k` of the way to its rim, on a random side
  function at(a, k) {
    const w = rand(0, 2 * Math.PI);
    return _p.set(a.p.x + Math.cos(w) * a.r * k, a.p.y + 1.2, a.p.z + Math.sin(w) * a.r * k).clone();
  }
  // One voice far off, then the answer from the other side, nearer
  function howl(a) {
    const w = a.from ?? rand(0, 2 * Math.PI), ear = camera.position;
    const side = (s, d) => new THREE.Vector3(ear.x - Math.sin(w) * d * s, ear.y, ear.z - Math.cos(w) * d * s);
    audio.play('amb_howl', side(1, 38));
    audio.play('amb_howl', side(-1, 22), 0.9, 1.5);
    o.daze?.(0.1);
  }

  // ---------------------------------------------------------------- figures in the fog
  function figure(a) {
    if (figures.length >= FIGURES || !o.Z.bodies.ready) return;
    // where the look goes, at the edge of what the fog lets through
    camera.getWorldDirection(_v);
    const w = Math.atan2(-_v.x, -_v.z) + rand(-0.7, 0.7), d = rand(17, 23);
    const x = camera.position.x - Math.sin(w) * d, z = camera.position.z - Math.cos(w) * d;
    if (Math.hypot(x - a.p.x, z - a.p.z) > a.r) return;
    const y = fx.floorUnder(_p.set(x, camera.position.y + 1, z), 5);
    if (y < -1e8) return;
    const actor = o.Z.bodies.create(Math.random() < 0.7 ? 0 : 1, Math.floor(rand(0, 4)));
    actor.loop(actor.has('Idle2') ? 'Idle2' : 'Idle1', 1, 0);
    figures.push({ actor, pos: new THREE.Vector3(x, y, z), yaw: w + Math.PI, t: rand(...FIGURE_S) });
  }
  function dropFigures() { for (const f of figures.splice(0)) f.actor.dispose(); }

  return {
    all,
    /** The bank round the camera, or null: { a, k (0..1 of its density) }. */
    get here() { return near; },
    welcome(list) { this.clear(); for (const e of list ?? []) set(e, true); },
    onEvent(ev) {
      if (ev.t !== 'ambush') return false;
      set(ev);
      return true;
    },
    clear() {
      dropFigures();
      all.clear();
      loop?.stop(0.3); weep?.stop(0.3);
      loop = weep = near = null;
      FOG.k16FogL.value.set(0, 0, 0, 0);
      FOG.k16FogLc.value.w = 0;
    },
    /** The engine of the own car misses now. */
    get chokes() { return choke; },
    /** The points for the maps. */
    marks: () => [...all.values()].filter((a) => a.phase !== 'end' && a.dense > 0.4).map((a) => ({ kind: 'fog', x: a.p.x, z: a.p.z })),
    update(dt) {
      clock += dt;
      choke = false;
      if (!all.size) return;
      near = null;
      let best = null, bd = Infinity;
      for (const [id, a] of all) {
        a.dense = THREE.MathUtils.clamp(a.dense + GROW[a.phase] * dt, 0, 1);
        if (a.left !== null) a.left = Math.max(0, a.left - dt);
        if (a.phase === 'end' && a.dense <= 0) { all.delete(id); continue; }
        const d = Math.hypot(camera.position.x - a.p.x, camera.position.z - a.p.z) - a.r;
        if (d < bd) { bd = d; best = a; }
      }
      const L = FOG.k16FogL.value, C = FOG.k16FogLc.value;
      if (!best) { this.clear(); return; }
      // the bank breathes; at night it is a pale grey, by day the colour of the sky
      const day = o.autumn.state().day ?? 1, k = best.dense * best.dense * (3 - 2 * best.dense);
      L.set(best.p.x, best.p.y, best.p.z, best.r * (1 + 0.03 * Math.sin(clock * 0.4)));
      _c.copy(scene.fog.color).lerp(new THREE.Color(0.32, 0.35, 0.37), 0.25 * day);
      // the own lamp lights the fog
      const pale = (o.lit() ? 2.6 : 1.7) * (1 - day);
      C.set(_c.r + 0.011 * pale, _c.g + 0.0122 * pale, _c.b + 0.0132 * pale, THICK * k);
      const nearK = THREE.MathUtils.clamp(-bd / 14 + 0.3, 0, 1) * k;
      if (nearK > 0.02) near = { a: best, k: nearK };

      if (near && !loop && audio.has('amb_fog_loop')) loop = audio.voice('amb_fog_loop', null, { loop: true, volume: 0.01 });
      if (loop) { loop.set(0.9 * nearK); if (!near) { loop.stop(2); loop = null; } }
      const lure = best.k === 3 && (best.phase === 'omen' || best.phase === 'howl' || (best.phase === 'fight' && o.Z.lured?.()));
      if (lure && !weep && audio.has('amb_lure_loop')) weep = audio.voice('amb_lure_loop', best.p.clone().setY(best.p.y + 1.3), { loop: true, fade: 1 });
      if (!lure && weep) { weep.stop(0.15); weep = null; }
      if (near && best.phase !== 'end' && o.me().seat) {
        chokeT -= dt;
        if (chokeT < 0) { chokeT = rand(2.5, 6); audio.play('amb_engine'); }
        choke = chokeT > 0 && chokeT < 0.45;
      }
      if (near && best.phase !== 'end') {
        if ((sounds -= dt) < 0) {
          sounds = rand(1.6, 4.2);
          const w = rand(0, 2 * Math.PI), d = rand(4, 15), name = ['amb_breath', 'amb_twig', 'amb_twig', 'amb_whisper'][Math.floor(rand(0, 4))];
          audio.play(name, _p.set(camera.position.x + Math.cos(w) * d, camera.position.y - 0.3, camera.position.z + Math.sin(w) * d).clone());
        }
        if ((wisps -= dt) < 0) {
          wisps = 0.12;
          const w = rand(0, 2 * Math.PI), d = rand(3, 13);
          _p.set(camera.position.x + Math.cos(w) * d, camera.position.y - rand(0.4, 1.3), camera.position.z + Math.sin(w) * d);
          fx.particles({ n: 1, p: _p, v: _v.set(rand(-0.4, 0.4), 0.03, rand(-0.4, 0.4)), tile: P.smokeBook, color: _c.getHex(), alpha: 0.13 * nearK, size: [2.2, 4.5], life: 5, drag: 0.1, spin: 0.1 });
        }
        if (best.phase === 'omen' && clock > nextFigure && best.dense > 0.55) { nextFigure = clock + rand(0.8, 2.4); figure(best); }
      }
      for (const f of [...figures]) {
        f.t -= dt;
        // near, or after a look: nobody was there
        if (f.t < 0 || !near || f.pos.distanceTo(camera.position) < FIGURE_NEAR) { f.actor.dispose(); figures.splice(figures.indexOf(f), 1); continue; }
        f.actor.update(dt, f.pos, f.yaw);
      }
    },
  };
}
