// The arms on the guns that are modelled by us (blender/build_guns.py): `gunClips` makes Aim_<w>, AimProne_<w> and FP_<w>_<clip> for
// tools/build_anims.mjs, and the tracks of the moving parts for weapon_anims.json. The body, the idle sway and the fingers come from the
// clips of the gun `from`; the hands go to the places of GUNS with a 2-bone IK.
//
// All places are in the frame of the gun as in blender/weapons/gun_kit.py: mm, x to the right, y to the muzzle, z up, the origin on the bore
// over the trigger. A hand = { p: the centre of the palm on the surface, f: wrist -> knuckles, n: out of the palm }; with `on` it goes with that
// part. Keys: [time in s, value]; a hand 'grip' = its place at rest.
import { FPS, Pose, THREE, sample } from './anim_lib.mjs';
import { GUNS } from './gun_moves.mjs';

const M4 = THREE.Matrix4, Q = THREE.Quaternion, V3 = THREE.Vector3, ONE = new V3(1, 1, 1);
const V = (a) => new V3(...a), mat = (p, q) => new M4().compose(p, q, ONE), of = (o) => mat(o.p, o.q);
const split = (m) => { const p = new V3(), q = new Q(); m.decompose(p, q, new V3()); return { p, q }; };
const ease = (k) => { const c = Math.min(1, Math.max(0, k)); return c * c * (3 - 2 * c); };
const AXES = new M4().set(1, 0, 0, 0, 0, 0, 1, 0, 0, -1, 0, 0, 0, 0, 0, 1), BACK = AXES.clone().invert();      // Blender -> glTF
const DEG = Math.PI / 180, UPPER = /^(spine_0\d|neck_01|head|(clavicle|upperarm|lowerarm|hand|thumb_0\d|index_0\d|middle_0\d|ring_0\d|pinky_0\d)_[lr])$/;
const FINGER = { l: /^(thumb|index|middle|ring|pinky)_0\d_l$/, r: /^(thumb|index|middle|ring|pinky)_0\d_r$/ };

/** The frame of a palm in the axes of the gun (glTF, m). */
function palm({ p, f, n }) {
  const y = V(f).normalize(), z = V(n), x = y.clone().cross(z.addScaledVector(y, -z.dot(y)).normalize());
  return AXES.clone().multiply(new M4().makeBasis(x, y, z).setPosition(V(p).multiplyScalar(0.001)));
}
/** A move of a part: [x, y, z] mm and turns [rx, ry, rz] in degrees about `pivot` (mm). */
function move(at, turn, pivot) {
  const q = new Q().setFromEuler(new THREE.Euler(...turn.map((d) => d * DEG), 'ZYX')), c = V(pivot).multiplyScalar(0.001);
  const m = new M4().makeTranslation(c.clone().add(V(at).multiplyScalar(0.001))).multiply(new M4().makeRotationFromQuaternion(q)).multiply(new M4().makeTranslation(c.negate()));
  return AXES.clone().multiply(m).multiply(BACK);
}
/** The two keys round `t` and how far it is from the first to the second. */
function span(keys, t) {
  let i = 0;
  while (i < keys.length - 2 && keys[i + 1][0] <= t) i++;
  const a = keys[i], b = keys[Math.min(keys.length - 1, i + 1)], u = b[0] > a[0] ? Math.min(1, Math.max(0, (t - a[0]) / (b[0] - a[0]))) : 1;
  return [a, b, 0.35 * u + 0.65 * ease(u), i];
}
const mix = (a, b, k) => a.map((x, i) => x + (b[i] - x) * k);

