// The keys (src/binds.js): the defaults, and the keys that a player saved before E became "lean to the right".
import { expect, test } from 'bun:test';

let n = 0;
async function binds(store = {}) {
  globalThis.localStorage = { getItem: (k) => store[k] ?? null, setItem: (k, v) => { store[k] = v; } };
  return { ...(await import(`../src/binds.js?${n++}`)), store };
}

test('Q and E lean, F uses, X fires the radio charges; each key has one action', async () => {
  const b = await binds();
  expect(['KeyQ', 'KeyE', 'KeyF', 'KeyX'].map(b.slot)).toEqual(['KeyQ', 'KeyX', 'KeyE', 'KeyF']);
  expect(b.label('KeyE')).toBe('F');
  expect(new Set(b.SLOT_CODES.map(b.keyFor)).size).toBe(b.SLOT_CODES.length);
});

test('old saved keys: a change of other keys stays, with the new defaults', async () => {
  const b = await binds({ 'k16.keys': '{"KeyG":"KeyJ"}' });
  expect(b.keyFor('KeyG')).toBe('KeyJ');
  expect(b.keyFor('KeyE')).toBe('KeyF');
});

test('old saved keys: who changed one of these keys keeps his own table', async () => {
  const b = await binds({ 'k16.keys': '{"KeyE":"KeyF","KeyF":"KeyE"}' });
  expect(['KeyE', 'KeyF', 'KeyX'].map(b.keyFor)).toEqual(['KeyF', 'KeyE', 'KeyX']);
});

test('a new key lasts, also one that is the name of its slot', async () => {
  const b = await binds();
  b.bind('KeyE', 'KeyE');
  const again = await binds(b.store);
  expect(again.keyFor('KeyE')).toBe('KeyE');
  expect(again.keyFor('KeyX')).toBe('KeyF');
  again.resetKeys();
  expect((await binds(b.store)).keyFor('KeyE')).toBe('KeyF');
});
