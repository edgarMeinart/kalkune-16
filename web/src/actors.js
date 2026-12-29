import * as THREE from 'three';
import * as SkeletonUtils from 'three/addons/utils/SkeletonUtils.js';
import { asset } from './assets.js';
import { loadModel } from './gltf.js';
import { sampleOf } from './shaderQueue.js';
import { GUNS, GUN, HELD, C4, defaultMods, effective, isHeld } from './arsenal.js';
import { createAttachments, findNode, setLegs } from './attachments.js';
import { RAW, CAPS, capLevels, withIndex, setLevel, positionsOf, valuesOf, decodeLevels, lookLevelsAsync } from './lod.js';

// Characters: MPFB2 humans (CC0) in 12 looks, animated by retargeted Quaternius mocap (CC0), built by
// blender/build_chars.py and build_elders.py (chars_m.glb, chars_f.glb, chars_meta.json). Weapons come from weapons.glb
// and arsenal.glb (blender/build_props.py), their numbers from arsenal.json, their modules from attachments.js.
//
// One clone of a body file per remote player (`Actor`): the look selects the visible clothes, a vertex attribute
// (`_FEATURE_ID_0`, bit = look) hides the skin under them. Hits paint wounds into a per-actor canvas that the materials blend
// over their colour map, springs on the bones make the body flinch, and a kill turns the body into a Rapier ragdoll.
// The local player sees the first-person arms of its body file (`createFirstPerson`: the meshes FP_MESHES, hands and
// jacket sleeves skinned to the same bones), drawn by a second camera on its own layer.

const HELD_IDS = HELD.map((w) => GUNS[w].id);
const FP_BIT = 1 << 15;
const FP_MESHES = new Set(['fp_skin', 'fp_sleeve']);      // only the first-person view shows them
const LOOPS = ['Idle', 'Walk', 'Jog', 'Sprint', 'CrouchIdle', 'CrouchWalk', 'Jump', 'Sit', 'Drive', 'ProneIdle', 'ProneCrawl'];
// The clips of tools/build_anims.mjs (anims_m.glb, anims_f.glb) that also run under the weapon pose of the upper body.
const SILLS = ['Sill0', 'Sill1', 'Sill2', 'Sill3', 'Sill4', 'Sill5'];      // the heights: `sills` of anims_meta.json
const MORE = ['SwimIdle', ...SILLS, 'StepL', 'StepR', 'JumpStart', 'JumpLand', 'TurnL', 'TurnR'];
/** The actions that a client tells the others (`act {a}`: the index): a clip once, over the pose of the moment. */
// (from `Pin0` on: the throw of a grenade, `throwAct`)
export const ACTS = ['Vault', 'Use', 'Take', 'Pin0', 'Pin1', 'Pin2', 'Over', 'Under', 'Unpin'];
/** The action `name` of ACTS on `actor`. */
export function doAct(actor, name) {
  if (name.startsWith('Pin')) actor.throwStart(+name[3]);
  else if (name === 'Unpin') actor.throwCancel();
  else if (name === 'Over' || name === 'Under') actor.throwRelease(name === 'Under');
  else actor.playAct(name);
}
const LOWER_BONES = /^(pelvis|thigh_[lr]|calf_[lr]|foot_[lr]|ball_[lr]|Root)$/;
const SPINE = ['spine_01', 'spine_02', 'spine_03'];
const UP = new THREE.Vector3(0, 1, 0);
const FAR = 90, NEAR_ANIM = 30;
const SHADOW_NEAR = 12;     // nearer than this a character is drawn also behind the camera: its shadow is in the view
const SHADOW_LAYER = 3;     // the body that casts the shadow of the own player: only the shadow cameras see it (lights.js)
const HAIR = /^(eye|short|ponytail|bob|long|braid|afro)/;      // the meshes of the eyes and of the hair
const isSkin = (name) => name === 'body' || name.startsWith('skin_');
// The meshes that a look shows: its clothes and hair, with the shared body or (`own`: the old people) a skin and eyes of its own.
const lookMeshes = (L) => new Set([...(L.own ? [] : ['body', 'eyes', 'eyebrows', 'eyelashes']), ...L.meshes]);

// The triangles of `g` that the mask `hide` leaves: the fragment shader drops a triangle with a hidden vertex
// (`int(k16mask + 0.5)`: the same rounding here).
function visibleIndex(g, hide) {
  const mask = g.attributes.k16mask, index = g.index.array;
  if (!mask) return index;
  const out = new index.constructor(index.length);
  let n = 0;
  for (let i = 0; i < index.length; i += 3) {
    const a = index[i], b = index[i + 1], c = index[i + 2];
    if ((Math.round(mask.getX(a)) | Math.round(mask.getX(b)) | Math.round(mask.getX(c))) & hide) continue;
    out[n++] = a; out[n++] = b; out[n++] = c;
  }
  return n === index.length ? index : out.slice(0, n);
}

// Hit capsules: from the head of bone `a` to the head of bone `b` (or `ext` metres past it along a→b), radius `r`.
// `head` runs 0.22 m from the head bone in the direction neck → head.
export const BODY = [
  { part: 'pelvis', a: 'pelvis', b: 'spine_01', r: 0.15, mass: 12 },
  { part: 'chest', a: 'spine_02', b: 'neck_01', r: 0.17, mass: 22 },
  { part: 'head', a: 'head', from: 'neck_01', len: 0.22, r: 0.10, mass: 5 },
  { part: 'upperarm_l', a: 'upperarm_l', b: 'lowerarm_l', r: 0.055, mass: 2.2 },
  { part: 'upperarm_r', a: 'upperarm_r', b: 'lowerarm_r', r: 0.055, mass: 2.2 },
  { part: 'lowerarm_l', a: 'lowerarm_l', b: 'hand_l', ext: 0.08, r: 0.045, mass: 1.6 },
  { part: 'lowerarm_r', a: 'lowerarm_r', b: 'hand_r', ext: 0.08, r: 0.045, mass: 1.6 },
  { part: 'thigh_l', a: 'thigh_l', b: 'calf_l', r: 0.085, mass: 8.5 },
  { part: 'thigh_r', a: 'thigh_r', b: 'calf_r', r: 0.085, mass: 8.5 },
  { part: 'calf_l', a: 'calf_l', b: 'foot_l', r: 0.06, mass: 4.5 },
  { part: 'calf_r', a: 'calf_r', b: 'foot_r', r: 0.06, mass: 4.5 },
];
const PLAYER = BODY;
const PART_INDEX = Object.fromEntries(BODY.map((b, i) => [b.part, i]));
// ragdoll: the body that moves each bone (fingers and toes keep their local pose)
const BONE_BODY = {
  pelvis: 'pelvis', spine_01: 'pelvis', spine_02: 'chest', spine_03: 'chest', clavicle_l: 'chest', clavicle_r: 'chest',
  neck_01: 'head', head: 'head',
  upperarm_l: 'upperarm_l', upperarm_r: 'upperarm_r', lowerarm_l: 'lowerarm_l', lowerarm_r: 'lowerarm_r', hand_l: 'lowerarm_l', hand_r: 'lowerarm_r',
  thigh_l: 'thigh_l', thigh_r: 'thigh_r', calf_l: 'calf_l', calf_r: 'calf_r', foot_l: 'calf_l', foot_r: 'calf_r', ball_l: 'calf_l', ball_r: 'calf_r',
};
// [parent body, child body, joint bone, kind, limit of each angular axis of a ball joint (rad, from the death pose)]
const JOINTS = [
  ['pelvis', 'chest', 'spine_02', 'ball', 0.5], ['chest', 'head', 'neck_01', 'ball', 0.6],
  ['chest', 'upperarm_l', 'upperarm_l', 'ball', 1.5], ['chest', 'upperarm_r', 'upperarm_r', 'ball', 1.5],
  ['pelvis', 'thigh_l', 'thigh_l', 'ball', 1.2], ['pelvis', 'thigh_r', 'thigh_r', 'ball', 1.2],
  ['upperarm_l', 'lowerarm_l', 'lowerarm_l', 'elbow'], ['upperarm_r', 'lowerarm_r', 'lowerarm_r', 'elbow'],
  ['thigh_l', 'calf_l', 'calf_l', 'knee'], ['thigh_r', 'calf_r', 'calf_r', 'knee'],
];

// Flinch spread over the bones per hit part.
const FLINCH = {
  chest: [['spine_01', 0.3], ['spine_02', 0.4], ['spine_03', 0.3]],
  head: [['neck_01', 0.4 * 1.6], ['head', 0.6 * 1.6]],
  pelvis: [['pelvis', 0.5], ['spine_01', 0.3]],
};
const SPRING_K = 220, SPRING_C = 16;

const _v = new THREE.Vector3(), _w = new THREE.Vector3(), _a = new THREE.Vector3(), _b = new THREE.Vector3();
const _c = new THREE.Vector3(), _q = new THREE.Quaternion(), _q2 = new THREE.Quaternion(), _m = new THREE.Matrix4();
const _m2 = new THREE.Matrix4(), _s = new THREE.Vector3(), _sphere = new THREE.Sphere(), _box = new THREE.Box3();
const _e = new THREE.Euler(), _q3 = new THREE.Quaternion(), _hipPos = new THREE.Vector3();

// The sight line of each weapon (`sights` in loadActors), in the space of the weapon root (three axes, metres), from
// the empties of weapons.glb: x, y = the line through the sights along -Z (empty `sight`); eye = z of the eye on it
// (empty `eye`); lens = the eye lens of a scope (empty `lens`: x, y, z, extra r). `fit` of attachments.js gives the line
// of the sight that is on the weapon in the hand.
const LEGS_TIME = 0.25;                 // s: the legs of a bipod open or fold
const CROUCH_UP = 0.45;                 // rad: the chest of a crouched player who throws a grenade
const PRONE_TIME = 0.25;                // s: the upper body goes into the prone aim pose
const CARRY_TIME = 0.22;                // s: the gun goes down for a sprint, or up
const AIR_MIN = 0.07;                   // s: shorter than this is a step of a stair
const TURN_AT = 0.95, TURN_MAX = 1.4;   // rad: the look against the feet that starts a turn on the spot; at most
const TURN_CLIP = 0.6, TURN_TIME = 0.5; // s: the length of TurnL and TurnR; of one turn in the game
const SILL_USUAL = 0.9;                 // m: the sill of a player whose window is not known
const SWIM_STROKE = 1.5;                // m/s of the clip SwimFwd at its own speed
const SWIM_HIPS = 1.06, SWIM_UP = 0.34; // m: the hips in SwimFwd; the body higher, so that it lies at the surface
const wrap = (a) => a - 2 * Math.PI * Math.round(a / (2 * Math.PI)), frac = (x) => x - Math.floor(x);
const over = (k) => (k > 0.9999 ? 1e4 : k / (1 - k));      // the mixer weight for the part `k` of the pose
const HOLD_MAX = 4, HOLD_TIRED = 3;     // s: breath held at most; s of heavier sway after it

const THROW_CLIPS = ['ThrowReady', 'ThrowOver', 'ThrowUnder'];      // each also with `Low`: of a player who lies

// ---------------------------------------------------------------- materials
const ACTOR_VERTEX = `
attribute float k16mask;
uniform int k16Hide;
varying float vK16Hide;
varying vec2 vK16Uv;
`;
const ACTOR_FRAGMENT = `
uniform sampler2D k16Wound;
varying float vK16Hide;
varying vec2 vK16Uv;
`;

const clearPixel = new THREE.DataTexture(new Uint8Array([0, 0, 0, 0]), 1, 1);
clearPixel.needsUpdate = true;

const SOFT = /hair|eyebrow|eyelash|ponytail|bob0|short0|long0|braid|afro/i;      // the soft materials (hair cards)
let hairA2C = false;
function setHair(m, a2c) {
  m.alphaToCoverage = a2c;
  m.transparent = !a2c;
  m.depthWrite = a2c;
  m.alphaTest = a2c ? 0 : 0.02;
  m.needsUpdate = true;
}

/** Reads the character and weapon files (main.js: at the start of the loading). `loader`: gltf.js. */
export function fetchActorFiles(loader) {
  return Promise.all([
    ...['chars_m.glb', 'chars_f.glb', 'weapons.glb', 'arsenal.glb', 'attachments.glb'].map((n) => loadModel(loader, n)),
    fetch(asset('chars_meta.json')).then((r) => r.json()),
    new THREE.ImageLoader().loadAsync(asset('fx/decals.png')),
    fetch(asset('weapon_anims.json')).then((r) => (r.ok ? r.json() : {})),
    ...['anims_m.glb', 'anims_f.glb'].map((n) => loadModel(loader, n)),
    fetch(asset('anims_meta.json')).then((r) => r.json()),
  ]);
}

// The one-shot clips of a weapon (fire, reload, draw) over the base pose of the upper body: the clip comes in over
// FADE_IN s and goes out over FADE_OUT s before its end; the base pose gets the rest of the weight.
const FADE_IN = 0.06, FADE_OUT = 0.15;
// the names of the moving parts of the weapon in hand (setPartNames): the part tracks of all weapons use them
const PART = { mag: 'k16_mag', bolt: 'k16_bolt', cover: 'k16_cover' };

/**
 * The first-person clips of one weapon on one body: { arms, parts, duration, loop, events } for each clip.
 * `arms`: the bone tracks of the clip FP_<w>_<name> of the body file; `parts`: the tracks of the magazine, the bolt and the feed cover
 * (weapon_anims.json, the same for all bodies).
 */
function weaponClips(clips, id, anims, body) {
  const A = anims[id];
  if (!A) return null;
  const out = {};
  for (const [name, c] of Object.entries(A.clips)) {
    const arms = clips[`FP_${id}_${name}`];
    if (!arms) throw new Error(`body file: no clip FP_${id}_${name}`);
    const tracks = [];
    for (const part of ['mag', 'bolt', 'cover']) {
      if (!c[part]) continue;
      const n = c[part].p.length / 3, times = new Float32Array(n);
      for (let i = 0; i < n; i++) times[i] = i / A.fps;
      tracks.push(new THREE.VectorKeyframeTrack(`${PART[part]}.position`, times, c[part].p),
        new THREE.QuaternionKeyframeTrack(`${PART[part]}.quaternion`, times, c[part].q));
    }
    out[name] = { arms, parts: tracks.length ? new THREE.AnimationClip(`${id}_${name}_parts`, c.duration, tracks) : null,
      duration: c.duration, loop: c.loop, events: c.events ?? [], W: c.W?.[body] ?? null, fps: A.fps };
  }
  return out;
}

/** Names the moving parts of a weapon in hand for the part tracks (`role` extras of weapons.glb). */
function setPartNames(w) {
  w.traverse((o) => { if (PART[o.userData.role]) o.name = PART[o.userData.role]; });
}

/**
 * The upper body of one character: a base action (the idle clip of the weapon, or its still aim pose) and at most one
 * one-shot clip over it. `onEvent(name)` gets the events of the clip (mag_out, mag_in, bolt, round_in, …) as they pass.
 */