export function gunClips(body, S, C, chars, { grip, arm }) {
  const idle = sample(S, C.Idle, 0), parts = {}, clips = {};
  const upper = (base, c, t) => { const P = base.clone(), F = sample(S, c, t); for (const n in c.tracks) P.q[n].copy(F.q[n]); return P; };
  const relaxed = idle.clone();
  for (const [id, g] of Object.entries(GUNS)) {
    const src = g.from, at0 = chars.aim[body][src], A = upper(idle, C[`Aim_${src}`], 0), W = A.fk();
    const G0 = mat(V(at0.pos), new Q(...at0.quat)), hold = of(W.hand_r).invert().multiply(G0);      // the gun `from` in its right hand
    // the bone of a hand against the frame of its palm
    const K = Object.fromEntries(['r', 'l'].map((s) => [s, G0.clone().multiply(palm(g.was[s])).invert().multiply(of(W[`hand_${s}`]))]));
    const shift = move(g.shift ?? [0, 0, 0], [0, 0, 0], [0, 0, 0]), rest = { r: palm(g.r), l: palm(g.l) };
    const fists = { grip: A, fist: grip, open: relaxed };
    const bend = (P, s, name) => {
      const [x, y, k] = Array.isArray(name) ? name : [name, name, 0];
      for (const n in P.q) if (FINGER[s].test(n)) P.q[n].copy(fists[x].q[n]).slerp(fists[y].q[n], k);
    };
    const miss = {}, far = new V3();      // far: what the last `reach` missed
    // both hands on their places of the gun `G`
    const reach = (base, G, r, l, tag) => {
      const P = base.clone(), B = base.fk();
      for (const [s, m] of [['r', r], ['l', l]]) {
        const h = split(G.clone().multiply(m).multiply(K[s])), a = B[`upperarm_${s}`].p, b = B[`lowerarm_${s}`].p, c = B[`hand_${s}`].p;
        const pole = b.clone().sub(a.clone().add(c).multiplyScalar(0.5)).normalize().add(V(s === 'r' ? [-0.25, -0.35, 0] : [0.25, -0.35, 0]));
        arm(P, s, h.p, pole, h.q);
        const off = P.fk()[`hand_${s}`].p.clone().sub(h.p);
        miss[tag] = Math.max(miss[tag] ?? 0, off.length());
        if (off.length() > far.length()) far.copy(off);
      }
      return P;
    };
    const still = (name, base, G) => {
      const P = reach(base, G, rest.r, rest.l, name);
      bend(P, 'r', g.fingers?.r ?? 'grip');
      bend(P, 'l', g.fingers?.l ?? 'grip');
      clips[name] = [P, P.clone()];
      return P;
    };
    const G = G0.clone().multiply(shift), at = split(G);
    const gripped = of(still(`Aim_${id}`, A, G).fk().hand_r).invert().multiply(G);      // the gun in the right hand at rest
    chars.aim[body][id] = { pos: at.p.toArray().map((x) => +x.toFixed(5)), quat: at.q.toArray().map((x) => +x.toFixed(6)) };
    const prone = upper(sample(S, C.ProneIdle, 0), C[`AimProne_${src}`], 0);
    still(`AimProne_${id}`, prone, of(prone.fk().hand_r).multiply(hold).multiply(shift));

    const info = parts[id] = { fps: FPS, clips: {} };
    const track = () => ({ p: [], q: [] }), put = (t, m) => { const o = split(m); t.p.push(...o.p.toArray().map((x) => +x.toFixed(4))); t.q.push(...o.q.toArray().map((x) => +x.toFixed(4))); };
    const gunOf = (P) => of(P.fk().hand_r).multiply(hold).multiply(shift);
    const write = (name, dur, loop, frame, events = [], show = null) => {
      const n = Math.round(dur * FPS), own = { W: { [body]: track() } }, frames = [];
      let leaves = false;      // the right hand leaves the grip: only then the gun has a way of its own
      for (let i = 0; i <= n; i++) {
        const t = Math.min(dur, i / FPS), f = frame(t);
        frames.push(f.P);
        put(own.W[body], f.G);
        const held = split(of(f.P.fk().hand_r).multiply(gripped)), now = split(f.G);
        leaves ||= held.p.distanceTo(now.p) > 0.001 || held.q.angleTo(now.q) > 0.01;
        for (const [role, m] of Object.entries(f.parts ?? {})) put(own[role] ??= track(), m);
      }
      if (!leaves) delete own.W;
      clips[`FP_${id}_${name}`] = frames;
      info.clips[name] = { duration: +(n / FPS).toFixed(4), loop, events, ...(show ? { show } : {}), ...own };
    };
    // the clips of the gun `from` with the hands on this gun
    for (const name of ['idle', 'draw', 'fire']) {
      if (g.clips[name]) continue;
      const c = C[`FP_${src}_${name}`];
      write(name, c.duration, name === 'idle', (t) => {
        const B = upper(idle, c, t), U = gunOf(B), P = reach(B, U, rest.r, rest.l, name);
        bend(P, 'r', g.fingers?.r ?? 'grip');
        bend(P, 'l', g.fingers?.l ?? 'grip');
        const own = {}, zero = [0, 0, 0];
        if (name === 'fire' && g.cycle) own.bolt = move([0, -g.cycle * Math.sin(Math.PI * Math.min(1, t / 0.11)), 0], zero, zero);
        if (name === 'fire' && g.spin) own[g.spin.role] = move(zero, mix(zero, g.spin.turn, t >= c.duration - 1e-6 ? 0 : ease((t - g.spin.from) / (g.spin.to - g.spin.from))), g.pivot[g.spin.role]);
        return { P, G: U, parts: own };
      });
    }
    // our own clips, from keys
    const B0 = upper(idle, C[`FP_${src}_idle`], 0), U0 = gunOf(B0);
    for (const [name, k] of Object.entries(g.clips)) {
      const roles = k.parts ?? {}, N = Math.round(k.dur * FPS), nearer = Array.from({ length: N + 1 }, () => new V3());
      const frame = (t) => {
        const now = {};
        for (const [role, keys] of Object.entries(roles)) {
          const [a, b, e] = span(keys, t);
          now[role] = move(mix(a[1], b[1], e), mix(a[2] ?? [0, 0, 0], b[2] ?? [0, 0, 0], e), g.pivot?.[role] ?? [0, 0, 0]);
        }
        const hand = (s) => {
          const keys = k[s];
          if (!keys) return rest[s];
          const one = (v) => v === 'grip' ? rest[s] : (v.on ? now[v.on].clone() : new M4()).multiply(palm(v));
          const [a, b, e, i] = span(keys, t), x = split(one(a[1])), y = split(one(b[1]));
          // an even way through the keys
          const pa = keys[i - 1] ? split(one(keys[i - 1][1])).p : x.p, pd = keys[i + 2] ? split(one(keys[i + 2][1])).p : y.p;
          const same = a[1] === b[1], u = same ? e : Math.min(1, Math.max(0, (t - a[0]) / Math.max(1e-6, b[0] - a[0])));
          const p = x.p.clone().lerp(y.p, e);
          if (!same) {
            const w = u * u * (1 - u) * (1 - u) * 4;
            p.addScaledVector(x.p.clone().sub(pa), w * 0.25).addScaledVector(y.p.clone().sub(pd), w * 0.25);
          }
          return mat(p, x.q.slerp(y.q, e));
        };
        const [a, b, e] = span(k.gun ?? [[0, [0, 0, 0]], [k.dur, [0, 0, 0]]], t);
        const U = U0.clone().multiply(move(mix(a[1], b[1], e), mix(a[2] ?? [0, 0, 0], b[2] ?? [0, 0, 0], e), [0, -150, -60])).premultiply(new M4().makeTranslation(nearer[Math.min(N, Math.round(t * FPS))]));
        far.set(0, 0, 0);
        const P = reach(B0, U, hand('r'), hand('l'), name);
        for (const s of ['r', 'l']) {
          const keys = k[`${s}f`];
          if (!keys) { bend(P, s, g.fingers?.[s] ?? 'grip'); continue; }
          const [x, y, e2] = span(keys, t), q = P.clone();
          bend(P, s, x[1]);
          bend(q, s, y[1]);
          P.mix(q, e2, FINGER[s]);
        }
        return { P, G: U, parts: now };
      };
      // a place that the arm cannot reach: the gun comes nearer, on a smooth way
      for (let pass = 0; pass < 4; pass++) {
        const need = nearer.map((_, i) => { frame(Math.min(k.dur, i / FPS)); return far.clone(); });
        if (Math.max(...need.map((v) => v.length())) < 0.002) break;
        const wide = need.map((_, i) => need.slice(Math.max(0, i - 4), i + 5).reduce((m, v) => v.length() > m.length() ? v : m, new V3()));
        nearer.forEach((v, i) => {
          const near = wide.slice(Math.max(0, i - 4), i + 5), edge = ease(Math.min(i, N - i) / 6);
          v.addScaledVector(near.reduce((m, x) => m.add(x), new V3()).divideScalar(near.length), edge * 1.1);
        });
      }
      delete miss[name];
      write(name, k.dur, false, frame, k.events ?? [], k.show);
    }
    const bad = Object.entries(miss).filter(([, v]) => v > 0.006).map(([n, v]) => `${n} ${(v * 1000).toFixed(0)}`);
    console.log(`gun_clips ${body} ${id}: ${Object.keys(info.clips).join(', ')}${bad.length ? `; a hand misses by mm: ${bad.join(', ')}` : ''}`);
  }
  // as clips of the body file, for the clips that build_anims.mjs makes of them
  const tracks = Object.fromEntries(Object.entries(clips).map(([name, frames]) => {
    const t = Float32Array.from(frames, (_, i) => i / FPS), bones = {};
    for (const b of S.bones) {
      if (!UPPER.test(b.name)) continue;
      let last = null;
      bones[b.name] = { rotation: { t, step: false, v: Float32Array.from(frames.flatMap((P) => { const q = P.q[b.name].clone().normalize(); if (last && last.dot(q) < 0) q.set(-q.x, -q.y, -q.z, -q.w); last = q; return q.toArray(); })) } };
    }
    return [name, { duration: (frames.length - 1) / FPS, tracks: bones }];
  }));
  return { frames: clips, tracks, parts, only: UPPER };
}
