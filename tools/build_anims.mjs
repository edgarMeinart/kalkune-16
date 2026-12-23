#!/usr/bin/env bun
// Makes the clips of the actions that the body files do not have (AGENTS.md, decision 96): swimming, the jump, the ladder,
// the window, the sill, the way down to the floor and up, the step aside, the turn on the spot, a hand that uses
// a thing, the gun carried in a run. Writes data/glb/anims_m.glb and anims_f.glb (bones and clips only) and
// web/public/anims_meta.json; then `tools/pack_glb.sh anims_m.glb anims_f.glb`.
//
//   bun tools/build_anims.mjs
//
// Two kinds of clips: motion capture of data/ual (Quaternius, CC0), retargeted as in blender/build_chars.py, and
// clips from key poses with 2-bone IK. The hands of an armed player keep their grip: the arms of `Carry_<w>` hold the
// two hands in the places that they have on the gun in the clip Aim_<w>.
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { FPS, Pose, THREE, readFile, retargeter, sample, skeleton, writeClips } from './anim_lib.mjs';

const ROOT = new URL('..', import.meta.url).pathname;
const V = (x, y, z) => new THREE.Vector3(x, y, z), Q = THREE.Quaternion;
const X = V(1, 0, 0), Y = V(0, 1, 0), Z = V(0, 0, 1);
const rot = (axis, deg) => new Q().setFromAxisAngle(axis, deg * Math.PI / 180);
const ease = (k) => { const c = Math.min(1, Math.max(0, k)); return c * c * (3 - 2 * c); };
const lerp = (a, b, k) => a + (b - a) * k, frac = (x) => x - Math.floor(x), TAU = 2 * Math.PI;
const LOWER = /^(pelvis|thigh_[lr]|calf_[lr]|foot_[lr]|ball_[lr])$/;
const ARMS = /^(clavicle|upperarm|lowerarm|hand|thumb_0\d|index_0\d|middle_0\d|ring_0\d|pinky_0\d)_[lr]$/;
const LEFT_ARM = /^(clavicle|upperarm|lowerarm|hand|thumb_0\d|index_0\d|middle_0\d|ring_0\d|pinky_0\d)_l$/;

export const RUNG = 0.3, RUNG_AHEAD = 0.41;      // m: the rungs of build_k16.py `ladder`; from the climber (the middle of the opening) to them
const TURN = 60;                                 // degrees of one turn on the spot
const SILL = 0.95;                               // m: the sill that `Vault` goes over (main.js moves the feet over the real one)
const ual = await readFile(`${ROOT}data/ual/AnimationLibrary_Godot_Standard.gltf`);
const chars = JSON.parse(readFileSync(`${ROOT}web/public/chars_meta.json`, 'utf8'));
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

  // ---- the gun on the sill: the knees and the hips bent, one foot back, a slow breath
  loop('Sill', 3, (u) => {
    const b = Math.sin(TAU * u), P = idle.clone();      // the hips of `Idle`: the aim pose stands on them
    P.setHips(V(-0.01, (0.665 + 0.005 * b) * k, -0.10));
    return legs(P, V(0.16, 0.1 * k, 0.17), V(-0.19, 0.125 * k, -0.36), 0.35, rot(Y, 8).multiply(S.by.foot_l.rest.q), rot(Y, -28).multiply(rot(X, 14)).multiply(S.by.foot_r.rest.q));
  }, LOWER);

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

  // ---- the gun in a run: the hands on the gun as in Aim_<w>, the gun across the chest, the chest of the sprint
  const run = C.Sprint, chest0 = idle.fk().spine_03;
  for (const g of guns) {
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
    }, /^(spine_0\d|neck_01|head|(clavicle|upperarm|lowerarm|hand|thumb_0\d|index_0\d|middle_0\d|ring_0\d|pinky_0\d)_[lr])$/);
    if (miss > 0.004) console.warn(`anims_${body}: Carry_${g.id}: a hand misses the gun by ${(miss * 1000).toFixed(0)} mm`);
  }

  writeClips(`${ROOT}data/glb/anims_${body}.glb`, S, out);
  return { S, out, meta };
}

export async function buildAll() {
  const res = {}, speeds = {};
  for (const body of ['m', 'f']) {
    res[body] = build(body, await readFile(`${ROOT}web/public/chars_${body}.glb`));
    for (const [n, v] of Object.entries(res[body].meta)) (speeds[n] ??= {})[body] = +v.toFixed(4);
  }
  writeFileSync(`${ROOT}web/public/anims_meta.json`, JSON.stringify({ speeds, turn: TURN, rung: RUNG }));
  return res;
}

if (import.meta.main) {
  const res = await buildAll();
  for (const [b, { out }] of Object.entries(res)) console.log(b, Object.entries(out).map(([n, c]) => `${n} ${((c.frames.length - 1) / FPS).toFixed(2)}`).join(', '));
}
