import { t } from './i18n.js';
import texts from './lang/names.js';

// The names in the data files (k16_meta.json, kvartal.json, the detailed houses, arsenal.json, …) are Russian: the same
// files make the model and feed the server. Here is their text in the language of the player.

const keys = new Map(Object.entries(texts.ru).map(([key, s]) => [s.toLowerCase(), key]));
const NUMBER = / \d[\d/]*$/;

/** The key of a name of a data file (`name.room` for `Комната 2`), or null: a name that needs no translation. */
export function nameKey(name) {
  const s = name.toLowerCase();
  return keys.get(s) ?? keys.get(s.replace(NUMBER, '')) ?? null;
}
/** A name of a data file in the language of the player, with its number. */
export function named(name) {
  const key = nameKey(name);
  if (!key) return name;
  return keys.has(name.toLowerCase()) ? t(key) : t(key) + NUMBER.exec(name)[0];
}
