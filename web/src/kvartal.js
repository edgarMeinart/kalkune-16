import * as THREE from 'three';
import { house20 } from './house20.js';
import { t } from './i18n.js';
import { named } from './names.js';

// The quarter at Jubilejas iela: Kalkūnes iela 7, 9, 11 with their sheds, the shop, the youth centre, Augustplatz, the
// boiler house with the water tower of 1954, the water tower at Ķieģeļu iela and the shelter. The model is a file of its
// own (kvartal.glb, kvartal.json; blender/export_kvartal.py). The whole quarter is one house for the server and the
// numbered parts (doors, panes, lamps, switches): the last one. Its frame is the game frame; each building (`parts`) has a
// frame of its own as house 20 (house20.js). The yards at Kalkūnes iela 10-19 (blender/build_yards.py) are parts of it too: their
// buildings have `cut` and break (plans.js `planKV`), `yard` = what stands outside. The other buildings do not break.

const LABELS = { J2: 'map.youth', SHOP: 'map.shop', KM: 'map.boiler', BUNKER: 'map.bunker', VT2H: 'map.tower' };
const inside = (r, x, z, pad = 0) => x > r[0] - pad && x < r[2] + pad && z > r[1] - pad && z < r[3] + pad;
const inRing = (ring, x, z) => {
  let hit = false;
  ring.forEach(([ax, az], i) => {
    const [bx, bz] = ring[(i + 1) % ring.length];
    if ((az > z) !== (bz > z) && x < ax + (z - az) / (bz - az) * (bx - ax)) hit = !hit;
  });
  return hit;
};

/** The parts of the quarter get the numbers after those of k16_meta.json: `meta` (all lists) and the names of the panes in `root`. */
export function mergeKvartal(meta, kv, root) {
  const h = meta.houses.length, L = meta.lamps.length, S = meta.switches.length, P = meta.panes.length;
  meta.houses.push(kv.houses);
  meta.lamps.push(...kv.lamps.map((m) => ({ ...m, h, sw: m.sw < 0 ? -1 : m.sw + S })));
  meta.switches.push(...kv.switches.map((m) => ({ ...m, h, lamps: m.lamps.map((i) => i + L) })));
  meta.panes.push(...kv.panes);
  meta.kv = kv;
  // the yards: the trees of the laser scan in place of the random trees of the site
  const { kinds, list } = meta.trees;
  meta.trees.list = [...list.filter(([, x, , z]) => !kv.trees.clear.some((r) => inRing(r, x, z))), ...kv.trees.list.map(([name, ...row]) => [kinds.indexOf(name), ...row])];
  root.traverse((o) => {
    const m = /^pane__v(\d+)$/.exec(o.name);
    if (m) o.name = `pane__${P + +m[1]}`;
  });
  return h;
}

/**
 * The materials of kvartal.glb: a bare one with the name of a material of k16.glb is that material; `k16_share` = the
 * textures of a material of `sources` (roots of k16.glb and of town_parts.glb) in the colour `k16_tint`.
 */
export function shareMaterials(root, sources) {
  const have = new Map();
  for (const s of sources) s.traverse((o) => { if (o.isMesh && !have.has(o.material.name)) have.set(o.material.name, o.material); });
  const seen = new Set();
  root.traverse((o) => {
    if (!o.isMesh) return;
    const m = o.material, same = have.get(m.name);
    if (same) { o.material = same; return; }
    if (seen.has(m)) return;
    seen.add(m);
    const src = have.get(m.userData.k16_share);
    if (!src) { if (m.userData.k16_share) console.warn('kvartal: no source material', m.userData.k16_share); return; }
    for (const k of ['map', 'normalMap', 'alphaTest']) m[k] = src[k];
    if (src.userData.k16_nr) m.userData.k16_nr = src.userData.k16_nr;
    m.normalScale.copy(src.normalScale);
  });
}

