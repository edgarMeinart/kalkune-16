import { afterEach, expect, test } from 'bun:test';
import { readdirSync, readFileSync } from 'node:fs';

// The languages: the same keys and parameters in each, no Russian outside of src/lang, a text for each name of the data files.

const SRC = new URL('../src/', import.meta.url), PUBLIC = new URL('../public/', import.meta.url);
const read = (url) => readFileSync(url, 'utf8');
const json = (name) => JSON.parse(read(new URL(name, PUBLIC)));
const CYRILLIC = /[\u0400-\u04FF]/;
const params = (s) => [...new Set(s.match(/\{\w+\}/g) ?? [])].sort().join();
const files = readdirSync(new URL('lang/', SRC)).filter((f) => f.endsWith('.js'));
const dicts = await Promise.all(files.map(async (f) => [f, (await import(`../src/lang/${f}`)).default]));

for (const [file, d] of dicts) test(`lang/${file}: the 3 languages have the same keys and parameters`, () => {
  expect(Object.keys(d).sort()).toEqual(['en', 'lv', 'ru']);
  for (const l of ['lv', 'ru']) {
    expect(Object.keys(d[l]).sort()).toEqual(Object.keys(d.en).sort());
    for (const k of Object.keys(d.en)) expect([l, k, params(d[l][k])]).toEqual([l, k, params(d.en[k])]);
  }
  for (const l of ['en', 'lv']) expect(Object.entries(d[l]).filter(([, s]) => CYRILLIC.test(s))).toEqual([]);
  expect(Object.entries(d).flatMap(([l, o]) => Object.entries(o).filter(([, s]) => !s.trim()).map(([k]) => `${l} ${k}`))).toEqual([]);
});

test('a key is in one file only', () => {
  const seen = new Map(), twice = [];
  for (const [file, d] of dicts) for (const k of Object.keys(d.en)) seen.has(k) ? twice.push(`${k}: ${seen.get(k)}, ${file}`) : seen.set(k, file);
  expect(twice).toEqual([]);
});

/** JavaScript without its comments; the strings stay. */
const code = (s) => s.replace(/("(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|\/(?![/*\s])(?:\\.|\[(?:\\.|[^\]\\\n])*\]|[^/\\\n[])+\/[a-z]*|`(?:\\.|[^`\\])*`)|\/\/[^\n]*|\/\*[\s\S]*?\*\//g, (m, str) => str ?? '');
const sources = readdirSync(SRC).filter((f) => f.endsWith('.js'));
// written by others at the moment: listed in the output, not a failure
const OPEN = ['zombies.js', 'zombieKinds.js', 'siegeHud.js', 'zombieActors.js'];

test('no Russian text outside of src/lang (signs.js: painted signs; i18n.js: the names of the languages)', () => {
  const left = sources.filter((f) => f !== 'signs.js' && f !== 'i18n.js').flatMap((f) => code(read(new URL(f, SRC))).split('\n').filter((l) => CYRILLIC.test(l)).map((l) => `${f}: ${l.trim().slice(0, 120)}`));
  const open = left.filter((l) => OPEN.includes(l.split(':')[0]));
  if (open.length) console.warn(`still open:\n${open.join('\n')}`);
  expect(left.filter((l) => !open.includes(l))).toEqual([]);
  expect(CYRILLIC.test(read(new URL('../index.html', import.meta.url)))).toBe(false);
});

test('each key in the code and in index.html has a text', () => {
  const known = new Set(dicts.flatMap(([, d]) => Object.keys(d.en))), areas = new Set([...known].map((k) => k.split('.')[0])), missing = [];
  const check = (file, key) => { if (!known.has(key)) missing.push(`${file}: ${key}`); };
  for (const f of sources) {
    const s = code(read(new URL(f, SRC)));
    for (const [, key] of s.matchAll(/\b(?:t|plural)\('([^']+)'/g)) check(f, key);
    // a key in a table, a condition or a call of `say`: any string that starts with an area
    for (const [, key, area] of s.matchAll(/'((\w+)\.[\w.]+)'/g)) if (areas.has(area) && !/\.(glb|webp|json|bin|png|jpg)$/.test(key)) check(f, key);
    for (const [, start] of s.matchAll(/\b(?:t|plural)\(`([^`$]+)\$\{/g)) if (![...known].some((k) => k.startsWith(start))) missing.push(`${f}: ${start}…`);
    if (f === 'main.js') for (const [, key] of s.matchAll(/\bspot\('([^']+)'/g)) check(f, `place.${key}`);
  }
  for (const [, key] of read(new URL('../index.html', import.meta.url)).matchAll(/data-t(?:-[a-z-]+)?="([^"]+)"/g)) check('index.html', key);
  expect(missing).toEqual([]);
});

test('each Russian name in the data files that a player sees has its text', async () => {
  const { nameKey } = await import('../src/names.js'), names = new Set(), add = (o) => { if (o) names.add(o); };
  const meta = json('k16_meta.json'), kv = json('kvartal.json'), arsenal = JSON.parse(read(new URL('arsenal.json', SRC)));
  const levels = [meta.levels, meta.k14.levels, meta.k18.levels, ...kv.parts.map((p) => p.levels)];
  for (const l of levels) for (const lv of Object.values(l)) for (const r of lv.rooms) add(r.name);
  for (const p of kv.parts) add(p.title);
  for (const s of json('town_meta.json').spots) { add(s.name); add(s.note); }
  for (const l of json('chars_meta.json').looks) add(l.name);
  for (const g of [...arsenal.guns, ...Object.values(arsenal.mods).flat()]) add(g.name);
  // the rooms of the detailed houses are in the JSON chunk of their tiles
  const DETAIL = new URL('detail/', PUBLIC);
  let dir = [];
  try { dir = readdirSync(DETAIL); } catch { /* a new worktree has no tiles */ }
  for (const f of dir.filter((x) => x.endsWith('.glb'))) {
    const b = readFileSync(new URL(f, DETAIL)), text = b.toString('utf8', 20, 20 + b.readUInt32LE(12));
    for (const [, name] of text.matchAll(/\\"name\\":\\"([^"\\]*)\\"/g)) add(name);
  }
  expect([...names].filter((n) => CYRILLIC.test(n) && !nameKey(n))).toEqual([]);
});

const { plural, setLang, t } = await import('../src/i18n.js');
const { named } = await import('../src/names.js');
globalThis.localStorage ??= { getItem: () => null, setItem() {}, removeItem() {} };
globalThis.document ??= { documentElement: {}, querySelectorAll: () => [] };
afterEach(() => setLang('en'));

test('plural forms and names follow the language', () => {
  const forms = (l) => { setLang(l); return [1, 2, 5, 10, 11, 21].map((n) => plural('hud.players', n)); };
  expect(forms('en')).toEqual(['1 player', '2 players', '5 players', '10 players', '11 players', '21 players']);
  expect(forms('lv')).toEqual(['1 spēlētājs', '2 spēlētāji', '5 spēlētāji', '10 spēlētāju', '11 spēlētāju', '21 spēlētājs']);
  expect(forms('ru')).toEqual(['1 игрок', '2 игрока', '5 игроков', '10 игроков', '11 игроков', '21 игрок']);
  setLang('lv');
  expect([named('Комната 2'), named('кухня'), named('Кладовая 13/16/17'), named('Kalkūnes iela 9')]).toEqual(['Istaba 2', 'Virtuve', 'Noliktava 13/16/17', 'Kalkūnes iela 9']);
  expect(t('level.n', { n: 3 })).toBe('3. stāvs');
});