class Overlay {
  constructor(mixer) {
    this.mixer = mixer;
    this.set = null;
    this.shot = null;       // { arms, parts, clip, t, dur, armWeight, fadeIn, w }
    this.onEvent = null;
    this.held = null;       // { obj, hand, root, pos, quat, moved }: the weapon in hand (bind)
    this.partClips = new Set();     // the part clips that have actions in the mixer (bind)
  }

  /** The weapon in hand `obj` (a child of the bone `hand`) and the character root `root`, at rest. */
  bind(obj, hand, root) {
    // The mixer keeps the binding of a part track (k16_mag.position) to the node that it found first: the part of the
    // weapon in hand before. A new weapon needs new bindings.
    if (obj !== this.held?.obj) {
      for (const clip of this.partClips) this.mixer.uncacheClip(clip);
      this.partClips.clear();
    }
    this.held = obj ? { obj, hand, root, pos: obj.position.clone(), quat: obj.quaternion.clone(), moved: false } : null;
  }

  /**
   * After the mixer: a clip in which the right hand leaves the grip (the bolt of a rifle) moves the weapon by its own
   * track W (the weapon root in the frame of the character root), not with the hand.
   */
  place() {
    const s = this.shot, b = this.held;
    if (!b) return;
    const W = s?.prone && s.p > 0.5 ? s.clip.proneW : s?.clip.W;
    if (!W) {
      if (b.moved) {
        b.obj.position.copy(b.pos);
        b.obj.quaternion.copy(b.quat);
        b.moved = false;
      }
      return;
    }
    const n = W.p.length / 3, f = Math.min(n - 1, s.arms.time * s.clip.fps), i = Math.min(n - 2, Math.floor(f)), k = f - i;
    _ovP.fromArray(W.p, i * 3).lerp(_ovV.fromArray(W.p, i * 3 + 3), k);
    _ovQ.fromArray(W.q, i * 4).slerp(_ovR.fromArray(W.q, i * 4 + 4), k);
    b.root.updateMatrixWorld(true);
    _ovM.compose(_ovP, _ovQ, _ovS.set(1, 1, 1));
    _ovM2.copy(b.hand.matrixWorld).invert().multiply(b.root.matrixWorld).multiply(_ovM);
    _ovM2.decompose(_ovP, _ovQ, _ovS);
    b.obj.position.lerpVectors(b.pos, _ovP, s.w);
    b.obj.quaternion.slerpQuaternions(b.quat, _ovQ, s.w);
    b.moved = true;
  }

  /** The clips of the weapon in hand (weaponClips), or null. Stops a running clip. */
  use(set) {
    this.stop();
    this.set = set;
  }

  has(name) { return !!this.set?.[name]; }

  /**
   * Plays clip `name` once in `dur` s (default: its own length). False when the weapon has no such clip.
   * `fadeIn` = 0: the clip has its full weight from the first frame (the draw of a new weapon: a blend with the base
   * pose swings the weapon through the view). `lying`: with the clip of a player who lies, if there is one (`step`).
   */
  play(name, dur = 0, armWeight = 1, fadeIn = FADE_IN, lying = false) {
    const c = this.set?.[name];
    if (!c) return false;
    this.stop();
    const scale = dur > 0 ? c.duration / dur : 1;
    const start = (clip) => {
      const a = this.mixer.clipAction(clip);
      a.setLoop(THREE.LoopOnce, 1);
      a.clampWhenFinished = true;
      a.timeScale = scale;
      a.reset().setEffectiveWeight(0).play();
      return a;
    };
    if (c.parts) this.partClips.add(c.parts);
    this.shot = { arms: start(c.arms), parts: c.parts ? start(c.parts) : null, clip: c, t: 0, dur: c.duration / scale, armWeight, fadeIn, w: 0, prone: lying && c.prone ? start(c.prone) : null, p: 0 };
    return true;
  }

  stop() {
    const s = this.shot;
    if (!s) return;
    s.arms.stop();
    s.prone?.stop();
    if (s.parts) {
      s.parts.stop();
      // the parts stay where the clip left them: put them back to rest
      for (const t of s.clip.parts.tracks) {
        const node = this.mixer.getRoot().getObjectByName(t.name.split('.')[0]);
        if (node) t.name.endsWith('position') ? node.position.set(0, 0, 0) : node.quaternion.identity();
      }
    }
    this.shot = null;
  }

  /**
   * Before the mixer update: the weight of the clip (0 without one) for the base actions; fires the events that the
   * clip passes in `dt`. `armWeight` = a scale of the arm motion now (the sights: less). `p` = how much the player lies
   * (0..1): the clip for it takes this part; without one the arms belong to an upright chest, and only the parts of the
   * weapon move.
   */
  step(dt, armWeight = 1, p = 0) {
    const s = this.shot;
    if (!s) return 0;
    const t0 = s.t;
    s.t += dt;
    if (this.onEvent) for (const [at, name] of s.clip.events) {
      const k = at * (s.dur / s.clip.duration);
      if (k > t0 && k <= s.t) this.onEvent(name);
    }
    if (s.t >= s.dur) {
      this.stop();
      return 0;
    }
    const w = Math.max(0, Math.min(1, s.fadeIn > 0 ? s.t / s.fadeIn : 1, (s.dur - s.t) / FADE_OUT)) * s.armWeight * armWeight * (s.prone ? 1 : 1 - p);
    s.arms.setEffectiveWeight(s.prone ? w * (1 - p) : w);
    s.prone?.setEffectiveWeight(w * p);
    s.p = p;
    if (s.parts) s.parts.setEffectiveWeight(1);
    s.w = w;
    return w;
  }
}
const _ovP = new THREE.Vector3(), _ovV = new THREE.Vector3(), _ovS = new THREE.Vector3(), _ovQ = new THREE.Quaternion();
const _ovR = new THREE.Quaternion(), _ovM = new THREE.Matrix4(), _ovM2 = new THREE.Matrix4();

/** A clone of a character material with the clothing mask and the wound overlay. */
function actorMaterial(src, hide) {
  const m = src.clone();
  const u = { k16Hide: { value: hide }, k16Wound: { value: clearPixel } };
  m.userData.k16 = u;
  // hair cards: soft strands need blending (an alpha test leaves a bald, speckled scalp); no depth write, drawn last.
  // With the 4 × MSAA of the view (option `aa`): alpha-to-coverage, no sorting (setHairCoverage).
  if (SOFT.test(src.name)) {
    m.userData.hair = true;
    m.side = THREE.DoubleSide;
    setHair(m, hairA2C);
  }
  m.onBeforeCompile = (s) => {
    Object.assign(s.uniforms, u);
    s.vertexShader = ACTOR_VERTEX + s.vertexShader.replace('#include <uv_vertex>',
      '#include <uv_vertex>\nvK16Uv = uv;\nvK16Hide = (int(k16mask + 0.5) & k16Hide) != 0 ? 1.0 : 0.0;');
    s.fragmentShader = ACTOR_FRAGMENT + s.fragmentShader
      .replace('#include <clipping_planes_fragment>', '#include <clipping_planes_fragment>\nif (vK16Hide > 0.001) discard;\nvec4 k16wd = texture2D(k16Wound, vK16Uv);')
      .replace('#include <map_fragment>', '#include <map_fragment>\ndiffuseColor.rgb = mix(diffuseColor.rgb, k16wd.rgb, k16wd.a);')
      .replace('#include <roughnessmap_fragment>', '#include <roughnessmap_fragment>\nroughnessFactor = mix(roughnessFactor, 0.3, k16wd.a * 0.8);');
  };
  m.customProgramCacheKey = () => 'k16actor';
  return m;
}

