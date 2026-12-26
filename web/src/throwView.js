import * as THREE from 'three';

// The throw of a hand grenade in the first person: the gun goes down, the left hand brings the grenade up, a finger of the
// right hand pulls the ring, the hand waits, then a throw over the arm or a toss from below, and the gun comes back.
// It turns the bones of the first-person arms (actors.js `FirstPerson`) after the clips of the gun: 2-bone IK toward keys in
// the space of the view, the fingers from `throw` of anims_meta.json (tools/build_anims.mjs, tools/grasp.mjs).
//
// deps (from game.js):
//   camera    the camera of the player; the arms are its children
//   fp        () => the FirstPerson of now, or null
//   data      `actors.throwData`: `throw` of anims_meta.json
//   fpLayer   the layer of the first-person view
// Calls: `update(dt)` once in a frame AFTER `fp.update(...)`; `setModels({ f1, rgd5, rdg2 })` once; `start(kind)` with the
// key down, `release(soft)` with the key up (early: the throw follows when the pin is out), `cancel()` (another weapon), `cancel(true)` (a death, a car: all ends at once).
// While `active`: no shot, no sights, no reload, and the thing in the hand of its own (the C4) hidden. At its end the arms
// are as `fp.setVisible` had them.
// `onRelease()`: the grenade leaves the hand; `releasePoint` = { p, d } (world). `onEvent(name)`: gun_down, grab, pin, lever,
// throw, gun_up (the sounds). `view` = { pitch, yaw, roll }: a visual offset of the view (rad), for `viewOffset` of game.js.

/** s: the length of each phase; `pin` = the ring comes out; `over`, `under` = the grenade leaves the hand. */
export const THROW_TIMES = { draw: 0.55, throw: 0.45, back: 0.35, pin: 0.4, over: 0.2, under: 0.25 };
const T = THROW_TIMES, STOW = 0.2;
const NAMES = ['f1', 'rgd5', 'rdg2'];
const FINGERS = ['thumb', 'index', 'middle', 'ring', 'pinky'].flatMap((f) => [1, 2, 3].map((n) => `${f}_0${n}`));
const EARLY = 0.2;          // s: the gun starts to come up before the end of the throw
const GUN_GONE = 0.17;      // s: the gun is under the view (the hand lets it go)

