import { expect, test } from 'bun:test';
import { siteGrid } from '../src/siteGrid.js';

test('the grid has the height of the ground on its nodes, and goes on from its edge where there is no ground', () => {
  // a slope y = x / 2 over x 0..2, z 0..4; the rest of the rectangle has no ground
  const pos = [0, 0, 0, 2, 1, 0, 2, 1, 4, 0, 0, 4], g = siteGrid([{ pos, idx: [0, 1, 2, 0, 2, 3] }], [0, 0, 4, 4], 1);
  expect([g.nx, g.nz]).toEqual([5, 5]);
  expect([0, 1, 2].map((i) => g.h[2 * g.nx + i])).toEqual([0, 0.5, 1]);
  expect(g.h[2 * g.nx + 3]).toBe(1);
  expect(g.h[2 * g.nx + 4]).toBe(1);
});