// ---------------------------------------------------------------- loading
export async function loadActors({ scene, camera, physics, fx, fpLayer, scope, light, lods, files }) {
  const [m, f, wf, af, tf, meta, decals, anims, moreM, moreF, more] = await files;
  // chars_m.glb and chars_f.glb contain the same vest, eye and shoe maps: one GPU texture for each content
  const texKey = (t) => {
    const d = t.mipmaps?.[0]?.data;
    if (!d) return null;
    let h = 2166136261;
    for (let i = 0; i < d.length; i++) h = Math.imul(h ^ d[i], 16777619);
    return `${t.image.width}x${t.image.height}:${d.length}:${h >>> 0}`;
  };
  const seenTex = new Map();
  for (const s of [m.scene, f.scene]) s.traverse((o) => {
    if (!o.isMesh) return;
    for (const slot of ['map', 'normalMap', 'roughnessMap', 'metalnessMap', 'aoMap', 'emissiveMap']) {
      const t = o.material[slot], k = t && texKey(t);
      if (!k) continue;
      const first = seenTex.get(k);
      if (first && first !== t) { o.material[slot] = first; t.dispose(); } else seenTex.set(k, t);
    }
  });
  const lodJobs = [];      // the levels of detail (lodWorker.js): all made before loadActors returns

  // ---- body files: shared clips (full, lower body, additive hits) and the rest pose data
  const bodies = {};
  for (const [key, gltf, extra] of [['m', m, moreM], ['f', f, moreF]]) {
    const clips = {};
    for (const c of [...gltf.animations, ...extra.animations]) clips[c.name] = c;
    const lower = {}, hits = {};
    for (const name of [...LOOPS, ...MORE]) {
      const c = clips[name];
      if (!c) throw new Error(`chars_${key}.glb, anims_${key}.glb: no clip ${name}`);
      lower[name] = new THREE.AnimationClip(`${name}_lower`, c.duration, c.tracks.filter((t) => LOWER_BONES.test(t.name.split('.')[0])));
    }
    const upperNames = new Set();
    gltf.scene.getObjectByName('spine_01').traverse((o) => upperNames.add(o.name));
    for (const name of ['HitChest', 'HitHead']) {
      const c = clips[name].clone();
      c.tracks = c.tracks.filter((t) => upperNames.has(t.name.split('.')[0]) && t.name.endsWith('.quaternion'));
      hits[name] = THREE.AnimationUtils.makeClipAdditive(c);
    }
    gltf.scene.traverse((o) => {
      if (!o.isMesh) return;
      if (o.geometry.attributes._feature_id_0) o.geometry.setAttribute('k16mask', o.geometry.attributes._feature_id_0);
      // a mesh of 2 or more materials (the vest) is a group of primitives: gltfpack keeps the name of the node (the
      // group), not that of the mesh, so GLTFLoader names the primitives mesh_<n>. The part rules below use the name.
      const m = /^mesh_\d+(_\d+)?$/.exec(o.name);
      if (m && o.parent?.name && !o.parent.isBone) o.name = o.parent.name + (m[1] ?? '');
    });
    const fp = {};
    for (const id of HELD_IDS) {
      fp[id] = weaponClips(clips, id, anims, key);
      // a reload of a player who lies has a clip of its own
      for (const name of ['reload', 'reload_empty']) {
        const c = fp[id]?.[name];
        if (c) Object.assign(c, { prone: clips[`Prone_${id}_${name}`] ?? null, proneW: more.prone[key][id]?.[name] ?? null });
      }
    }
    bodies[key] = { scene: gltf.scene, clips, lower, hits, fp, eye: new THREE.Vector3().fromArray(meta.eye[key]), aim: meta.aim?.[key] ?? {}, sitPelvis: {} };
  }

  // ---- weapons: one root per weapon, forward -Z, with `muzzle`, `grip_r`, `grip_l` empties
  // `sights`: the sight line of each weapon as built (attachments.js `fit` gives the line with its modules)
  const weapons = {}, sights = {};
  for (const id of [...HELD_IDS, 'pg7v']) {
    const name = id === 'pg7v' ? 'pg7v' : `w_${id}`;
    const root = wf.scene.getObjectByName(name) ?? af.scene.getObjectByName(name);
    if (!root) throw new Error(`weapons.glb, arsenal.glb: no ${name}`);
    root.removeFromParent();
    root.position.set(0, 0, 0);
    root.quaternion.identity();
    root.updateMatrixWorld(true);
    // A clone keeps the mesh of the file until `lods.add`: the first-person weapon has the mesh of the file.
    root.traverse((o) => {
      if (!o.isMesh) return;
      // the baked colour map has all colours: vertex colours of a source model tint it again and need shader programs
      // of their own
      for (const name of Object.keys(o.geometry.attributes)) if (name.startsWith('color')) o.geometry.deleteAttribute(name);
      o.material.vertexColors = false;
      o.castShadow = false;
      o.receiveShadow = true;
      lodJobs.push(capLevels(o.geometry, CAPS.hard));
    });
    weapons[id] = root;
    if (id === 'pg7v') continue;
    // the sight line from the empties of the file (root at rest: local = weapon space)
    const sight = findNode(root, 'sight'), eye = findNode(root, 'eye'), lens = findNode(root, 'lens');
    if (!sight || !eye) throw new Error(`${name} has no sight or eye`);
    const S = sights[id] = { x: sight.position.x, y: sight.position.y, eye: eye.position.z, sway: GUN[id].sway };
    if (lens) S.lens = { x: lens.position.x, y: lens.position.y, z: lensFront(root, lens.position, lens.userData.r), r: lens.userData.r };
  }
  const modules = createAttachments(tf, light);
  for (const root of Object.values(modules.models)) {
    root.traverse((o) => { if (o.isMesh) lodJobs.push(capLevels(o.geometry, CAPS.hard)); });
    light.patchTree(root);
  }
  const vest = m.scene.getObjectByName('vest_item');
  if (vest) {
    vest.removeFromParent();
    vest.traverse((o) => { if (o.isMesh) lodJobs.push(capLevels(o.geometry, CAPS.hard)); });
  }
  // the light of the lamps (lights.js) on the weapons and the vest; the bodies get it with their material clones
  for (const w of Object.values(weapons)) light.patchTree(w);
  if (vest) light.patchTree(vest);

  // first-person muzzle flash: side flames along the barrel (particles tiles 8..11) and a front star (tiles 12..15) of
  // fx/particles.png (4 x 4 tiles, blender/build_fx.py). Each shot shows a random variant of each.
  const particleTex = new THREE.TextureLoader().load(asset('fx/particles.png'));
  particleTex.colorSpace = THREE.SRGBColorSpace;
  const tileMat = (tile) => {
    const map = particleTex.clone();      // the clones share one image: one upload
    map.repeat.set(1 / 4, 1 / 4);
    map.offset.set((tile % 4) / 4, 1 - (Math.floor(tile / 4) + 1) / 4);
    // colour 2: the flame is brighter than white in the HDR view
    return new THREE.MeshBasicMaterial({ map, color: new THREE.Color(2, 2, 2), transparent: true, blending: THREE.AdditiveBlending, depthWrite: false, side: THREE.DoubleSide, toneMapped: false });
  };
  const flashMats = { side: [8, 9, 10, 11].map(tileMat), front: [12, 13, 14, 15].map(tileMat) };
  /** `L` = the length of the flame (m). */
  function makeFlash(L) {
    const g = new THREE.Group();
    // two crossed side planes along the barrel (-Z), and a star facing the shooter
    const plane = new THREE.PlaneGeometry(L * 0.5, L);
    const uv = plane.attributes.uv;
    for (let i = 0; i < uv.count; i++) uv.setXY(i, uv.getY(i), uv.getX(i));      // the flame of the atlas lies along u: turn it along the barrel
    plane.rotateX(-Math.PI / 2).translate(0, 0, -L / 2);
    const sides = [0, Math.PI / 2].map((rz) => {
      const side = new THREE.Mesh(plane, flashMats.side[0]);
      side.rotation.z = rz;
      g.add(side);
      return side;
    });
    const s = Math.max(0.12, L * 0.6);
    const front = new THREE.Mesh(new THREE.PlaneGeometry(s, s), flashMats.front[0]);
    g.add(front);
    // a new variant after a pause: the draw of this frame keeps the material of its render list, the next shot has
    // the new one
    let last = 0;
    sides[0].onBeforeRender = () => {
      const now = performance.now();
      if (now - last > 80) {
        const pick = (a) => a[Math.floor(Math.random() * a.length)];
        sides[0].material = pick(flashMats.side);
        sides[1].material = pick(flashMats.side);
        front.material = pick(flashMats.front);
      }
      last = now;
    };
    g.visible = false;
    return g;
  }

  const looks = meta.looks;
  const clipSpeed = (name, body) => more.speeds[name]?.[body] ?? meta.clips[name][body] ?? meta.clips[name].speed;
  // graphics option: the characters of the other players and their guns cast shadows (the own arms never do)
  let castShadows = false;
  let charge = null;          // the model of the charge (setCharge)
  let grenades = null;        // the models of the grenades: f1, rgd5, rdg2 (setGrenades)
  const all = new Set();      // living Actor objects
  const setCast = (root, on) => root.traverse((o) => { if (o.isMesh) o.castShadow = on; });
  const lookGeo = new Map();  // mask (bit of the look, or with the bit of the first person) -> mesh of a file -> its levels (first person: its geometry)
  // The levels of the meshes of look `look` (in lodWorker.js). Level 0: without the triangles that the mask hides (the
  // fragment shader drops a triangle with a hidden vertex: no change of the picture). Levels 1 and 2: also without
  // the skin and the cloth under cloth (also under a second layer of the same mesh), then fewer triangles with a
  // fixed edge. The vest is on or off, and the hair has holes in its texture: they are not a cover, and nothing is
  // cut under them. All meshes of a body file have one frame (the same bind matrix).
  async function lookLevels(look) {
    const L = looks[look], hide = 1 << look, src = bodies[L.body].scene;
    const keep = lookMeshes(L);
    const parts = [];
    src.traverse((o) => {
      if (!o.isMesh) return;
      const name = o.name.replace(/_\d+$/, '');
      if (!keep.has(name) && name !== 'vest') return;
      const g = o.geometry, mat = o.material, hair = HAIR.test(name), layer = !hair && name !== 'vest';
      // the cover rule on the material of actorMaterial: SOFT makes it transparent with an alpha test
      const cover = layer && !isSkin(name) && !SOFT.test(mat.name) && !mat.transparent && !mat.alphaTest;
      if (!g.boundingBox) g.computeBoundingBox();
      if (!g.boundingSphere) g.computeBoundingSphere();
      parts.push({ g, msg: { key: g.uuid, p: positionsOf(g), rp: layer ? valuesOf(g.attributes.position) : null, rn: layer ? valuesOf(g.attributes.normal) : null,
        index: visibleIndex(g, hide), cover, layer, hair, caps: hair ? CAPS.hair : CAPS.body } });
    });
    const { parts: res } = await lookLevelsAsync(parts.map((x) => x.msg));
    const table = new Map();
    res.forEach((r, i) => table.set(r.key, decodeLevels(parts[i].g, parts[i].msg.index, r.levels)));
    lookGeo.set(hide, table);
  }
  let frustum = new THREE.Frustum(), camPos = new THREE.Vector3();

  /** A skinned clone of the body of `look`; `hide` = mask bits that discard vertices. */
  function build(look, hide, firstPerson) {
    const L = looks[look] ?? looks[0];
    const B = bodies[L.body];
    const root = SkeletonUtils.clone(B.scene);
    const keep = lookMeshes(L);
    const meshes = [];
    const vestMeshes = [];
    const used = [];        // the meshes that this look can show
    const drop = [];        // the first-person arms of a body seen from outside
    root.traverse((o) => {
      if (!o.isMesh) return;
      const name = o.name.replace(/_\d+$/, '');
      const isVest = name === 'vest';
      if (!firstPerson && FP_MESHES.has(name)) { drop.push(o); return; }
      const shown = firstPerson ? FP_MESHES.has(name) : keep.has(name) || isVest;
      o.visible = shown;
      if (isVest) { vestMeshes.push(o); o.visible = false; }
      o.material = actorMaterial(o.material, hide);
      if (shown) used.push({ o, name });
      light.patch(o.material);
      if (o.material.transparent) o.renderOrder = 1;
      o.castShadow = !firstPerson && castShadows;
      o.receiveShadow = true;
      o.frustumCulled = !firstPerson;      // the static sphere below is the cull volume
      // static raycast bounds in actor space: the skinned vertices stay within them in every pose
      o.boundingSphere = new THREE.Sphere(new THREE.Vector3(0, 0.9, 0), 1.6);
      o.boundingBox = null;
      o.userData.kind = isVest ? 'vest' : isSkin(name) ? 'skin' : HAIR.test(name) ? 'hair' : 'cloth';
      meshes.push(o);
    });
    for (const o of drop) o.removeFromParent();
    // One skeleton for all skinned meshes of this clone: three.js updates and uploads each skeleton in each render. The
    // meshes of a body file share the bind matrix and the joints (build_chars.py); a mesh that does not keeps its own.
    let shared = null;
    for (const o of meshes) {
      if (!o.isSkinnedMesh) continue;
      if (!shared) { shared = o; continue; }
      const a = o.skeleton, b = shared.skeleton;
      if (a === b || a.bones.length !== b.bones.length || !o.bindMatrix.equals(shared.bindMatrix)) continue;
      let same = true;
      for (let i = 0; i < a.bones.length && same; i++) same = a.bones[i] === b.bones[i] && a.boneInverses[i].equals(b.boneInverses[i]);
      if (!same) continue;
      a.dispose();
      o.bind(b, o.bindMatrix);
    }
    if (!RAW) {
      let table = lookGeo.get(hide);
      if (!table) {
        // first person: only without the triangles that the mask hides (the other looks: lookLevels at the loading)
        if (!firstPerson) throw new Error(`look ${look}: no levels`);
        table = new Map(used.map(({ o }) => [o.geometry.uuid, [withIndex(o.geometry, visibleIndex(o.geometry, hide))]]));
        lookGeo.set(hide, table);
      }
      for (const { o } of used) o.geometry = table.get(o.geometry.uuid)[0];
    }
    const bones = {};
    root.traverse((o) => { if (o.isBone) bones[o.name] = o; });
    return { root, meshes, vestMeshes, bones, B, L };
  }

  /** A clone of the model of gun `n` with the modules `mods`: { obj, S } (S: attachments.js `fit`). */
  function fitted(n, mods = defaultMods(n)) {
    const id = GUNS[n].id, obj = weapons[id].clone();
    return { obj, S: modules.fit(obj, n, mods, sights[id]) };
  }

  function attachWeapon(bones, B, n, mods, target) {
    const id = GUNS[n].id, { obj: w, S } = fitted(n, mods);
    const hand = bones.hand_r;
    const aim = B.aim[id];
    target.updateMatrixWorld(true);
    if (aim) {
      // weapon root in actor space (aim pose) relative to the hand
      _m.compose(_a.fromArray(aim.pos), _q.fromArray(aim.quat), _s.set(1, 1, 1));
      _m2.copy(target.matrixWorld).invert().multiply(hand.matrixWorld).invert().multiply(_m);
      _m2.decompose(w.position, w.quaternion, w.scale);
    } else {
      const grip = findNode(w, 'grip_r');
      _m.copy(grip.matrix).invert();
      _m.decompose(w.position, w.quaternion, w.scale);
    }
    hand.add(w);
    return { obj: w, S };
  }
  /** The legs of the bipod of the weapon in hand `S` open (`open`) or fold: `t` = 0 .. 1 now; returns the new t. */
  function moveLegs(S, t, open, dt) {
    const to = Math.max(0, Math.min(1, t + (open ? dt : -dt) / LEGS_TIME));
    if (to !== t) setLegs(S.legs, to);
    return to;
  }

  // ---------------------------------------------------------------- remote player
  class Actor {
    /** `shadowOnly` = the body of the own player: no camera draws it, it only casts a shadow. */
    constructor(look, shadowOnly = false) {
      this.look = looks[look] ? look : 0;
      this.shadowOnly = shadowOnly;
      const b = build(this.look, 1 << this.look, false);
      Object.assign(this, b);
      if (shadowOnly) for (const o of this.meshes) o.layers.set(SHADOW_LAYER);
      this.group = new THREE.Group();
      this.group.add(this.root);
      this.group.visible = false;
      scene.add(this.group);
      // the shadow body of the own player: always the middle level
      if (shadowOnly) setLevel(this.group, 1);
      else lods.add(this.group, this.bones.pelvis);
      all.add(this);
      this.mixer = new THREE.AnimationMixer(this.root);
      this.over = new Overlay(this.mixer);
      this.over.onEvent = (name) => {
        if (name === 'round_in' || name === 'mag_in') this.setRound(true);
        this.onEvent?.(name);
      };
      /** `onEvent(name)`: an event of a clip passed (mag_out, mag_in, bolt, round_in; game.js sets it). */
      this.onEvent = null;
      this.base = null;
      this.baseName = '';
      this.aim = null;                // the upper body: the idle clip or the aim pose of the weapon
      this.proneAim = null;           // the still aim pose of a player who lies
      this.proneT = 0;                // 0 = upright .. 1 = lies
      this.weapon = null;             // the id of the gun
      this.weaponKey = '';            // the gun and its modules
      this.weaponObj = null;
      this.S = null;                  // the places of the weapon (attachments.js `fit`)
      this.legsT = 0;
      this.still = 0;                 // s without a move (the bipod opens)
      this.armored = false;
      this.alive = true;
      this.held = null;               // the charge (C4) in the right hand: { obj, arm (the clip of the arm) }
      this.heldK = 0;                 // 0 .. 1: the arm holds it up
      this.heldAway = 0;              // s: the hand is empty (the charge is on the wall)
      this.throwing = null;           // a grenade in the left hand (throwStart)
      /** `onThrow(kind, p)`: the grenade leaves the hand at the world point `p`. */
      this.onThrow = null;
      this.sill = null;               // the second clip of the pose at a sill (setSill)
      this.sillK = 0;                 // its part
      this.springs = new Map();       // bone -> { ax, w }
      this.posed = new Map();         // bone -> its animated rotation before postPose
      this.saved = new Map();         // bone -> the quaternion object that `posed` reuses
      this.wounds = new Map();        // mesh -> canvas record
      this.ragdoll = null;
      this.dropped = null;
      this.animClock = 0;
      this.offset = 0;                // pelvis turn toward a sideways move
      this.twist = 0;                 // the part of it that the spine turns back to `yaw`
      this.planted = null;            // the yaw of the feet of a player who stands (null: he moves)
      this.turning = null;            // { t, side, done }: a turn on the spot
      this.acts = [];                 // clips that play once over the pose (playAct)
      this.carry = null;              // the arms of a sprint with the weapon
      this.carryT = 0;                // 0 = the gun is up .. 1 = carried in a sprint
      this.busy = 0;                  // s: he shoots or reloads, no carry
      this.airT = 0;                  // s in the air
      this.fall = 0;                  // the largest speed down of this fall (m/s)
      this.lay = null;                // the last `prone`
      this.peek = 0;                  // the look round a corner: -1 = left .. 1 = right
      this.wet = 0;                   // 0 = upright .. 1 = swims along (the body lies in the water)
      this.tilt = 0;                  // the angle of a dive
      this.seated = false;            // the last update had `st.seat`
      this.yaw = 0;
      this.pitch = 0;
      this.vel = new THREE.Vector3();
      this.setBase('Idle', 1);
      this.mixer.update(0);
    }

    /** `full` = the whole body from the clip, also with a weapon (the driver, a dead passenger). */
    setBase(name, scale, full = false) {
      const armed = !!this.weapon && !full;
      const key = `${name}|${armed}`;
      if (key !== this.baseName) {
        const clip = armed ? this.B.lower[name] : this.B.clips[name];
        const next = this.mixer.clipAction(clip);
        next.reset().setEffectiveWeight(1).play();
        if (this.base) this.base.crossFadeTo(next, 0.2, false);
        this.base = next;
        this.baseName = key;
      }
      this.base.timeScale = scale;
    }

    setArmor(on) {
      this.armored = on;
      for (const o of this.vestMeshes) o.visible = on;
    }

    /** `w` = the number of a gun that the arms hold, or anything else for empty hands; `mods` = its modules. */
    setWeapon(w, mods = undefined) {
      const id = isHeld(w) ? GUNS[w].id : null, key = id ? `${id}|${mods?.join() ?? ''}` : w === C4 ? 'c4' : '';
      if (key === this.weaponKey) return;
      this.weaponKey = key;
      this.unpose();
      this.dropHeld();
      this.endThrow();
      this.over.use(null);
      if (this.weaponObj) this.weaponObj.removeFromParent();
      this.weaponObj = this.S = null;
      this.legsT = this.carryT = 0;
      const had = this.weapon;
      this.acts.length = 0;
      if (this.aim) this.aim.fadeOut(0.15);
      this.carry = null;
      this.aim = this.proneAim = null;
      this.weapon = id;
      this.quiet = id ? !effective(w, mods).flash : false;
      this.baseName = '';
      if (key === 'c4') this.takeHeld();
      if (id) {
        const clip = this.B.clips[`Aim_${id}`];
        this.aim = this.mixer.clipAction(clip);
        this.aim.reset().setEffectiveWeight(1).play();
        // the hand reaches the grip in the aim pose over the first idle frame (the pose the build aimed in)
        this.mixer.stopAllAction();
        this.aim.play();
        this.mixer.clipAction(this.B.lower.Idle).reset().play();
        this.mixer.update(0);
        const { obj, S } = attachWeapon(this.bones, this.B, w, mods, this.root);
        this.weaponObj = obj;
        this.S = S;
        setPartNames(this.weaponObj);
        setCast(this.weaponObj, castShadows);
        if (this.shadowOnly) this.weaponObj.traverse((o) => o.layers.set(SHADOW_LAYER));
        this.mixer.stopAllAction();
        // the base of the upper body: the idle clip of the weapon (it starts in the aim pose), else the still aim pose
        const set = this.B.fp[id];
        this.over.use(set);
        this.over.bind(this.weaponObj, this.bones.hand_r, this.root);
        if (set?.idle) this.aim = this.mixer.clipAction(set.idle.arms);
        this.aim.reset().setEffectiveWeight(1).play();
        this.proneAim = this.mixer.clipAction(this.B.clips[`AimProne_${id}`]).reset().setEffectiveWeight(0).play();
        const carry = this.B.clips[`Carry_${id}`];
        if (carry) {
          this.carry = this.mixer.clipAction(carry).reset().setEffectiveWeight(0).play();
          this.carry.timeScale = 0;      // its time is the time of the sprint
        }
        this.base = null;
        if (had && had !== id) this.over.play('draw', 0, 1, 0);
      }
      this.setBase('Idle', 1);
      if (!this.shadowOnly) lods.add(this.group, this.bones.pelvis);
      else if (this.weaponObj) setLevel(this.weaponObj, 1);
    }

    /** The charge on the open palm of the right hand. */
    takeHeld() {
      if (!charge) return;
      const obj = charge.clone(), at = more.charge[this.L.body];
      obj.position.fromArray(at.p);
      obj.quaternion.fromArray(at.q);
      setCast(obj, castShadows);
      if (this.shadowOnly) obj.traverse((o) => o.layers.set(SHADOW_LAYER));
      this.bones.hand_r.add(obj);
      this.held = { obj, arm: this.mixer.clipAction(this.B.clips.HoldC4).reset().setEffectiveWeight(0).play() };
      this.heldK = this.heldAway = 0;
    }

    dropHeld() {
      if (!this.held) return;
      this.held.obj.removeFromParent();
      this.held.arm.stop();
      this.held = null;
    }

    /** The hand puts the charge on a wall. */
    plant() {
      if (!this.held) return;
      this.playAct('PlantC4', { fadeIn: 0.1, fadeOut: 0.2 });
      this.heldAway = 0.9;
      this.heldT = 0.5;      // s: until then the charge is still in the hand
    }

    /** `on`: the arm holds the charge up (not in water, on a ladder, on the floor, in a car). */
    stepHeld(dt, on) {
      if (!this.held) return;
      this.heldT = Math.max(0, (this.heldT ?? 0) - dt);
      this.heldAway = Math.max(0, this.heldAway - dt);
      this.heldK = THREE.MathUtils.clamp(this.heldK + (on ? dt : -dt) / 0.2, 0, 1);
      this.held.obj.visible = this.heldK > 0 && (this.heldAway === 0 || this.heldT > 0);
      this.held.arm.setEffectiveWeight(over(0.999 * this.heldK * this.heldK * (3 - 2 * this.heldK)));
    }

    // ---- a grenade
    /** The left hand takes grenade `kind` (0 F-1, 1 RGD-5, 2 RDG-2b), pulls the pin and waits behind the ear. */
    throwStart(kind) {
      const src = grenades?.[kind];
      if (!src || !this.alive || this.seated) return;
      this.endThrow();
      const at = more.throw[this.L.body].hold[kind === 2 ? 'stick' : 'egg'], obj = src.obj.clone();
      obj.position.fromArray(at.p);
      obj.quaternion.fromArray(at.q).multiply(_q.setFromAxisAngle(UP, src.turn));
      obj.visible = false;
      setCast(obj, castShadows);
      if (this.shadowOnly) obj.traverse((o) => o.layers.set(SHADOW_LAYER));
      this.bones.hand_l.add(obj);
      const pin = obj.getObjectByName(src.pin);
      const acts = THROW_CLIPS.map((n) => [n, `${n}Low`].map((c) => {
        const a = this.mixer.clipAction(this.B.clips[c]).reset().setEffectiveWeight(0).play();
        a.timeScale = 0;      // stepThrow sets its time
        return a;
      }));
      this.throwing = { kind, obj, pin, acts, i: 0, t: 0, k: 0, want: null, low: this.crouched ? 1 : 0 };
    }

    /** The throw: over the arm, or `soft` from below. During the pin: when it is out. */
    throwRelease(soft = false) {
      if (this.throwing?.i === 0) this.throwing.want = soft ? 2 : 1;
    }

    /** The grenade goes back to the vest. */
    throwCancel() {
      const T = this.throwing;
      if (!T || T.out) return;
      T.out = true;
      T.obj.visible = false;
    }

    endThrow() {
      const T = this.throwing;
      if (!T) return;
      T.obj.removeFromParent();
      for (const a of T.acts.flat()) a.stop();
      this.throwing = null;
    }

    /** The clock of the throw (also of a player out of the view); the weights of its clips. */
    stepThrow(dt) {
      const T = this.throwing, M = more.throw;
      if (!T) return;
      // the others see a throw that is on its way at once: a late pin goes at twice its speed
      T.t += T.i === 0 && T.want !== null ? 2 * dt : dt;
      if (T.i === 0) {
        if (!T.out) T.obj.visible = T.t >= M.grab;
        if (T.pin && T.t >= M.pin) T.pin.visible = false;
        if (T.want !== null && T.t >= M.ready) { T.i = T.want; T.t = 0; }
      }
      const info = T.i === 0 ? null : T.i === 1 ? M.over : M.under;
      if (info && T.obj.visible && T.t >= info.release) {
        this.group.updateMatrixWorld(true);
        T.obj.getWorldPosition(_a);
        T.obj.visible = false;
        this.onThrow?.(T.kind, _a);
      }
      const dur = info ? info.dur : M.ready;
      if (T.out || (info && T.t > dur - 0.22)) T.k -= dt / 0.22;
      else T.k = Math.min(1, T.k + dt / 0.1);
      // the hips of a crouch lean ahead: the chest goes back up, else the gun in the one hand touches the ground
      T.low = THREE.MathUtils.clamp(T.low + (this.crouched && !this.lay ? dt : -dt) / 0.2, 0, 1);
      if (T.k <= 0 && (T.out || info)) { this.endThrow(); return; }
      const k = T.k * T.k * (3 - 2 * T.k), p = this.proneT * this.proneT * (3 - 2 * this.proneT);
      T.acts.forEach((two, i) => two.forEach((a, low) => {
        a.setEffectiveWeight(i === T.i ? over(k) * (low ? p : 1 - p) : 0);
        a.time = Math.min(1, T.t / dur) * a.getClip().duration;
      }));
    }

    /**
     * The legs at a sill `h` m above the feet (null: he is not at one): the base is the clip of the height below it;
     * returns its name. The clip of the height above it gets its part here.
     */
    setSill(dt, h) {
      let k = 0, name = null, next = null;
      if (h !== null) {
        const H = more.sills, x = THREE.MathUtils.clamp((h - H[0]) / (H[1] - H[0]), 0, H.length - 1), i = Math.min(H.length - 2, Math.floor(x));
        name = SILLS[i];
        next = SILLS[i + 1];
        k = x - i;
      }
      if (next && next !== this.sillName) {
        this.sill?.stop();
        this.sill = this.mixer.clipAction(this.B.lower[next]).reset().setEffectiveWeight(0).play();
        this.sillName = next;
        this.sillK = 0;
      }
      if (!this.sill) return name;
      this.sillK += THREE.MathUtils.clamp(k - this.sillK, -dt / 0.2, dt / 0.2);
      if (this.sillK <= 0 && !next) {
        this.sill.stop();
        this.sill = this.sillName = null;
      } else {
        this.sill.setEffectiveWeight(over(this.sillK));
        if (this.base) this.sill.time = this.base.time % this.sill.getClip().duration;
      }
      return name;
    }

    /**
     * Snapshot state: `pos` = feet, `vel` estimate (m/s), `yaw`, `pitch`, `crouched`, `prone`, `onFloor`.
     * In a car: `seat` = 'drive' | 'sit', `pos` = the seat H-point (world; the pelvis bone goes there), `quat` = the car
     * quaternion, `feet` = the 2 ankles on the floor of the car (world; the clips sit on a chair, higher than a car
     * seat), `relYaw` = the look yaw relative to the car (the upper body turns up to ±60°), `seatDead` = a dead
     * occupant (the 'Sit' pose of the whole body, the head down, no weapon; no ragdoll).
     * `ride` = { k, at, right }: he gets into the seat (k = 0 stands beside the door .. 1 sits; backward: gets out), `at`
     * = the world place of his feet at k = 0, `right` = by the right side of the car.
     * `mounted`: the gun lies on a sill `sill` m above the feet.
     * Thrown out of a car: `thrown` = { axis, k, h }: the body lies (k = 1; 0 = upright) head first along its flight,
     * turned about the horizontal `axis`, its middle `h` above the feet.
     * `swims`: he is in deep water. `ladder` = { yaw, h }: he is on a ladder; the yaw toward the rungs, the feet `h`
     * above its foot.
     */
    update(dt, st) {
      if (!this.alive) {
        this.updateRagdoll(dt);
        return;
      }
      this.group.position.copy(st.pos);
      this.yaw = st.yaw;
      this.pitch = st.seatDead ? 0 : st.pitch;
      if (st.vel) this.vel.copy(st.vel);
      this.crouched = st.crouched;
      // visibility: sphere around the pelvis in the view, not too far
      _sphere.center.copy(st.pos);
      if (!st.seat) _sphere.center.y += 0.9;
      _sphere.radius = 1.3;
      const dist = _sphere.center.distanceTo(camPos);
      this.group.visible = this.shadowOnly || (dist < FAR && (dist < SHADOW_NEAR || frustum.intersectsSphere(_sphere)));
      if (st.seat) this.updateSeated(dt, st, dist);
      else this.updateWalking(dt, st, dist);
    }

    /** The pose in a car seat (see `update`). */
    updateSeated(dt, st, dist) {
      this.seated = true;
      this.seatDead = !!st.seatDead;
      this.feet = st.feet;
      this.group.quaternion.copy(st.quat);
      const name = st.seat === 'drive' ? 'Drive' : 'Sit';
      this.setSill(dt, null);
      this.stepHeld(dt, false);
      this.endThrow();
      this.riding = !!st.ride;
      this.feetK = 1;
      if (st.ride) {
        this.updateRide(dt, st, dist, name);
        return;
      }
      // the driver holds the wheel, a dead occupant drops the weapon pose: the whole body from the clip
      const full = name === 'Drive' || this.seatDead || !this.weapon;
      if (this.weaponObj) this.weaponObj.visible = !full;
      this.offset = this.twist = this.seatDead ? 0 : THREE.MathUtils.clamp(st.relYaw ?? 0, -Math.PI / 3, Math.PI / 3);
      this.planted = this.turning = this.lay = null;
      this.carryT = this.wet = this.tilt = this.airT = this.fall = 0;
      this.stopActs();
      this.root.rotation.y = Math.PI;
      this.proneT = 0;
      this.root.position.copy(this.sitPelvis(name)).negate();
      this.setBase(name, 1, full);
      this.animate(dt, dist, full);
    }

    /** The way into the seat or out of it: the clip, and the root on the path that build_anims.mjs made for it. */
    updateRide(dt, st, dist, seat) {
      const { k, at, right } = st.ride, name = seat === 'Drive' ? 'CarDrive' : right ? 'CarSitR' : 'CarSitL';
      const P = more.car[this.L.body][name], n = P.length / 4 - 1, i = Math.min(n - 1, Math.floor(k * n)), f = k * n - i;
      const get = (c) => P[i * 4 + c] + (P[i * 4 + 4 + c] - P[i * 4 + c]) * f;
      const hips = this.sitPelvis(seat);
      if (this.weaponObj) this.weaponObj.visible = false;
      this.planted = this.turning = this.lay = null;
      this.offset = this.twist = this.carryT = this.wet = this.tilt = this.airT = this.fall = this.swing = this.proneT = 0;
      this.stopActs();
      this.pitch *= k;
      // beside the car he stands upright, in it he leans with it
      const q0 = _q.setFromAxisAngle(UP, Math.atan2(2 * (st.quat.w * st.quat.y + st.quat.x * st.quat.z), 1 - 2 * (st.quat.x * st.quat.x + st.quat.y * st.quat.y)));
      const start = _v.set(-P[0], P[1], -P[2]).sub(hips).applyQuaternion(q0).add(st.pos);
      const e = THREE.MathUtils.clamp(k / 0.75, 0, 1);
      this.group.position.addScaledVector(start.subVectors(at, start), 1 - e * e * (3 - 2 * e));
      this.group.quaternion.slerpQuaternions(q0, st.quat, k);
      this.root.position.set(-get(0), get(1), -get(2)).sub(hips);
      this.root.rotation.y = Math.PI + get(3);
      this.rideYaw = _e.setFromQuaternion(this.group.quaternion, 'YXZ').y + get(3);      // the way that the hips face
      this.feetK = THREE.MathUtils.smoothstep(k, 0.8, 1);
      this.setBase(name, 0, true);
      this.base.time = k * this.base.getClip().duration;
      this.animate(dt, dist, true);
    }

    /**
     * The pelvis bone of the first frame of seated clip `name` in the frame of `group` (root at the origin, turned by
     * π), from the tracks of the clip and the rest of the bones above it. One value for each body file.
     */
    sitPelvis(name) {
      const cache = this.B.sitPelvis;
      if (cache[name]) return cache[name];
      const clip = this.B.clips[name];
      const at = (node, prop, out) => {
        const t = clip.tracks.find((k) => k.name === `${node.name}.${prop}`);
        return t ? out.fromArray(t.values, 0) : out.copy(node[prop]);
      };
      const m = new THREE.Matrix4(), local = new THREE.Matrix4();
      for (let o = this.bones.pelvis; o && o !== this.root; o = o.parent) {
        local.compose(at(o, 'position', _a), at(o, 'quaternion', _q), at(o, 'scale', _s));
        m.premultiply(local);
      }
      m.premultiply(local.makeRotationY(Math.PI));
      return (cache[name] = new THREE.Vector3().setFromMatrixPosition(m));
    }

    /** Standing, walking, crouching, jumping (see `update`). */
    updateWalking(dt, st, dist) {
      if (this.seated) {
        this.seated = false;
        this.seatDead = false;
        this.group.quaternion.identity();
        this.root.position.set(0, 0, 0);
        // out of a car: the feet stand as the clip left them, `stand` turns them to the look
        if (this.riding) this.offset = wrap(st.yaw - this.rideYaw);
        this.riding = false;
      }
      if (st.thrown) {
        const { axis, k, h } = st.thrown;
        this.tossed = true;
        this.group.quaternion.setFromAxisAngle(axis, k * 1.5);
        this.group.position.y += 0.9 + k * (h - 0.9);
        this.group.position.sub(_v.set(0, 0.9, 0).applyQuaternion(this.group.quaternion));
      } else if (this.tossed) {
        this.tossed = false;
        this.group.quaternion.identity();
      }
      this.busy = Math.max(0, this.busy - dt);
      const aside = st.prone || st.thrown || st.swims || st.ladder ? 0 : st.peek ?? 0;
      this.peek += (aside - this.peek) * (1 - Math.exp(-11 * dt));
      if (Math.abs(this.peek) < 0.005) this.peek = 0;
      // locomotion
      const s = Math.hypot(st.vel.x, st.vel.z);
      const fx = -Math.sin(st.yaw), fz = -Math.cos(st.yaw);
      const fwd = st.vel.x * fx + st.vel.z * fz;
      const side = st.vel.x * -fz + st.vel.z * fx;       // + = to the right
      let name = 'Idle', scale = 1;
      const prone = !!st.prone, armed = !!this.weapon;
      const still = s < 0.3 && !prone && !st.thrown && !st.swims && !st.ladder && st.onFloor;
      let full = false;             // the whole body from the clip, the gun away
      let steps = false;            // a step aside: the hips stay on `yaw`
      if (this.lay !== null && this.lay !== prone && !st.thrown && !st.swims) this.playAct(prone ? 'LieDown' : 'GetUp', { fadeIn: 0.12, fadeOut: 0.18 });
      this.lay = prone;
      this.jump(dt, st, s, armed);
      this.proneT = Math.max(0, Math.min(1, this.proneT + (prone ? dt : -dt) / PRONE_TIME));
      // the legs of the bipod open by themselves when the player lies still or rests the gun on a sill
      this.still = (prone || st.mounted) && s < 0.2 ? this.still + dt : 0;
      if (this.S?.legs) this.legsT = moveLegs(this.S, this.legsT, this.still > LEGS_TIME, dt);
      if (st.ladder) {
        name = 'Climb';
        scale = 0;
        full = true;
      } else if (st.swims) {
        // along: the whole body lies in the water (a shot brings the gun up again)
        full = s >= 0.5 && fwd > -0.2 * s && !(armed && this.busy > 0);
        name = full ? 'SwimFwd' : 'SwimIdle';
        if (full) scale = THREE.MathUtils.clamp(Math.hypot(s, st.vel.y) / SWIM_STROKE, 0.7, 1.5);
      } else if (prone) {
        if (s >= 0.15) { name = 'ProneCrawl'; scale = THREE.MathUtils.clamp(s / clipSpeed('ProneCrawl', this.L.body), 0.4, 1.6); }
        else name = 'ProneIdle';
      } else if (st.crouched && !st.thrown) {
        if (s >= 0.3) { name = 'CrouchWalk'; scale = THREE.MathUtils.clamp(s / clipSpeed('CrouchWalk', this.L.body), 0.6, 1.6); }
        else name = 'CrouchIdle';
      } else if (st.thrown || this.airT > AIR_MIN) name = 'Jump';
      else if (st.mounted && s < 0.3 && armed) name = SILLS[0];
      else if (s >= 0.3 && s < 2.0 && Math.abs(side) > 1.4 * Math.abs(fwd)) {
        name = side > 0 ? 'StepR' : 'StepL';
        scale = THREE.MathUtils.clamp(s / clipSpeed(name, this.L.body), 0.6, 1.6);
        steps = true;
      } else if (s >= 0.3) {
        name = s < 2.0 ? 'Walk' : s < 3.6 ? 'Jog' : 'Sprint';
        scale = THREE.MathUtils.clamp(s / clipSpeed(name, this.L.body), 0.6, 1.6);
      }
      if (fwd < -0.3 * s && s >= 0.3 && !steps && !full) scale = -scale;
      // sideways: the hips turn toward the move (up to 60°), the spine keeps the upper body on `yaw`
      let target = 0;
      if (full && st.swims) target = Math.atan2(side, fwd);
      else if (s >= 0.3 && !prone && !steps && !st.ladder) {
        target = Math.atan2(side, Math.abs(fwd)) * (fwd < -0.3 * s ? -1 : 1);
        target = THREE.MathUtils.clamp(target, -Math.PI / 3, Math.PI / 3);
      }
      if (still) this.stand(dt, st.yaw, name === 'Idle');
      else {
        this.planted = this.turning = null;
        this.offset += (target - this.offset) * Math.min(1, dt * 8);
      }
      this.twist = full ? 0 : this.offset;
      this.root.rotation.y = st.yaw + Math.PI - this.offset;
      if (st.ladder) {
        // the face to the rungs; the head and the chest turn a little toward the look
        this.offset = wrap(st.yaw - st.ladder.yaw);
        this.root.rotation.y = st.ladder.yaw + Math.PI;
        this.twist = THREE.MathUtils.clamp(this.offset, -0.6, 0.6);
        this.pitch = THREE.MathUtils.clamp(this.pitch, -0.5, 0.5) * 0.6;
      }
      if (this.weaponObj) this.weaponObj.visible = !full;
      this.swimTilt(dt, st, full && st.swims, s);
      name = this.setSill(dt, name === SILLS[0] ? st.sill ?? SILL_USUAL : null) ?? name;
      this.stepHeld(dt, !st.swims && !st.ladder && !st.thrown && !prone);
      if (full || st.thrown) this.throwCancel();
      this.stepThrow(dt);
      this.setBase(name, scale, full);
      // the hands and the feet stay on the rungs: the time of the clip is the height
      if (st.ladder) this.base.time = frac(st.ladder.h / (2 * more.rung)) * this.base.getClip().duration;
      const carries = name === 'Sprint' && scale > 0 && this.carry && this.busy === 0 && !this.over.shot && !this.throwing;
      this.carryT = THREE.MathUtils.clamp(this.carryT + (carries ? dt : -dt) / CARRY_TIME, 0, 1);
      // an armed player who walks: the chest turns against the hips
      this.swing = armed && !full && (name === 'Walk' || name === 'Jog' || name === 'CrouchWalk') ? Math.min(1, s / 2) : 0;
      this.animate(dt, dist, full);
    }

    /** The jump: the push with the legs, and the legs that take the landing. */
    jump(dt, st, s, armed) {
      if (st.onFloor || st.thrown || st.swims || st.ladder || st.prone) {
        if (st.onFloor && !st.thrown && !st.swims && !st.ladder && !st.prone && this.airT > 0.25 && this.fall > 2) {
          const run = s > 1;
          this.playAct('JumpLand', { lower: armed, fadeIn: 0.05, fadeOut: run ? 0.25 : 0.4, dur: run ? 0.38 : 0, weight: THREE.MathUtils.clamp(this.fall / 6.5, 0.35, 1) * (run ? 0.7 : 1) });
        }
        this.airT = this.fall = 0;
        return;
      }
      const was = this.airT;
      this.airT += dt;
      this.fall = Math.max(this.fall, -st.vel.y);
      if (was <= AIR_MIN && this.airT > AIR_MIN && st.vel.y > 1.2 && !st.crouched) this.playAct('JumpStart', { lower: armed, fadeIn: 0.05, fadeOut: 0.2 });
    }

    /** The feet of a player who stands stay where they are; the hips follow the look by steps. `clip`: he stands upright. */
    stand(dt, yaw, clip) {
      this.planted ??= yaw - this.offset;
      let off = wrap(yaw - this.planted);
      if (!this.turning && Math.abs(off) > TURN_AT) {
        this.turning = { t: 0, side: Math.sign(off), done: 0 };
        if (clip) this.playAct(off > 0 ? 'TurnL' : 'TurnR', { lower: true, fadeIn: 0.08, fadeOut: 0.1, speed: TURN_CLIP / TURN_TIME });
      }
      const T = this.turning;
      if (T) {
        T.t += dt;
        const k = Math.min(1, T.t / TURN_TIME), e = k * k * (3 - 2 * k) * more.turn * Math.PI / 180;
        this.planted += T.side * (e - T.done);
        T.done = e;
        if (k === 1) this.turning = null;
        off = wrap(yaw - this.planted);
      }
      this.offset = THREE.MathUtils.clamp(off, -TURN_MAX, TURN_MAX);
      if (off !== this.offset) this.planted = yaw - this.offset;
    }

    /** `along`: he swims along, near the surface level, in a dive along his way. */
    swimTilt(dt, st, along, s) {
      this.wet += ((along ? 1 : 0) - this.wet) * Math.min(1, dt * 6);
      this.tilt += ((along ? THREE.MathUtils.clamp(Math.atan2(st.vel.y, s), -1.2, 1.2) : 0) - this.tilt) * Math.min(1, dt * 5);
      if (this.wet < 0.003) {
        if (this.root.position.y) {
          this.root.position.y = 0;
          this.group.quaternion.identity();
        }
        return;
      }
      this.root.position.y = SWIM_UP * this.wet;
      if (this.tossed) return;
      // turn about the hips
      this.group.quaternion.setFromAxisAngle(_v.set(-1, 0, 0).applyAxisAngle(UP, this.root.rotation.y), this.tilt);
      const hips = SWIM_HIPS + SWIM_UP;
      this.group.position.y += hips;
      this.group.position.sub(_v.set(0, hips, 0).applyQuaternion(this.group.quaternion));
    }

    /**
     * Plays the clip `name` once over the pose of the moment. `lower`: only the legs (the arms hold the gun); `dur` = 0:
     * the whole clip; `weight` = its part of the pose. A clip of the left arm goes along with a clip of the body.
     */
    playAct(name, { lower = false, fadeIn = 0.1, fadeOut = 0.2, dur = 0, weight = 1, speed = 1 } = {}) {
      if (!this.group.visible || !this.alive || this.seated) return;
      const clip = lower ? this.B.lower[name] : this.B.clips[name], arm = name === 'Use' || name === 'Take' || name === 'PlantC4';
      const action = this.mixer.clipAction(clip);
      for (const o of [...this.acts]) {
        if (o.action === action) this.acts.splice(this.acts.indexOf(o), 1);
        else if (o.arm === arm) Object.assign(o, { weight: o.k, fadeIn: 0, fadeOut: 0.1, dur: Math.min(o.dur, o.t + 0.1) });
      }
      action.setLoop(THREE.LoopOnce, 1);
      action.clampWhenFinished = true;
      action.reset().setEffectiveWeight(0).play();
      action.timeScale = speed;
      this.acts.push({ action, arm, t: 0, dur: dur || clip.duration / speed, fadeIn, fadeOut, weight, k: 0 });
    }

    stopActs() {
      for (const o of this.acts) o.action.stop();
      this.acts.length = 0;
    }

    /** The weights of the clips of playAct: the mixer divides by the sum, so a part `k` of the pose is k / (1 - k). */
    stepActs(dt) {
      for (let i = this.acts.length - 1; i >= 0; i--) {
        const o = this.acts[i];
        o.t += dt;
        if (o.t >= o.dur) {
          o.action.stop();
          this.acts.splice(i, 1);
          continue;
        }
        const k = Math.min(1, o.fadeIn ? o.t / o.fadeIn : 1, (o.dur - o.t) / o.fadeOut);
        o.k = o.weight * k * k * (3 - 2 * k);
        o.action.setEffectiveWeight(over(o.k));
      }
    }

    /** The mixer, the weapon clips and the post-pose turns of a visible actor. `full` = no upper-body weapon pose. */
    animate(dt, dist, full) {
      if (!this.group.visible) return;
      // far away: the animation at 15 Hz
      this.animClock += dt;
      if (dist > NEAR_ANIM && this.animClock < 1 / 15) return;
      const step = this.animClock;
      // undo the last post-pose turns: the mixer writes a bone only when its animated value changes (a still aim
      // pose never does), so without this the turns would add up every frame
      this.unpose();
      const p = this.proneT * this.proneT * (3 - 2 * this.proneT);
      const w = full ? 0 : this.over.step(step, 1, p);
      if (this.aim) this.aim.setEffectiveWeight(full ? 0 : (1 - w) * (1 - p));
      if (this.proneAim) this.proneAim.setEffectiveWeight(full ? 0 : (1 - w) * p);
      this.stepActs(step);
      if (this.carry) {
        const k = full ? 0 : this.carryT * this.carryT * (3 - 2 * this.carryT);
        this.carry.setEffectiveWeight(over(k));
        if (k > 0 && this.base) this.carry.time = this.base.time;
      }
      this.mixer.update(step);
      this.over.place();
      this.animClock = 0;
      this.postPose(step);
    }

    /** Puts back the animated rotations of the bones that postPose turned. */
    unpose() {
      for (const [bone, q] of this.posed) bone.quaternion.copy(q);
      this.posed.clear();
    }

    /** Turns a bone by a world rotation after the mixer; keeps its animated rotation for the next update. */
    turn(bone, q) {
      if (!this.posed.has(bone)) {
        let s = this.saved.get(bone);
        if (!s) this.saved.set(bone, s = new THREE.Quaternion());
        this.posed.set(bone, s.copy(bone.quaternion));
      }
      rotateBoneWorld(bone, q);
    }

    /** After the mixer: hip/spine turn, look pitch and the hit springs. */
    postPose(dt) {
      const bones = this.bones;
      // the right axis of the actor (faces +Z locally: right = -X)
      const right = _w.set(-1, 0, 0).applyQuaternion(worldQuat(this.root, _q2));
      // the up axis of the actor: the car can tilt
      const up = this.seated ? _up.copy(UP).applyQuaternion(this.group.quaternion) : UP;
      // the yaw turn, then the pitch turn of each spine bone: one world turn qPitch · qYaw
      const T = this.throwing, pitch = this.pitch * (1 - 0.5 * this.proneT) + (T ? CROUCH_UP * T.k * T.low : 0);
      for (const name of SPINE) this.turn(bones[name], _q.setFromAxisAngle(right, pitch / 3).multiply(_qy.setFromAxisAngle(up, this.twist / 3)));
      if (this.swing && !this.seated && this.base) {
        const a = this.base.time / this.base.getClip().duration * 2 * Math.PI, k = this.swing * (1 - this.carryT);
        this.turn(bones.spine_02, _q.setFromAxisAngle(up, 0.075 * k * Math.cos(a)).multiply(_qy.setFromAxisAngle(right, 0.02 * k * Math.cos(2 * a))));
      }
      this.turn(bones.head, _q.setFromAxisAngle(right, this.seatDead ? -1.2 : this.pitch * 0.3));
      if (this.peek && !this.seated) {
        // round a corner: the hips and the spine bend aside, the head stays more upright, the feet stay where they are
        const ahead = _ahead.crossVectors(UP, right), roll = (k) => _q.setFromAxisAngle(ahead, k * this.peek);
        this.group.updateMatrixWorld(true);
        for (const [i, side] of ['l', 'r'].entries()) _planted[i].setFromMatrixPosition(bones[`foot_${side}`].matrixWorld);
        this.turn(bones.pelvis, roll(0.16));
        for (const name of SPINE) this.turn(bones[name], roll(0.19));
        this.turn(bones.head, roll(-0.3));
        this.group.updateMatrixWorld(true);
        for (const [i, side] of ['l', 'r'].entries()) this.legTo(side, _planted[i]);
      }
      const n = Math.ceil(dt * 120), h = dt / n;
      for (const [bone, sp] of this.springs) {
        for (let i = 0; i < n; i++) {
          sp.w.addScaledVector(sp.ax, -SPRING_K * h).addScaledVector(sp.w, -SPRING_C * h);
          sp.ax.addScaledVector(sp.w, h);
        }
        if (sp.ax.lengthSq() < 1e-7 && sp.w.lengthSq() < 1e-5) { this.springs.delete(bone); continue; }
        const ang = sp.ax.length();
        this.turn(bone, _q.setFromAxisAngle(_v.copy(sp.ax).divideScalar(ang), ang));
      }
      if (this.seated && this.feetK > 0) {
        this.group.updateMatrixWorld(true);
        for (const [i, side] of ['l', 'r'].entries()) {
          this.legTo(side, _foot.setFromMatrixPosition(this.bones[`foot_${side}`].matrixWorld).lerp(this.feet[i], this.feetK));
        }
      }
      this.group.updateMatrixWorld(true);      // the only update: the capsules, the muzzle and the name tag read the bones
    }

    /** Bends the leg `side` so that its ankle comes to the world point `to`: the knee up, the foot keeps its angle. */
    legTo(side, to) {
      const thigh = this.bones[`thigh_${side}`], calf = this.bones[`calf_${side}`], foot = this.bones[`foot_${side}`];
      const hip = _hip.setFromMatrixPosition(thigh.matrixWorld), knee = _knee.setFromMatrixPosition(calf.matrixWorld);
      const shin = _shin.setFromMatrixPosition(foot.matrixWorld).sub(knee);
      knee.sub(hip);      // from here all points are relative to the hip
      const a = knee.length(), b = shin.length();
      const dir = _dir.subVectors(to, hip), d = THREE.MathUtils.clamp(dir.length(), Math.abs(a - b) + 0.01, a + b - 0.01);
      dir.normalize();
      const along = (a * a + d * d - b * b) / (2 * d);
      const pole = _pole.copy(UP).applyQuaternion(this.group.quaternion).addScaledVector(dir, -dir.dot(_pole)).normalize();
      const bent = pole.multiplyScalar(Math.sqrt(Math.max(0, a * a - along * along))).addScaledVector(dir, along);
      const q1 = _legQ1.setFromUnitVectors(knee.normalize(), _v.copy(bent).normalize());
      const q2 = _legQ2.setFromUnitVectors(shin.applyQuaternion(q1).normalize(), dir.multiplyScalar(d).sub(bent).normalize());
      this.turn(thigh, q1);
      this.turn(calf, q2);
      this.turn(foot, q2.multiply(q1).invert());
    }

    // ---- hits
    /** Nearest hit capsule on the ray: { dist, part, point } or null. */
    raycast(ray, far) {
      if (!this.alive) return null;
      // coarse: the pelvis is within 0.5 m of feet + 0.9 m in each pose (lying: 0.8 m), the capsules within 1.35 m of the pelvis
      _sphere.center.copy(this.group.position);
      _sphere.center.y += 0.9;
      _sphere.radius = 1.7;
      if (!ray.intersectsSphere(_sphere)) return null;
      this.group.updateMatrixWorld(true);       // the group too: its position changed in this frame
      const pelvis = this.bones.pelvis.getWorldPosition(_c);
      _sphere.set(pelvis, 1.35);
      if (!ray.intersectsSphere(_sphere)) return null;
      let best = null;
      for (const p of BODY) {
        this.capsule(p, _a, _b);
        const t = rayCapsule(ray, _a, _b, p.r);
        if (t >= 0 && t <= far && (!best || t < best.dist)) best = { dist: t, part: p.part, point: ray.at(t, new THREE.Vector3()) };
      }
      return best;
    }

    /** The body part nearest to a point (a hit the ray test missed by lag): { dist, part, point }. */
    nearestPart(p) {
      this.root.updateMatrixWorld(true);
      let best = null;
      const line = new THREE.Line3();
      for (const b of BODY) {
        this.capsule(b, line.start, line.end);
        const q = line.closestPointToPoint(p, true, new THREE.Vector3());
        const d = q.distanceTo(p) - b.r;
        if (!best || d < best.d) best = { d, part: b.part, point: q.add(_v.subVectors(p, q).setLength(b.r)) };
      }
      return { dist: 0, part: best.part, point: best.point };
    }

    /** Capsule ends of a body part in world space. */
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

    /** The visible skinned surface on the ray: { mesh, uv, face, point, kind } or null. */
    refine(ray, far) {
      const rc = new THREE.Raycaster(ray.origin, ray.direction, 0, far);
      const hits = rc.intersectObjects(this.meshes.filter((o) => o.visible && o.userData.kind !== 'hair'), false);
      const h = hits.find((x) => x.uv);
      return h ? { mesh: h.object, uv: h.uv, face: h.face, point: h.point, kind: h.object.userData.kind, distance: h.distance } : null;
    }

    /** Paints a wound (or a scuff on the vest) at a refined hit. */
    wound(hit) {
      const rec = this.woundCanvas(hit.mesh);
      const mpu = metresPerUv(hit.mesh, hit.face);
      const px = (m) => (m / mpu) * rec.size;
      const kind = hit.kind;
      // tiled UVs (vest webbing) repeat the canvas
      const frac = (x) => x - Math.floor(x);
      const w = { u: frac(hit.uv.x) * rec.size, v: frac(hit.uv.y) * rec.size, rot: Math.random() * Math.PI * 2, t0: performance.now() / 1000, kind, px };
      w.hole = px(kind === 'skin' ? 0.01 : kind === 'vest' ? 0.03 : 0.012);
      w.r0 = px(kind === 'skin' ? 0.025 : 0.03);
      w.r1 = px(kind === 'skin' ? 0.03 : kind === 'vest' ? 0.03 : 0.07);
      rec.list.push(w);
      if (rec.list.length > 24) rec.list.shift();
      this.lastWoundUv = [+hit.uv.x.toFixed(4), +hit.uv.y.toFixed(4)];
      rec.growing = 4;
      rec.next = 0;
      paintWounds(rec, decals);
    }

    woundCanvas(mesh) {
      let rec = this.wounds.get(mesh);
      if (!rec) {
        const size = 512;
        const canvas = document.createElement('canvas');
        canvas.width = canvas.height = size;
        const tex = new THREE.CanvasTexture(canvas);
        tex.flipY = false;
        tex.wrapS = tex.wrapT = THREE.RepeatWrapping;
        tex.colorSpace = THREE.SRGBColorSpace;
        rec = { canvas, g: canvas.getContext('2d'), tex, size, list: [], growing: 0, next: 0 };
        mesh.material.userData.k16.k16Wound.value = tex;
        this.wounds.set(mesh, rec);
      }
      return rec;
    }

    updateWounds() {
      const now = performance.now() / 1000;
      for (const rec of this.wounds.values()) {
        if (!rec.growing) continue;
        const age = now - rec.list[rec.list.length - 1].t0;
        if (age < rec.next) continue;
        rec.next = Math.floor(age) + 1;
        if (age > 4) rec.growing = 0;
        paintWounds(rec, decals);
      }
    }

    clearWounds() {
      for (const [mesh, rec] of this.wounds) {
        mesh.material.userData.k16.k16Wound.value = clearPixel;
        rec.tex.dispose();
      }
      this.wounds.clear();
    }

    /** Flinch: springs on the bones of the hit part and an additive hit clip. */
    hitReact(part, dir, w) {
      const W = GUN[w] ?? GUN.pm;
      const axis = _a.crossVectors(UP, dir);
      if (axis.lengthSq() < 1e-6) axis.set(1, 0, 0);
      axis.normalize();
      const spread = FLINCH[part] ?? (part.startsWith('upperarm') || part.startsWith('lowerarm') ? [[part, 1]]
        : part.startsWith('thigh') || part.startsWith('calf') ? [[`calf_${part.slice(-1)}`, 0.6], [`thigh_${part.slice(-1)}`, 0.4]] : [['spine_02', 1]]);
      for (const [name, k] of spread) {
        const bone = this.bones[name];
        if (!bone) continue;
        let sp = this.springs.get(bone);
        if (!sp) this.springs.set(bone, sp = { ax: new THREE.Vector3(), w: new THREE.Vector3() });
        sp.w.addScaledVector(axis, W.flinch * k);
      }
      const clip = this.B.hits[part === 'head' ? 'HitHead' : 'HitChest'];
      const a = this.mixer.clipAction(clip);
      a.setLoop(THREE.LoopOnce, 1);
      a.blendMode = THREE.AdditiveAnimationBlendMode;
      a.reset().setEffectiveWeight(W.hitWeight).play();
    }

    /** The magazine of a remote player: `dur` s (the reload time of the weapon); `full` = from an empty magazine. */
    reloadAnim(full, dur) {
      if (this.held) this.heldAway = Math.max(this.heldAway, dur * 0.6);      // the next charge comes out of the bag
      if (!this.weapon) return;
      this.busy = dur;
      if (!this.over.play(full ? 'reload_empty' : 'reload', dur, 1, FADE_IN, true)) this.over.play('reload', dur, 1, FADE_IN, true);
    }

    /** The PG-7V in the tube of the RPG-7 (the `mag` part): off after a shot, on when a reload puts it in. */
    setRound(on) {
      if (this.weapon !== 'rpg7' || !this.weaponObj) return;
      const g = this.weaponObj.getObjectByName(PART.mag);
      if (g) g.visible = on;
    }

    /** Recoil of a shot of a remote player. */
    fireAnim(w) {
      this.busy = 1;
      this.over.play('fire');
      if (w === 'rpg7') this.setRound(false);
      const W = GUN[w] ?? GUN.pm;
      const right = _w.set(-1, 0, 0).applyQuaternion(this.root.getWorldQuaternion(_q2));
      for (const [name, k] of [['spine_03', 2], ['upperarm_r', 1.5]]) {
        const bone = this.bones[name];
        let sp = this.springs.get(bone);
        if (!sp) this.springs.set(bone, sp = { ax: new THREE.Vector3(), w: new THREE.Vector3() });
        sp.w.addScaledVector(right, k * (W.recoil[1] / 0.08));
      }
      if (this.weaponObj && this.group.visible && !this.quiet) fx?.muzzle(this.muzzleWorld(new THREE.Vector3()), this.muzzleDir(new THREE.Vector3()), w);
    }

    /** World position of the front of the laser or the light, or null. */
    beamWorld(out) {
      return this.S?.beam && this.weaponObj?.visible ? this.S.beam.getWorldPosition(out) : null;
    }

    muzzleWorld(out) {
      const m = this.S?.muzzle;
      if (!m) return this.bones.head.getWorldPosition(out);
      this.root.updateMatrixWorld(true);
      return m.getWorldPosition(out);
    }

    muzzleDir(out) {
      if (!this.weaponObj) return out.set(-Math.sin(this.yaw), 0, -Math.cos(this.yaw));
      return out.set(0, 0, -1).transformDirection(this.weaponObj.matrixWorld);
    }

    /** Point above the head for the name tag. */
    tagPos(out) {
      this.bones.head.getWorldPosition(out);
      out.y += 0.32;
      return out;
    }

    // ---- death
    /**
     * Ragdoll. `hit` = { part, point, dir, w } of the killing shot, or { blast: Vector3 } of a rocket or C4,
     * or nothing (a small push along the facing).
     */
    die(hit = {}) {
      if (!this.alive) return;
      this.alive = false;
      this.endThrow();
      this.springs.clear();
      this.mixer.stopAllAction();
      this.group.visible = true;
      for (const o of this.meshes) o.frustumCulled = false;      // the ragdoll moves the bones away from the cull sphere
      if (!physics) return;
      this.group.updateMatrixWorld(true);
      physics.ensureStatic(this.bones.pelvis.getWorldPosition(_c), 4);
      this.ragdoll = makeRagdoll(this, physics, hit);
      live.push(this);
      while (live.filter((a) => a.ragdoll && !a.ragdoll.frozen).length > 8) live.find((a) => a.ragdoll && !a.ragdoll.frozen).freezeRagdoll();
      // the gun falls out of the hand
      if (this.weaponObj) {
        const obj = this.weaponObj;
        obj.updateMatrixWorld(true);
        obj.matrixWorld.decompose(_a, _q, _s);
        obj.removeFromParent();
        scene.add(obj);
        obj.position.copy(_a);
        obj.quaternion.copy(_q);
        obj.scale.set(1, 1, 1);
        if (!this.shadowOnly) {
          lods.add(this.group, this.bones.pelvis);
          lods.add(obj);
        }
        _box.setFromObject(obj);
        const R = physics.RAPIER;
        const body = physics.world.createRigidBody(R.RigidBodyDesc.dynamic().setTranslation(_a.x, _a.y, _a.z)
          .setRotation(_q).setCcdEnabled(true).setLinvel(this.vel.x, this.vel.y + 1, this.vel.z));
        const size = _box.getSize(_v);
        const local = _box.getCenter(_w).sub(_a).applyQuaternion(_q2.copy(_q).invert());
        size.applyQuaternion(_q2);
        physics.world.createCollider(R.ColliderDesc.cuboid(Math.max(0.01, Math.abs(size.x) / 2), Math.max(0.01, Math.abs(size.y) / 2), Math.max(0.01, Math.abs(size.z) / 2))
          .setTranslation(local.x, local.y, local.z).setDensity(800).setFriction(0.7).setCollisionGroups(0x00020011), body);
        physics.track(body);
        this.dropped = { obj, body, t: 0 };
        this.weaponObj = this.S = null;
        this.weapon = null;
        this.weaponKey = '';
      }
    }

    updateRagdoll(dt) {
      const r = this.ragdoll;
      if (r && !r.frozen) {
        r.t += dt;
        stepRagdoll(physics, r, dt);
        if (r.t > 15 || (r.t > 1.5 && r.bodies.every((b) => b.isSleeping()))) this.freezeRagdoll();
      }
      const d = this.dropped;
      if (d?.body) {
        d.t += dt;
        physics.pose(d.body, d.obj.position, d.obj.quaternion);
        if (d.t > 15 || (d.t > 1 && d.body.isSleeping())) {
          physics.remove(d.body);
          d.body = null;
        }
      }
      this.updateWounds();
    }

    freezeRagdoll() {
      const r = this.ragdoll;
      if (!r || r.frozen) return;
      for (const b of r.bodies) physics.remove(b);
      r.frozen = true;
    }

    respawn() {
      this.freezeRagdoll();
      this.ragdoll = null;
      for (const o of this.meshes) o.frustumCulled = true;
      if (this.dropped) {
        if (this.dropped.body) physics.remove(this.dropped.body);
        scene.remove(this.dropped.obj);
        this.dropped = null;
      }
      const i = live.indexOf(this);
      if (i >= 0) live.splice(i, 1);
      this.clearWounds();
      this.alive = true;
      this.springs.clear();
      this.unpose();
      this.over.use(null);
      this.dropHeld();
      this.endThrow();
      this.sill = this.sillName = null;
      this.sillK = 0;
      this.riding = false;
      this.weapon = null;
      this.weaponKey = '';
      if (this.weaponObj) this.weaponObj.removeFromParent();
      this.weaponObj = this.S = null;
      this.aim = this.proneAim = null;
      this.proneT = this.legsT = this.still = 0;
      this.offset = this.twist = this.carryT = this.busy = this.airT = this.fall = this.wet = this.tilt = this.swing = 0;
      this.planted = this.turning = this.lay = this.carry = null;
      this.acts.length = 0;
      this.root.position.set(0, 0, 0);
      this.group.quaternion.identity();
      this.base = null;
      this.baseName = '';
      this.mixer.stopAllAction();
      this.setBase('Idle', 1);
      this.mixer.update(0);
    }

    dispose() {
      this.respawn();
      all.delete(this);
      scene.remove(this.group);
      for (const o of this.meshes) o.material.dispose();
    }
  }
  const live = [];
  const lensGeo = new THREE.CircleGeometry(1, 48);

  // ---------------------------------------------------------------- first person
  class FirstPerson {
    constructor(look) {
      this.look = looks[look] ? look : 0;
      const b = build(this.look, (1 << this.look) | FP_BIT, true);
      Object.assign(this, b);
      this.holder = new THREE.Group();     // recoil, bob, sway
      this.holder.add(this.root);
      this.root.rotation.y = Math.PI;
      // the eye of the aim pose at the camera
      this.root.position.set(this.B.eye.x, -this.B.eye.y, this.B.eye.z);
      camera.add(this.holder);
      this.holder.traverse((o) => o.layers.set(fpLayer));
      this.mixer = new THREE.AnimationMixer(this.root);
      this.weapon = null;
      this.weaponKey = '';
      this.weaponObj = null;
      this.S = null;          // the places of the weapon (attachments.js `fit`)
      this.legsT = 0;
      this.flash = null;
      this.bob = 0;
      this.sway = { x: 0, y: 0, vx: 0, vy: 0 };
      this.kick = { z: 0, vz: 0, p: 0, vp: 0, yw: 0, vyw: 0 };
      this.holder.visible = false;
      // the holder pose with the sights on the view axis (setWeapon), the breath sway and the held breath
      this.adsPos = new THREE.Vector3();
      this.adsQuat = new THREE.Quaternion();
      this.t = 0;
      this.hold = 1;
      this.held = 0;
      this.tired = 0;
      this.e = 0;
      /** Breath sway of the weapon in the sights (rad): the bullet follows it. */
      this.aimOff = { pitch: 0, yaw: 0 };
      this.lens = null;
      // the arms: the still aim pose (in the sights) and the idle clip (from the hip) under the one-shot clips
      this.over = new Overlay(this.mixer);
      this.over.onEvent = (name) => this.onEvent?.(name);
      /** `onEvent(name)`: an event of a clip passed (mag_out, mag_in, bolt, round_in; game.js sets it). */
      this.onEvent = null;
      this.aimAct = null;
      this.idleAct = null;
      this.raise = 0;         // 1 .. 0: the weapon comes up from below (a weapon without a draw clip)
    }

    /** `w` = the number of a gun that the arms hold, else empty hands; `mods` = its modules. */
    setWeapon(w, mods = undefined) {
      const id = isHeld(w) ? GUNS[w].id : null, key = id ? `${id}|${mods?.join() ?? ''}` : '';
      if (key === this.weaponKey) return;
      const same = id === this.weapon;      // new modules on the gun in the hand: no draw
      this.weaponKey = key;
      this.weapon = id;
      this.over.use(null);
      if (this.weaponObj) this.weaponObj.removeFromParent();
      this.weaponObj = this.S = this.flash = null;
      this.legsT = 0;
      this.mixer.stopAllAction();
      this.aimAct = this.idleAct = null;
      this.lens = null;
      if (scope) scope.lens = null;
      if (!id) { this.holder.visible = false; return; }
      // a still pose: the aim over the first idle frame, as the build placed the eye and the grips
      // (update() changes the weights of these actions: put them back)
      this.aimAct = this.mixer.clipAction(this.B.clips[`Aim_${id}`]).reset().setEffectiveWeight(1).play();
      // The lower body holds its first idle frame: the pelvis of the idle clip moves, and with it the arms and the
      // sight line of the weapon (up to 2 cm at the eye: the picture of the PSO-1 went dark at its exit pupil).
      this.mixer.clipAction(this.B.lower.Idle).reset().setEffectiveWeight(1).play().paused = true;
      this.mixer.update(0);
      const { obj, S } = attachWeapon(this.bones, this.B, w, mods, this.root);
      this.weaponObj = obj;
      this.S = S;
      setPartNames(this.weaponObj);
      this.weaponObj.traverse((o) => o.layers.set(fpLayer));
      const { flash } = effective(w, mods);
      if (flash) {
        this.flash = makeFlash(flash);
        S.muzzle.add(this.flash);
        this.flash.traverse((o) => o.layers.set(fpLayer));
      }
      // ADS: the holder pose H that puts the sight line on the view axis, the eye `eye` behind the weapon root:
      // H · W = translation(-x, -y, -eye), W = the weapon in holder space
      this.holder.position.set(0, 0, 0);
      this.holder.quaternion.identity();
      this.holder.updateMatrixWorld(true);
      _m.copy(this.holder.matrixWorld).invert().multiply(this.weaponObj.matrixWorld);
      _m2.makeTranslation(-S.x, -S.y, -S.eye).multiply(_m.invert());
      _m2.decompose(this.adsPos, this.adsQuat, _s);
      if (S.lens && scope) {
        this.lens = new THREE.Mesh(lensGeo, scope.material);
        this.lens.scale.setScalar(S.lens.r);
        this.lens.position.set(S.lens.x, S.lens.y, S.lens.z);
        this.lens.layers.set(fpLayer);
        this.lens.renderOrder = 3;
        this.lens.visible = false;
        this.weaponObj.add(this.lens);
        scope.configure(S.scope.id, S.scope.scope, S.lens.r);
      }
      if (scope) scope.lens = this.lens;
      // the clips of the weapon: idle under the one-shot clips, and the draw (or the weapon comes up from below)
      const set = this.B.fp[id];
      this.over.use(set);
      this.over.bind(this.weaponObj, this.bones.hand_r, this.root);
      if (set?.idle) this.idleAct = this.mixer.clipAction(set.idle.arms).reset().setEffectiveWeight(0).play();
      this.raise = same || this.over.play('draw', 0, 1, 0) ? 0 : 1;
    }

    /** A reload in `dur` s (the reload time of the weapon); `full` = from an empty magazine (it also works the bolt). */
    reload(full, dur) {
      if (!this.weapon) return;
      if (!this.over.play(full ? 'reload_empty' : 'reload', dur)) this.over.play('reload', dur);
    }

    /** A reload stops (a weapon change does it too). */
    stopReload() {
      const s = this.over.shot;
      if (s && s.clip !== this.over.set?.fire && s.clip !== this.over.set?.draw) this.over.stop();
    }

    /** The PG-7V in the tube of the RPG-7 (the `mag` part). */
    setRound(on) {
      if (this.weapon !== 'rpg7' || !this.weaponObj) return;
      const g = this.weaponObj.getObjectByName(PART.mag);
      if (g) g.visible = on;
    }

    setVisible(on) { this.holder.visible = on && !!this.weapon; }

    /** The held breath for the HUD: 1..0 while it is held, −1..0 (the sign − = tired) in the pause after it, else null. */
    get breath() { return this.tired > 0 ? -this.tired / HOLD_TIRED : this.held > 0 ? 1 - this.held / HOLD_MAX : null; }

    /**
     * `move` = { speed (m/s), onFloor, crouched, prone, deployed (on the open bipod), sway (its factor), breath (key held),
     * dx, dy (mouse delta, rad) }; the legs of a bipod follow `legs` (true = open);
     * `e` = aim down the sights, eased (0 = hip, 1 = at the eye).
     */
    update(dt, move, e = 0) {
      this.e = e;
      if (scope) {
        scope.active = !!this.lens && this.holder.visible && e > 0.01;
        if (this.lens) this.lens.visible = scope.active;
      }
      if (!this.holder.visible) {
        this.aimOff.pitch = this.aimOff.yaw = 0;
        return;
      }
      // the arms: the clip (in the sights only its parts and a little of its arm motion), the idle clip from the hip,
      // the still aim pose in the sights (it holds the sight line where setWeapon put it)
      const w = this.over.step(dt, 1 - 0.85 * e);
      const still = this.idleAct ? e : 1;
      this.aimAct?.setEffectiveWeight((1 - w) * still);
      this.idleAct?.setEffectiveWeight((1 - w) * (1 - still));
      this.mixer.update(dt);
      this.over.place();
      this.raise = Math.max(0, this.raise - dt / 0.35);
      // walking bob at the step frequency
      if (move.onFloor && move.speed > 0.3) this.bob += dt * Math.PI * 2 * (move.speed / 1.4) * 0.5;
      const amp = move.onFloor ? Math.min(1, move.speed / 3) : 0;
      const by = Math.abs(Math.sin(this.bob)) * 0.012 * amp, bx = Math.sin(this.bob) * 0.008 * amp;
      // sway: the weapon lags behind the mouse
      const s = this.sway;
      const n = Math.ceil(dt * 120), h = dt / n;
      for (let i = 0; i < n; i++) {
        s.vx += (-move.dx * 3 / dt - s.x * 60 - s.vx * 12) * h;
        s.vy += (-move.dy * 3 / dt - s.y * 60 - s.vy * 12) * h;
        s.x = THREE.MathUtils.clamp(s.x + s.vx * h, -0.03, 0.03);
        s.y = THREE.MathUtils.clamp(s.y + s.vy * h, -0.03, 0.03);
      }
      // recoil: critically damped springs back to rest (exact step, stable for any dt)
      const k = this.kick, om = 20, decay = Math.exp(-om * dt);
      for (const [x, v] of [['z', 'vz'], ['p', 'vp'], ['yw', 'vyw']]) {
        const c = k[v] + om * k[x];
        k[x] = (k[x] + c * dt) * decay;
        k[v] = (k[v] - om * c * dt) * decay;
      }
      // breath sway in the sights; Shift holds the breath for up to HOLD_MAX s, then the sway is heavier for a time
      this.t += dt;
      let hold = 1;
      if (this.tired > 0) {
        this.tired -= dt;
        this.held = 0;
        hold = 2.5;
      } else if (e > 0.9 && move.breath) {
        this.held += dt;
        hold = 0.15;
        if (this.held > HOLD_MAX) {
          this.tired = HOLD_TIRED;
          this.held = 0;
        }
      } else this.held = 0;
      this.hold += (hold - this.hold) * Math.min(1, dt * 5);
      const S = this.S;
      // no gun: empty hands that throw a grenade (throwView.js)
      if (S?.legs) this.legsT = moveLegs(S, this.legsT, !!move.legs, dt);
      const A = (S?.sway ?? 0) * (move.sway ?? (move.crouched ? 0.6 : 1)) * (1 + move.speed / 1.5) * this.hold;
      const t = this.t;
      const breathYaw = A * (0.6 * Math.sin(1.3 * t) + 0.4 * Math.sin(0.7 * t + 1));
      const breathPitch = 0.8 * A * (0.6 * Math.sin(1.9 * t + 0.5) + 0.4 * Math.sin(0.9 * t));
      // a weapon without a draw clip comes up from below with the muzzle low
      const r = this.raise * this.raise;
      _hipPos.set(bx, -by - 0.25 * r, k.z + 0.05 * r);
      const hipPitch = s.y + k.p - 0.6 * r, hipYaw = s.x + k.yw, hipRoll = 0.3 * r;
      if (e > 0) {
        // the ADS pose turns about the eye
        const qOff = _q2.setFromEuler(_e.set(breathPitch + 0.3 * s.y + k.p, breathYaw + 0.3 * s.x + k.yw, 0));
        _a.copy(this.adsPos).applyQuaternion(qOff).add(_b.set(0.15 * bx, -0.15 * by, 0.6 * k.z));
        _q3.copy(qOff).multiply(this.adsQuat);
        _q.setFromEuler(_e.set(hipPitch, hipYaw, hipRoll));
        this.holder.position.lerpVectors(_hipPos, _a, e);
        this.holder.quaternion.slerpQuaternions(_q, _q3, e);
      } else {
        this.holder.position.copy(_hipPos);
        this.holder.rotation.set(hipPitch, hipYaw, hipRoll);
      }
      this.aimOff.pitch = breathPitch * e;
      this.aimOff.yaw = breathYaw * e;
      if (this.flash) {
        this.flashT = Math.max(0, (this.flashT ?? 0) - dt);
        this.flash.visible = this.flashT > 0;
      }
    }

    fire() {
      // from the hip the fire clip moves the arms too: the springs give half the kick then
      const k = this.over.play('fire') ? 0.5 + 0.5 * this.e : 1;
      if (this.weapon === 'rpg7') this.setRound(false);
      const W = GUN[this.weapon] ?? GUN.pm;
      this.kick.vz += W.recoil[0] * 25 * k;
      this.kick.vp += W.recoil[1] * 25 * k;
      this.kick.vyw += (Math.random() * 2 - 1) * W.recoil[2] * 25 * k;
      if (this.flash) {
        this.flashT = 0.05;
        this.flash.rotation.z = Math.random() * Math.PI * 2;
      }
    }

    dispose() {
      camera.remove(this.holder);
      for (const o of this.meshes) o.material.dispose();
      if (scope && scope.lens === this.lens) scope.lens = null;
    }

    /** Screen position [x, y] (NDC) of a point 1 m ahead on the sight line, or null without a weapon. */
    sightNdc() {
      if (!this.weaponObj || !this.holder.visible) return null;
      const S = this.S;
      camera.updateMatrixWorld(true);
      const p = this.weaponObj.localToWorld(new THREE.Vector3(S.x, S.y, -1)).project(camera);
      return [+p.x.toFixed(4), +p.y.toFixed(4)];
    }

    /** World position of the muzzle (tracer start). */
    muzzleWorld(out) {
      const m = this.S?.muzzle;
      if (!m || !this.holder.visible) return null;
      camera.updateMatrixWorld(true);
      return m.getWorldPosition(out);
    }

    /** World position of the front of the laser or the light, or null. */
    beamWorld(out) {
      return this.S?.beam && this.holder.visible ? this.S.beam.getWorldPosition(out) : null;
    }
  }

  // the levels of all looks and of the weapons and the vest (?rawmesh: the meshes of the files, no levels of the looks)
  if (!RAW) lodJobs.push(...looks.map((_, i) => lookLevels(i)));
  await Promise.all(lodJobs);

  return {
    looks,
    meta,
    create: (look) => new Actor(look),
    /** The body that casts the shadow of the own player. Feed it the own state with `update`. */
    createShadow: (look) => new Actor(look, true),
    createFirstPerson: (look) => new FirstPerson(look),
    fitted,
    /** For the shader queue: each mesh of the two bodies. The materials stay, so the programs outlive the players. */
    samples() {
      const out = [];
      for (const { scene: body } of Object.values(bodies)) {
        body.traverse((o) => {
          if (!o.isMesh) return;
          const m = actorMaterial(o.material, 0);
          light.patch(m);
          const s = sampleOf(o, m);
          s.castShadow = true;
          out.push(s);
        });
      }
      return out;
    },
    vestItem: () => vest?.clone() ?? null,
    /** The model that a player with C4 has in the hand. */
    setCharge(model) { charge = model; },
    /** The grenades in the hands of the others: { f1, rgd5, rdg2 } as `setModels` of throwView.js. */
    setGrenades(set) {
      grenades = ['f1', 'rgd5', 'rdg2'].map((n) => {
        const obj = set[n].clone(), part = (what) => { let r = null; obj.traverse((o) => { if (o.name.endsWith(`_${what}`)) r ??= o; }); return r; };
        obj.position.set(0, 0, 0);
        obj.quaternion.identity();
        obj.updateMatrixWorld(true);
        // the lever lies under the thumb
        const lever = part('lever'), at = lever && _box.setFromObject(lever).getCenter(_a);
        return { obj, pin: (part('cap') ?? part('pin'))?.name, turn: at ? Math.atan2(at.z, at.x) : 0 };
      });
    },
    /** `throw` of anims_meta.json: the numbers of the hands for throwView.js. */
    throwData: more.throw,
    pg7v: () => weapons.pg7v.clone(),
    /** Once per frame before the actors update: view frustum for their culling. */
    beginFrame(cam) {
      cam.updateMatrixWorld();
      _m.multiplyMatrices(cam.projectionMatrix, cam.matrixWorldInverse);
      frustum.setFromProjectionMatrix(_m);
      camPos.setFromMatrixPosition(cam.matrixWorld);
    },
    stats: () => ({ ragdolls: live.filter((a) => a.ragdoll && !a.ragdoll.frozen).length, actors: all.size,
      skeletons: new Set([...all].flatMap((a) => a.meshes.filter((o) => o.isSkinnedMesh).map((o) => o.skeleton))).size }),
    /** Graphics option `aa`: hair cards with alpha-to-coverage (4 × MSAA of the view) in place of blending. */
    setHairCoverage(on) {
      hairA2C = !!on;
      for (const a of all) for (const o of a.meshes) if (o.material.userData.hair) setHair(o.material, hairA2C);
    },
    /** Graphics option: the other players and their guns cast shadows. */
    setShadows(on) {
      castShadows = on;
      for (const a of all) {
        for (const o of a.meshes) o.castShadow = on;
        if (a.weaponObj) setCast(a.weaponObj, on);
        if (a.held) setCast(a.held.obj, on);
        if (a.throwing) setCast(a.throwing.obj, on);
      }
    },
  };
}

