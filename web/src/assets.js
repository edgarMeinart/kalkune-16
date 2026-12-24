/* global __ASSET_HASH__, __START_SIZE__ */
import { START_FILES } from '../startFiles.js';

// The URL of a file of public/ with the hash of its content (vite.config.js): after a deploy the browser loads the new
// file and not the copy in its cache.

/** @param {string} name   path in public/, for example 'k16.glb' or 'sfx/door_1.ogg' */
export function asset(name) {
  const hash = __ASSET_HASH__[name];
  return hash ? `${name}?v=${hash}` : name;
}

// The large files download while the player is in the menu (start.js); main.js takes them with `bytes`.
const running = new Map();      // name -> Promise<ArrayBuffer>, until `bytes` takes it
const got = new Map();          // name -> the bytes that are here
const total = START_FILES.reduce((n, name) => n + __START_SIZE__[name], 0);
let started = false;

async function download(name) {
  got.set(name, 0);
  try {
    const res = await fetch(asset(name), { priority: 'low' });      // after the code of the game
    if (!res.ok) throw new Error(`${name}: ${res.status}`);
    const reader = res.body.getReader();
    let out = new Uint8Array(__START_SIZE__[name] ?? 1 << 20), n = 0;
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      if (n + value.length > out.length) {
        const next = new Uint8Array(Math.max(2 * out.length, n + value.length));
        next.set(out.subarray(0, n));
        out = next;
      }
      out.set(value, n);
      got.set(name, n += value.length);
    }
    return n === out.length ? out.buffer : out.buffer.slice(0, n);
  } catch (e) {
    running.delete(name);      // the next `bytes` asks for it again
    got.delete(name);
    throw e;
  }
}

function start(name) {
  const file = download(name);
  file.catch(() => {});      // `arrived` and `bytes` report a fault
  running.set(name, file);
  return file;
}
/** Starts the downloads of the start files. A second call does nothing. */
export function preload() {
  if (started) return;
  started = true;
  for (const name of START_FILES) if (!running.has(name)) start(name);
}
/**
 * All start files are here. A file that failed before downloads again. The loading waits for this before it changes the
 * scene: after a fault of the network the next try starts from an empty world, with the files that arrived.
 */
export const arrived = () => Promise.all(START_FILES.map((name) => running.get(name) ?? start(name)));

/** The content of a file of public/. The caller owns it: the next call downloads the file again. */
export function bytes(name) {
  const file = running.get(name) ?? download(name);
  running.delete(name);
  return file;
}
export const json = async (name) => JSON.parse(new TextDecoder().decode(await bytes(name)));

/** The part of the start files that is here: 0..1. */
export function loaded() {
  let n = 0;
  for (const name of START_FILES) n += Math.min(got.get(name) ?? 0, __START_SIZE__[name]);
  return n / total;
}
