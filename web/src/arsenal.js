import DATA from './arsenal.json';
import { zeroAngle } from './ballistics.js';

// The weapons and their modules: one table (arsenal.json) for this page and for the server (data/arsenal.json there,
// copied by its tools/points.py). The index of a gun is its number on the wire; the module value of a slot is its index
// in the list of the slot (0 = none / as built).
//
// Gun: `hip` / `ads` = cone half-angle of the spread (rad); `kick` = [pitch up, ± random yaw, yaw drift to the right]
// (rad) of the view per shot; `heat` = spread added per shot of a burst (rad); `fov` = field of view in the sights (°);
// `adsTime` = seconds to raise the weapon to the eye; `move` = walk speed factor; `sway` = breath sway in the sights
// (rad); `recoil` = first-person recoil [back m, pitch rad, yaw rad]; `flashSize` = the muzzle flame (m); `light` = its
// light; `flinch` (rad/s), `push` (N·s), `hitWeight` = a hit on a player; `blood` = the stain on a wall (m); `keep` = the
// part of the speed that a bullet keeps through a panel of a car; `v0`, `k`, `zero` = ballistics.js; `ext` = rounds in the
// extended magazine; `fit` = the modules of each slot; `built` = the modules that are a part of the gun; `def` = the
// modules at the start; `rail` = the base under a sight. `fx` of a module: factors, except `keep` (added), `v0max` and
// the flags.
export const GUNS = DATA.guns;
export const SLOTS = DATA.slots;
export const MODS = DATA.mods;
/** What a dealer sells besides the guns: grenades (a player carries at most `max`) and the vest. */
export const GEAR = DATA.gear;
/** Gun by its id (`pm`, `ak74m`, …). */
export const GUN = Object.fromEntries(GUNS.map((g) => [g.id, g]));
export const RPG = 3;
export const C4 = 4;
export const SIGHT = 0, MUZZLE = 1, UNDER = 2, SIDE = 3, MAG = 4, AMMO = 5, SKIN = 6;

export const isBullet = (w) => GUNS[w]?.v0 !== undefined;
/** A gun that the arms hold (not C4, not empty hands). */
export const isHeld = (w) => w !== C4 && GUNS[w] !== undefined;
/** The guns without `price`: each player has them (a bit for each number, as `purse.own` of the server). */
export const FREE_GUNS = GUNS.reduce((m, g, w) => (g.price ? m : m | (1 << w)), 0);
export const owns = (own, w) => ((own >> w) & 1) === 1;
export const isPistol = (w) => GUNS[w]?.cls === 'pistol';
/** The numbers of the guns that the arms hold. */
export const HELD = GUNS.map((_, w) => w).filter(isHeld);
const PRIMARY = HELD.filter((w) => isBullet(w) && !isPistol(w));

/** The module values (indices) that gun `w` can have in slot `s`. */
export function options(w, s) {
  const G = GUNS[w], all = MODS[SLOTS[s]];
  if (!G || w === C4) return [0];
  if (s === SKIN) return all.map((_, i) => i);
  if (s === AMMO) return isBullet(w) ? all.map((_, i) => i) : [0];
  if (s === MAG) return G.ext ? [0, 1] : [0];
  const fit = G.fit?.[SLOTS[s]] ?? [];
  return all.map((_, i) => i).filter((i) => i === 0 || fit.includes(all[i].id));
}
const OPTIONS = GUNS.map((_, w) => SLOTS.map((_s, s) => options(w, s)));

/** The modules of gun `w` at the start. */
export const defaultMods = (w) => SLOTS.map((s) => Math.max(0, MODS[s].findIndex((x) => x.id === GUNS[w].def?.[s])));
const DEFAULT_MODS = GUNS.map((_, w) => defaultMods(w));
export const defaultKit = () => ({ k: [1, 2, 0], m: DEFAULT_MODS.map((m) => [...m]) });
/** The module (row of MODS) of slot `s`. */
export const mod = (m, s) => MODS[SLOTS[s]][m[s]];

const stats = new Map();
/** The numbers of gun `w` with the modules `m`: one object for each combination (do not change it). */
export function effective(w, m = DEFAULT_MODS[w]) {
  const key = `${w}|${m.join()}`;
  let e = stats.get(key);
  if (e) return e;
  const G = GUNS[w];
  e = {
    dmg: G.dmg, range: G.range, reload: G.reload, mag: G.mag, cd: G.cd, modes: G.modes ?? [], auto: !!G.modes?.some((x) => x !== 'semi'),
    hip: G.hip, ads: G.ads, heat: G.heat, adsTime: G.adsTime, fov: G.fov, move: G.move ?? 1, keep: G.keep ?? 0,
    v0: G.v0, k: G.k, quiet: !!G.quiet, pierce: false, tracer: false, bipod: G.built?.under === 'bipod', scope: null, angle: 0, kick: null,
  };
  let kp = 1, ky = 1;
  SLOTS.forEach((_, s) => {
    const M = mod(m, s), fx = M.fx ?? {};
    for (const x of ['dmg', 'range', 'reload', 'hip', 'heat', 'adsTime']) if (fx[x]) e[x] *= fx[x];
    kp *= fx.kickP ?? 1;
    ky *= fx.kickY ?? 1;
    e.keep += fx.keep ?? 0;
    if (fx.ext) e.mag = G.ext;
    if (fx.v0max) e.v0 = Math.min(e.v0, fx.v0max);
    for (const x of ['quiet', 'pierce', 'tracer', 'bipod']) if (fx[x]) e[x] = true;
    if (M.scope) { e.scope = M; e.fov = 55; }
  });
  e.dmg = Math.round(e.dmg);
  e.keep = Math.min(0.95, e.keep);
  e.flash = e.quiet ? 0 : G.flashSize ?? 0;
  if (G.kick) e.kick = [G.kick[0] * kp, G.kick[1] * ky, G.kick[2] * ky];
  if (isBullet(w)) e.angle = zeroAngle({ v0: e.v0, k: G.k, zero: G.zero });
  stats.set(key, e);
  return e;
}

