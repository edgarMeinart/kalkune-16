#!/usr/bin/env bun
// Makes the clips of the actions that the body files do not have (AGENTS.md, decision 96): swimming, the jump, the ladder,
// the window, the sill, the way down to the floor and up, the step aside, the turn on the spot, a hand that uses
// a thing, the gun carried in a run, the way into a car, a reload on the floor, the charge in the hand, a grenade throw. Writes data/glb/anims_m.glb and anims_f.glb (bones and clips only) and
// web/public/anims_meta.json; then `tools/pack_glb.sh anims_m.glb anims_f.glb`.
//
//   bun tools/build_anims.mjs
//
// Two kinds of clips: motion capture of data/ual (Quaternius, CC0), retargeted as in blender/build_chars.py, and
// clips from key poses with 2-bone IK. The hands of an armed player keep their grip: the arms of `Carry_<w>` hold the
// two hands in the places that they have on the gun in the clip Aim_<w>.
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { FPS, Pose, THREE, readFile, retargeter, sample, skeleton, writeClips } from './anim_lib.mjs';
import { grasper } from './grasp.mjs';
import { gunClips } from './gun_clips.mjs';
import { GUNS } from './gun_moves.mjs';

const ROOT = new URL('..', import.meta.url).pathname;
const V = (x, y, z) => new THREE.Vector3(x, y, z), Q = THREE.Quaternion;
const X = V(1, 0, 0), Y = V(0, 1, 0), Z = V(0, 0, 1);
const rot = (axis, deg) => new Q().setFromAxisAngle(axis, deg * Math.PI / 180);
const ease = (k) => { const c = Math.min(1, Math.max(0, k)); return c * c * (3 - 2 * c); };
const lerp = (a, b, k) => a + (b - a) * k, frac = (x) => x - Math.floor(x), TAU = 2 * Math.PI;
const LOWER = /^(pelvis|thigh_[lr]|calf_[lr]|foot_[lr]|ball_[lr])$/;
const ARMS = /^(clavicle|upperarm|lowerarm|hand|thumb_0\d|index_0\d|middle_0\d|ring_0\d|pinky_0\d)_[lr]$/;
const UPPER = /^(spine_0\d|neck_01|head|(clavicle|upperarm|lowerarm|hand|thumb_0\d|index_0\d|middle_0\d|ring_0\d|pinky_0\d)_[lr])$/;
const RIGHT_ARM = /^(clavicle|upperarm|lowerarm|hand|thumb_0\d|index_0\d|middle_0\d|ring_0\d|pinky_0\d)_r$/;
const LEFT_ARM = /^(clavicle|upperarm|lowerarm|hand|thumb_0\d|index_0\d|middle_0\d|ring_0\d|pinky_0\d)_l$/;

export const RUNG = 0.3, RUNG_AHEAD = 0.41;      // m: the rungs of build_k16.py `ladder`; from the climber (the middle of the opening) to them
const TURN = 60;                                 // degrees of one turn on the spot
const SILLS = [0.5, 0.65, 0.8, 0.95, 1.1, 1.25];  // m above the feet: the heights of a sill with a gun (windows.js REST); the eye is
const SILL_EYE = 0.4;                            // m over it (main.js MOUNT_EYE)
// The car (car.glb): the seat point and the ankles on its floor above the ground, the door place from the seat, the feet before the seat.
const CAR = { front: { seat: 0.547, out: 0.958, feet: 0.636 }, rear: { seat: 0.564, out: 0.89, feet: 0.516 }, ankle: 0.34 };
// The throw of a grenade (s): the hand takes it from the vest, the pin is out, the hand is behind the ear (the end of
// ThrowReady); in ThrowOver and ThrowUnder the grenade leaves the hand at `release`. throwView.js has its own times.
const THROW = { grab: 0.16, pin: 0.36, ready: 0.55, over: { release: 0.2, dur: 0.65 }, under: { release: 0.3, dur: 0.75 } };
const SILL = 0.95;                               // m: the sill that `Vault` goes over (main.js moves the feet over the real one)
const ual = await readFile(`${ROOT}data/ual/AnimationLibrary_Godot_Standard.gltf`);
const chars = JSON.parse(readFileSync(`${ROOT}web/public/chars_meta.json`, 'utf8'));
const parts = JSON.parse(readFileSync(`${ROOT}web/public/weapon_anims.json`, 'utf8'));
const guns = JSON.parse(readFileSync(`${ROOT}web/src/arsenal.json`, 'utf8')).guns;
mkdirSync(`${ROOT}data/glb`, { recursive: true });

// Where the gun is in a run, in the frame of the upright body: the right hand, the turn of the barrel to the left and up.
const CARRY = {
  pistol: { hand: V(-0.10, 1.16, 0.27), left: 18, up: -38, tilt: 0 },
  rifle: { hand: V(-0.17, 1.10, 0.23), left: 58, up: 24, tilt: -12 },
  heavy: { hand: V(-0.19, 1.02, 0.22), left: 55, up: 16, tilt: -10 },
};