// ---------------------------------------------------------------- helpers

/**
 * z of the lens disc of a scope (weapon space, the eye toward +z): 0.5 mm in front of the eye glass of the model. The
 * `lens` empty is the middle of the last 4 mm of the glass, and the glass bulges 2 mm toward the eye in its centre: a
 * disc at the empty is behind the glass, and the picture of the scope does not show. `root` is at rest.
 */
function lensFront(root, at, r) {
  let z = at.z;
  root.traverse((o) => {
    if (!o.isMesh) return;
    const p = o.geometry.attributes.position;
    for (let i = 0; i < p.count; i++) {
      _v.fromBufferAttribute(p, i).applyMatrix4(o.matrixWorld);
      if (Math.abs(_v.z - at.z) < 0.01 && Math.hypot(_v.x - at.x, _v.y - at.y) < 0.8 * r) z = Math.max(z, _v.z + 0.0005);
    }
  });
  return z;
}

const _wq = new THREE.Quaternion(), _wqi = new THREE.Quaternion(), _qy = new THREE.Quaternion(), _up = new THREE.Vector3();
/** World rotation of `o` from the quaternions of its ancestors (no matrix update; no non-uniform scale in an actor). */
function worldQuat(o, out) {
  out.identity();
  for (let n = o; n; n = n.parent) out.premultiply(n.quaternion);
  return out;
}
const _hip = new THREE.Vector3(), _knee = new THREE.Vector3(), _shin = new THREE.Vector3(), _dir = new THREE.Vector3(), _pole = new THREE.Vector3();
const _foot = new THREE.Vector3(), _ahead = new THREE.Vector3(), _planted = [new THREE.Vector3(), new THREE.Vector3()];
const _legQ1 = new THREE.Quaternion(), _legQ2 = new THREE.Quaternion();
/** Turns a bone by a world-space rotation `q` (local' = parentW⁻¹ · q · parentW · local). The caller updates the matrices. */
function rotateBoneWorld(bone, q) {
  worldQuat(bone.parent, _wq);
  _wqi.copy(_wq).invert();
  bone.quaternion.premultiply(_wq).premultiply(q).premultiply(_wqi);
}

