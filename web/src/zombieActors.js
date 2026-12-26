import * as THREE from 'three';
import { asset } from './assets.js';
import { loadModel } from './gltf.js';
import { BODY, makeRagdoll, rayCapsule, stepRagdoll } from './actors.js';
import { P, TILE } from './fx.js';
import { KINDS, LOST } from './zombieKinds.js';

// The bodies of the zombies: blender/build_zombies.py makes one file for each rig of zombies_meta.json (zombies_<rig>.glb: one skeleton, a
// mesh of 3 levels for each look, all clips) and zombies_gore.glb (torn parts). A zombie is one skinned mesh with one
// material: one draw call. The bones have the names of the player characters, so the hit capsules and the ragdoll of
// actors.js work here too.
//
// A torn limb: its bone shrinks to a point, the skin closes there, and a stump covers it. Wounds are spots in the space
// of the rest pose (`k16W`): the shader paints them, there is no texture for each body.

const LEVELS = [9, 24];             // m: from here the level 1, 2
const FAR = 220;                    // m: a body farther than this is not drawn (night, fog, 2 pixels)
const WOUNDS = 8;
const LIVE_RAGDOLLS = 6, CORPSES = 16, CORPSE_S = 40, SINK_S = 4;
const FADE = 0.22;
const UP = new THREE.Vector3(0, 1, 0);
const SMALL = new THREE.Vector3(0.001, 0.001, 0.001);
// The bone that goes with a lost part, the bone that carries the stump, its radius (m)
const CUTS = {
  [LOST.head]: ['head', 'neck_01', 0.062], [LOST.armL]: ['lowerarm_l', 'upperarm_l', 0.047], [LOST.armR]: ['lowerarm_r', 'upperarm_r', 0.047],
  [LOST.legL]: ['calf_l', 'thigh_l', 0.062], [LOST.legR]: ['calf_r', 'thigh_r', 0.062],
};
const GIB_OF = { [LOST.head]: 'gib_head', [LOST.armL]: 'gib_arm', [LOST.armR]: 'gib_arm', [LOST.legL]: 'gib_leg', [LOST.legR]: 'gib_leg' };

const _a = new THREE.Vector3(), _b = new THREE.Vector3(), _v = new THREE.Vector3(), _w = new THREE.Vector3();
const _m = new THREE.Matrix4(), _q = new THREE.Quaternion(), _sphere = new THREE.Sphere();

function zombieMaterial(src) {
  const m = src.clone();
  const u = { k16W: { value: Array.from({ length: WOUNDS }, () => new THREE.Vector4(0, 0, 0, 0)) } };
  m.userData.k16 = u;
  m.onBeforeCompile = (s) => {
    Object.assign(s.uniforms, u);
    s.vertexShader = 'varying vec3 vK16B;\n' + s.vertexShader.replace('#include <skinning_vertex>', '#include <skinning_vertex>\nvK16B = (bindMatrix * vec4(position, 1.0)).xyz;');
    s.fragmentShader = `varying vec3 vK16B;\nuniform vec4 k16W[${WOUNDS}];\n` + s.fragmentShader
      .replace('#include <map_fragment>', `#include <map_fragment>
        float k16wet = 0.0;
        for (int i = 0; i < ${WOUNDS}; i++) {
          if (k16W[i].w <= 0.0) continue;
          vec3 k16d = vK16B - k16W[i].xyz;
          float k16r = length(k16d) / k16W[i].w;
          k16r += 0.28 * sin(k16d.x * 190.0 + float(i)) * sin(k16d.y * 170.0) + 0.2 * sin(k16d.z * 230.0 + k16d.y * 90.0);
          // the blood runs down
          k16r = min(k16r, max(abs(k16d.x) * 5.0 / k16W[i].w, max(k16d.y, -k16d.y / 4.0) / k16W[i].w));
          float k16s = 1.0 - smoothstep(0.55, 1.0, k16r);
          diffuseColor.rgb = mix(diffuseColor.rgb, k16r < 0.3 ? vec3(0.012, 0.001, 0.001) : vec3(0.09, 0.006, 0.004), k16s);
          k16wet = max(k16wet, k16s);
        }`)
      .replace('#include <roughnessmap_fragment>', '#include <roughnessmap_fragment>\nroughnessFactor = mix(roughnessFactor, 0.22, k16wet);');
  };
  m.customProgramCacheKey = () => 'k16zombie';
  return m;
}

