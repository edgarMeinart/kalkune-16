// The languages of the page: English (the default), Latvian, Russian. The texts are in src/lang/<area>.js, one object for
// each language with the same keys; `{name}` in a text is a parameter. The player chooses the language on the first
// screen (start.js) and in the settings.
export const LANGS = [['en', 'English'], ['lv', 'Latviešu'], ['ru', 'Русский']];
const KEY = 'k16.lang';
const files = import.meta.glob('./lang/*.js', { eager: true, import: 'default' });
const texts = { en: {}, lv: {}, ru: {} };
for (const file of Object.values(files)) for (const [l] of LANGS) Object.assign(texts[l], file[l]);

const known = (l) => (LANGS.some(([id]) => id === l) ? l : null);
let now = known(globalThis.localStorage?.getItem(KEY)) ?? 'en';
let rules = new Intl.PluralRules(now);
const listeners = new Set();

export const lang = () => now;
/** The player chose a language before (else the first screen asks). */
export const chosen = () => known(localStorage.getItem(KEY)) !== null;
export function setLang(l) {
  now = known(l) ?? 'en';
  localStorage.setItem(KEY, now);
  rules = new Intl.PluralRules(now);
  document.documentElement.lang = now;
  translate();
  for (const fn of listeners) fn(now);
}
/** `fn(lang)` after each change of the language. */
export const onLang = (fn) => listeners.add(fn);

/** The text `key` in the language of the player; `{x}` takes `params.x`. */
export function t(key, params) {
  const s = texts[now][key] ?? texts.en[key];
  if (s === undefined) throw new Error(`no text ${key}`);
  return params ? s.replace(/\{(\w+)\}/g, (m, k) => params[k] ?? m) : s;
}
/** The part for this language of { en, lv, ru }. */
export const pick = (o) => o[now] ?? o.en;
/**
 * The form of a word for the number `n`: the text `key` has the forms with `|` between them. English: one|other;
 * Latvian: zero|one|other; Russian: one|few|many. `{n}` = the number.
 */
export function plural(key, n, params = {}) {
  const order = { en: ['one', 'other'], lv: ['zero', 'one', 'other'], ru: ['one', 'few', 'many'] }[now];
  const forms = t(key).split('|'), i = order.indexOf(rules.select(n));
  return (forms[i < 0 ? forms.length - 1 : i]).replace(/\{(\w+)\}/g, (m, k) => (k === 'n' ? n : params[k] ?? m));
}
/** The number `n` as this language writes it, with `digits` after the point. */
export const number = (n, digits = 0) => n.toLocaleString(now, { useGrouping: 'always', minimumFractionDigits: digits, maximumFractionDigits: digits });
/** The text `key` into the element `n`; it follows a change of the language. No key = no text. */
export function say(n, key, params) {
  if (key) n.dataset.t = key;
  else delete n.dataset.t;
  if (params) n.dataset.params = JSON.stringify(params);
  else delete n.dataset.params;
  n.textContent = key ? t(key, params) : '';
}
/** The fixed texts of the page: `data-t` = the content (`data-params` = its parameters), `data-t-<attribute>` = an attribute. */
export function translate(root = document) {
  for (const n of root.querySelectorAll('[data-t]')) n.textContent = t(n.dataset.t, n.dataset.params && JSON.parse(n.dataset.params));
  for (const a of ['placeholder', 'aria-label', 'title', 'alt']) for (const n of root.querySelectorAll(`[data-t-${a}]`)) n.setAttribute(a, t(n.getAttribute(`data-t-${a}`)));
}