/** Distance along the ray to a capsule (segment a-b, radius r), or -1. */
export function rayCapsule(ray, a, b, r) {
  // closest approach between the ray and the segment, then a sphere test there
  const ba = _v.subVectors(b, a), oa = _w.subVectors(ray.origin, a);
  const d = ray.direction;
  const baba = ba.dot(ba), bard = ba.dot(d), baoa = ba.dot(oa), rdoa = d.dot(oa), oaoa = oa.dot(oa);
  const A = baba - bard * bard;
  let B = baba * rdoa - baoa * bard;
  let C = baba * oaoa - baoa * baoa - r * r * baba;
  let h = B * B - A * C;
  if (A > 1e-9 && h >= 0) {
    const t = (-B - Math.sqrt(h)) / A;
    const y = baoa + t * bard;
    if (y > 0 && y < baba) return t >= 0 ? t : -1;
  }
  // caps
  for (const end of [a, b]) {
    const oc = oa.subVectors(ray.origin, end);
    B = d.dot(oc);
    C = oc.dot(oc) - r * r;
    h = B * B - C;
    if (h >= 0) {
      const t = -B - Math.sqrt(h);
      if (t >= 0) return t;
    }
  }
  return -1;
}

/** Metres per UV unit at a face of a skinned mesh (current pose). */
function metresPerUv(mesh, face) {
  const uv = mesh.geometry.attributes.uv;
  const p = [face.a, face.b, face.c].map((i) => mesh.getVertexPosition(i, new THREE.Vector3()).applyMatrix4(mesh.matrixWorld));
  const area = _v.subVectors(p[1], p[0]).cross(_w.subVectors(p[2], p[0])).length() / 2;
  const t = [face.a, face.b, face.c].map((i) => [uv.getX(i), uv.getY(i)]);
  const uvArea = Math.abs((t[1][0] - t[0][0]) * (t[2][1] - t[0][1]) - (t[2][0] - t[0][0]) * (t[1][1] - t[0][1])) / 2;
  return uvArea > 1e-12 ? Math.sqrt(area / uvArea) : 1;
}