/**
 * @param {object} o
 * @param {object} o.loader   GLTFLoader of main.js
 * @param {(at: THREE.Vector3) => number} o.zoom   the zoom of the sight: the levels follow distance / zoom
 */
export function createZombieActors({ scene, camera, physics, fx, lights: light, loader, zoom }) {
  const rigs = {}, looks = [], byKind = {}, gore = {};
  let meta = null, ready = false, loading = null, shadows = false;
  const live = [], corpses = [], gibs = [], freeGibs = [];
  const frustum = new THREE.Frustum(), camPos = new THREE.Vector3();

  function takeRig(name, gltf) {
    const root = gltf.scene;
    root.updateMatrixWorld(true);
    const meshes = {};
    const list = [];
    root.traverse((o) => { if (o.isSkinnedMesh) list.push(o); });
    for (const o of list) {
      // gltfpack keeps the name of the node, which can be the group round the primitive
      const id = /^z_/.test(o.name) ? o.name : o.parent?.name ?? '';
      if (!/^z_/.test(id)) throw new Error(`zombies_${name}.glb: mesh ${o.name}`);
      const joints = o.skeleton.bones.map((b) => b.name);
      meshes[id] = { geo: o.geometry, mat: o.material, joints, inverses: o.skeleton.boneInverses, bind: o.bindMatrix.clone() };
    }
    for (const o of list) o.removeFromParent();
    const clips = {};
    for (const c of gltf.animations) {
      // `setLost` shrinks bones: no clip sets a scale
      c.tracks = c.tracks.filter((t) => !t.name.endsWith('.scale'));
      clips[c.name] = c;
    }
    for (const n of ['HitChest', 'HitHead']) if (clips[n]) {
      const upper = new Set();
      root.getObjectByName('spine_01').traverse((o) => upper.add(o.name));
      const c = clips[n].clone();
      c.tracks = c.tracks.filter((t) => upper.has(t.name.split('.')[0]) && t.name.endsWith('.quaternion'));
      clips[n] = THREE.AnimationUtils.makeClipAdditive(c);
    }
    rigs[name] = { root, meshes, clips };
  }

  function load() {
    return (loading ??= (async () => {
      meta = await fetch(asset('zombies_meta.json')).then((r) => r.json());
      const names = [...new Set(meta.looks.map((l) => l.rig))];
      const [g, ...files] = await Promise.all([loadModel(loader, 'zombies_gore.glb'), ...names.map((r) => loadModel(loader, `zombies_${r}.glb`))]);
      names.forEach((r, i) => takeRig(r, files[i]));
      g.scene.updateMatrixWorld(true);
      g.scene.traverse((o) => { if (o.isMesh) gore[/^(gib|stump)/.test(o.name) ? o.name : o.parent.name] = o; });
      for (const o of Object.values(gore)) light.patch(o.material);
      for (const l of meta.looks) {
        const mesh = rigs[l.rig].meshes[`z_${l.id}`];
        if (!mesh) throw new Error(`zombies_${l.rig}.glb: no z_${l.id}`);
        looks.push(l);
        for (const k of l.kinds) (byKind[k] ??= []).push(l);
      }
      for (const k of KINDS) if (!byKind[k.id]) throw new Error(`zombies_meta.json: no look for ${k.id}`);
      ready = true;
    })());
  }

  // ---------------------------------------------------------------- torn parts that fly
  function gib(name, at, v, size = 1) {
    const src = gore[name];
    if (!src) return;
    let g = freeGibs.pop();
    if (!g && gibs.length >= 48) { g = gibs.shift(); }
    if (!g) {
      g = { o: new THREE.Mesh(), v: new THREE.Vector3(), w: new THREE.Vector3(), t: 0, floor: 0, still: false };
      scene.add(g.o);
    }
    g.o.geometry = src.geometry;
    g.o.material = src.material;
    g.o.position.copy(at);
    g.o.quaternion.random();
    g.o.scale.setScalar(size);
    g.o.visible = true;
    g.o.receiveShadow = true;
    g.o.updateMatrixWorld(true);
    g.v.copy(v);
    g.w.randomDirection().multiplyScalar(4 + 8 * Math.random());
    g.t = 0;
    g.still = false;
    g.floor = fx.floorUnder(_v.copy(at).setY(at.y + 0.2), 12);
    gibs.push(g);
  }
  function moveGibs(dt) {
    for (let i = gibs.length - 1; i >= 0; i--) {
      const g = gibs[i];
      g.t += dt;
      if (g.t > 25) {
        g.o.visible = false;
        gibs.splice(i, 1);
        freeGibs.push(g);
        continue;
      }
      if (g.still) continue;
      g.v.y -= 9.81 * dt;
      g.o.position.addScaledVector(g.v, dt);
      const s = g.w.length();
      if (s > 0.01) g.o.quaternion.premultiply(_q.setFromAxisAngle(_v.copy(g.w).divideScalar(s), s * dt));
      if (g.o.position.y < g.floor + 0.05 && g.v.y < 0) {
        g.o.position.y = g.floor + 0.05;
        if (g.v.y < -1.5) fx.decal(_v.copy(g.o.position).setY(g.floor), UP, Math.random() < 0.5 ? TILE.bloodA : TILE.bloodB, 0.25 + 0.3 * Math.random());
        g.v.set(g.v.x * 0.45, -g.v.y * 0.25, g.v.z * 0.45);
        g.w.multiplyScalar(0.4);
        if (g.v.lengthSq() < 0.15) g.still = true;
      }
      g.o.updateMatrixWorld(true);
    }
  }
  /** A body goes to pieces at `p`. */
  function burst(p, power = 1, big = false) {
    const floor = fx.floorUnder(p, 6);
    fx.particles({ n: 26, p, jitter: 0.3, spread: 3 * power, tile: P.smoke, color: 0x5a0808, alpha: 0.75, size: [0.25, 1.3], life: 0.8, drag: 3 });
    fx.particles({ n: 70, p, jitter: 0.3, dir: UP, cone: 1.4, speed: [2, 7 * power], tile: P.drop, color: 0x4a0707, size: 0.022, life: 2, gravity: 1, drag: 0.4, stretch: 0.02, floor, stain: true, hold: true });
    const names = ['gib_chunk_0', 'gib_chunk_1', 'gib_chunk_2', 'gib_chunk_3', 'gib_chunk_0', 'gib_rib', 'gib_arm', 'gib_leg'];
    for (const n of big ? [...names, ...names] : names) {
      _w.set(Math.random() - 0.5, 0.4 + Math.random() * 0.7, Math.random() - 0.5).normalize().multiplyScalar((3 + 4 * Math.random()) * power);
      gib(n, _b.copy(p).add(_v.randomDirection().multiplyScalar(0.25)), _w, big ? 1.5 : 1);
    }
    for (let i = 0; i < 6; i++) {
      const a = Math.random() * 2 * Math.PI, r = Math.random() * 1.8 * power;
      if (floor > -1e8) fx.decal(_v.set(p.x + Math.cos(a) * r, floor, p.z + Math.sin(a) * r), UP, i & 1 ? TILE.bloodA : TILE.bloodB, 0.6 + Math.random() * 0.9);
    }
  }

  class ZombieActor {
    constructor(k, v) {
      const kind = KINDS[k], list = byKind[kind.id], L = list[v % list.length], R = rigs[L.rig];
      this.k = k;
      this.kind = kind;
      this.look = L;
      this.meta = meta.clips[L.rig];
      this.clips = R.clips;
      this.group = new THREE.Group();
      this.root = R.root.clone(true);
      this.group.add(this.root);
      this.bones = {};
      this.root.traverse((o) => { if (o.isBone) this.bones[o.name] = o; });
      const skeletons = new Map();
      this.meshes = ['', '_1', '_2'].map((s) => {
        const src = R.meshes[`z_${L.id}${s}`];
        if (!src) return null;
        const id = src.joints.join();
        let sk = skeletons.get(id);
        if (!sk) skeletons.set(id, sk = new THREE.Skeleton(src.joints.map((n) => this.bones[n]), src.inverses));
        if (!this.mat) light.patch(this.mat = zombieMaterial(src.mat));
        const o = new THREE.SkinnedMesh(src.geo, this.mat);
        o.boundingSphere = new THREE.Sphere(new THREE.Vector3(0, L.h / 2, 0), L.h);
        o.receiveShadow = true;
        this.root.add(o);
        o.bind(sk, src.bind);
        o.visible = s === '';
        return o;
      });
      // bigger bodies than the player: wider capsules
      const s = L.h / 1.75, wide = Math.max(s, (L.r ?? 0.3) / 0.3);
      this.size = s;
      this.body = BODY.map((p) => ({ ...p, r: p.r * (p.part === 'pelvis' || p.part === 'chest' ? wide : s), mass: p.mass * s * s * s, len: p.len && p.len * s, ext: p.ext && p.ext * s }));
      this.mixer = new THREE.AnimationMixer(this.root);
      this.base = null;
      this.baseName = '';
      this.shot = null;             // the clip that plays once: { a, name, t, dur }
      this.vel = new THREE.Vector3();
      this.yaw = 0;
      this.lost = 0;
      this.alive = true;
      this.ragdoll = null;
      this.level = 0;
      this.skip = Math.random();    // s of animation that wait (far bodies move in steps)
      this.springs = new THREE.Vector3();
      this.springV = new THREE.Vector3();
      this.woundAt = 0;
      this.dead = 0;
      this.group.visible = false;
      scene.add(this.group);
    }

    has(name) { return !!this.clips[name]; }
    info(name) { return this.meta[name]; }

    /** The clip under the others; `rate` = its speed. */
    loop(name, rate = 1, fade = FADE) {
      if (name !== this.baseName) {
        const a = this.mixer.clipAction(this.clips[name]);
        a.reset().setEffectiveWeight(1).play();
        a.time = Math.random() * a.getClip().duration;
        if (this.base && fade > 0) a.crossFadeFrom(this.base, fade, false);
        else this.base?.stop();
        this.base = a;
        this.baseName = name;
      }
      this.base.timeScale = rate;
    }

    /** A clip once over the loop. `hold`: it stays at its last pose (the caller stops it). Returns its length in s. */
    play(name, { rate = 1, fade = 0.12, hold = false } = {}) {
      this.stop(fade);
      const c = this.clips[name];
      if (!c) return 0;
      const a = this.mixer.clipAction(c);
      a.setLoop(THREE.LoopOnce, 1);
      a.clampWhenFinished = true;
      a.reset().setEffectiveTimeScale(rate).setEffectiveWeight(1).play();
      if (fade > 0) a.fadeIn(fade);
      this.shot = { a, name, t: 0, dur: c.duration / rate, hold };
      this.base?.fadeOut(Math.max(fade, 0.01));
      return this.shot.dur;
    }
    stop(fade = 0.18) {
      if (!this.shot) return;
      this.shot.a.fadeOut(fade);
      this.shot = null;
      if (this.base) this.base.reset().setEffectiveWeight(1).fadeIn(fade).play();
    }

    update(dt, pos, yaw) {
      this.group.position.copy(pos);
      this.yaw = yaw;
      this.root.rotation.y = yaw + Math.PI;
      _sphere.center.copy(pos).y += this.look.h / 2;
      _sphere.radius = this.look.h * 0.85;
      const d = _sphere.center.distanceTo(camPos), near = d / zoom();
      const seen = near < FAR && (d < 14 || frustum.intersectsSphere(_sphere));
      this.group.visible = seen;
      if (this.shot) {
        this.shot.t += dt;
        if (this.shot.t >= this.shot.dur - 0.15 && !this.shot.hold) this.stop(0.2);
      }
      this.skip += dt;
      if (!seen) { if (this.skip > 0.5) this.animate(); return; }
      this.setLevel(near);
      if (this.skip < (near < 25 ? 0 : near < 60 ? 0.05 : 0.1)) return;
      this.animate();
    }
    animate() {
      const dt = this.skip;
      this.skip = 0;
      this.mixer.update(dt);
      // the flinch of a hit: the chest swings back
      if (this.springs.lengthSq() + this.springV.lengthSq() > 1e-5) {
        const h = Math.min(dt, 0.04);
        this.springV.addScaledVector(this.springs, -190 * h).multiplyScalar(Math.exp(-13 * h));
        this.springs.addScaledVector(this.springV, h);
        const s = this.springs.length();
        if (s > 1e-4) for (const n of ['spine_01', 'spine_03']) {
          const bone = this.bones[n];
          bone.parent.getWorldQuaternion(_q).invert();
          bone.quaternion.premultiply(_q.setFromAxisAngle(_v.copy(this.springs).divideScalar(s).applyQuaternion(_q), s * 0.5));
        }
      }
      this.group.updateMatrixWorld(true);
    }
    setLevel(d) {
      let n = d < LEVELS[0] ? 0 : d < LEVELS[1] ? 1 : 2;
      while (n > 0 && !this.meshes[n]) n--;
      for (let i = 0; i < 3; i++) if (this.meshes[i]) this.meshes[i].visible = i === n;
      this.level = n;
      this.meshes[n].castShadow = shadows && d < 28;
    }

    capsule(p, a, b) {
      const bones = this.bones;
      bones[p.a].getWorldPosition(a);
      if (p.from) {
        bones[p.from].getWorldPosition(b);
        b.subVectors(a, b).normalize().multiplyScalar(p.len).add(a);
      } else {
        bones[p.b].getWorldPosition(b);
        if (p.ext) b.add(_v.subVectors(b, a).normalize().multiplyScalar(p.ext));
      }
    }
    /** The nearest part on the ray: { dist, part, point } or null. */
    raycast(ray, far) {
      if (!this.alive || !this.group.visible && this.skip > 0.4) return null;
      _sphere.center.copy(this.group.position).y += this.look.h / 2;
      _sphere.radius = this.look.h;
      if (!ray.intersectsSphere(_sphere)) return null;
      let best = null;
      for (const p of this.body) {
        if (this.gone(p.part)) continue;
        this.capsule(p, _a, _b);
        const t = rayCapsule(ray, _a, _b, p.r);
        if (t >= 0 && t <= far && (!best || t < best.dist)) best = { dist: t, part: p.part, point: ray.at(t, new THREE.Vector3()) };
      }
      return best;
    }
    gone(part) {
      const l = this.lost;
      return !!l && ((part === 'head' && l & LOST.head) || (part === 'lowerarm_l' && l & LOST.armL) || (part === 'lowerarm_r' && l & LOST.armR)
        || (part === 'calf_l' && l & LOST.legL) || (part === 'calf_r' && l & LOST.legR));
    }

    /** A wound at the point `p` (world) of the body part `part`, `r` m wide. */
    wound(p, part, r = 0.05) {
      const mesh = this.meshes[0], P = this.body.find((x) => x.part === part) ?? this.body[1];
      const i = mesh.skeleton.bones.indexOf(this.bones[P.a]);
      if (i < 0) return;
      _m.multiplyMatrices(this.bones[P.a].matrixWorld, mesh.skeleton.boneInverses[i]).invert();
      _v.copy(p).applyMatrix4(_m);
      this.mat.userData.k16.k16W.value[this.woundAt++ % WOUNDS].set(_v.x, _v.y, _v.z, r * this.size);
    }
    /** The push of a hit from the direction `dir`. */
    flinch(part, dir, k = 1) {
      _v.crossVectors(UP, dir);
      if (_v.lengthSq() > 1e-6) this.springV.addScaledVector(_v.normalize(), 7 * k / this.size);
      const c = this.clips[part === 'head' ? 'HitHead' : 'HitChest'];
      if (!c || this.kind.boss) return;
      const a = this.mixer.clipAction(c);
      a.setLoop(THREE.LoopOnce, 1);
      a.blendMode = THREE.AdditiveAnimationBlendMode;
      a.reset().setEffectiveWeight(Math.min(1, 0.7 * k)).play();
    }

    /** The parts `bits` are gone. `fly`: they tear off now, with the push `dir` (else they were gone before). */
    setLost(bits, fly = false, dir = null) {
      for (const [b, [bone, holder, r]] of Object.entries(CUTS)) {
        const bit = +b;
        if (!(bits & bit) || this.lost & bit) continue;
        this.lost |= bit;
        const node = this.bones[bone];
        node.getWorldPosition(_a);
        const at = node.position.clone();
        node.scale.copy(SMALL);
        if (gore.stump) {
          const s = new THREE.Mesh(gore.stump.geometry, gore.stump.material);
          s.position.copy(at);
          s.quaternion.setFromUnitVectors(UP, at.normalize());
          s.scale.setScalar(r * this.size);
          this.bones[holder].add(s);
        }
        if (!fly) continue;
        _w.copy(dir ?? UP).multiplyScalar(2.5).add(_v.set(Math.random() - 0.5, 1.6 + Math.random() * 1.6, Math.random() - 0.5));
        gib(GIB_OF[bit], _a, _w, this.size);
        const floor = fx.floorUnder(_a);
        fx.particles({ n: 30, p: _a.clone(), dir: UP, cone: 0.7, speed: [1.5, 4.5], tile: P.drop, color: 0x4a0707, size: 0.016, life: 1.6, gravity: 1, drag: 0.3, stretch: 0.02, floor, stain: true, hold: true });
      }
      this.group.updateMatrixWorld(true);
    }

    /** `hit` = { part, dir, point, w } or { blast } (actors.js `makeRagdoll`). */
    die(hit = {}) {
      if (!this.alive) return;
      this.alive = false;
      this.mixer.stopAllAction();
      this.group.updateMatrixWorld(true);
      for (const o of this.meshes) if (o) o.frustumCulled = false;
      corpses.push(this);
      if (corpses.length > CORPSES) corpses[0].dead = Math.max(corpses[0].dead, CORPSE_S);
      if (!physics || _sphere.center.copy(this.group.position).distanceTo(camPos) > 110) return;
      physics.ensureStatic(this.bones.pelvis.getWorldPosition(_v), 4);
      this.ragdoll = makeRagdoll(this, physics, hit);
      live.push(this);
      // too many: the ones that lie already stop first; a fresh one never freezes in the air
      while (live.length > LIVE_RAGDOLLS && (live[0].ragdoll.t > 1.4 || live.length > 2 * LIVE_RAGDOLLS)) live[0].freeze();
    }
    freeze() {
      const r = this.ragdoll, i = live.indexOf(this);
      if (i >= 0) live.splice(i, 1);
      if (!r || r.frozen) return;
      for (const b of r.bodies) physics.remove(b);
      r.frozen = true;
    }
    /** After the death. False = the body is gone. */
    lie(dt) {
      this.dead += dt;
      const r = this.ragdoll;
      if (r && !r.frozen) {
        r.t += dt;
        stepRagdoll(physics, r, dt);
        if (r.t > 10 || (live.length > LIVE_RAGDOLLS && r.t > 1.8) || (r.t > 1.5 && r.bodies.every((b) => b.isSleeping()))) this.freeze();
      }
      const at = this.bones.pelvis.getWorldPosition(_v), d = at.distanceTo(camPos) / zoom();
      this.group.visible = d < FAR && (d < 8 || frustum.intersectsSphere(_sphere.set(at, 1.6 * this.size)));
      if (this.group.visible) this.setLevel(Math.max(d, 5));
      if (this.dead > CORPSE_S) {
        this.freeze();
        this.group.position.y -= dt * 0.12;
        this.group.updateMatrixWorld(true);
      }
      if (this.dead < CORPSE_S + SINK_S) return true;
      this.dispose();
      return false;
    }
    headAt(out) { return this.bones.head.getWorldPosition(out); }
    chestAt(out) { return this.bones.spine_03.getWorldPosition(out); }
    dispose() {
      this.freeze();
      const i = corpses.indexOf(this);
      if (i >= 0) corpses.splice(i, 1);
      this.mixer.stopAllAction();
      this.mixer.uncacheRoot(this.root);
      scene.remove(this.group);
      this.mat.dispose();
      for (const s of new Set(this.meshes.filter(Boolean).map((o) => o.skeleton))) s.dispose();
    }
  }

  return {
    load,
    get ready() { return ready; },
    create: (k, v) => new ZombieActor(k, v),
    burst,
    gib,
    /** Once a frame, before the bodies. */
    begin(dt) {
      camPos.copy(camera.position);
      frustum.setFromProjectionMatrix(_m.multiplyMatrices(camera.projectionMatrix, camera.matrixWorldInverse));
      moveGibs(dt);
      for (let i = corpses.length - 1; i >= 0; i--) corpses[i].lie(dt);
    },
    clear() {
      for (const c of [...corpses]) c.dispose();
      for (const g of gibs.splice(0)) { g.o.visible = false; freeGibs.push(g); }
    },
    setShadows(on) { shadows = on; },
    /** One body of each look and the torn parts, for the shader queue (main.js `prepareRest`). */
    samples() {
      const g = new THREE.Group();
      const A = new ZombieActor(0, 0);
      scene.remove(A.group);
      A.group.visible = true;
      for (const o of A.meshes) if (o) { o.castShadow = true; o.visible = true; }
      g.add(A.group);
      for (const o of Object.values(gore)) g.add(new THREE.Mesh(o.geometry, o.material));
      return g;
    },
    stats: () => ({ corpses: corpses.length, ragdolls: live.length, gibs: gibs.length, looks: looks.length }),
  };
}