/** The places of the quarter: `kv` = kvartal.json. */
export function createKvartal(kv) {
  const parts = kv.parts.map((p) => {
    const frame = house20(p);
    // the bounds in the game frame, for a quick test
    const b = [Infinity, Infinity, -Infinity, -Infinity];
    for (const r of p.rects) for (const [x, z] of [[r[0], r[1]], [r[2], r[1]], [r[2], r[3]], [r[0], r[3]]]) {
      const [gx, gz] = frame.world(x, z);
      b[0] = Math.min(b[0], gx); b[1] = Math.min(b[1], gz); b[2] = Math.max(b[2], gx); b[3] = Math.max(b[3], gz);
    }
    return { ...p, frame, b };
  });
  const area = kv.parts.reduce((a, p) => [Math.min(a[0], p.x), Math.min(a[1], p.z), Math.max(a[2], p.x), Math.max(a[3], p.z)], [1e9, 1e9, -1e9, -1e9]);
  /** The building at a game point (`pad` m wider): { part, lx, lz, top (the height below which it is dry) }, or null. */
  function at(x, z, pad = 0) {
    for (const part of parts) {
      if (!inside(part.b, x, z, pad)) continue;
      const [lx, lz] = part.frame.local(x, z);
      let top = null;
      for (const r of part.rects) if (inside(r, lx, lz, pad)) top = Math.max(top ?? -1e9, r[4]);
      if (top !== null) return { part, lx, lz, top: part.y + top };
    }
    return null;
  }
  const storey = (part, feet) => {
    let i = 0;
    while (i + 1 < part.levels.length && feet - part.y > part.levels[i + 1].z - 0.6) i++;
    return i;
  };
  /** The storey of the plan at a game point: { part, i, level } or null (also on a roof). */
  function level(x, z, feet, pad = 0) {
    const h = at(x, z, pad);
    if (!h || feet > h.top - 0.8) return null;
    const i = storey(h.part, feet);
    return { part: h.part, i, level: h.part.levels[i] };
  }
  /** The HUD text of a game point in the quarter, else null. */
  function loc(x, z, feet) {
    if (x < area[0] - 60 || x > area[2] + 45 || z < area[1] - 40 || z > area[3] + 45) return null;
    const h = at(x, z);
    const title = (p) => named(p.title).replace(/ \(.*/, '');
    if (h) {
      const i = storey(h.part, feet), lv = h.part.levels[i];
      if (feet > h.top - 0.3) return `<b>${title(h.part)}</b> · ${t('place.roof')}`;
      let best = null;
      for (const r of lv.rooms) if (h.lx > r.X0 && h.lx < r.X1 && h.lz > r.Y0 && h.lz < r.Y1 && (!best || (r.X1 - r.X0) * (r.Y1 - r.Y0) < (best.X1 - best.X0) * (best.Y1 - best.Y0))) best = r;
      const under = feet < h.part.y - 1 ? ` · ${t('place.underground')}` : '';
      return `<b>${title(h.part)}</b>${h.part.levels.length > 1 ? ` · ${t('level.n', { n: i + 1 })}` : ''}${best?.apt ? ` · ${t('place.apt')} <b>${best.apt.split('–').pop().trim()}</b>` : ''}${best ? ` · ${named(best.name)}` : ''}${under}`;
    }
    // the yard: the nearest building within 14 m (`near` of a part: another distance)
    let near = null, d = 14;
    for (const p of parts) {
      if (p.yard) continue;
      const [lx, lz] = p.frame.local(x, z);
      for (const r of p.rects.length ? p.rects : [[-3, -3, 3, 3]]) {
        const e = Math.hypot(Math.max(r[0] - lx, 0, lx - r[2]), Math.max(r[1] - lz, 0, lz - r[3]));
        if (e < Math.min(d, p.near ?? 14)) { d = e; near = p; }
      }
    }
    if (near && near.id !== 'AUGF') return `<b>${t('place.yard')}</b> · ${title(near)}`;
    return x > -10 && z < -125 && z > -240 ? `<b>Kalkūni</b> · ${t('place.quarter')}` : null;
  }
  return {
    parts, at, level, loc,
    /** A game point under a roof of the quarter. */
    inside: (p) => { const h = at(p.x, p.z); return !!h && p.y < h.top; },
    /** The rows for the rain and the wet surfaces (autumn.js setRows): 4 corners and the height of the roof. */
    rows: parts.flatMap((p) => p.rects.map((r) => ({ q: [[r[0], r[1]], [r[2], r[1]], [r[2], r[3]], [r[0], r[3]]].map(([x, z]) => p.frame.world(x, z)), top: p.y + r[4] }))),
    /** The outlines for the world map. */
    rings: parts.filter((p) => p.rects.length).map((p) => p.rects.map((r) => [[r[0], r[1]], [r[2], r[1]], [r[2], r[3]], [r[0], r[3]]].map(([x, z]) => p.frame.world(x, z)))),
    /** The name of part `id` on the world map; '' = none. */
    label: (id) => (LABELS[id] ? t(LABELS[id]) : /^H\d+$/.test(id) ? id.slice(1) : id === 'AUG' ? 'Augustplatz' : ''),
  };
}