function build(body, file) {
  const S = skeleton(file), C = file.clips, mocap = retargeter(S, ual), k = S.by.pelvis.rest.p.y / 0.99;      // k: the size against the man
  const clip = (name, t) => sample(S, C[name], t);
  const idle = clip('Idle', 0), crouch = clip('CrouchIdle', 0), prone = clip('ProneIdle', 0);
  const grip = clip('Drive', 0);                      // both hands closed round a rim
  const out = {}, meta = {};
  const add = (name, dur, pose, only = null) => {
    const n = Math.round(dur * FPS);
    out[name] = { frames: Array.from({ length: n + 1 }, (_, i) => pose(i / n, i / FPS)), only };
  };
  const loop = (name, dur, pose, only = null) => { add(name, dur, pose, only); out[name].frames.at(-1).mix(out[name].frames[0], 1); };

  // ---- tools for key poses
  const legs = (P, l, r, knee = 0.12, ql = null, qr = null) => {
    for (const [s, to, q] of [['l', l, ql], ['r', r, qr]]) P.ik(`thigh_${s}`, `calf_${s}`, `foot_${s}`, to, V(s === 'l' ? knee : -knee, 0.1, 1), crouch, q ?? S.by[`foot_${s}`].rest.q.clone());
    return P;
  };
  // the frame of a hand: the way wrist -> knuckles and the palm, from a closed hand
  const G = grip.fk(), palm = {};
  for (const s of ['l', 'r']) {
    const iq = G[`hand_${s}`].q.clone().invert(), f = G[`middle_01_${s}`].p.clone().sub(G[`hand_${s}`].p).applyQuaternion(iq).normalize();
    const p = G[`middle_03_${s}`].p.clone().sub(G[`middle_01_${s}`].p).applyQuaternion(iq);
    p.addScaledVector(f, -p.dot(f)).normalize();
    palm[s] = new THREE.Matrix4().makeBasis(f, p, f.clone().cross(p)).invert();
  }
  const handQ = (s, fwd, inward) => {
    const f = fwd.clone().normalize(), p = inward.clone().addScaledVector(f, -inward.dot(f)).normalize();
    return new Q().setFromRotationMatrix(new THREE.Matrix4().makeBasis(f, p, f.clone().cross(p)).multiply(palm[s]));
  };
  const arm = (P, s, to, pole, q) => P.ik(`upperarm_${s}`, `lowerarm_${s}`, `hand_${s}`, to, pole, G_REF, q);
  const G_REF = grip;
  const close = (P, s) => { for (const n in P.q) if (new RegExp(`^(thumb|index|middle|ring|pinky)_0\\d_${s}$`).test(n)) P.q[n].copy(grip.q[n]); return P; };
  const lean = (P, deg, side = 0, turn = 0) => {
    for (const n of ['spine_01', 'spine_02', 'spine_03']) P.turn(n, rot(Y, turn / 3).multiply(rot(X, deg / 3)).multiply(rot(Z, side / 3)));
    return P;
  };
  const upright = () => { const P = new Pose(S); P.setHips(S.by.pelvis.rest.p.clone()); return P; };
  // the right hand alone holds the gun: level at `to` (muzzle forward, `up` degrees), so that no barrel goes into the ground
  const aimed = clip('Aim_ak74m', 0);
  const AW = (() => { const P = idle.clone(); for (const n in C.Aim_ak74m.tracks) P.q[n].copy(aimed.q[n]); return P.fk().hand_r.q; })();
  const gunArm = (P, to = null, up = 0) => {
    for (const n in P.q) if (ARMS.test(n) && n.endsWith('_r')) P.q[n].copy(aimed.q[n]);
    return to ? arm(P, 'r', to, V(-1, -0.6, -0.6), rot(X, -up).multiply(AW)) : P;
  };
  // key poses [[time 0..1, Pose]] with an even speed at the keys
  const keys = (list) => (u) => {
    let i = 0;
    while (i < list.length - 2 && list[i + 1][0] <= u) i++;
    const [a, A] = list[i], [b, B] = list[i + 1];
    return A.clone().mix(B, ease((u - a) / (b - a)));
  };
  const feetOf = (P) => { const W = P.fk(); return ['l', 'r'].map((s) => ({ p: W[`foot_${s}`].p, q: W[`foot_${s}`].q })); };

  // ---- motion capture
  const cut = (name, src, from, to, only = null) => add(name, to - from, (u, t) => mocap(ual.clips[src], from + t), only);
  cut('JumpStart', 'Jump_Start', 0.04, 0.5);
  cut('JumpLand', 'Jump_Land', 0, 1.1);
  loop('SwimIdle', ual.clips.Swim_Idle_Loop.duration, (u, t) => mocap(ual.clips.Swim_Idle_Loop, t));
  loop('SwimFwd', ual.clips.Swim_Fwd_Loop.duration, (u, t) => mocap(ual.clips.Swim_Fwd_Loop, t));
  cut('Use', 'Interact', 0.2, 1.5, LEFT_ARM);
  cut('Take', 'PickUp_Table', 0, 0.83, LEFT_ARM);

  // ---- the ladder: one cycle = 2 rungs. The hands and the feet stand still in the world while they hold (the game sets
  // the time of the clip from the height of the feet), the left hand goes with the right foot.
  const H = 2 * RUNG;
  loop('Climb', 1, (u) => {
    const P = upright(), h = u * H, hold = 0.64;
    const limb = (off, top) => {
      const f = frac(u - off), y = f < hold ? top - H * f : top - H * f + H * ease((f - hold) / (1 - hold));
      return { y, away: f < hold ? 0 : Math.sin(Math.PI * (f - hold) / (1 - hold)) };
    };
    const sway = Math.sin(TAU * u);
    P.setHips(V(0.025 * sway, 0.82 * k + 0.01 * Math.cos(2 * TAU * u), 0.0));
    lean(P, 7, -2.5 * sway, 4 * sway);
    P.turn('neck_01', rot(X, -10));
    // the rungs are at k * RUNG over the foot of the ladder: a limb that takes its rung at u = off is at the height h = off * H then
    const rung = (n, off) => n * RUNG - off * H;
    const fl = limb(0.5, rung(2, 0.5)), fr = limb(0, rung(1, 0));
    const foot = rot(X, 14);
    const at = (x, l) => V(x, l.y + 0.115 * k, RUNG_AHEAD - 0.13 * k - 0.09 * l.away);
    legs(P, at(0.12, fl), at(-0.12, fr), 0.55, foot.clone().multiply(S.by.foot_l.rest.q), foot.clone().multiply(S.by.foot_r.rest.q));
    const top = Math.round(1.62 * k / RUNG) * RUNG;
    const hl = limb(0, top), hr = limb(0.5, top);
    for (const [s, l, x] of [['l', hl, 0.17], ['r', hr, -0.17]]) {
      close(P, s);
      arm(P, s, V(x, l.y - 0.075 * k, RUNG_AHEAD - 0.045 - 0.10 * l.away), V(x * 3, -1, -0.3), handQ(s, V(0, 1, 0.25), V(0, -0.2, 1)));
    }
    return P;
  });

  // ---- out of a window (main.js moveVault: the feet go from the floor to the height of the sill, then through)
  {
    const a = idle.clone();
    const b = idle.clone();
    b.setHips(V(0, 0.80 * k, 0.02)); lean(b, 24, 0, -10); gunArm(b, V(-0.22, 1.05 * k, 0.36), 20);
    legs(b, V(0.13, 0.1, 0.2), V(-0.14, 0.12, -0.22));
    arm(b, 'l', V(0.24, SILL - 0.28, 0.42), V(1, -0.2, -1), handQ('l', V(0.1, -0.1, 1), V(0, -1, 0)));
    const c = crouch.clone();      // the feet are at the sill: a deep crouch on the left hand
    c.setHips(V(-0.03, 0.47 * k, -0.06)); lean(c, 14, 6, -14); gunArm(c, V(-0.25, 0.5 * k, 0.46), 16);
    legs(c, V(0.10, 0.13, -0.20), V(-0.16, 0.24, 0.32), 0.3, rot(X, 35).multiply(S.by.foot_l.rest.q), rot(X, -10).multiply(S.by.foot_r.rest.q));
    arm(c, 'l', V(0.33, 0.05, 0.22), V(1, 0.1, -0.6), handQ('l', V(0.3, -0.15, 1), V(0, -1, 0)));
    const d = crouch.clone();      // over the sill: the right leg first, the hand still behind on it
    d.setHips(V(-0.02, 0.60 * k, 0.02)); lean(d, -4, 5, -4); gunArm(d, V(-0.23, 0.74 * k, 0.42), 14);
    legs(d, V(0.12, 0.26, -0.24), V(-0.12, 0.06, 0.36), 0.2, rot(X, 45).multiply(S.by.foot_l.rest.q), rot(X, -18).multiply(S.by.foot_r.rest.q));
    arm(d, 'l', V(0.38, 0.14, -0.16), V(1, 0.2, -0.8), handQ('l', V(0.4, -0.6, 0.6), V(0, -1, -0.3)));
    const e = gunArm(mocap(ual.clips.Jump_Loop, 0));
    add('Vault', 0.75, keys([[0, a], [0.2, b], [0.42, c], [0.66, d], [1, e]]));
  }

  // ---- the gun on the sill, for each height of SILLS: the knees and the hips bent, one foot back; at a low sill he
  // kneels on the right knee, at the lowest he sits on the heel. The aim pose stands on the hips of `Idle`.
  SILLS.forEach((sill, i) => {
    const hips = idle.fk().pelvis.p.y, want = hips - chars.eye[body][1] + sill + SILL_EYE;
    // at the highest sill a small player stands on the toes
    const tip = Math.min(0.08, Math.max(0, want - 0.93 * k)), H = Math.min(0.93 * k + tip, Math.max(0.29 * k, want)), heel = Math.asin(tip / 0.14) * 180 / Math.PI;
    const thigh = S.by.thigh_r.rest.p.distanceTo(S.by.calf_r.rest.p), shin = S.by.calf_r.rest.p.distanceTo(S.by.foot_r.rest.p);
    loop(`Sill${i}`, 3, (u) => {
      const y = H + 0.004 * k * Math.sin(TAU * u), P = idle.clone(), kneel = H < 0.56 * k;
      P.setHips(V(-0.01, y, -0.10));
      if (!kneel) {
        const low = ease((0.92 * k - H) / (0.3 * k));
        return legs(P, V(0.16, 0.1 * k + tip, 0.04 + 0.13 * low), V(-0.19, (0.1 + 0.025 * low) * k + tip, -0.2 - 0.16 * low), 0.35, rot(Y, 8).multiply(rot(X, heel)).multiply(S.by.foot_l.rest.q), rot(Y, -28).multiply(rot(X, 14 * low + heel)).multiply(S.by.foot_r.rest.q));
      }
      // the right knee is on the floor, the shin lies behind it
      const drop = P.fk().thigh_r.p, knee = 0.065, ahead = Math.sqrt(Math.max(0, thigh * thigh - (drop.y - knee) ** 2)), ankle = 0.165;
      const back = Math.sqrt(shin * shin - (ankle - knee) ** 2);
      legs(P, V(0.17, 0.1 * k, 0.26), V(-0.15, ankle, drop.z + ahead - back), 0.45, rot(Y, 8).multiply(S.by.foot_l.rest.q), rot(X, 72).multiply(S.by.foot_r.rest.q));
      return P.ik('thigh_r', 'calf_r', 'foot_r', V(-0.15, ankle, drop.z + ahead - back), V(-0.05, -0.4, 1), crouch, rot(X, 72).multiply(S.by.foot_r.rest.q));
    }, LOWER);
  });

  // ---- down to the floor and up again
  {
    const [fl, fr] = feetOf(prone), hand = (P, s, x, z, y = 0.05) => arm(P, s, V(x, y, z), V(x * 6, 0.3, -0.5), handQ(s, V(0, -0.05, 1), V(0, -1, 0)));
    const a = idle.clone();
    const b = crouch.clone();
    b.setHips(V(0, 0.54 * k, -0.14)); lean(b, 32); gunArm(b, V(-0.25, 0.47 * k, 0.42), 6);
    legs(b, V(0.17, 0.1, 0.08), V(-0.17, 0.14, -0.42), 0.3, null, rot(X, 38).multiply(S.by.foot_r.rest.q));
    hand(b, 'l', 0.26, 0.52, 0.12);
    const c = crouch.clone();      // on the knees and the left hand
    c.setHips(V(0, 0.43 * k, -0.24)); c.setWorld('pelvis', rot(X, 74).multiply(S.by.pelvis.rest.q)); gunArm(c, V(-0.24, 0.32 * k, 0.42), 6);
    legs(c, V(0.17, 0.115, -0.62), V(-0.18, 0.115, -0.66), 0.25, rot(X, 80).multiply(S.by.foot_l.rest.q), rot(X, 80).multiply(S.by.foot_r.rest.q));
    hand(c, 'l', 0.25, 0.55);
    const d = prone.clone();
    d.setHips(V(0, 0.21 * k, -0.04)); d.turn('spine_01', rot(X, -9)); gunArm(d, V(-0.2, 0.3 * k, 0.6), 2);
    legs(d, fl.p.clone().setZ(-0.86), fr.p.clone().setZ(-0.86), 0.5, fl.q, fr.q);
    hand(d, 'l', 0.26, 0.56);
    // between two keys the feet go straight in the world and stay over the floor, and the knees too
    const list = [[0, a], [0.3, b], [0.62, c], [0.86, d], [1, prone]], mix = keys(list), feet = list.map(([, P]) => feetOf(P));
    const way = (u) => {
      const P = mix(u), i = Math.max(0, Math.min(list.length - 2, list.findLastIndex(([t]) => t <= u))), e = ease((u - list[i][0]) / (list[i + 1][0] - list[i][0]));
      const f = feet[i].map((A, n) => {
        const B = feet[i + 1][n];
        return { p: A.p.clone().lerp(B.p, e).add(V(0, 0.25 * A.p.distanceTo(B.p) * e * (1 - e), 0)), q: A.q.clone().slerp(B.q, e) };
      });
      for (let n = 0; n < 3; n++) {
        legs(P, f[0].p, f[1].p, 0.3, f[0].q, f[1].q);
        const W = P.fk(), knee = 0.05 - Math.min(W.calf_l.p.y, W.calf_r.p.y);
        if (knee > 0) P.setHips(W.pelvis.p.clone().add(V(0, knee, 0)));
        for (const [m, s] of ['l', 'r'].entries()) f[m].p.y += Math.max(0, 0.02 - W[`ball_${s}`].p.y, 0.05 - W[`foot_${s}`].p.y);
      }
      return P;
    };
    add('LieDown', 0.85, way);
    add('GetUp', 0.95, (u) => way(1 - u));
  }

  // ---- a step aside (to 2 m/s): the feet do not cross
  for (const [name, side] of [['StepL', 1], ['StepR', -1]]) {
    const dur = 0.64, reach = 0.36, hold = 0.56;
    loop(name, dur, (u) => {
      const P = idle.clone(), foot = (off) => {
        const f = frac(u + off);
        return f < hold ? { x: side * reach * (0.5 - f / hold), y: 0 } : { x: side * reach * (ease((f - hold) / (1 - hold)) - 0.5), y: Math.sin(Math.PI * (f - hold) / (1 - hold)) };
      };
      const l = foot(0), r = foot(0.5);
      P.setHips(V(side * 0.015 * Math.cos(TAU * u), (0.895 + 0.016 * Math.cos(2 * TAU * (u - 0.03))) * k, -0.02));
      P.turn('pelvis', rot(Z, side * 2 * Math.sin(TAU * u)));
      const roll = (f) => rot(X, 16 * f.y);
      return legs(P, V(0.19 + l.x, (0.1 + 0.085 * l.y) * k, 0.05), V(-0.19 + r.x, (0.1 + 0.085 * r.y) * k, -0.05), 0.2, rot(Y, 8).multiply(roll(l)).multiply(S.by.foot_l.rest.q), rot(Y, -8).multiply(roll(r)).multiply(S.by.foot_r.rest.q));
    });
    meta[name] = reach / (hold * dur);
  }

  // ---- a turn on the spot by TURN: each foot stands still in the world until its step (the game turns the root by ease(t))
  for (const [name, side] of [['TurnL', 1], ['TurnR', -1]]) {
    const [l0, r0] = feetOf(idle);
    add(name, 0.6, (u) => {
      const P = idle.clone(), now = side * TURN * ease(u);
      const foot = (f0, from, to) => {
        const s = ease((u - from) / (to - from)), q = rot(Y, side * TURN * s - now), up = Math.sin(Math.PI * Math.min(1, Math.max(0, (u - from) / (to - from))));
        return { p: f0.p.clone().applyQuaternion(q).add(V(0, 0.07 * up, 0)), q: q.multiply(f0.q) };
      };
      // the foot on the side of the turn goes first
      const l = side > 0 ? foot(l0, 0.05, 0.52) : foot(l0, 0.45, 0.95), r = side > 0 ? foot(r0, 0.45, 0.95) : foot(r0, 0.05, 0.52);
      P.setHips(idle.fk().pelvis.p.clone().add(V(0, -0.025 * Math.sin(Math.PI * u), 0)));
      return legs(P, l.p, r.p, 0.2, l.q, r.q);
    }, LOWER);
  }

  // ---- the guns that are modelled by us: their poses and clips (gun_moves.mjs)
  const ours = gunClips(body, S, C, chars, { grip: G_REF, arm });
  for (const [name, frames] of Object.entries(ours.frames)) out[name] = { frames, only: ours.only };
  Object.assign(C, ours.tracks);
  for (const [id, { fps, clips }] of Object.entries(ours.parts)) {
    const into = ((parts[id] ??= { fps, clips: {} }));
    // the way of the gun is for each body, the parts are the same for both
    for (const [name, c] of Object.entries(clips)) into.clips[name] = { ...c, ...(c.W ? { W: { ...(body === 'f' ? into.clips[name]?.W : {}), ...c.W } } : {}) };
  }
  const held = [...guns, ...Object.keys(ours.parts).filter((id) => !guns.some((g) => g.id === id)).map((id) => ({ id, cls: GUNS[id].cls ?? 'rifle' }))];

  // ---- the gun in a run: the hands on the gun as in Aim_<w>, the gun across the chest, the chest of the sprint
  const run = C.Sprint, chest0 = idle.fk().spine_03;
  for (const g of held) {
    const at = CARRY[g.cls], aim = C[`Aim_${g.id}`];
    if (!at || !aim) continue;
    const A = idle.clone(), still = sample(S, aim, 0);
    for (const n in aim.tracks) A.q[n].copy(still.q[n]);
    const W = A.fk(), gun = chars.aim[body][g.id], q0 = new Q().fromArray(gun.quat);
    const q1 = rot(Y, at.left).multiply(rot(X, -at.up)).multiply(rot(Z, at.tilt)).multiply(rot(Y, 180));
    const dq = q1.clone().multiply(q0.clone().invert()), home = at.hand.clone().multiplyScalar(k);
    let miss = 0, elbow = null;
    loop(`Carry_${g.id}`, run.duration, (u, t) => {
      const P = sample(S, run, t), c = P.fk().spine_03;
      for (const n in P.q) if (ARMS.test(n)) P.q[n].copy(A.q[n]);
      // the frame of the chest now against the upright one; the gun swings with the steps
      const dc = c.q.clone().multiply(chest0.q.clone().invert()), swing = Math.sin(TAU * u), bump = Math.cos(2 * TAU * u);
      const turn = dc.clone().multiply(rot(Y, 5 * swing)).multiply(rot(Z, 4 * swing)).multiply(dq);
      const move = home.clone().add(V(0.022 * swing, 0.014 * bump, 0)).sub(chest0.p).applyQuaternion(dc).add(c.p);
      const hand = (s) => ({ p: W[`hand_${s}`].p.clone().sub(W.hand_r.p).applyQuaternion(turn).add(move), q: turn.clone().multiply(W[`hand_${s}`].q) });
      const r = hand('r'), l = hand('l');
      arm(P, 'r', r.p, V(-1, -0.9, -0.5), r.q);
      // the elbow goes down and out, by the way that is the farthest from the line of the arm (else it flips in the swing)
      elbow ??= (() => {
        const way = l.p.clone().sub(P.fk().upperarm_l.p).normalize();
        return [V(0.9, -1, 0), V(0.15, -1, -0.1), V(1, -0.3, -0.6), V(0.6, -0.4, -1)].map((p) => p.normalize()).sort((x, y) => Math.abs(x.dot(way)) - Math.abs(y.dot(way)))[0];
      })();
      arm(P, 'l', l.p, elbow, l.q);
      const w = P.fk();
      miss = Math.max(miss, w.hand_r.p.distanceTo(r.p), w.hand_l.p.distanceTo(l.p));
      return P;
    }, UPPER);
    if (miss > 0.004) console.warn(`anims_${body}: Carry_${g.id}: a hand misses the gun by ${(miss * 1000).toFixed(0)} mm`);
  }

  // ---- into a car seat (played backward: out of it). The root goes along `path` from the place beside the door to the
  // place of the clip of the seat (the game puts it there), so that the pose itself blends with a walk and with the seat.
  const path = {};
  for (const [name, end, at, side] of [['CarDrive', 'Drive', CAR.front, 1], ['CarSitL', 'Sit', CAR.rear, 1], ['CarSitR', 'Sit', CAR.front, -1]]) {
    const o = side > 0 ? 'l' : 'r', i = side > 0 ? 'r' : 'l';      // the outer and the inner side
    const last = clip(end, 0), sit = last.fk().pelvis.p.clone(), ground = sit.y - at.seat, floor = ground + CAR.ankle, D = at.out;
    const p = (x, y, z) => V(side * x, ground + y, sit.z + z), n = 30, T0 = p(D, 0, 0), A0 = -45 * side;
    legs(last, V(0.1, floor, sit.z + at.feet), V(-0.1, floor, sit.z + at.feet), 0.12);
    const turned = (P, deg, to) => { const W = P.fk().pelvis; P.setHips(to); return P.setWorld('pelvis', rot(Y, deg).multiply(W.q)); };
    const flat = (s, x = 0, y = 0) => rot(Y, y).multiply(rot(X, x)).multiply(S.by[`foot_${s}`].rest.q);
    const hips0 = idle.fk().pelvis.p, a = turned(idle.clone(), A0, hips0.clone().applyQuaternion(rot(Y, A0)).add(T0));
    const b = turned(idle.clone().mix(last, 0.15), A0 * 0.55, p(D - 0.24, 0.80 * k, -0.03)); lean(b, 30, side * 10);
    const c = turned(idle.clone().mix(last, 0.75), A0 * 0.2, p(0.30, at.seat + 0.05, -0.04)); lean(c, 24, side * 14);
    const d = last.clone(); d.setHips(p(0.04, at.seat + 0.01, -0.01)); lean(d, 9, side * 5);
    for (const P of [b, c]) P.turn('neck_01', rot(X, -14));
    const reach = (P, to) => arm(P, o, to, V(side, -0.7, -0.6), handQ(o, V(-side * 0.2, 0.2, 1), V(-side * 0.3, -1, 0)));
    reach(b, p(D + 0.14, 1.0, 0.47)); reach(c, p(D - 0.02, 0.96, 0.46)); reach(d, p(0.55, 0.74, 0.34));
    const f0 = feetOf(a), fe = feetOf(last), L = side > 0 ? 0 : 1, R = 1 - L;
    const list = [[0, a], [0.32, b], [0.6, c], [0.82, d], [1, last]];
    // the ankles at the keys: the inner foot goes in first, the outer one stands until he sits
    const steps = {
      [o]: [f0[L], { p: p(D - 0.10, 0.1, 0.05), q: flat(o, 0, A0 * 0.6) }, { p: p(D - 0.18, 0.12, 0.10), q: flat(o, 12, A0 * 0.4) }, { p: p(0.40, CAR.ankle + 0.15, 0.40), q: flat(o, 8) }, fe[L]],
      [i]: [f0[R], { p: p(0.34, CAR.ankle + 0.10, 0.34), q: flat(i, 5, A0 * 0.4) }, { p: p(0.02, CAR.ankle + 0.02, at.feet - 0.1), q: flat(i) }, fe[R], fe[R]],
    };
    const lift = { [o]: [0.05, 0, 0.12, 0.02], [i]: [0.16, 0.05, 0.01, 0] };
    const hipsAt = list.map(([, P]) => P.fk().pelvis.p), times = list.map(([t]) => t);
    // an even way through the keys (Hermite with the slopes of the neighbours)
    const curve = (pts, u, j, e) => {
      const h = times[j + 1] - times[j], m = (x) => (x === 0 || x === pts.length - 1 ? V(0, 0, 0) : pts[x + 1].clone().sub(pts[x - 1]).divideScalar(times[x + 1] - times[x - 1]));
      const e2 = e * e, e3 = e2 * e;
      return pts[j].clone().multiplyScalar(2 * e3 - 3 * e2 + 1).addScaledVector(m(j), (e3 - 2 * e2 + e) * h).addScaledVector(pts[j + 1], 3 * e2 - 2 * e3).addScaledVector(m(j + 1), (e3 - e2) * h);
    };
    path[name] = [];
    add(name, n / FPS, (u) => {
      const j = Math.min(list.length - 2, times.findLastIndex((t) => t <= u + 1e-9)), lin = (u - times[j]) / (times[j + 1] - times[j]), e = ease(lin);
      const P = list[j][1].clone().mix(list[j + 1][1], lerp(lin, e, 0.6));
      P.setHips(curve(hipsAt, u, j, lin));
      const foot = (s) => {
        const A = steps[s][j], B = steps[s][j + 1];
        return { p: A.p.clone().lerp(B.p, e).add(V(0, lift[s][j] * Math.sin(Math.PI * e), 0)), q: A.q.clone().slerp(B.q, e) };
      };
      const l = foot('l'), r = foot('r');
      legs(P, l.p, r.p, 0.14, l.q, r.q);
      // into the frame of the moving root
      const g = ease(u), T = T0.clone().multiplyScalar(1 - g), yaw = A0 * (1 - g), W = P.fk().pelvis, back = rot(Y, -yaw);
      path[name].push(...T.toArray(), yaw * Math.PI / 180);
      P.setHips(W.p.clone().sub(T).applyQuaternion(back));
      return P.setWorld('pelvis', back.clone().multiply(W.q));
    });
  }

  // ---- a reload on the floor: the two hands go on the gun as in the clip of an upright player, but the gun lies in the
  // place of AimProne_<w>, turns its magazine to the left hand and moves only half as much
  const guns3 = {}, mat = (p, q) => new THREE.Matrix4().compose(p, q, V(1, 1, 1)), of = (o) => mat(o.p, o.q);
  const split = (m) => { const p = V(0, 0, 0), q = new Q(); m.decompose(p, q, V(0, 0, 0)); return { p, q }; };
  for (const g of held) {
    const lies = C[`AimProne_${g.id}`];
    if (!lies || !parts[g.id]) continue;
    const upper = (P, c, t) => { const F = sample(S, c, t); for (const n in c.tracks) P.q[n].copy(F.q[n]); return P; };
    const gun = chars.aim[body][g.id], aimW = upper(idle.clone(), C[`Aim_${g.id}`], 0).fk();
    const grip0 = of(aimW.hand_r).invert().multiply(mat(V(...gun.pos), new Q().fromArray(gun.quat)));      // the gun in the hand
    const base = upper(prone.clone(), lies, 0), G0 = split(of(base.fk().hand_r).multiply(grip0));
    for (const kind of ['reload', 'reload_empty']) {
      const src = C[`FP_${g.id}_${kind}`], info = parts[g.id].clips[kind];
      if (!src || !info) continue;
      const own = info.W?.[body], track = own ? { p: [], q: [] } : null, dur = info.duration;
      const gunAt = (t, W) => {
        if (!own) return of(W.hand_r).multiply(grip0);
        const m = own.p.length / 3, f = Math.min(m - 1, t * parts[g.id].fps), i = Math.min(m - 2, Math.floor(f)), e = f - i;
        return mat(V(...own.p.slice(i * 3, i * 3 + 3)).lerp(V(...own.p.slice(i * 3 + 3, i * 3 + 6)), e), new Q().fromArray(own.q, i * 4).slerp(new Q().fromArray(own.q, i * 4 + 4), e));
      };
      const first = gunAt(0, upper(idle.clone(), src, 0).fk()).invert();
      const m = Math.round(dur * FPS), B0 = base.fk();
      // the way of an elbow from the line shoulder - hand
      const elbow = Object.fromEntries(['l', 'r'].map((s) => [s, B0[`lowerarm_${s}`].p.clone().sub(B0[`upperarm_${s}`].p.clone().add(B0[`hand_${s}`].p).multiplyScalar(0.5))]));
      const home = { l: V(0.8, 0.75, -0.4).normalize(), r: V(-0.8, 0.75, -0.4).normalize() };
      add(`Prone_${g.id}_${kind}`, m / FPS, (u) => {
        const t = u * dur, F = upper(idle.clone(), src, t), W = F.fk(), U = gunAt(t, W), inv = U.clone().invert();
        const move = split(first.clone().multiply(U)), on = ease(u * dur / 0.3) * ease((1 - u) * dur / 0.3);
        const now = { p: G0.p.clone().add(move.p.multiplyScalar(0.5).applyQuaternion(G0.q)).add(V(0, 0.045 * on, 0)), q: G0.q.clone().multiply(new Q().slerp(move.q, 0.5)).multiply(rot(Z, -32 * on)) };
        now.p.y = Math.max(now.p.y, G0.p.y - 0.02);
        const P = base.clone(), M = mat(now.p, now.q);
        for (const n in P.q) if (/^(thumb|index|middle|ring|pinky)_/.test(n)) P.q[n].copy(F.q[n]);
        const hand = (s) => { const h = split(M.clone().multiply(inv).multiply(of(W[`hand_${s}`]))); h.p.y = Math.max(0.06, h.p.y); return h; };
        const r = hand('r'), l = hand('l');
        // the clip of the pistols takes the new magazine out of the view in one frame: the left hand goes there in 5
        l.p.set(0, 0, 0);
        for (const d of [-2, -1, 0, 1, 2]) {
          const at = Math.min(dur, Math.max(0, t + d / FPS)), w = upper(idle.clone(), src, at).fk();
          l.p.add(split(M.clone().multiply(gunAt(at, w).invert()).multiply(of(w.hand_l))).p.multiplyScalar(0.2));
        }
        l.p.y = Math.max(0.06, l.p.y);
        // the start and the end are the pose that lies
        const B = base.fk(), join = ease(u * dur / 0.15) * ease((1 - u) * dur / 0.15);
        for (const [h, s] of [[r, 'r'], [l, 'l']]) { h.p.lerpVectors(B[`hand_${s}`].p, h.p.clone(), join); h.q.copy(B[`hand_${s}`].q.clone().slerp(h.q, join)); }
        for (const [h, s] of [[r, 'r'], [l, 'l']]) {
          // the elbow turns about the line shoulder - hand toward its side, over the floor, by a few degrees in a frame
          const from = P.fk()[`upperarm_${s}`].p, line = h.p.clone().sub(from).normalize(), flat = (v) => v.clone().addScaledVector(line, -v.dot(line)).normalize();
          const was = flat(elbow[s]), want = flat(home[s]), turn = Math.atan2(was.clone().cross(want).dot(line), was.dot(want));
          elbow[s] = was.applyAxisAngle(line, Math.max(-0.12, Math.min(0.12, turn)));
          arm(P, s, h.p, elbow[s], h.q);
        }
        P.mix(base, 1 - ease((1 - u) * dur / 0.5), ARMS);
        if (track) {
          const at = join < 1 ? { p: G0.p.clone().lerp(now.p, join), q: G0.q.clone().slerp(now.q, join) } : now;
          track.p.push(...at.p.toArray().map((x) => +x.toFixed(4)));
          track.q.push(...at.q.toArray().map((x) => +x.toFixed(4)));
        }
        return P;
      }, UPPER);
      if (track) (guns3[g.id] ??= {})[kind] = track;
    }
  }

  // ---- the charge in the right hand, on the open palm before the belly, and the hand that puts it on a wall
  const charge = {};
  {
    const hold = (to, fwd, inward) => arm(close(idle.clone(), 'r').mix(idle, 0.6, /^(thumb|index|middle|ring|pinky)_/), 'r', to, V(-0.7, -1, -0.5), handQ('r', fwd, inward));
    const rest = hold(V(-0.17, 1.06 * k, 0.33), V(0.25, 0.08, 1), V(0, 1, 0)), W = rest.fk();
    // the bottom of the charge (its origin) lies on the palm, its long side along the hand
    const mid = W.middle_01_r.p.clone().lerp(W.hand_r.p, 0.25).add(V(0, 0.022, 0));
    const at = split(of(W.hand_r).invert().multiply(mat(mid, rot(Y, 14))));
    charge.p = at.p.toArray().map((x) => +x.toFixed(4));
    charge.q = at.q.toArray().map((x) => +x.toFixed(4));
    add('HoldC4', 2 / FPS, () => rest.clone(), RIGHT_ARM);
    const back = hold(V(-0.22, 1.15 * k, 0.24), V(0.1, 0.6, 1), V(0, 0.4, 1)), on = hold(V(-0.12, 1.24 * k, 0.60), V(0.05, 1, 0.25), V(0, -0.1, 1));
    add('PlantC4', 0.9, keys([[0, rest], [0.22, back], [0.45, on], [0.62, on], [1, rest]]), RIGHT_ARM);
  }

  // ---- a grenade: the left hand takes it from the vest to the right one (with the gun), which holds the ring; then the hand
  // goes behind the ear and waits (the end of ThrowReady). The gun stays in the right hand: its fingers have no tracks.
  // Of a player who lies only the left arm moves: the gun lies as in AimProne_<w>.
  const thrown = {};
  {
    const r4 = (a) => a.map((x) => +x.toFixed(4)), hands = {}, frame = {}, bend = {};
    for (const s of ['l', 'r']) {
      hands[s] = grasper(file, S, s, palm[s], grip);
      frame[s] = r4(hands[s].H.toArray());
      // the hinge of the elbow in the frames of the two bones of the arm
      const [a, b, c] = ['upperarm', 'lowerarm', 'hand'].map((n) => G[`${n}_${s}`]), h = b.p.clone().sub(a.p).cross(c.p.clone().sub(b.p)).normalize();
      bend[s] = [a, b].map((o) => r4(h.clone().applyQuaternion(o.q.clone().invert()).toArray()));
    }
    const pack = (q) => Object.fromEntries(Object.entries(q).map(([n, v]) => [n, r4(v.toArray())]));
    const hold = {}, size = k < 0.95 ? 0.9 : 1;
    for (const shape of ['egg', 'stick']) {
      const g = hands.l.solve(shape, { f: 0.086 * size, l: 0 }, { lever: shape === 'egg' ? 0.004 : 0 }), tip = hands.l.skinAt('thumb', g.angles.thumb).filter((v) => v.bone === 'thumb_03_l');
      const pad = tip.reduce((o, v) => o.add(v.p), V(0, 0, 0)).divideScalar(tip.length).sub(g.c);
      // the frame of the grenade: +Y to the fuze (the side of the thumb), +X to the pad of the thumb: there is the lever
      const x = V(pad.x, pad.y, 0).normalize(), y = V(0, 0, -1);
      const q = new Q().setFromRotationMatrix(new THREE.Matrix4().makeBasis(x, y, x.clone().cross(y)));
      const H1 = hands.l.H.clone().invert();      // into the frame of the bone hand_l
      hold[shape] = { p: r4(g.c.clone().applyQuaternion(H1).toArray()), q: r4(H1.clone().multiply(q).toArray()), fingers: pack(g.q), solved: g };
      console.log(`anims_${body}: grasp ${shape}`, JSON.stringify(g.miss));
    }
    // the right hand: the forefinger in the ring, the grasp of the cap of a smoke grenade; the left hand open
    const hook = { index: [16, 38, 30, 0], middle: [62, 80, 45, 0], ring: [70, 85, 48, 0], pinky: [72, 85, 48, 0], thumb: [20, 28, 0, 0, 0] };
    const ring = hands.r.joint('index', hook.index, 2).lerp(hands.r.joint('index', hook.index, 3), 1.15);
    const cap = hands.r.solve('stick', { f: 0.086 * size, l: 0 });
    const open = { index: [12, 14, 8, 4], middle: [10, 14, 8, 0], ring: [14, 16, 10, -3], pinky: [18, 18, 10, -6], thumb: [2, 8, 0, 0, 0] };
    const H1r = hands.r.H.clone().invert();
    Object.assign(thrown, { frame, bend, hold: Object.fromEntries(Object.entries(hold).map(([n, { solved, ...o }]) => [n, o])),
      ring: { p: r4(ring.applyQuaternion(H1r).toArray()), fingers: pack(hands.r.locals(hook)) },
      cap: { p: r4(cap.c.clone().applyQuaternion(H1r).toArray()), fingers: pack(cap.q) }, open: pack(hands.l.locals(open)) });

    // Keys on an even way (Catmull-Rom over uneven times): [time, { name: number or vector }]; a name that a key does not
    // have keeps its way between its neighbours.
    const track = (list) => {
      const names = [...new Set(list.flatMap(([, v]) => Object.keys(v)))], tr = {};
      for (const n of names) tr[n] = list.filter(([, v]) => v[n] !== undefined).map(([t, v]) => [t, [v[n]].flat()]);
      return (t) => Object.fromEntries(names.map((n) => {
        const K = tr[n], i = Math.max(0, Math.min(K.length - 2, K.findLastIndex(([a]) => a <= t))), [t1, b] = K[i], [t2, c] = K[i + 1];
        const h = t2 - t1, u = Math.min(1, Math.max(0, (t - t1) / h)), a = K[i - 1], d = K[i + 2], u2 = u * u, u3 = u2 * u;
        const v = b.map((x, j) => {
          const m1 = a ? (c[j] - a[1][j]) / (t2 - a[0]) : 0, m2 = d ? (d[1][j] - x) / (d[0] - t1) : 0;
          return (2 * u3 - 3 * u2 + 1) * x + (u3 - 2 * u2 + u) * h * m1 + (3 * u2 - 2 * u3) * c[j] + (u3 - u2) * h * m2;
        });
        return [n, v.length === 1 ? v[0] : V(...v)];
      }));
    };
    const gunHand = idle.clone();
    for (const n in C.Aim_ak74m.tracks) gunHand.q[n].copy(aimed.q[n]);
    const lies = prone.clone(), low = sample(S, C.AimProne_ak74m, 0);
    for (const n in C.AimProne_ak74m.tracks) lies.q[n].copy(low.q[n]);
    const fingers = (P, from, g, o) => {      // g: 0 as at the gun .. 1 round the grenade, o: 1 open after the release
      for (const n in hold.egg.solved.q) P.q[n].copy(from.q[n]).slerp(hold.egg.solved.q[n], Math.min(1, Math.max(0, g))).slerp(openQ[n], Math.min(1, Math.max(0, o)));
      return P;
    };
    const openQ = hands.l.locals(open), headAt = idle.fk().head.q;
    const stand = (v) => {
      const P = idle.clone();
      lean(P, v.lean, v.side, v.turn);
      const W = P.fk();
      P.setWorld('neck_01', W.neck_01.q.clone().slerp(rot(Y, -v.turn * 0.6).multiply(rot(X, -v.lean * 0.5)).multiply(W.neck_01.q), 0.8));
      P.setWorld('head', P.fk().head.q.slerp(headAt, 0.8));
      P.turn('clavicle_l', rot(Z, v.lift ?? 0));
      for (const n in P.q) if (ARMS.test(n) && n.endsWith('_r')) P.q[n].copy(gunHand.q[n]);
      arm(P, 'r', v.R.clone().multiplyScalar(k), V(-1, -0.8, -0.5), rot(Y, v.gunY ?? 0).multiply(rot(X, -v.up)).multiply(AW));
      arm(P, 'l', v.L.clone().multiplyScalar(k), v.pole, handQ('l', v.f, v.p));
      return fingers(P, gunHand, v.g, v.o ?? 0);
    };
    const flat = (v) => {
      const P = lies.clone();
      arm(P, 'l', v.L.clone().multiplyScalar(k), v.pole, handQ('l', v.f, v.p));
      return fingers(P, lies, v.g, v.o ?? 0);
    };
    const NO_FINGERS_R = /^(spine_0\d|neck_01|head|(clavicle|upperarm|lowerarm|hand)_[lr]|(thumb|index|middle|ring|pinky)_0\d_l)$/;
    const O = THROW.over, U = THROW.under, D = THROW.ready;
    // from the gun: the frame of the left hand on it
    const start = (P) => {
      const W = P.fk(), q = W.hand_l.q.clone().multiply(hands.l.H.clone().invert()), e = W.lowerarm_l.p.clone().sub(W.upperarm_l.p.clone().add(W.hand_l.p).multiplyScalar(0.5)).normalize();
      return { L: W.hand_l.p.clone().divideScalar(k).toArray(), f: V(1, 0, 0).applyQuaternion(q).toArray(), p: V(0, 1, 0).applyQuaternion(q).toArray(), pole: e.toArray() };
    };
    const sG = start(gunHand), sP = start(lies);
    const cocked = { turn: 28, lean: -7, side: -4, lift: 10, L: [0.36, 1.63, -0.02], f: [0.1, 0.85, -0.5], p: [-0.35, 0.45, 0.8], pole: [1, -0.6, 0.1], R: [-0.2, 1.22, 0.36], up: -10, gunY: -6, g: 1, o: 0 };
    const clipOf = (name, dur, pose, list, only) => { const at = track(list); add(name, dur, (u) => pose(at(u * dur)), only); };
    clipOf('ThrowReady', D, stand, [
      [0, { turn: -26, lean: 4, side: 0, lift: 0, ...sG, R: [-0.169, 1.45, 0.31], up: 0, gunY: 0, g: 0, o: 0 }],
      [THROW.grab, { turn: -14, lean: 7, side: 2, lift: 0, L: [0.19, 1.13, 0.2], f: [-0.35, -0.55, 0.6], p: [-0.8, 0.1, -0.5], pole: [0.75, -0.9, -0.6], R: [-0.19, 1.27, 0.33], up: -15, g: 0.8 }],
      [0.29, { turn: -8, lean: 6, side: 0, L: [0.09, 1.30, 0.29], f: [-0.7, 0.25, 0.6], p: [-0.6, 0, -0.75], pole: [0.75, -1, -0.1], R: [-0.17, 1.24, 0.31], up: -19, gunY: -8, g: 1 }],
      [THROW.pin, { turn: -2, lean: 4, L: [0.13, 1.34, 0.28], f: [-0.6, 0.35, 0.6], p: [-0.7, 0.05, -0.6], pole: [0.75, -1, -0.1], R: [-0.2, 1.21, 0.32], up: -18, gunY: -8 }],
      [D, cocked],
    ], NO_FINGERS_R);
    clipOf('ThrowOver', O.dur, stand, [
      [0, cocked],
      [0.09, { turn: 36, lean: -11, side: -7, lift: 14, L: [0.36, 1.60, -0.13], f: [0.1, 0.65, -0.75], p: [-0.3, 0.6, 0.7], pole: [1, -0.3, 0.3], R: [-0.17, 1.27, 0.40], up: -6, g: 1, o: 0 }],
      [O.release, { turn: -10, lean: 9, side: 5, lift: 16, L: [0.17, 1.84, 0.36], f: [-0.05, 0.75, 0.65], p: [-0.1, -0.65, 0.75], pole: [1, 0.1, 0.1], R: [-0.24, 1.17, 0.28], up: -14, g: 0.9, o: 0.15 }],
      [0.29, { turn: -34, lean: 17, side: 4, lift: 6, L: [0.0, 1.40, 0.55], f: [-0.3, -0.45, 0.85], p: [-0.35, -0.85, -0.4], pole: [1, -0.2, 0.2], R: [-0.27, 1.12, 0.2], up: -18, o: 1 }],
      [0.42, { turn: -36, lean: 16, side: 1, lift: 0, L: [-0.05, 1.08, 0.40], f: [-0.4, -0.75, 0.5], p: [-0.6, -0.3, -0.75], pole: [1, -0.4, -0.2], R: [-0.25, 1.15, 0.24], up: -17, o: 0.8 }],
      [O.dur, { turn: -26, lean: 6, side: 0, lift: 0, L: [0.0, 1.30, 0.44], f: [-0.5, 0.2, 0.8], p: [-0.4, 0.8, 0.1], pole: [0.8, -1, 0], R: [-0.18, 1.36, 0.31], up: -6, gunY: 0, g: 0.2, o: 0.5 }],
    ], NO_FINGERS_R);
    clipOf('ThrowUnder', U.dur, stand, [
      [0, cocked],
      [0.09, { turn: 24, lean: 4, side: -6, L: [0.37, 1.30, 0.19], f: [0.15, 0.35, 0.75], p: [-0.7, 0.4, -0.1], pole: [1, -0.7, -0.5] }],
      [0.19, { turn: 14, lean: 10, side: -7, lift: 0, L: [0.33, 0.95, -0.10], f: [0.1, -0.85, -0.45], p: [-0.35, -0.35, 0.8], pole: [0.8, -0.2, -1], R: [-0.2, 1.2, 0.35], up: -13, g: 1, o: 0 }],
      [U.release, { turn: -8, lean: 9, side: -2, lift: 2, L: [0.18, 1.12, 0.47], f: [-0.05, 0.15, 1], p: [-0.1, 1, -0.1], pole: [0.8, -0.8, -0.6], R: [-0.22, 1.18, 0.31], up: -15, g: 0.9, o: 0.15 }],
      [0.42, { turn: -16, lean: 5, side: 0, lift: 6, L: [0.12, 1.42, 0.46], f: [-0.05, 0.8, 0.6], p: [-0.1, 0.6, -0.8], pole: [1, -0.8, 0], R: [-0.22, 1.2, 0.3], up: -14, o: 1 }],
      [U.dur, { turn: -26, lean: 5, side: 0, lift: 0, L: [0.02, 1.32, 0.45], f: [-0.5, 0.3, 0.8], p: [-0.4, 0.8, 0], pole: [0.8, -1, 0], R: [-0.18, 1.38, 0.31], up: -5, gunY: 0, g: 0.2, o: 0.5 }],
    ], NO_FINGERS_R);
    // lying: the gun and the chest stay, the hand goes over the floor
    const cockedLow = { L: [0.20, 0.40, 0.46], f: [0.35, 0.75, -0.3], p: [-0.5, 0.3, 0.8], pole: [1, 0.1, -0.5], g: 1, o: 0 };
    clipOf('ThrowReadyLow', D, flat, [
      [0, { ...sP, g: 0, o: 0 }],
      [THROW.grab, { L: [0.11, 0.13, 0.62], f: [-0.7, 0.1, 0.5], p: [-0.6, 0.2, -0.75], pole: [1, 0.2, -0.3], g: 0.8 }],
      [0.29, { L: [-0.03, 0.19, 0.78], f: [-0.85, 0.2, 0.4], p: [-0.4, 0, -0.9], pole: [1, 0, 0.2], g: 1 }],
      [THROW.pin, { L: [0.02, 0.22, 0.75], f: [-0.8, 0.3, 0.4], p: [-0.4, 0.1, -0.9], pole: [1, 0, 0.1] }],
      [D, cockedLow],
    ], LEFT_ARM);
    clipOf('ThrowOverLow', O.dur, flat, [
      [0, cockedLow],
      [0.09, { L: [0.23, 0.42, 0.40], f: [0.3, 0.65, -0.6], p: [-0.4, 0.5, 0.75], pole: [1, 0.2, -0.4], g: 1, o: 0 }],
      [O.release, { L: [0.02, 0.60, 0.84], f: [-0.1, 0.7, 0.7], p: [-0.1, -0.6, 0.75], pole: [1, 0.3, 0], g: 0.9, o: 0.15 }],
      [0.29, { L: [-0.09, 0.32, 1.0], f: [-0.2, -0.3, 0.95], p: [-0.3, -0.9, -0.3], pole: [1, 0.2, 0], o: 1 }],
      [O.dur, { L: [-0.16, 0.17, 0.92], f: [-0.6, 0.1, 0.8], p: [-0.3, 0.9, 0], pole: [1, 0.1, 0], g: 0.2, o: 0.5 }],
    ], LEFT_ARM);
    clipOf('ThrowUnderLow', U.dur, flat, [
      [0, cockedLow],
      [0.17, { L: [0.31, 0.20, 0.40], f: [0.85, 0.1, -0.2], p: [0.2, 0.3, 0.9], pole: [0.6, 0.6, -1], g: 1, o: 0 }],
      [U.release, { L: [0.18, 0.22, 0.86], f: [0.3, 0.2, 0.9], p: [-0.7, 0.6, 0.2], pole: [1, 0.3, -0.3], g: 0.9, o: 0.15 }],
      [0.42, { L: [0.0, 0.33, 0.97], f: [-0.5, 0.45, 0.75], p: [-0.7, 0.3, -0.6], pole: [1, 0.2, 0], o: 1 }],
      [U.dur, { L: [-0.14, 0.18, 0.92], f: [-0.6, 0.1, 0.8], p: [-0.3, 0.9, 0], pole: [1, 0.1, 0], g: 0.2, o: 0.5 }],
    ], LEFT_ARM);
  }

  writeClips(`${ROOT}data/glb/anims_${body}.glb`, S, out);
  return { S, out, meta, path, prone: guns3, charge, thrown };
}