// ---------------------------------------------------------------- the kit of the player
// `k` = [main weapon 1, main weapon 2, pistol]; the RPG-7 and the C4 are always there. `m` = the modules of each gun.
/** A kit with each value checked (`sanitize` and `owned` of the server): a wrong value becomes the one of the start. */
export function sanitizeKit(kit, own = -1) {
  const out = defaultKit(), k = kit?.k?.every?.((w) => owns(own, w)) ? kit.k : null;
  if (Array.isArray(k) && k.length === 3 && k[0] !== k[1] && PRIMARY.includes(k[0]) && PRIMARY.includes(k[1]) && isPistol(k[2])) out.k = [...k];
  if (Array.isArray(kit?.m)) out.m.forEach((m, w) => m.forEach((_, s) => {
    const v = kit.m[w]?.[s];
    if (OPTIONS[w][s].includes(v)) m[s] = v;
  }));
  return out;
}
/** The carried weapons: the keys 1 to 5, the wheel. */
export const carried = (kit) => [...kit.k, RPG, C4];

const read = (key) => { try { return JSON.parse(localStorage.getItem(key)); } catch { return null; } };
const write = (key, v) => { try { localStorage.setItem(key, JSON.stringify(v)); } catch { /* no storage: the kit lasts for this page */ } };
export const loadKit = () => sanitizeKit(read('k16.kit'));
export const saveKit = (kit) => write('k16.kit', kit);
/** The 3 stored kits of the inventory: a kit or null. */
export const presets = {
  load() { const a = read('k16.kits'); return [0, 1, 2].map((i) => (a?.[i] ? sanitizeKit(a[i]) : null)); },
  save(i, kit) { const a = this.load(); a[i] = sanitizeKit(structuredClone(kit)); write('k16.kits', a); return a; },
};

// ---------------------------------------------------------------- texts of the inventory
const pct = (f) => `${f > 1 ? '+' : '−'}${Math.round(Math.abs(f - 1) * 100)} %`;
// [text, the factor is good when it is lower]
const FACTORS = {
  dmg: ['урон', false], range: ['дальность', false], reload: ['время перезарядки', true], adsTime: ['время прицеливания', true],
  hip: ['разброс от бедра', true], heat: ['разброс в очереди', true],
};
/** The effects of value `v` of slot `s` on gun `w` as [{ text, good }]. */
export function effectTexts(w, s, v) {
  const M = MODS[SLOTS[s]][v], fx = M.fx ?? {}, out = [];
  if (M.scope) out.push({ text: 'увеличение', good: true });
  if (M.scope?.night) out.push({ text: 'видит в темноте', good: true }, { text: 'засвечен днём', good: false });
  if (fx.ext) out.push({ text: `магазин ${GUNS[w].ext}`, good: true });
  if (fx.quiet) out.push({ text: 'тихий, без вспышки', good: true });
  if (fx.pierce) out.push({ text: 'пробивает броню', good: true });
  if (fx.bipod) out.push({ text: 'упор лёжа', good: true });
  if (fx.v0max) out.push({ text: 'без хлопка пули', good: true });
  if (fx.kickP && fx.kickP === fx.kickY) out.push({ text: `отдача ${pct(fx.kickP)}`, good: fx.kickP < 1 });
  else {
    if (fx.kickP) out.push({ text: `подброс ${pct(fx.kickP)}`, good: fx.kickP < 1 });
    if (fx.kickY) out.push({ text: `увод вбок ${pct(fx.kickY)}`, good: fx.kickY < 1 });
  }
  for (const [x, [text, low]] of Object.entries(FACTORS)) if (fx[x]) out.push({ text: `${text} ${pct(fx[x])}`, good: low === fx[x] < 1 });
  if (M.id === 'laser') out.push({ text: 'луч видят все', good: false });
  if (M.id === 'light') out.push({ text: 'светит в темноте', good: true }, { text: 'свет видят все', good: false });
  if (fx.tracer) out.push({ text: 'след пули видят все', good: false });
  return out;
}
