// What the tiles leave to the city on the other bank (src/citySide.js). Places of the real map in the game frame.
import { expect, test } from 'bun:test';
import { cityOwns, fenceInRiver, hidesCity, onBridge, withoutCity, withoutSite } from '../src/citySide.js';

test('the other bank belongs to the city, this bank does not', () => {
  for (const [x, z] of [[-1713, -3921], [-1386, -2902], [-2161, -2080], [-3828, -1846]]) expect(cityOwns(x, z)).toBe(true);      // cathedral, heating plant, university, fortress
  for (const [x, z] of [[0, 0], [-1644, -1791], [-2650, -1560], [-1100, -2300], [2000, -100]]) expect(cityOwns(x, z)).toBe(false);
});

test('only the wood outside the fence at the river goes', () => {
  expect(hidesCity(-1400, -1950)).toBe(true);
  expect(hidesCity(-1644, -1791)).toBe(false);     // inside the fence
  expect(hidesCity(-3000, 2000)).toBe(false);      // the wood in the south stays
});

test('the deck over the water goes, the way to the bridge stays', () => {
  expect(onBridge(-1618.8, -12, -2213.2)).toBe(true);
  expect(onBridge(-1618.8, -27, -2213.2)).toBe(false);      // the water under it
  expect(onBridge(-1644, -14, -1791)).toBe(false);
  expect(onBridge(-3279.5, -14.4, -1721.1)).toBe(true);
});

test('a fence panel on the river bed goes, one on the bank stays', () => {
  expect(fenceInRiver(-2400, -28, -1784)).toBe(true);
  expect(fenceInRiver(-3282, -15, -1638)).toBe(false);
});

test('withoutCity takes the triangles of the other bank out of the index and nothing else', () => {
  const at = (x, z) => [x, 0, z, x + 1, 0, z, x, 0, z + 1];
  const pos = new Float32Array([...at(0, 0), ...at(-1713, -3921), ...at(-1644, -1791)]);
  const idx = new Uint32Array([0, 1, 2, 3, 4, 5, 6, 7, 8]);
  expect([...withoutCity(pos, idx)]).toEqual([0, 1, 2, 6, 7, 8]);
  const near = new Uint16Array([0, 1, 2]);
  expect(withoutCity(pos, near)).toBe(near);
});

test('no far tree line stands on the site, the others stay whole', () => {
  // two quads: one behind house 16, one that only touches the border of the site from outside
  const quad = (ax, az, bx, bz) => [ax, 0, az, bx, 0, bz, bx, 20, bz, ax, 20, az];
  const pos = [...quad(0, 29, 56, 28), ...quad(300, 0, 360, 0)], idx = Uint16Array.of(0, 1, 2, 0, 2, 3, 4, 5, 6, 4, 6, 7);
  expect([...withoutSite(pos, idx, [-240, -240, 304, 240])]).toEqual([4, 5, 6, 4, 6, 7]);
  expect(withoutSite(pos, idx, [1000, 0, 1100, 10])).toBe(idx);
});
