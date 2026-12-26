import * as THREE from 'three';
import PLACES from './shops.json';
import { GUN, defaultMods, GUNS } from './arsenal.js';

// The arms dealers: a tent with a counter, a rack with real guns, the dealer behind it (gear.glb, gear_meta.json of
// blender/build_gear.py). The places are in shops.json, which the server reads too (tools/points.py there). The page of
// the goods is shopView.js; the server sells (game/shop.rs).

/** [{ id, x, z, yaw, name }]: the middle of the tent; the customer stands on its −z side. */
export const SHOPS = PLACES;

const REACH = 2.6;               // m: from the dealer's counter
const SHOW = 70;                 // m: the dealer moves
const LAMP = 45;                 // m: his lamp shines at night
const ON_SHOW = ['pkp', 'rpk74m', 'm249', 'svd', 'val', 'm16', 'deagle', 'ak74m'];
const LOOKS = [2, 0, 4];
const _v = new THREE.Vector3(), _w = new THREE.Vector3(), _ray = new THREE.Ray();

/** The deepest push of a capsule (feet `y0`, top `y1`, radius `r`) at the local place (x, z) out of the boxes: { x, y, z, depth }. */
export function pushOut(boxes, x, y0, y1, z, r, out) {
  let best = 0;
  for (const [bx0, by0, bz0, bx1, by1, bz1] of boxes) {
    if (y0 >= by1 || y1 <= by0) continue;
    const cx = Math.max(bx0, Math.min(bx1, x)), cz = Math.max(bz0, Math.min(bz1, z));
    const dx = x - cx, dz = z - cz, d = Math.hypot(dx, dz);
    if (d >= r) continue;
    let depth, nx = 0, ny = 0, nz = 0;
    if (by1 - y0 < 0.3) { depth = by1 - y0; ny = 1; }            // low, or he stands on it
    else if (d > 1e-5) { depth = r - d; nx = dx / d; nz = dz / d; }
    else {
      const side = [x - bx0, bx1 - x, z - bz0, bz1 - z], f = side.indexOf(Math.min(...side));
      depth = side[f] + r;
      nx = f === 0 ? -1 : f === 1 ? 1 : 0;
      nz = f === 2 ? -1 : f === 3 ? 1 : 0;
    }
    if (depth > best) { best = depth; out.x = nx; out.y = ny; out.z = nz; out.depth = depth; }
  }
  return best > 0;
}

