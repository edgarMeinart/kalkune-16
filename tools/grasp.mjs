// The fingers round a thing for tools/build_anims.mjs (AGENTS.md, decision 96): each finger closes until the skin of the
// first-person hand lies on the surface of the thing and nothing of it goes in. A finger bends about one axis (the joints
// of a finger lie in one plane), the thumb also turns in its root.
// Frame of a hand: f = wrist -> knuckles, p = out of the palm, l = f x p. The left hand has the fuze at -l, the right at +l.
import { THREE } from './anim_lib.mjs';

const V = THREE.Vector3, Q = THREE.Quaternion;
const FINGERS = ['index', 'middle', 'ring', 'pinky'];
const RAD = Math.PI / 180;

/** The signed distance (m) to the grenades: `y` along the axis from the middle of the body, `r` from the axis. */
export const SHAPES = {
  // F-1 and RGD-5: an egg of 57 x 80 mm (the fuze is over the hand)
  egg: (y, r) => {
    const a = 0.0285, b = 0.040, k0 = Math.hypot(r / a, y / b), k1 = Math.hypot(r / (a * a), y / (b * b));
    return k1 < 1e-6 ? -a : k0 * (k0 - 1) / k1;
  },
  // RDG-2b: a tube of 46 x 242 mm
  stick: (y, r) => {
    const x = r - 0.023, z = Math.abs(y) - 0.121;
    return Math.hypot(Math.max(0, x), Math.max(0, z)) + Math.min(0, Math.max(x, z));
  },
};

/** The skin of the first-person hand `s`: for each vertex its places in the frames of its bones. */
export function handSkin(file, S, s) {
  const { json, read } = file, skin = json.skins[0], ibm = read(skin.inverseBindMatrices), out = [];
  const inv = skin.joints.map((_, i) => new THREE.Matrix4().fromArray(ibm, i * 16));
  const names = skin.joints.map((j) => json.nodes[j].name);
  for (const p of json.meshes[json.nodes.find((n) => n.name === 'fp_skin').mesh].primitives) {
    const pos = read(p.attributes.POSITION), jo = read(p.attributes.JOINTS_0), we = read(p.attributes.WEIGHTS_0);
    for (let i = 0; i < pos.length / 3; i++) {
      const v = new V().fromArray(pos, i * 3), parts = [];
      let sum = 0, best = 0;
      for (let k = 0; k < 4; k++) {
        const w = we[i * 4 + k];
        if (w < 1e-3) continue;
        parts.push({ bone: names[jo[i * 4 + k]], w, v: v.clone().applyMatrix4(inv[jo[i * 4 + k]]) });
        sum += w;
        if (w > (parts[best]?.w ?? 0)) best = parts.length - 1;
      }
      if (!parts.length || !parts[best].bone.endsWith(`_${s}`)) continue;
      for (const q of parts) q.w /= sum;
      out.push({ bone: parts[best].bone, parts });
    }
  }
  return out;
}

const chain = (f, s) => [1, 2, 3].map((i) => `${f}_0${i}_${s}`);

/**
 * A hand in its own frame: `pose(angles)` gives the local rotations of the 15 finger bones, `solve(shape, at)` closes it round
 * the thing. `palm` = the matrix that takes the frame of the bone to (f, p, l) (build_anims.mjs), `grip` = a closed hand.
 */