// Keys in the space of the view (+X right, +Y up, −Z ahead; m): `at` = the middle of the grenade (left) or of the ring
// (right), f = wrist -> knuckles, p = out of the palm, e = the way of the elbow, g = the fingers: 0 as on the gun, 1 round
// the thing, o = open. A key without `at` is the hand on the gun.
const DRAW_L = [
  [0, { gun: 1, g: 0 }],
  [0.13, { at: [-0.27, -0.36, -0.28], f: [0.25, -0.25, -0.95], p: [0.95, 0.1, 0.2], g: 0.7 }],
  [0.29, { at: [-0.075, -0.115, -0.40], f: [0.62, 0.42, -0.66], p: [0.72, -0.1, 0.65], g: 1 }],
  [0.36, { at: [-0.065, -0.105, -0.395], f: [0.62, 0.42, -0.66], p: [0.72, -0.1, 0.65] }],
  [T.pin, { at: [-0.085, -0.095, -0.39], f: [0.56, 0.48, -0.68], p: [0.76, -0.08, 0.58] }],
  [T.draw, { hold: 1 }],
];
const HOLD = { at: [-0.215, 0.015, -0.375], f: [0.12, 0.86, -0.42], p: [0.86, 0.02, 0.22], e: [-0.7, -1, 0.15], g: 1, o: 0 };
const OVER_L = [
  [0, { hold: 1 }],
  [0.095, { at: [-0.30, 0.13, -0.20], f: [0.05, 0.92, 0.25], p: [0.6, 0.12, -0.75], e: [-0.7, -1, 0.2], g: 1, o: 0 }],
  [T.over, { at: [-0.07, 0.115, -0.60], f: [0.12, 0.72, -0.68], p: [0.2, -0.68, -0.7], e: [-0.3, -1, 0.1], g: 0.95, o: 0.1 }],
  [0.28, { at: [0.09, -0.13, -0.58], f: [0.38, -0.35, -0.85], p: [0.1, -0.92, 0.38], e: [-0.3, -1, 0.1], o: 1 }],
  [0.36, { at: [0.12, -0.34, -0.45], f: [0.5, -0.7, -0.5], p: [0.3, -0.5, 0.8], o: 0.9 }],
  [T.throw, { at: [0.02, -0.56, -0.32], f: [0.4, -0.7, -0.6], p: [0.5, -0.4, 0.75], e: [-0.5, -1, 0.2], g: 0.3, o: 0.5 }],
];
const UNDER_L = [
  [0, { hold: 1 }],
  [0.13, { at: [-0.25, -0.31, -0.27], f: [0.05, -0.35, -0.93], p: [0.55, 0.75, -0.25], e: [-0.8, 0.1, 1], g: 1, o: 0 }],
  [T.under, { at: [-0.08, -0.09, -0.60], f: [0.10, 0.22, -0.97], p: [0.15, 0.97, 0.22], e: [-0.7, -1, 0.3], g: 0.95, o: 0.1 }],
  [0.34, { at: [-0.05, 0.02, -0.58], f: [0.12, 0.72, -0.66], p: [0.15, 0.66, 0.72], e: [-0.8, -1, 0], o: 1 }],
  [T.throw, { at: [-0.16, -0.42, -0.42], f: [0.1, 0.2, -0.95], p: [0.5, 0.6, 0.3], e: [-0.8, -1, 0.1], g: 0.3, o: 0.5 }],
];
// the right hand from the gun under the view to the ring, and away with it
const RING_F = [-0.42, 0.36, -0.83], RING_P = [-0.85, -0.1, 0.4];
const DRAW_R = [
  [GUN_GONE, { at: [0.16, -0.40, -0.28], f: [-0.35, 0.5, -0.75], p: [-0.85, -0.1, 0.4], e: [0.8, -1, 0.1] }],
  [0.30, { ring: 1, f: RING_F, p: RING_P }],
  [0.355, { ring: 1, f: RING_F, p: RING_P }],
  [T.pin, { pull: [0.055, -0.012, 0.055], f: [-0.40, 0.42, -0.80], p: [-0.86, -0.1, 0.4] }],
  [0.46, { pull: [0.15, -0.07, 0.09], f: [-0.30, 0.45, -0.82], p: [-0.9, 0, 0.35] }],
  [T.draw, { at: [0.24, -0.40, -0.28], f: [-0.4, -0.1, -0.9], p: [-0.85, -0.2, 0.4], e: [0.8, -1, 0.2] }],
];
// the cap of a smoke grenade: up and away
const DRAW_CAP = DRAW_R.map(([t, k]) => [t, k.pull ? { ...k, pull: [k.pull[0] * 0.9, k.pull[1] + 0.055, k.pull[2]] } : k]);

const V = THREE.Vector3, Q = THREE.Quaternion;
const clamp = THREE.MathUtils.clamp, ease = (k) => { const c = clamp(k, 0, 1); return c * c * (3 - 2 * c); };
const _a = new V(), _b = new V(), _c = new V(), _d = new V(), _f = new V(), _p = new V(), _l = new V(), _x = new V(), _y = new V();
const _q = new Q(), _q1 = new Q(), _q2 = new Q(), _q3 = new Q(), _m = new THREE.Matrix4(), _m1 = new THREE.Matrix4(), _s = new V(), _box = new THREE.Box3();
const _e = new THREE.Euler();

