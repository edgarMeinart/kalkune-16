// The streamed files of the territory: the exteriors and interiors of the detailed houses, the waters, their catalogs.
// web/tiles.json (tools/tiles.py) names each one with the hash of its content, and it is a part of the script: a page
// that was opened before a release goes on with the files that fit it. The host serves them (`host` there: the one setting
// for the address, also for the base tiles of town.js); the dev server serves the files of public/.
import INDEX from '../tiles.json';
import { asset } from './assets.js';

const FIRST_MS = 5000, LONGEST_MS = 120000;

/** `?tiles=<address>` takes the files of another host, also in the dev server. */
const elsewhere = () => new URLSearchParams(location.search).get('tiles');
export const HOST = INDEX.host;

/** The address of 'detail/d_9_4.glb' in the store `base`: <base>/d_9_4.<hash>.glb. */
export function address(base, files, name) {
  const mark = files[name];
  if (!mark) throw new Error(`${name} is not in tiles.json`);
  const file = name.slice(name.lastIndexOf('/') + 1), dot = file.lastIndexOf('.');
  return `${base}/${file.slice(0, dot)}.${mark.split(' ')[0]}${file.slice(dot)}`;
}

/** @param {string} name   for example 'detail/d_9_4.glb' */
export function tileFile(name) {
  const base = elsewhere();
  if (import.meta.env.DEV && !base) return new URL(name, document.baseURI).href;
  return address(base ?? `${HOST}/files`, INDEX.files, name);
}

/**
 * The time of the next try after a fault: 5 s, 10 s, 20 s … 2 min, ±20 % so that the players do not all come back at once.
 * `retryNow` ends the wait of all.
 */
export class Backoff {
  static #turn = 0;
  n = 0; at = 0; #gen = 0;
  /** Something arrived: the host is there again. */
  static retryNow() { Backoff.#turn++; }
  fail(now, random = Math.random()) {
    this.#gen = Backoff.#turn;
    this.at = now + Math.min(FIRST_MS * 2 ** this.n++, LONGEST_MS) * (0.8 + 0.4 * random);
  }
  ready(now) { return now >= this.at || this.#gen !== Backoff.#turn; }
}

const hex = (buf) => [...new Uint8Array(buf)].map((b) => b.toString(16).padStart(2, '0')).join('');

/**
 * detail.json or water.json of this page. The site has a copy; after a release it is the one of the next page: then the
 * host has ours. Without both the game goes on with `none`.
 */
export async function readCatalog(name, none) {
  const read = async (url, check) => {
    const res = await fetch(url, { signal: AbortSignal.timeout(15000) });
    if (!res.ok) throw new Error(`${res.status}`);
    const buf = await res.arrayBuffer();
    if (check && hex(await crypto.subtle.digest('SHA-256', buf)).slice(0, 16) !== INDEX.files[name].split(' ')[0]) throw new Error('of another release');
    return JSON.parse(new TextDecoder().decode(buf));
  };
  const own = !(import.meta.env.DEV && !elsewhere());
  try {
    return await read(asset(name), own);
  } catch (e) {
    if (!own) throw e;
    console.warn(`${name} of the site: ${e.message}`);
  }
  for (let i = 0; i < 3; i++) {
    try { return await read(tileFile(name), true); } catch (e) { console.warn(`${name} of the host: ${e.message}`); }
    await new Promise((r) => setTimeout(r, 1000 * 2 ** i));
  }
  return none;
}