/** Repaints all wounds of one canvas: tile 13 (cloth), 14 (skin), 15 (vest scuff) of fx/decals.png. */
function paintWounds(rec, decals) {
  const g = rec.g, now = performance.now() / 1000;
  g.clearRect(0, 0, rec.size, rec.size);
  const T = decals.width / 4;
  for (const w of rec.list) {
    const tile = w.kind === 'skin' ? 14 : w.kind === 'vest' ? 15 : 13;
    const grow = Math.min(1, (now - w.t0) / 4);
    const r = w.r0 + (w.r1 - w.r0) * grow;
    g.save();
    g.translate(w.u, w.v);
    g.rotate(w.rot);
    g.drawImage(decals, (tile % 4) * T, Math.floor(tile / 4) * T, T, T, -r, -r, 2 * r, 2 * r);
    if (w.kind !== 'vest') {
      // the hole itself
      const grad = g.createRadialGradient(0, 0, 0, 0, 0, w.hole);
      grad.addColorStop(0, 'rgba(12,2,2,1)');
      grad.addColorStop(0.7, 'rgba(40,4,4,0.95)');
      grad.addColorStop(1, 'rgba(60,6,6,0)');
      g.fillStyle = grad;
      g.beginPath();
      g.arc(0, 0, w.hole, 0, Math.PI * 2);
      g.fill();
    }
    g.restore();
  }
  rec.tex.needsUpdate = true;
}

