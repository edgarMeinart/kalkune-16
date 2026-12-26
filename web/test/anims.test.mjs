// The clips of tools/build_anims.mjs as they are in web/public (packed): the bones of both bodies, closed loops, no foot or
// hand under the floor, hands and feet still on the rungs, two hands on the carried gun.
import { expect, test } from 'bun:test';
import { readFileSync } from 'node:fs';
import { readFile, sample, skeleton } from '../../tools/anim_lib.mjs';
import { SHAPES } from '../../tools/grasp.mjs';

const pub = new URL('../public/', import.meta.url).pathname;
const more = JSON.parse(readFileSync(`${pub}anims_meta.json`, 'utf8'));
const LOOPS = /^(SwimIdle|SwimFwd|Climb|Sill\d|Step[LR]|Carry_.*)$/;

for (const body of ['m', 'f']) {
  const chars = await readFile(`${pub}chars_${body}.glb`), S = skeleton(chars), { clips } = await readFile(`${pub}anims_${body}.glb`);
  const idle = sample(S, chars.clips.Idle, 0);
  // the pose of a clip over `Idle`: a clip of the legs or the arms has no other bones
  const at = (name, t) => {
    const P = sample(S, clips[name], t), out = idle.clone();
    for (const n in clips[name].tracks) {
      out.q[n].copy(P.q[n]);
      if (n === 'pelvis') out.p.copy(P.p);
    }
    return out.fk();
  };
  const frames = (name, n = 24) => Array.from({ length: n + 1 }, (_, i) => at(name, clips[name].duration * i / n));

  test(`${body}: loops close`, () => {
    for (const name of Object.keys(clips).filter((n) => LOOPS.test(n))) {
      const a = at(name, 0), b = at(name, clips[name].duration);
      for (const bone of ['hand_l', 'hand_r', 'foot_l', 'foot_r', 'head']) expect(a[bone].p.distanceTo(b[bone].p), `${name} ${bone}`).toBeLessThan(0.006);
    }
  });

  test(`${body}: nothing goes under the floor`, () => {
    for (const name of ['LieDown', 'GetUp', 'StepL', 'StepR', 'TurnL', 'TurnR', 'Sill0', 'Sill1', 'Sill2', 'Sill3', 'Sill4', 'Sill5', 'JumpLand', ...Object.keys(clips).filter((n) => n.startsWith('Prone_'))]) {
      for (const W of frames(name)) {
        for (const bone of ['foot_l', 'foot_r', 'ball_l', 'ball_r', 'calf_l', 'calf_r', 'hand_l', 'hand_r']) expect(W[bone].p.y, `${name} ${bone}`).toBeGreaterThan(0);
      }
    }
  });

  test(`${body}: no joint jumps between two frames`, () => {
    for (const name of Object.keys(clips)) {
      const n = Math.round(clips[name].duration * 30), F = frames(name, n);
      for (let i = 1; i <= n; i++) for (const bone of ['hand_l', 'hand_r', 'foot_l', 'foot_r', 'lowerarm_l', 'calf_l', 'calf_r', 'head']) expect(F[i][bone].p.distanceTo(F[i - 1][bone].p), `${name} ${bone} frame ${i}`).toBeLessThan(0.24);
    }
  });

  test(`${body}: a hand or a foot that holds a rung stands still in the world`, () => {
    const H = 2 * more.rung, n = 50, F = frames('Climb', n);
    for (const [bone, off] of [['hand_l', 0], ['foot_r', 0], ['hand_r', 0.5], ['foot_l', 0.5]]) {
      const held = [];
      for (let i = Math.round(off * n) + 1; i < Math.round((off + 0.62) * n); i++) held.push(F[i % n][bone].p.y + i / n * H);
      expect(Math.max(...held) - Math.min(...held), bone).toBeLessThan(0.015);
    }
  });

  test(`${body}: a planted foot does not slide while the root turns or goes aside`, () => {
    const n = 40, ease = (k) => k * k * (3 - 2 * k);
    for (const [name, s] of [['TurnL', 1], ['TurnR', -1]]) {
      const F = frames(name, n), last = s > 0 ? 'foot_r' : 'foot_l';
      const world = (i) => F[i][last].p.clone().applyAxisAngle({ x: 0, y: 1, z: 0 }, s * more.turn * Math.PI / 180 * ease(i / n));
      for (let i = 1; i < n * 0.42; i++) expect(world(i).distanceTo(world(0)), name).toBeLessThan(0.02);
    }
    for (const [name, s] of [['StepL', 1], ['StepR', -1]]) {
      const F = frames(name, n), d = clips[name].duration;
      const x = (i) => F[i].foot_l.p.x + s * more.speeds[name][body] * d * i / n;
      for (let i = 1; i < n * 0.52; i++) expect(Math.abs(x(i) - x(0)), name).toBeLessThan(0.015);
    }
  });

  test(`${body}: the two hands of Carry_<w> are as far apart as on the aimed gun`, () => {
    for (const name of Object.keys(clips).filter((c) => c.startsWith('Carry_'))) {
      const A = idle.clone(), aim = chars.clips[name.replace('Carry', 'Aim')], P = sample(S, aim, 0);
      for (const b in aim.tracks) A.q[b].copy(P.q[b]);
      const W = A.fk(), d = W.hand_l.p.distanceTo(W.hand_r.p);
      for (const F of frames(name, 12)) expect(Math.abs(F.hand_l.p.distanceTo(F.hand_r.p) - d), name).toBeLessThan(0.008);
    }
  });

  // the pose of a clip of the upper body over the player who lies
  const lies = (c, t) => {
    const P = sample(S, c, t), out = sample(S, chars.clips.ProneIdle, 0);
    for (const n in c.tracks) out.q[n].copy(P.q[n]);
    return out.fk();
  };

  test(`${body}: a reload on the floor starts and ends in the aim pose, the hands and the elbows over the floor`, () => {
    for (const name of Object.keys(clips).filter((n) => n.startsWith('Prone_'))) {
      const aim = lies(chars.clips[`AimProne_${name.split('_')[1]}`], 0), d = clips[name].duration;
      for (const t of [0, d]) for (const b of ['hand_l', 'hand_r']) expect(lies(clips[name], t)[b].p.distanceTo(aim[b].p), `${name} ${b}`).toBeLessThan(0.02);
      let way = 0;
      for (let i = 0; i <= 40; i++) {
        const W = lies(clips[name], d * i / 40);
        for (const b of ['hand_l', 'hand_r', 'lowerarm_l', 'lowerarm_r']) expect(W[b].p.y, `${name} ${b}`).toBeGreaterThan(0.02);
        way = Math.max(way, W.hand_l.p.distanceTo(aim.hand_l.p));
      }
      expect(way, name).toBeGreaterThan(0.1);
    }
  });

  test(`${body}: the eye is over the sill, for each height and between two`, () => {
    const eye = JSON.parse(readFileSync(`${pub}chars_meta.json`, 'utf8')).eye[body][1], hips = idle.clone().fk().pelvis.p.y, H = more.sills;
    for (const [i, h] of H.entries()) {
      const at0 = eye - hips + at(`Sill${i}`, 0).pelvis.p.y - h;
      expect(Math.abs(at0 - 0.4), `sill ${h}`).toBeLessThan(h < 0.6 ? 0.15 : 0.08);
    }
    for (let i = 0; i < H.length - 1; i++) {
      const A = sample(S, clips[`Sill${i}`], 0), W = A.clone().mix(sample(S, clips[`Sill${i + 1}`], 0), 0.5).fk();
      for (const b of ['foot_l', 'foot_r', 'ball_l', 'ball_r', 'calf_r']) expect(W[b].p.y, `between ${i} and ${i + 1}: ${b}`).toBeGreaterThan(0);
    }
  });

  test(`${body}: into the car: he starts on the ground beside it and ends in the seat, the head under the roof`, () => {
    for (const [name, end, seat, out, right] of [['CarDrive', 'Drive', 0.547, 0.958, false], ['CarSitL', 'Sit', 0.564, 0.89, false], ['CarSitR', 'Sit', 0.547, 0.958, true]]) {
      const P = more.car[body][name], n = P.length / 4 - 1, sit = sample(S, chars.clips[end], 0).fk().pelvis.p;
      const F = frames(name, n), side = right ? -1 : 1;
      const world = (i, b) => F[i][b].p.clone().applyAxisAngle({ x: 0, y: 1, z: 0 }, P[i * 4 + 3]).add({ x: P[i * 4], y: P[i * 4 + 1], z: P[i * 4 + 2] });
      const ground = sit.y - seat, up = (i, b) => world(i, b).y - ground;
      expect(Math.abs(up(0, 'foot_l') - idle.fk().foot_l.p.y), name).toBeLessThan(0.02);
      expect(world(n, 'pelvis').distanceTo(sit), name).toBeLessThan(0.02);
      expect(Math.abs(P[0] * side - out), name).toBeLessThan(0.01);
      for (let i = 0; i <= n; i++) {
        for (const b of ['foot_l', 'foot_r', 'ball_l', 'ball_r']) expect(up(i, b), `${name} ${b} frame ${i}`).toBeGreaterThan(0);
        // the side of the car is 0.8 m from its middle, the seat 0.292 m (0.36 m behind)
        const x = world(i, 'head').x * side + (seat > 0.55 ? 0.36 : 0.292);
        if (x < 0.72) expect(up(i, 'head'), `${name} head frame ${i} x ${x.toFixed(2)}`).toBeLessThan(1.26);
        if (i) for (const b of ['hand_l', 'hand_r', 'foot_l', 'foot_r', 'head', 'pelvis']) expect(world(i, b).distanceTo(world(i - 1, b)), `${name} ${b} frame ${i}`).toBeLessThan(0.2);
      }
    }
  });

  // a grenade: `throw` of anims_meta.json has the times of the game (actors.js stepThrow)
  const T = more.throw, onGun = sample(S, chars.clips.AimProne_ak74m, 0);
  const low = (name, t) => {
    const P = sample(S, clips[name], t), out = sample(S, chars.clips.ProneIdle, 0);
    for (const n in chars.clips.AimProne_ak74m.tracks) out.q[n].copy(onGun.q[n]);
    for (const n in clips[name].tracks) out.q[n].copy(P.q[n]);
    return out.fk();
  };
  const PARTS = [['', at], ['Low', low]];

  test(`${body}: a throw starts from the cocked hand, and the grenade leaves it far in front of the body, over the floor`, () => {
    for (const [l, pose] of PARTS) for (const [name, info] of [['ThrowOver', T.over], ['ThrowUnder', T.under]]) {
      const end = pose(`ThrowReady${l}`, clips[`ThrowReady${l}`].duration), first = pose(name + l, 0);
      for (const b of ['hand_l', 'lowerarm_l', 'hand_r', 'head']) expect(first[b].p.distanceTo(end[b].p), `${name}${l} ${b}`).toBeLessThan(0.01);
      const W = pose(name + l, info.release / info.dur * clips[name + l].duration);
      expect(W.hand_l.p.z - W.upperarm_l.p.z, name + l).toBeGreaterThan(0.15);
      for (let i = 0; i <= 30; i++) for (const b of ['hand_l', 'hand_r', 'lowerarm_l', 'lowerarm_r']) expect(pose(name + l, clips[name + l].duration * i / 30)[b].p.y, `${name}${l} ${b}`).toBeGreaterThan(0.04);
    }
  });

  test(`${body}: the hands of a throw: no tracks for the fingers on the gun; of a player who lies only the left arm`, () => {
    for (const name of ['ThrowReady', 'ThrowOver', 'ThrowUnder']) {
      expect(Object.keys(clips[name].tracks).filter((n) => /^(thumb|index|middle|ring|pinky)_0\d_r$|^(pelvis|thigh|calf|foot)/.test(n)), name).toEqual([]);
      expect(Object.keys(clips[`${name}Low`].tracks).filter((n) => !n.endsWith('_l') || /^(thigh|calf|foot|ball)/.test(n)), `${name}Low`).toEqual([]);
    }
  });

  test(`${body}: the hand touches the grenade with the palm, the fingers and the thumb`, () => {
    const { frame, hold } = T[body];
    for (const shape of ['egg', 'stick']) {
      const G = hold[shape], P = idle.clone();
      for (const [n, q] of Object.entries(G.fingers)) P.q[n].fromArray(q);
      const W = P.fk(), q = W.hand_l.q.clone().multiply(P.q.hand_l.clone().fromArray(G.q)), mid = P.p.clone().fromArray(G.p).applyQuaternion(W.hand_l.q).add(W.hand_l.p);
      expect(frame.l.length).toBe(4);
      for (const f of ['thumb', 'index', 'middle', 'ring', 'pinky']) {
        // the last joint is in the middle of a finger about 14 mm thick
        const p = W[`${f}_03_l`].p.clone().sub(mid).applyQuaternion(q.clone().invert()), d = SHAPES[shape](p.y, Math.hypot(p.x, p.z));
        expect(d, `${shape} ${f}`).toBeGreaterThan(0.002);
        expect(d, `${shape} ${f}`).toBeLessThan(0.03);
      }
    }
  });
}