export async function buildAll() {
  const res = {}, speeds = {}, car = {}, prone = {}, charge = {}, thrown = { ...THROW };
  for (const body of ['m', 'f']) {
    res[body] = build(body, await readFile(`${ROOT}web/public/chars_${body}.glb`));
    for (const [n, v] of Object.entries(res[body].meta)) (speeds[n] ??= {})[body] = +v.toFixed(4);
    car[body] = Object.fromEntries(Object.entries(res[body].path).map(([n, v]) => [n, v.map((x) => +x.toFixed(4))]));
    prone[body] = res[body].prone;
    charge[body] = res[body].charge;
    thrown[body] = res[body].thrown;
  }
  writeFileSync(`${ROOT}web/public/anims_meta.json`, JSON.stringify({ speeds, turn: TURN, rung: RUNG, sills: SILLS, car, prone, charge, throw: thrown }));
  writeFileSync(`${ROOT}web/public/chars_meta.json`, JSON.stringify(chars, null, 1));
  writeFileSync(`${ROOT}web/public/weapon_anims.json`, JSON.stringify(parts));
  return res;
}

if (import.meta.main) {
  const res = await buildAll();
  for (const [b, { out }] of Object.entries(res)) console.log(b, Object.entries(out).map(([n, c]) => `${n} ${((c.frames.length - 1) / FPS).toFixed(2)}`).join(', '));
}
