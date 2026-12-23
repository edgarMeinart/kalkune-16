// The clips of tools/build_anims.mjs as they are in web/public (packed): the bones of both bodies, closed loops, no foot or
// hand under the floor, hands and feet still on the rungs, two hands on the carried gun.
import { expect, test } from 'bun:test';
import { readFileSync } from 'node:fs';
import { readFile, sample, skeleton } from '../../tools/anim_lib.mjs';

const pub = new URL('../public/', import.meta.url).pathname;
const more = JSON.parse(readFileSync(`${pub}anims_meta.json`, 'utf8'));
const LOOPS = /^(SwimIdle|SwimFwd|Climb|Sill|Step[LR]|Carry_.*)$/;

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
    for (const name of ['LieDown', 'GetUp', 'StepL', 'StepR', 'TurnL', 'TurnR', 'Sill', 'JumpLand']) {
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
}