export function createShops({ scene, camera, world, actors, lights, autumn, lods, renderer, ready }) {
  const list = SHOPS.map((s, i) => ({ ...s, i, y: null, group: null, dealer: null, lamp: null, cos: Math.cos(s.yaw), sin: Math.sin(s.yaw) }));
  let tpl = null, meta = null, checkT = 0;

  /** `model` = the tent of gear.glb (its materials are patched), `m` = gear_meta.json. */
  function setModel(model, m) {
    meta = m;
    tpl = model;
    tpl.traverse((o) => { if (o.isMesh) o.castShadow = o.receiveShadow = true; });
  }

  function groundAt(x, z) {
    _ray.origin.set(x, 250, z);
    _ray.direction.set(0, -1, 0);
    const d = world.rayDistance(_ray, 400);
    return d < 400 ? 250 - d : null;
  }
  const toWorld = (S, x, z, out) => out.set(S.x + x * S.cos + z * S.sin, S.y, S.z - x * S.sin + z * S.cos);

  function build(S) {
    const y = groundAt(S.x, S.z);
    if (y === null) return;
    S.y = y;
    const g = S.group = new THREE.Group();
    g.name = `shop_${S.id}`;
    const model = tpl.clone(true);
    model.position.set(0, 0, 0);
    model.quaternion.identity();
    g.add(model);
    g.position.set(S.x, y, S.z);
    g.rotation.y = S.yaw;
    g.userData.k16static = true;      // its shadow is in the cache (shadows.js)
    ON_SHOW.forEach((id, i) => {
      const at = model.getObjectByName(`shop_gun_${i}`), w = GUNS.indexOf(GUN[id]);
      if (!at) return;
      const { obj } = actors.fitted(w, defaultMods(w));
      obj.traverse((o) => { if (o.isMesh) o.castShadow = o.receiveShadow = true; });
      at.add(obj);
    });
    scene.add(g);
    g.updateMatrixWorld(true);
    lods.add(g);
    renderer.shadowMap.needsUpdate = true;
    const feet = model.getObjectByName('shop_dealer');
    S.feet = feet.getWorldPosition(new THREE.Vector3());
    S.base = S.yaw;                // the dealer looks to −z of the tent
    S.turn = S.base;
    S.lampAt = model.getObjectByName('shop_lamp').getWorldPosition(new THREE.Vector3());
    S.counter = toWorld(S, 0, -1.1, new THREE.Vector3());
  }

  const _st = { pos: null, yaw: 0, pitch: 0, crouched: false, prone: false, mounted: false, swims: false, ladder: null, vel: new THREE.Vector3(), onFloor: true };
  function moveDealer(S, dt, d) {
    if (!S.dealer) {
      S.dealer = actors.create(LOOKS[S.i % LOOKS.length]);
      S.dealer.setWeapon(GUNS.indexOf(GUN.aks74u), defaultMods(GUNS.indexOf(GUN.aks74u)));
    }
    S.dealer.group.visible = true;
    // he looks at a customer in front of him
    let want = S.base;
    if (d < 9) {
      const a = Math.atan2(S.feet.x - camera.position.x, S.feet.z - camera.position.z), off = a - S.base;
      const rel = off - 2 * Math.PI * Math.round(off / (2 * Math.PI));
      if (Math.abs(rel) < 1.3) want = S.base + rel;
    }
    S.turn += (want - S.turn) * (1 - Math.exp(-5 * dt));
    _st.pos = S.feet;
    _st.yaw = S.turn;
    _st.pitch = -0.35;            // the gun hangs low
    S.dealer.update(dt, _st);
  }

  function near(S, dt) {
    const d = Math.hypot(camera.position.x - S.x, camera.position.z - S.z);
    if (d < SHOW) moveDealer(S, dt, d);
    else if (S.dealer) S.dealer.group.visible = false;
    const on = d < LAMP && autumn.state().day < 0.6;
    if (on && !S.lamp) S.lamp = lights.flash('shoplamp', S.lampAt);
    else if (!on && S.lamp) { S.lamp.end(); S.lamp = null; }
  }

  // the boxes of the model in the frame of the tent
  const inside = (S, p, out) => {
    const dx = p.x - S.x, dz = p.z - S.z;
    return out.set(dx * S.cos - dz * S.sin, p.y - S.y, dx * S.sin + dz * S.cos);
  };
  const _push = { x: 0, y: 0, z: 0, depth: 0 }, _res = { normal: new THREE.Vector3(), depth: 0 };

  return {
    list,
    setModel,
    update(dt) {
      if (!tpl) return;
      checkT -= dt;
      if (checkT <= 0) {
        checkT = 1;
        for (const S of list) if (!S.group && ready(S.x, S.z)) build(S);
      }
      for (const S of list) if (S.group) near(S, dt);
    },
    /** The push of the own capsule out of the tents, or false. */
    collide(capsule) {
      for (const S of list) {
        if (!S.group || Math.abs(capsule.start.x - S.x) > 6 || Math.abs(capsule.start.z - S.z) > 6) continue;
        inside(S, capsule.start, _v);
        if (!pushOut(meta.boxes, _v.x, _v.y - capsule.radius, _v.y + capsule.end.y - capsule.start.y + capsule.radius, _v.z, capsule.radius, _push)) continue;
        _res.normal.set(_push.x * S.cos + _push.z * S.sin, _push.y, -_push.x * S.sin + _push.z * S.cos);
        _res.depth = _push.depth;
        return _res;
      }
      return false;
    },
    /** The first box of a tent on a ray within `max`: { dist, normal, surface } or null. */
    ray(o, d, max) {
      let best = null;
      for (const S of list) {
        if (!S.group) continue;
        inside(S, o, _v);
        _w.set(d.x * S.cos - d.z * S.sin, d.y, d.x * S.sin + d.z * S.cos);
        for (const b of meta.boxes) {
          let t0 = 0, t1 = best?.dist ?? max, axis = -1;
          for (let k = 0; k < 3 && t0 <= t1; k++) {
            const from = _v.getComponent(k), dir = _w.getComponent(k);
            if (Math.abs(dir) < 1e-9) { if (from < b[k] || from > b[k + 3]) t1 = -1; continue; }
            const a = (b[k] - from) / dir, c = (b[k + 3] - from) / dir;
            if (Math.min(a, c) > t0) { t0 = Math.min(a, c); axis = k; }
            t1 = Math.min(t1, Math.max(a, c));
          }
          if (axis < 0 || t0 > t1) continue;
          const n = [0, 0, 0];
          n[axis] = -Math.sign(_w.getComponent(axis));
          best = { dist: t0, normal: new THREE.Vector3(n[0] * S.cos + n[2] * S.sin, n[1], -n[0] * S.sin + n[2] * S.cos), surface: 'wood' };
        }
      }
      return best;
    },
    /** The shop whose counter the player at `feet` can reach, or null. */
    at(feet) {
      for (const S of list) if (S.group && Math.abs(feet.y - S.y) < 2 && Math.hypot(feet.x - S.counter.x, feet.z - S.counter.z) < REACH) return S;
      return null;
    },
    state: () => list.map((S) => ({ id: S.id, y: S.y, built: !!S.group })),
  };
}