// ---------------------------------------------------------------- ragdoll
const MUSCLE_S = 1.0;

/** `actor`: { bones, root, vel, yaw, capsule(p, a, b), body (its own capsules, in the order of `BODY`; else `BODY`) }. */
export function makeRagdoll(actor, physics, hit) {
  const R = physics.RAPIER, world = physics.world, BODY = actor.body ?? PLAYER;
  const bodies = [], parts = {};
  const groups = 0x00020011;      // membership: ragdoll, filter: static world and cars
  for (const p of BODY) {
    actor.capsule(p, _a, _b);
    const center = new THREE.Vector3().addVectors(_a, _b).multiplyScalar(0.5);
    const axis = new THREE.Vector3().subVectors(_b, _a);
    const len = axis.length();
    axis.divideScalar(len || 1);
    const rot = new THREE.Quaternion().setFromUnitVectors(UP, axis);
    // body frames start aligned with the world: joint frames given in world axes stay consistent for both bodies
    const body = world.createRigidBody(R.RigidBodyDesc.dynamic().setTranslation(center.x, center.y, center.z)
      .setLinvel(actor.vel.x, actor.vel.y, actor.vel.z).setAngularDamping(1.5).setLinearDamping(0.05).setCcdEnabled(true));
    const half = Math.max(0.01, len / 2 - p.r * 0.5);
    world.createCollider(R.ColliderDesc.capsule(half, p.r).setRotation(rot).setMass(p.mass)
      .setFriction(0.9).setRestitution(0.05).setCollisionGroups(groups), body);
    physics.track(body);
    bodies.push(body);
    parts[p.part] = { body, center, rest: new THREE.Quaternion() };
  }
  // joints at the death pose
  const joints = [];
  for (const [pa, pb, boneName, kind, lim] of JOINTS) {
    const A = parts[pa], B = parts[pb];
    const at = actor.bones[boneName].getWorldPosition(new THREE.Vector3());
    const a1 = at.clone().sub(A.center), a2 = at.clone().sub(B.center);
    let data;
    if (kind === 'ball') data = R.JointData.spherical(a1, a2);
    else {
      // hinge axis: across the bend of the limb; straight limb: across the facing
      const parentP = BODY[PART_INDEX[pa]], childP = BODY[PART_INDEX[pb]];
      actor.capsule(parentP, _a, _b);
      const u1 = new THREE.Vector3().subVectors(_b, _a).normalize();
      actor.capsule(childP, _a, _b);
      const u2 = new THREE.Vector3().subVectors(_b, _a).normalize();
      const facing = new THREE.Vector3(-Math.sin(actor.yaw), 0, -Math.cos(actor.yaw));
      let ax = new THREE.Vector3().crossVectors(u1, u2);
      let bend = Math.acos(THREE.MathUtils.clamp(u1.dot(u2), -1, 1));
      if (ax.lengthSq() < 0.03) {
        // the elbow folds the forearm forward, the knee folds the shin back
        ax = new THREE.Vector3().crossVectors(u1, kind === 'elbow' ? facing : facing.clone().negate());
        bend = 0;
      }
      ax.normalize();
      data = R.JointData.revolute(a1, a2, ax);
      data.limitsEnabled = true;
      data.limits = [-bend, 2.6 - bend];
    }
    const j = world.createImpulseJoint(data, A.body, B.body, true);
    j.setContactsEnabled(false);
    // a ball joint without limits lets the head or a limb turn round: limit each angular axis
    if (kind === 'ball') for (const ax of [R.JointAxis.AngX, R.JointAxis.AngY, R.JointAxis.AngZ]) j.rawSet.jointSetLimits(j.handle, ax, -lim, lim);
    joints.push({ j, A, B, kind });
  }
  // the killing push
  const pushAt = (part, impulse, point) => {
    const b = parts[part]?.body ?? parts.chest.body;
    b.applyImpulseAtPoint(impulse, point, true);
  };
  if (hit.blast) {
    for (const p of BODY) {
      const c = parts[p.part].center;
      const d = c.distanceTo(hit.blast);
      if (d > 5) continue;
      const dir = _v.subVectors(c, hit.blast).normalize();
      const k = (1 - d / 5) * p.mass / 22;
      parts[p.part].body.applyImpulse({ x: (120 * dir.x) * k, y: (120 * dir.y + 40) * k, z: (120 * dir.z) * k }, true);
    }
  } else if (hit.part) {
    const W = GUN[hit.w] ?? GUN.pm;
    pushAt(hit.part, _v.copy(hit.dir).normalize().multiplyScalar(W.push), hit.point);
  } else {
    const c = parts.chest;
    c.body.applyImpulse({ x: -Math.sin(actor.yaw) * 8, y: 0, z: -Math.cos(actor.yaw) * 8 }, true);
  }
  // bone offsets: bone world = body world · offset
  const order = [];
  actor.root.traverse((o) => { if (o.isBone && BONE_BODY[o.name]) order.push(o); });
  const offsets = order.map((bone) => {
    const part = parts[BONE_BODY[bone.name]];
    const bodyM = new THREE.Matrix4().makeTranslation(part.center.x, part.center.y, part.center.z);
    return { bone, part, offset: bodyM.invert().multiply(bone.matrixWorld.clone()) };
  });
  for (const p of Object.values(parts)) p.rest.identity();
  return { bodies, parts, joints, offsets, t: 0, frozen: false };
}