/** Hermite (Catmull-Rom over uneven times) of the vector `n` of the ready keys `K` at `t`. */
function spline(K, n, t, out) {
  let i = 0;
  while (i < K.length - 2 && K[i + 1].t <= t) i++;
  const B = K[i], C = K[i + 1], A = K[i - 1], D = K[i + 2], h = C.t - B.t, u = clamp((t - B.t) / h, 0, 1), u2 = u * u, u3 = u2 * u;
  out.set(0, 0, 0).addScaledVector(B[n], 2 * u3 - 3 * u2 + 1).addScaledVector(C[n], 3 * u2 - 2 * u3);
  if (A) out.addScaledVector(_s.subVectors(C[n], A[n]), (u3 - 2 * u2 + u) * h / (C.t - A.t));
  if (D) out.addScaledVector(_s.subVectors(D[n], B[n]), (u3 - u2) * h / (D.t - B.t));
  return out;
}

export function createThrowView({ camera, fp, data, fpLayer }) {
  let phase = 'idle', t = 0, clock = 0, kind = 0, want = null, soft = false, thrown = false;
  let F = null;                    // the FirstPerson that the bones below belong to
  let bones = null, D = null;      // its bones; the numbers of its body
  let nade = null;                 // { obj, pin, lever, cap, ring, grip } in the hand
  const models = [null, null, null];
  const kept = new Map();          // bone -> { q, p, wq, wp }: as the clips left it, as this module set it
  const loose = [];                // the lever and the ring in the air: { obj, v, w, axis, t }
  const kick = { pitch: 0, yaw: 0, roll: 0, vp: 0, vy: 0, vr: 0 };
  const view = { pitch: 0, yaw: 0, roll: 0 };
  const releasePoint = { p: new V(), d: new V() };
  const hand = () => ({ at: new V(), f: new V(), p: new V(), e: new V(), g: 0, o: 0 });
  const now = { l: hand(), r: hand() }, from = { l: hand(), r: hand() }, gunAt = { l: hand(), r: hand() };
  let gunK = 0;                    // 0 = the gun is up .. 1 = under the view
  const api = {
    start, release, cancel, update, setModels, releasePoint, view,
    onRelease: null, onEvent: null,
    get phase() { return phase; },
    get active() { return phase !== 'idle'; },
  };

  /** `f1`, `rgd5`, `rdg2`: Object3D, origin in the middle of the body, +Y to the fuze, children `<root>_pin`, `_lever`, `_cap`. */
  function setModels(set) {
    NAMES.forEach((n, i) => {
      const src = set[n];
      if (!src) throw new Error(`throwView: no model ${n}`);
      const obj = src.clone(), part = (what) => { let r = null; obj.traverse((o) => { if (o.name.endsWith(`_${what}`)) r ??= o; }); return r; };
      obj.position.set(0, 0, 0);
      obj.quaternion.identity();
      obj.updateMatrixWorld(true);
      obj.traverse((o) => { o.layers.set(fpLayer); if (o.isMesh) { o.castShadow = false; o.frustumCulled = false; } });
      const pin = part('pin'), lever = part('lever'), cap = part('cap');
      models[i] = { obj, pin: pin?.name, lever: lever?.name, cap: cap?.name, ring: null, turn: 0 };
      // the lever goes under the thumb: its side in the model; a smoke grenade has none
      if (lever) { _box.setFromObject(lever).getCenter(_a); models[i].turn = Math.atan2(_a.z, _a.x); }
      const take = cap ?? pin;
      if (take) models[i].ring = ringOf(take, !!cap);
    });
  }

  // the middle of the ring of a pin: the part that is the farthest from the axis; of a cap: its middle
  function ringOf(part, isCap) {
    if (isCap) return _box.setFromObject(part).getCenter(new V());
    const pts = [];
    part.traverse((o) => {
      const g = o.isMesh && o.geometry.attributes.position;
      if (g) for (let i = 0; i < g.count; i++) pts.push(new V().fromBufferAttribute(g, i).applyMatrix4(o.matrixWorld));
    });
    const far = pts.reduce((a, b) => (Math.hypot(a.x, a.z) > Math.hypot(b.x, b.z) ? a : b));
    // the ring is about 24 mm wide: the middle of the points within its width of the farthest one
    const box = new THREE.Box3().setFromPoints(pts.filter((v) => v.distanceTo(far) < 0.026));
    return box.getCenter(new V());
  }

  function start(k) {
    if (phase !== 'idle' || !models[k] || !bind()) return false;
    kind = k;
    want = null;
    thrown = false;
    go('draw');
    const m = models[k], obj = m.obj.clone(), grip = D.hold[k === 2 ? 'stick' : 'egg'];
    const part = (n) => (n ? obj.getObjectByName(n) : null);
    nade = { obj, pin: part(m.pin), lever: part(m.lever), cap: part(m.cap), ring: m.ring, grip, took: false };
    obj.position.fromArray(grip.p);
    obj.quaternion.fromArray(grip.q).multiply(_q.setFromAxisAngle(_y.set(0, 1, 0), m.turn));
    obj.visible = false;
    bones.hand_l.add(obj);
    keysL = ready(DRAW_L, 'l', grip.p);
    keysR = nade.ring ? ready(nade.cap ? DRAW_CAP : DRAW_R, 'r', (nade.cap ? D.cap : D.ring).p, ringAt) : null;
    return true;
  }

  function release(isSoft = false) {
    if (phase === 'draw' || phase === 'hold') want = isSoft ? 1 : 0;
  }

  /** The grenade goes back (not thrown), the gun comes up; `hard`: all ends at once (a death, a car). */
  function cancel(hard = false) {
    if (hard) { if (phase !== 'idle') end(); }
    else if (phase === 'draw' || phase === 'hold') go('return');
    want = null;
  }

  function go(next) {
    for (const s of ['l', 'r']) {
      const A = from[s], B = now[s];
      for (const n of ['at', 'f', 'p', 'e']) A[n].copy(B[n]);
      A.g = B.g;
      A.o = B.o;
    }
    phase = next;
    t = 0;
    if (next === 'draw') api.onEvent?.('gun_down');
    if (next === 'return') api.onEvent?.('gun_up');
  }

  function bind() {
    const now = fp();
    if (!now) return false;
    F = now;
    bones = F.bones;
    D = data[F.L.body];
    kept.clear();
    for (const s of ['l', 'r']) for (const n of ['upperarm', 'lowerarm', 'hand', ...FINGERS]) kept.set(bones[`${n}_${s}`], null);
    // empty hands: the bones of the arms hold no clip; the aim pose of a rifle is the base
    if (!F.weapon) for (const tr of F.B.clips.Aim_ak74m.tracks) {
      const [bone, prop] = tr.name.split('.');
      if (prop === 'quaternion') bones[bone]?.quaternion.fromArray(tr.values);
    }
    return true;
  }

  function end() {
    for (const [bone, k] of kept) if (k) { bone.quaternion.copy(k.q); bone.position.copy(k.p); }
    kept.clear();
    nade?.obj.removeFromParent();
    nade?.pin?.removeFromParent();
    nade?.cap?.removeFromParent();
    nade = null;
    if (F?.weaponObj) F.weaponObj.visible = true;
    F?.setVisible(!!F.weapon);
    F = bones = null;
    phase = 'idle';
  }

  // The mixer writes a bone only when its value changes: a bone that still has the turn of the last frame goes back to
  // what the clips gave it.
  function base() {
    for (const [bone, k] of kept) {
      if (!k) kept.set(bone, { q: bone.quaternion.clone(), p: bone.position.clone(), wq: new Q(), wp: bone.position.clone() });
      else {
        if (bone.quaternion.equals(k.wq)) bone.quaternion.copy(k.q); else k.q.copy(bone.quaternion);
        bone.position.copy(k.p);
      }
    }
  }

  // ---- the hands in the space of the holder (the view with the sway of the arms)
  /** The hand `s` on the gun, `gunK` under the view: `at` = the wrist. */
  function onGun(s, out) {
    const b = bones[`hand_${s}`];
    _m.copy(F.holder.matrixWorld).invert().multiply(b.matrixWorld).decompose(_a, _q, _s);
    const k = ease(gunK);
    // the gun turns about the wrist of the right hand and goes down
    _q1.setFromEuler(_e.set(-0.75 * k, 0.35 * k, 0.45 * k));
    if (s === 'r') pivot.copy(_a);
    _a.sub(pivot).applyQuaternion(_q1).add(pivot).add(_b.set(0.05 * k, -0.42 * k, 0.10 * k));
    _q.premultiply(_q1).multiply(_q2.fromArray(D.frame[s]).invert());
    out.at.copy(_a);
    out.f.set(1, 0, 0).applyQuaternion(_q);
    out.p.set(0, 1, 0).applyQuaternion(_q);
    // the elbow as the clip has it
    _m.copy(F.holder.matrixWorld).invert();
    _c.setFromMatrixPosition(bones[`lowerarm_${s}`].matrixWorld).applyMatrix4(_m);
    _d.setFromMatrixPosition(bones[`upperarm_${s}`].matrixWorld).applyMatrix4(_m).add(_x.setFromMatrixPosition(b.matrixWorld).applyMatrix4(_m)).multiplyScalar(0.5);
    out.e.subVectors(_c, _d).normalize();
    out.g = out.o = 0;
    return out;
  }

  // f, p -> the rotation of the frame of the hand (f, p, f x p)
  function frameOf(f, p, out) {
    _f.copy(f).normalize();
    _p.copy(p).addScaledVector(_f, -p.dot(_f)).normalize();
    return out.setFromRotationMatrix(_m1.makeBasis(_f, _p, _l.crossVectors(_f, _p)));
  }

  /** The wrist when the point `local` (in the frame of the bone of hand `s`) is at `at`. */
  function wrist(s, at, f, p, local, out) {
    frameOf(f, p, _q3).multiply(_q2.fromArray(D.frame[s]));
    return out.copy(at).sub(_y.fromArray(local).applyQuaternion(_q3));
  }

  const vec = (a, fallback) => (a ? new V(...a) : fallback);
  /** The keys with all places as wrists. `ring(out)`: the place of the ring now. */
  function ready(list, s, local, ring) {
    const last = { f: null, p: null, e: new V(s === 'l' ? -0.7 : 0.8, -1, 0.1), g: 0, o: 0 };
    return list.map(([time, key]) => {
      const k = key.hold ? HOLD : key;
      let K;
      if (k.gun) K = { t: time, at: gunAt[s].at, f: gunAt[s].f, p: gunAt[s].p, e: gunAt[s].e, g: 0, o: 0 };
      else {
        const f = vec(k.f, last.f), p = vec(k.p, last.p);
        const at = k.ring || k.pull ? ring(new V()).add(k.pull ? _x.fromArray(k.pull) : _x.set(0, 0, 0)) : new V(...k.at);
        K = { t: time, f, p, e: vec(k.e, last.e), g: k.g ?? last.g, o: k.o ?? last.o, at: wrist(s, at, f, p, local, new V()) };
      }
      Object.assign(last, K);
      return K;
    });
  }

  function along(K, time, out) {
    for (const n of ['at', 'f', 'p', 'e']) spline(K, n, time, out[n]);
    let i = 0;
    while (i < K.length - 2 && K[i + 1].t <= time) i++;
    const u = ease((time - K[i].t) / (K[i + 1].t - K[i].t));
    out.g = K[i].g + (K[i + 1].g - K[i].g) * u;
    out.o = K[i].o + (K[i + 1].o - K[i].o) * u;
    return out;
  }

  function blend(A, B, k, out) {
    for (const n of ['at', 'f', 'p', 'e']) out[n].lerpVectors(A[n], B[n], k);
    out.g = A.g + (B.g - A.g) * k;
    out.o = A.o + (B.o - A.o) * k;
    return out;
  }

  // The ring in the space of the holder when the left hand is at its keys (the ring stands still from 0.29 s)
  let keysL = null, keysR = null;
  function ringAt(out) {
    const h = along(keysL, 0.33, tmp);
    frameOf(h.f, h.p, _q3).multiply(_q2.fromArray(D.frame.l));      // the rotation of the bone
    return out.copy(nade.ring).applyQuaternion(nade.obj.quaternion).add(nade.obj.position).applyQuaternion(_q3).add(h.at);
  }

  /**
   * Puts the wrist of hand `s` to `h` (space of the holder). An arm that is too short moves its shoulder: the body behind
   * the view turns with the throw. `w` = 0: as the clip.
   */
  function reach(s, h, w) {
    const U = bones[`upperarm_${s}`], L = bones[`lowerarm_${s}`], H = bones[`hand_${s}`], bend = D.bend[s];
    const up = U.parent;
    // all in world space
    const M = F.holder.matrixWorld;
    M.decompose(_a, _q1, _s);
    const to = _a.copy(h.at).applyMatrix4(M), pole = _b.copy(h.e).applyQuaternion(_q1);
    const handQ = frameOf(h.f, h.p, _q3).premultiply(_q1).multiply(_q2.fromArray(D.frame[s])).clone();
    const root = _c.setFromMatrixPosition(U.matrixWorld);
    const a = L.position.length(), b = H.position.length(), far = 0.985 * (a + b);
    const d0 = _d.subVectors(to, root), n = d0.length();
    if (n > far) {
      root.addScaledVector(d0, (n - far) / n);
      U.position.copy(root).applyMatrix4(_m.copy(up.matrixWorld).invert());
    }
    const dir = _d.subVectors(to, root), dist = clamp(dir.length(), Math.abs(a - b) + 0.02, far);
    dir.normalize();
    const al = (a * a + dist * dist - b * b) / (2 * dist);
    const side = pole.addScaledVector(dir, -pole.dot(dir)).normalize();
    const elbow = _x.copy(dir).multiplyScalar(al).addScaledVector(side, Math.sqrt(Math.max(0, a * a - al * al)));
    const upWay = _y.copy(elbow).normalize(), lowWay = _p.copy(dir).multiplyScalar(dist).sub(elbow).normalize();
    const hinge = _l.crossVectors(upWay, lowWay).normalize();
    // the frame (bone axis, hinge) of the bone -> the same in the world
    const set = (bone, axis, h0, way) => {
      _m.makeBasis(way, hinge, _s.crossVectors(way, hinge));
      const x = _f.copy(axis).normalize(), hh = _s.fromArray(h0).addScaledVector(x, -_s.dot(x)).normalize();
      _m1.makeBasis(x, hh, x.clone().cross(hh)).invert();
      _q1.setFromRotationMatrix(_m.multiply(_m1));
      return _q1;
    };
    up.getWorldQuaternion(_q2);
    const uw = set(U, L.position, bend[0], upWay).clone(), lw = set(L, H.position, bend[1], lowWay).clone();
    // the wrist turns no more than the forearm lets it: half of the roll of the hand is in the forearm
    const x = _f.copy(H.position).normalize();
    const rel = _q1.copy(lw).invert().multiply(handQ).multiply(_q.copy(kept.get(H).rest ??= restOf(H)).invert());
    const roll = 2 * Math.atan2(rel.x * x.x + rel.y * x.y + rel.z * x.z, rel.w);
    lw.multiply(_q.setFromAxisAngle(x, 0.5 * (roll - 2 * Math.PI * Math.round(roll / (2 * Math.PI)))));
    const put = (bone, world, parent) => {
      _q.copy(parent).invert().multiply(world);
      const k = kept.get(bone);
      bone.quaternion.copy(k.q).slerp(_q, w);
    };
    put(U, uw, _q2);
    put(L, lw, uw);
    put(H, handQ, lw);
  }
  const restOf = (bone) => {
    // the rest of the bone against its parent: from the bind matrices of the skin
    const sk = F.meshes.find((o) => o.isSkinnedMesh).skeleton, i = sk.bones.indexOf(bone), j = sk.bones.indexOf(bone.parent);
    return new Q().setFromRotationMatrix(_m.copy(sk.boneInverses[j]).multiply(_m1.copy(sk.boneInverses[i]).invert()));
  };

  /** The fingers of hand `s`: from the clip to the grasp `set` by `g`, then to the open hand by `o`. */
  function fingers(s, set, g, o) {
    for (const n of FINGERS) {
      const name = `${n}_${s}`, bone = bones[name], k = kept.get(bone);
      bone.quaternion.copy(k.q);
      // the small fingers lead, the forefinger and the thumb follow
      const late = n[0] === 't' || n[0] === 'i' ? 0.25 : 0;
      if (g > 0) bone.quaternion.slerp(_q.fromArray(set[name]), ease((g - late * (1 - g)) / 0.92));
      if (o > 0 && s === 'l') bone.quaternion.slerp(_q.fromArray(D.open[name]), clamp(o, 0, 1));
    }
  }

  const tmp = hand(), pivot = new V();
  function update(dt) {
    moveLoose(dt);
    moveView(dt);
    if (phase === 'idle') return;
    if (fp() !== F) { end(); return; }
    clock += dt;
    t += dt;
    if (phase === 'draw' && t >= T.draw) { t -= T.draw; const r = t; go('hold'); t = r; }
    if (phase === 'hold' && want !== null) {
      soft = want === 1;
      want = null;
      go('throw');
      keysL = ready(soft ? UNDER_L : OVER_L, 'l', nade.grip.p);
      for (const n of ['at', 'f', 'p', 'e']) keysL[0][n] = from.l[n];      // from the place of the idle motion
      impulse(soft ? [0.10, 0, 0] : [0.35, 0.12, 0.10]);
    }
    if (phase === 'throw' && t >= T.throw) { const r = t - T.throw; go('return'); t = r; }
    const back = thrown ? T.back : STOW + T.back;
    if (phase === 'return' && t >= back) { end(); return; }

    // ---- the gun
    // it comes up while the hand still falls after the throw
    const u = phase === 'return' ? t - (back - T.back) : phase === 'throw' ? t - T.throw : -1;
    gunK = !F.weapon ? 1 : phase === 'draw' ? Math.min(1, t / GUN_GONE) ** 1.7 : clamp((0.9 * T.back - u) / (0.9 * T.back + EARLY), 0, 1) ** 1.5;
    F.holder.visible = true;
    if (F.weaponObj) F.weaponObj.visible = gunK < 1;
    base();
    camera.updateMatrixWorld(true);
    onGun('r', gunAt.r);
    onGun('l', gunAt.l);

    // ---- the hands
    const { grip } = nade, take = nade.cap ? D.cap : D.ring;
    let L = now.l, R = now.r, wl = 1, wr = 1;
    if (phase === 'draw') {
      along(keysL, t, L);
      wl = ease(t / 0.09);
      if (t < GUN_GONE || !keysR) blend(gunAt.r, gunAt.r, 0, R);
      else along(keysR, t, R);
      if (t < GUN_GONE) wr = ease(t / 0.09);
      const near = ease((t - 0.2) / 0.1);
      R.g = near;
    } else if (phase === 'hold') {
      along(keysL, T.draw, L);
      idle(L);
      blend(from.r, from.r, 0, R);
      R.at.y -= 0.1 * ease(t / 0.2);
    } else if (phase === 'throw') {
      along(keysL, t, L);
      const k = ease(t / (T.throw - EARLY));
      blend(from.r, gunAt.r, k, R);
      R.g = 1 - k;
    } else {
      // the hand with a grenade that is not thrown goes down first
      const away = back - T.back;
      if (away > 0 && t < away) {
        blend(from.l, from.l, 0, L);
        L.at.y -= 0.45 * ease(t / away);
        L.at.x -= 0.06 * ease(t / away);
        blend(from.r, gunAt.r, ease(t / away), R);
        R.g = from.r.g * (1 - ease(t / away));
        if (t > 0.8 * away) nade.obj.visible = false;
      } else {
        const k = clamp(u / (0.95 * T.back), 0, 1), e = 1 - (1 - k) ** 3;
        if (!low.on) { blend(now.l, now.l, 0, low.h); low.on = true; }
        blend(low.h, gunAt.l, e, L);
        L.at.y -= 0.05 * Math.sin(Math.PI * e);
        L.g = low.h.g * (1 - ease(k * 1.2));
        L.o = low.h.o * (1 - ease(k * 1.3));
        blend(gunAt.r, gunAt.r, 0, R);
        wl = wr = 1 - ease((u - 0.72 * T.back) / (0.28 * T.back));
      }
    }
    if (phase !== 'return') low.on = false;

    reach('r', R, wr);
    fingers('r', take.fingers, R.g, 0);
    reach('l', L, wl);
    fingers('l', grip.fingers, L.g, L.o);
    for (const [bone, k] of kept) k.wq.copy(bone.quaternion);
    F.root.updateMatrixWorld(true);
    parts();
  }
  const low = { h: hand(), on: false };

  // what happens in the hand: the grenade shows, the ring and the lever go, the release
  function parts() {
    if (!nade) return;
    if (phase === 'draw') {
      if (!nade.obj.visible && t >= 0.11) { nade.obj.visible = true; api.onEvent?.('grab'); }
      const part = nade.cap ?? nade.pin;
      if (part && !nade.took && t >= 0.355) {
        // the ring is on the finger now
        nade.took = true;
        bones.hand_r.attach(part);
        api.onEvent?.('pin');
        impulse([-0.12, -0.16, -0.10]);
      }
    }
    if (phase !== 'draw' && nade.took) (nade.cap ?? nade.pin).visible = false;
    if (phase === 'throw' && !thrown && t >= (soft ? T.under : T.over)) {
      thrown = true;
      nade.obj.getWorldPosition(releasePoint.p);
      releasePoint.d.set(0, soft ? 0.25 : 0.12, -1).normalize().transformDirection(camera.matrixWorld);
      if (nade.lever) {
        camera.attach(nade.lever);
        loose.push({ obj: nade.lever, v: soft ? new V(-0.5, 1.3, -1.0) : new V(-0.7, 1.5, -1.3), axis: new V(0.8, 0.3, 0.5).normalize(), w: 19, t: 0.9 });
        api.onEvent?.('lever');
      }
      nade.obj.visible = false;
      impulse(soft ? [-0.28, -0.05, 0] : [-1.0, -0.30, -0.35]);
      api.onEvent?.('throw');
      api.onRelease?.();
    }
  }

  // breath and the weight of the grenade in the waiting hand
  function idle(h) {
    const k = ease(t / 0.35), a = clock;
    h.at.x += k * 0.0035 * Math.sin(1.7 * a);
    h.at.y += k * (0.005 * Math.sin(2.3 * a + 0.6) + 0.0015 * Math.sin(7.1 * a));
    h.at.z += k * 0.003 * Math.sin(1.3 * a + 2);
    h.p.z += k * 0.05 * Math.sin(1.1 * a);
    h.f.x += k * 0.03 * Math.sin(1.5 * a + 1);
  }

  function moveLoose(dt) {
    for (let i = loose.length - 1; i >= 0; i--) {
      const o = loose[i];
      o.t -= dt;
      if (o.t <= 0) { o.obj.removeFromParent(); loose.splice(i, 1); continue; }
      o.v.y -= 9.8 * dt;
      o.obj.position.addScaledVector(o.v, dt);
      o.obj.rotateOnWorldAxis(o.axis, o.w * dt);
    }
  }

  function impulse([p, y, r]) { kick.vp += p; kick.vy += y; kick.vr += r; }
  // critically damped springs back to rest (exact step)
  function moveView(dt) {
    const om = 13, d = Math.exp(-om * dt);
    for (const [x, v] of [['pitch', 'vp'], ['yaw', 'vy'], ['roll', 'vr']]) {
      const c = kick[v] + om * kick[x];
      kick[x] = (kick[x] + c * dt) * d;
      kick[v] = (kick[v] - om * c * dt) * d;
      view[x] = kick[x];
    }
  }
  return api;
}