export function grasper(file, S, s, palm, grip) {
  const hand = `hand_${s}`, H = new Q().setFromRotationMatrix(palm);      // bone -> (f, p, l)
  const skin = handSkin(file, S, s), side = s === 'l' ? -1 : 1;
  const local = (n) => S.by[n].lp, rest = {}, axis = {}, dir = {};
  // rest rotations in the frame of the hand
  for (const f of [...FINGERS, 'thumb']) {
    let q = H.clone();
    const [a, b] = chain(f, s);
    for (const n of chain(f, s)) rest[n] = (q = q.clone().multiply(S.by[n].lq));
    dir[f] = local(b).clone().applyQuaternion(rest[a]).normalize();
    axis[f] = dir[f].clone().cross(new V(0, 1, 0)).normalize();
  }
  {
    // the hinge of the thumb: the turn of its last joints from the rest to the closed hand
    const n = `thumb_03_${s}`, d = S.by[n].lq.clone().invert().multiply(grip.q[n]);
    if (d.w < 0) d.set(-d.x, -d.y, -d.z, -d.w);
    axis.thumb = new V(d.x, d.y, d.z).normalize().applyQuaternion(rest[n]);
  }
  // world rotations (in the frame of the hand) of a finger from its angles: [bend 1, bend 2, bend 3, spread] or the thumb [bend 2, bend 3, turn f, turn p, turn l]
  const turns = (f, a) => {
    const n = chain(f, s), W = {};
    if (f === 'thumb') {
      const q = new Q().setFromEuler(new THREE.Euler(a[2] * RAD, a[3] * RAD, a[4] * RAD)), ax = axis.thumb.clone().applyQuaternion(q);
      W[n[0]] = q.clone().multiply(rest[n[0]]);
      W[n[1]] = new Q().setFromAxisAngle(ax, a[0] * RAD).multiply(q).multiply(rest[n[1]]);
      W[n[2]] = new Q().setFromAxisAngle(ax, (a[0] + a[1]) * RAD).multiply(q).multiply(rest[n[2]]);
      return W;
    }
    const sp = new Q().setFromAxisAngle(new V(0, 1, 0), a[3] * RAD), ax = axis[f].clone().applyQuaternion(sp);
    let sum = 0;
    n.forEach((x, i) => { sum += a[i]; W[x] = new Q().setFromAxisAngle(ax, sum * RAD).multiply(sp).multiply(rest[x]); });
    return W;
  };
  const places = (f, W) => {
    const n = chain(f, s), P = {};
    P[n[0]] = local(n[0]).clone().applyQuaternion(H);
    P[n[1]] = local(n[1]).clone().applyQuaternion(W[n[0]]).add(P[n[0]]);
    P[n[2]] = local(n[2]).clone().applyQuaternion(W[n[1]]).add(P[n[1]]);
    return P;
  };
  const mine = {};
  for (const f of [...FINGERS, 'thumb', 'hand']) mine[f] = skin.filter((v) => v.bone.startsWith(f));
  // the skin of finger `f` at the angles `a`, in the frame of the hand
  const skinAt = (f, a) => {
    const W = f === 'hand' ? {} : turns(f, a), P = f === 'hand' ? {} : places(f, W), out = [];
    for (const v of mine[f]) {
      const p = new V();
      for (const k of v.parts) {
        // a bone that this finger does not move: as at rest in the hand
        const q = W[k.bone] ?? (k.bone === hand ? H : rest[k.bone]);
        if (!q) continue;
        p.addScaledVector(k.v.clone().applyQuaternion(q).add(P[k.bone] ?? (rest[k.bone] ? restPlace(k.bone) : new V())), k.w);
      }
      out.push({ p, bone: v.bone });
    }
    return out;
  };
  const R = {};
  const restPlace = (n) => {
    if (!R[n]) {
      const f = n.split('_')[0], a = f === 'thumb' ? [0, 0, 0, 0, 0] : [0, 0, 0, 0], P = places(f, turns(f, a));
      Object.assign(R, P);
    }
    return R[n];
  };
  const locals = (angles) => {
    const out = {};
    for (const [f, a] of Object.entries(angles)) {
      const W = turns(f, a);
      let up = H;
      for (const n of chain(f, s)) { out[n] = up.clone().invert().multiply(W[n]).normalize(); up = W[n]; }
    }
    return out;
  };
  /** `at` = { f, l }: the middle of the thing along the hand and across it (toward the fuze side); `lever`: how far (m) it lies over the body, under the thumb. */
  const solve = (shape, at, { lever = 0 } = {}) => {
    const d = SHAPES[shape], c = new V(at.f, 0, side * at.l);
    const dist = (p) => d((p.z - c.z) * side, Math.hypot(p.x - c.x, p.y - c.y));
    // out of the palm until nothing of the palm is in it
    const palmSkin = skinAt('hand', []);
    for (c.y = 0; c.y < 0.09; c.y += 0.0005) if (palmSkin.every((v) => dist(v.p) > -0.0015)) break;
    const angles = {}, miss = {};
    for (const f of ['middle', 'index', 'ring', 'pinky', 'thumb']) {
      const n = chain(f, s), th = f === 'thumb', last = { index: angles.middle, ring: angles.middle, pinky: angles.ring }[f];
      const lo = th ? [-10, 0, -55, -45, -45] : [0, 5, 0, -7], hi = th ? [55, 70, 55, 45, 45] : [95, 105, 65, 7];
      const cost = (a) => {
        let e = 0;
        const near = [1, 1, 1];
        for (const v of skinAt(f, a)) {
          const x = dist(v.p) - (th ? lever : 0), i = n.indexOf(v.bone);
          if (x < 0) e += x * x * 3e6;
          near[i] = Math.min(near[i], Math.abs(x));
        }
        near.forEach((x, i) => { if (!th || i > 0) e += (i === 2 ? 3 : 1) * x * x * 1e6 * 0.4; });
        if (!th) {
          e += 0.0008 * (a[2] - 0.55 * a[1]) ** 2 + 0.02 * a[3] ** 2 + 0.0004 * (a[0] - 0.8 * a[1]) ** 2;
          if (last) for (let i = 0; i < 3; i++) e += 0.0008 * (a[i] - last[i]) ** 2;      // as the finger beside it
        }
        else {
          e += 0.0008 * (a[2] ** 2 + a[3] ** 2 + a[4] ** 2) + 0.0004 * (a[1] - a[0]) ** 2;
          // the pad of the thumb lies on the side of the lever, over the index finger
          const tip = skinAt(f, a).filter((v) => v.bone === n[2]).reduce((o, v) => o.add(v.p), new V()).multiplyScalar(1 / Math.max(1, mine.thumb.filter((v) => v.bone === n[2]).length));
          e += 6e3 * Math.max(0, 0.012 - (tip.z - c.z) * side) ** 2 * 10;
        }
        return e;
      };
      let best = null;
      const starts = th ? [[10, 20, 0, 0, 0], [20, 30, 25, 10, 0], [20, 30, -25, 10, 0], [10, 30, 0, 20, 25], [10, 30, 0, -20, -25]] : [[40, 50, 25, 0], [20, 60, 30, 0], [60, 30, 20, 0], ...(last ? [last] : [])];
      for (const s0 of starts) {
        const a = s0.slice();
        let e = cost(a);
        for (let step = 16; step > 0.3; step *= 0.6) for (let go = true, n = 0; go && n < 12; n++) {
          go = false;
          for (let i = 0; i < a.length; i++) for (const g of [step, -step]) {
            const was = a[i];
            a[i] = Math.min(hi[i], Math.max(lo[i], was + g));
            const e1 = cost(a);
            if (e1 < e - 1e-9) { e = e1; go = true; } else a[i] = was;
          }
        }
        if (!best || e < best.e) best = { a, e };
      }
      angles[f] = best.a;
      const x = skinAt(f, best.a).map((v) => dist(v.p) - (th ? lever : 0));
      miss[f] = [Math.min(...x), Math.min(...skinAt(f, best.a).filter((v) => v.bone === n[2]).map((v) => Math.abs(dist(v.p) - (th ? lever : 0))))].map((v) => +(v * 1000).toFixed(1));
    }
    return { c, angles, q: locals(angles), miss };
  };
  /** The place of a finger joint at the angles `a`. */
  const joint = (f, a, n) => places(f, turns(f, a))[`${f}_0${n}_${s}`];
  return { H, locals, solve, skinAt, joint };
}