const _bm = new THREE.Matrix4(), _pq = new THREE.Quaternion(), _pp = new THREE.Vector3(), _rq = new THREE.Quaternion();
export function stepRagdoll(physics, r, dt) {
  // muscle tone: the death pose holds for a moment, then the body goes limp
  const k = Math.max(0, 1 - r.t / MUSCLE_S);
  if (k > 0) {
    for (const { A, B, kind } of r.joints) {
      if (kind !== 'ball') continue;
      const qa = A.body.rotation(), qb = B.body.rotation();
      // relative rotation error (both started at identity)
      _q.set(qa.x, qa.y, qa.z, qa.w).invert().multiply(_q2.set(qb.x, qb.y, qb.z, qb.w));
      if (_q.w < 0) _q.set(-_q.x, -_q.y, -_q.z, -_q.w);
      const err = _v.set(_q.x, _q.y, _q.z).multiplyScalar(2).applyQuaternion(_q2.set(qa.x, qa.y, qa.z, qa.w));
      const wa = A.body.angvel(), wb = B.body.angvel();
      const stiff = (A === r.parts.pelvis && B === r.parts.chest ? 80 : 40) * k;
      const torque = _w.copy(err).multiplyScalar(-stiff).addScaledVector(_a.set(wb.x - wa.x, wb.y - wa.y, wb.z - wa.z), -4 * k).multiplyScalar(dt);
      B.body.applyTorqueImpulse(torque, true);
      A.body.applyTorqueImpulse(torque.negate(), true);
    }
  }
  // bones follow the bodies, parents first
  for (const { bone, part, offset } of r.offsets) {
    physics.pose(part.body, _pp, _pq);      // interpolated (the muscle torques above keep the raw rotation)
    _bm.compose(_pp, _pq, _s.set(1, 1, 1)).multiply(offset);
    // local = parentWorld^-1 · world
    bone.parent.updateWorldMatrix(false, false);
    _m.copy(bone.parent.matrixWorld).invert().multiply(_bm);
    _m.decompose(bone.position, bone.quaternion, _s);
    bone.updateMatrixWorld(true);
  }
}
