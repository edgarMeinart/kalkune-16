// The skeleton math of tools/build_anims.mjs: reads the clips and the rest pose of a GLB or glTF, forward kinematics,
// the retarget from the rig of the Quaternius library, a 2-bone IK, and a writer for a GLB with clips only.
// Space: glTF (metres, +Y up). A character faces +Z, its left hand is at +X. The +Y axis of a bone node runs along the
// bone (the Blender exporter).
import { readFileSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import * as THREE from '../web/node_modules/three/build/three.module.js';
import { MeshoptDecoder } from '../web/node_modules/three/examples/jsm/libs/meshopt_decoder.module.js';

export { THREE };
export const FPS = 30;
const V = THREE.Vector3, Q = THREE.Quaternion;
const SIZE = { SCALAR: 1, VEC3: 3, VEC4: 4, MAT4: 16 };
const ARRAY = { 5120: Int8Array, 5121: Uint8Array, 5122: Int16Array, 5123: Uint16Array, 5126: Float32Array };
const NORM = { 5120: 127, 5121: 255, 5122: 32767, 5123: 65535 };

/** { nodes, clips } of a file: `clips[name]` = { duration, tracks: { node name: { rotation|translation: { t, v, step } } } }. */
export async function readFile(path) {
  await MeshoptDecoder.ready;
  const raw = readFileSync(path);
  let json, bin;
  if (raw.toString('latin1', 0, 4) === 'glTF') {
    const n = raw.readUInt32LE(12);
    json = JSON.parse(raw.toString('utf8', 20, 20 + n));
    bin = raw.subarray(28 + n);
  } else {
    json = JSON.parse(raw.toString('utf8'));
    bin = readFileSync(join(dirname(path), json.buffers[0].uri));
  }
  const views = new Map();
  const view = (i) => {
    let v = views.get(i);
    if (v) return v;
    const b = json.bufferViews[i], x = b.extensions?.EXT_meshopt_compression;
    if (x) {
      v = new Uint8Array(x.count * x.byteStride);
      MeshoptDecoder.decodeGltfBuffer(v, x.count, x.byteStride, bin.subarray(x.byteOffset ?? 0, (x.byteOffset ?? 0) + x.byteLength), x.mode, x.filter);
    } else v = Uint8Array.prototype.slice.call(bin, b.byteOffset ?? 0, (b.byteOffset ?? 0) + b.byteLength);
    views.set(i, v);
    return v;
  };
  const read = (i) => {
    const a = json.accessors[i], n = SIZE[a.type], T = ARRAY[a.componentType], v = view(a.bufferView);
    const stride = json.bufferViews[a.bufferView].byteStride || json.bufferViews[a.bufferView].extensions?.EXT_meshopt_compression?.byteStride || n * T.BYTES_PER_ELEMENT;
    const out = new Float32Array(a.count * n), k = a.normalized ? 1 / NORM[a.componentType] : 1;
    for (let j = 0; j < a.count; j++) {
      const row = new T(v.buffer.slice(v.byteOffset + (a.byteOffset ?? 0) + j * stride, v.byteOffset + (a.byteOffset ?? 0) + j * stride + n * T.BYTES_PER_ELEMENT));
      for (let c = 0; c < n; c++) out[j * n + c] = row[c] * k;
    }
    return out;
  };
  const clips = {};
  for (const a of json.animations) {
    const tracks = {};
    let duration = 0;
    for (const c of a.channels) {
      const s = a.samplers[c.sampler], t = read(s.input);
      duration = Math.max(duration, t[t.length - 1]);
      (tracks[json.nodes[c.target.node].name] ??= {})[c.target.path] = { t, v: read(s.output), step: s.interpolation === 'STEP' };
    }
    clips[a.name] = { duration, tracks };
  }
  return { json, read, clips };
}

/** The bones of the first skin in parent-first order with their rest pose (the inverse bind matrices, in the frame of the skin). */
export function skeleton(file) {
  const { json, read } = file, skin = json.skins[0], ibm = read(skin.inverseBindMatrices);
  const parentOf = {};
  json.nodes.forEach((n, i) => (n.children ?? []).forEach((c) => { parentOf[c] = i; }));
  const rest = {}, isJoint = new Set(skin.joints);
  skin.joints.forEach((j, i) => {
    const m = new THREE.Matrix4().fromArray(ibm, i * 16).invert(), p = new V(), q = new Q();
    m.decompose(p, q, new V());
    rest[json.nodes[j].name] = { p, q };
  });
  const bones = [];
  const add = (j, parent) => {
    const name = json.nodes[j].name, r = rest[name], up = parent && rest[parent];
    const iq = up ? up.q.clone().invert() : null;
    bones.push({ name, parent, rest: r, lp: up ? r.p.clone().sub(up.p).applyQuaternion(iq) : r.p.clone(), lq: up ? iq.multiply(r.q) : r.q.clone() });
    for (const c of json.nodes[j].children ?? []) if (isJoint.has(c)) add(c, name);
  };
  for (const j of skin.joints) if (!isJoint.has(parentOf[j])) add(j, null);
  return { bones, by: Object.fromEntries(bones.map((b) => [b.name, b])) };
}

function at(track, t, n) {
  const { t: T, v, step } = track;
  let i = 0;
  while (i < T.length - 2 && T[i + 1] <= t) i++;
  const j = Math.min(T.length - 1, i + 1);
  const k = step ? (t >= T[j] ? 1 : 0) : T[j] > T[i] ? Math.min(1, Math.max(0, (t - T[i]) / (T[j] - T[i]))) : 0;
  if (n === 4) return new Q().fromArray(v, i * 4).slerp(new Q().fromArray(v, j * 4), k).normalize();
  return new V().fromArray(v, i * 3).lerp(new V().fromArray(v, j * 3), k);
}

/** A pose: the local rotation of each bone and the local place of the pelvis (or of the bone `hips`). */
export class Pose {
  constructor(S, hips = 'pelvis') {
    this.S = S;
    this.hips = hips;
    this.q = Object.fromEntries(S.bones.map((b) => [b.name, b.lq.clone()]));
    this.p = S.by[hips].lp.clone();
  }
  clone() {
    const c = new Pose(this.S, this.hips);
    for (const n in this.q) c.q[n].copy(this.q[n]);
    c.p.copy(this.p);
    return c;
  }
  /** The places and rotations of all bones in the frame of the character. */
  fk() {
    const W = {};
    for (const b of this.S.bones) {
      const u = b.parent && W[b.parent], lp = b.name === this.hips ? this.p : b.lp;
      W[b.name] = u ? { p: lp.clone().applyQuaternion(u.q).add(u.p), q: u.q.clone().multiply(this.q[b.name]) } : { p: lp.clone(), q: this.q[b.name].clone() };
    }
    return W;
  }
  /** Sets the rotation of a bone in the frame of the character. */
  setWorld(name, q, W = this.fk()) {
    const { parent } = this.S.by[name];
    this.q[name].copy(parent ? W[parent].q.clone().invert().multiply(q) : q).normalize();
    return this;
  }
  /** Turns a bone (with all below it) by `q` in the frame of the character. */
  turn(name, q) { return this.setWorld(name, q.clone().multiply(this.fk()[name].q)); }
  /** Moves the pelvis to a place in the frame of the character. */
  setHips(p) {
    const { parent } = this.S.by[this.hips], u = parent && this.fk()[parent];
    this.p.copy(u ? p.clone().sub(u.p).applyQuaternion(u.q.clone().invert()) : p);
    return this;
  }
  mix(o, k, only = null) {
    for (const n in this.q) if (!only || only.test(n)) this.q[n].slerp(o.q[n], k);
    if (!only || only.test(this.hips)) this.p.lerp(o.p, k);
    return this;
  }
  /**
   * 2-bone IK: the head of `end` goes to `target`, the middle joint toward `pole` (a direction). The hinge of the joint is
   * read from `ref` (a pose in which this limb is bent). `endQ` = the rotation of `end` after it (default: kept).
   */
  ik(upper, lower, end, target, pole, ref, endQ = null) {
    const W = this.fk(), R = ref.fk();
    const a = R[lower].p.distanceTo(R[upper].p), b = R[end].p.distanceTo(R[lower].p);
    const root = W[upper].p, to = target.clone().sub(root), d = Math.min(a + b - 0.002, Math.max(Math.abs(a - b) + 0.01, to.length()));
    const dir = to.normalize(), along = (a * a + d * d - b * b) / (2 * d);
    const side = pole.clone().addScaledVector(dir, -pole.dot(dir)).normalize();
    const mid = dir.clone().multiplyScalar(along).addScaledVector(side, Math.sqrt(Math.max(0, a * a - along * along)));
    const low = dir.clone().multiplyScalar(d).sub(mid).normalize(), up = mid.clone().normalize();
    const hinge = up.clone().cross(low).normalize();
    const keep = endQ ?? W[end].q;
    const u0 = R[lower].p.clone().sub(R[upper].p).normalize(), l0 = R[end].p.clone().sub(R[lower].p).normalize(), h0 = u0.clone().cross(l0).normalize();
    // the frame (along, hinge) of the reference goes onto the new one
    const frame = (x, h) => new THREE.Matrix4().makeBasis(x, h, x.clone().cross(h));
    const turnTo = (x0, x1) => new Q().setFromRotationMatrix(frame(x1, hinge).multiply(frame(x0, h0).invert()));
    this.setWorld(upper, turnTo(u0, up).multiply(R[upper].q));
    this.setWorld(lower, turnTo(l0, low).multiply(R[lower].q));
    this.setWorld(end, keep);
    return this;
  }
}

/** Pose of clip `c` at `t` on the skeleton `S`. */
export function sample(S, c, t, hips = 'pelvis') {
  const P = new Pose(S, hips);
  for (const b of S.bones) {
    const k = c.tracks[b.name];
    if (k?.rotation) P.q[b.name].copy(at(k.rotation, t, 4));
    if (b.name === hips && k?.translation) P.p.copy(at(k.translation, t, 3));
  }
  return P;
}

// The rig of the Quaternius library (Rigify DEF) -> the bones of the game, as BONE_MAP of blender/build_chars.py.
export const MAP = { pelvis: 'DEF-hips', spine_01: 'DEF-spine.001', spine_02: 'DEF-spine.002', spine_03: 'DEF-spine.003', neck_01: 'DEF-neck', head: 'DEF-head' };
for (const [s, t] of [['L', 'l'], ['R', 'r']]) {
  Object.assign(MAP, { [`clavicle_${t}`]: `DEF-shoulder.${s}`, [`upperarm_${t}`]: `DEF-upper_arm.${s}`, [`lowerarm_${t}`]: `DEF-forearm.${s}`, [`hand_${t}`]: `DEF-hand.${s}`,
    [`thigh_${t}`]: `DEF-thigh.${s}`, [`calf_${t}`]: `DEF-shin.${s}`, [`foot_${t}`]: `DEF-foot.${s}`, [`ball_${t}`]: `DEF-toe.${s}` });
  for (const n of [1, 2, 3]) {
    MAP[`thumb_0${n}_${t}`] = `DEF-thumb.0${n}.${s}`;
    for (const f of ['index', 'middle', 'ring', 'pinky']) MAP[`${f}_0${n}_${t}`] = `DEF-f_${f}.0${n}.${s}`;
  }
}

/** A retargeter: (clip of the library, time) -> pose on `S`. Each bone gets the turn of its source bone from its rest. */
export function retargeter(S, src) {
  const L = skeleton(src), Y = new V(0, 1, 0), fix = {};
  const ratio = S.by.pelvis.rest.p.y / L.by['DEF-hips'].rest.p.y;
  for (const [t, s] of Object.entries(MAP)) {
    const a = S.by[t].rest.q, b = L.by[s].rest.q;
    const c = new Q().setFromUnitVectors(Y.clone().applyQuaternion(a), Y.clone().applyQuaternion(b));
    fix[t] = b.clone().invert().multiply(c).multiply(a);
  }
  return (clip, time) => {
    const W = sample(L, clip, time, 'DEF-hips').fk(), P = new Pose(S);
    P.setHips(S.by.pelvis.rest.p.clone().add(W['DEF-hips'].p.sub(L.by['DEF-hips'].rest.p).multiplyScalar(ratio)));
    const w = {};
    for (const b of S.bones) {
      const u = b.parent && w[b.parent];
      const q = MAP[b.name] ? W[MAP[b.name]].q.clone().multiply(fix[b.name]) : u ? u.clone().multiply(b.lq) : b.lq.clone();
      w[b.name] = q;
      P.q[b.name].copy(u ? u.clone().invert().multiply(q) : q).normalize();
    }
    return P;
  };
}

/** Writes a GLB with the bones as nodes and the clips { name: { frames: [Pose], only: RegExp or null } }. */
export function writeClips(path, S, clips) {
  const chunks = [], json = { asset: { version: '2.0', generator: 'tools/build_anims.mjs' }, scene: 0, scenes: [{ nodes: [] }], nodes: [], buffers: [], bufferViews: [], accessors: [], animations: [] };
  let size = 0;
  const index = Object.fromEntries(S.bones.map((b, i) => [b.name, i]));
  for (const b of S.bones) json.nodes.push({ name: b.name, translation: b.lp.toArray(), rotation: b.lq.toArray(), children: S.bones.filter((c) => c.parent === b.name).map((c) => index[c.name]) });
  for (const n of json.nodes) if (!n.children.length) delete n.children;
  json.scenes[0].nodes = S.bones.filter((b) => !b.parent).map((b) => index[b.name]);
  const put = (data, type) => {
    const n = SIZE[type], a = new Float32Array(data), e = { bufferView: json.bufferViews.length, componentType: 5126, count: a.length / n, type };
    if (type === 'SCALAR') { e.min = [a[0]]; e.max = [a[a.length - 1]]; }
    json.bufferViews.push({ buffer: 0, byteOffset: size, byteLength: a.byteLength });
    chunks.push(Buffer.from(a.buffer));
    size += a.byteLength;
    return json.accessors.push(e) - 1;
  };
  for (const [name, { frames, only }] of Object.entries(clips)) {
    const anim = { name, samplers: [], channels: [] }, input = put(frames.map((_, i) => i / FPS), 'SCALAR');
    for (const b of S.bones) {
      if (b.name === 'Root' || (only && !only.test(b.name))) continue;
      let last = null;
      const q = frames.flatMap((f) => { const x = f.q[b.name].clone(); if (last && last.dot(x) < 0) x.set(-x.x, -x.y, -x.z, -x.w); last = x; return x.toArray(); });
      anim.channels.push({ sampler: anim.samplers.push({ input, output: put(q, 'VEC4') }) - 1, target: { node: index[b.name], path: 'rotation' } });
      if (b.name === 'pelvis') anim.channels.push({ sampler: anim.samplers.push({ input, output: put(frames.flatMap((f) => f.p.toArray()), 'VEC3') }) - 1, target: { node: index.pelvis, path: 'translation' } });
    }
    json.animations.push(anim);
  }
  json.buffers.push({ byteLength: size });
  let text = Buffer.from(JSON.stringify(json));
  text = Buffer.concat([text, Buffer.alloc((4 - (text.length % 4)) % 4, 32)]);
  const head = Buffer.alloc(20), mid = Buffer.alloc(8);
  head.write('glTF'); head.writeUInt32LE(2, 4); head.writeUInt32LE(28 + text.length + size, 8); head.writeUInt32LE(text.length, 12); head.write('JSON', 16);
  mid.writeUInt32LE(size, 0); mid.write('BIN\0', 4);
  writeFileSync(path, Buffer.concat([head, text, mid, ...chunks]));
}
