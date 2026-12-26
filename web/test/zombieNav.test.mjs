import { expect, test } from 'bun:test';
import { createNav } from '../src/zombieNav.js';

// A flat world with walls ([x0, z0, x1, z1] boxes), a door in one of them and a stair to a floor above.
function flat({ walls = [], doors = [], floor = () => [0] } = {}) {
  const inBox = (b, x, z, r) => x > b[0] - r && x < b[2] + r && z > b[1] - r && z < b[3] + r;
  const crosses = (b, p, q) => {
    for (let t = 0; t <= 1; t += 0.05) if (inBox(b, p.x + (q.x - p.x) * t, p.z + (q.z - p.z) * t, 0)) return true;
    return false;
  };
  return {
    floor(x, y, z) {
      const f = floor(x, z).filter((h) => h <= y + 1 && h >= y - 0.7);
      return f.length ? Math.max(...f) : null;
    },
    stand(x, y, z) { return !walls.some((b) => (b[4] ?? 0) <= y + 1 && inBox(b, x, z, 0.2)); },
    open: (a, b) => !walls.some((w) => crosses(w, a, b)),
    door: (a, b) => doors.find((d) => crosses(d.box, a, b)) ?? null,
    shut: (d) => d.shut,
  };
}
function walk(nav, x, y, z, limit = 400) {
  const at = {}, seen = [];
  for (let n = 0; n < limit; n++) {
    if (!nav.next(x, y, z, at)) return { x, y, z, seen, lost: true };
    if (at.door) seen.push(at.door);
    const d = Math.hypot(at.x - x, at.z - z);
    if (at.left < 0.8) return { x, y, z, seen, n };
    x += (at.x - x) / d * Math.min(d, 0.2); z += (at.z - z) / d * Math.min(d, 0.2); y = at.y;
  }
  return { x, y, z, seen, stuck: true };
}
const field = (probe, x, y, z) => {
  const nav = createNav(probe);
  for (let n = 0; n < 200; n++) nav.update(x, y, z, 50);
  return nav;
};

test('a zombie goes round a wall to the player', () => {
  const nav = field(flat({ walls: [[-5, 3, 5, 3.2]] }), 0.25, 0, 0.25);
  const end = walk(nav, 0.25, 0, 6.25);
  expect(end.lost || end.stuck).toBeFalsy();
  expect(Math.hypot(end.x - 0.25, end.z - 0.25)).toBeLessThan(1.2);
});

test('a closed door on the only way is reported, a long way round an open one is not taken', () => {
  const door = { box: [0, 3, 1, 3.2], shut: true };
  const walls = [[-30, 3, 0, 3.2], [1, 3, 30, 3.2], [-30, -30, -29.8, 3], [29.8, -30, 30, 3], [-30, -30, 30, -29.8]];
  const nav = field(flat({ walls, doors: [door] }), 0.5, 0, -2);
  const end = walk(nav, 0.5, 0, 6);
  expect(end.lost || end.stuck).toBeFalsy();
  expect(end.seen).toContain(door);
});

test('the way up a stair leads to the floor of the player, not to the place under him', () => {
  // the upper floor (3 m) over x > 6; the stair rises from x = 0 to x = 6 at z 0..2
  const floor = (x, z) => [0, ...(x > 6 ? [3] : []), ...(x >= 0 && x <= 6 && z > 0 && z < 2 ? [x / 2] : [])];
  const nav = field(flat({ floor }), 9, 3, 1);
  const end = walk(nav, 9, 0, 1);
  expect(end.lost || end.stuck).toBeFalsy();
  expect(end.y).toBeCloseTo(3, 1);
});

test('a new hole in a wall opens the way after `forget`', () => {
  const walls = [[-60, 3, 60, 3.2]];
  const probe = flat({ walls });
  const nav = field(probe, 0.25, 0, 0.25);
  expect(nav.next(0.25, 0, 6, {})).toBe(false);
  walls.splice(0, 1, [-60, 3, -1, 3.2], [1, 3, 60, 3.2]);
  nav.forget(0, 3, 1.5);
  for (let n = 0; n < 200; n++) nav.update(0.25, 0, 0.25, 50);
  expect(nav.next(0.25, 0, 6, {})).toBe(true);
});

test('the field follows a player who moves and keeps the old one until the new one is done', () => {
  const nav = field(flat(), 0.25, 0, 0.25);
  let t = 0;
  nav.update(10.25, 0, 0.25, 1, () => t++);        // one step of the new search only
  expect(nav.next(5.25, 0, 5.25, {})).toBe(true);
  for (let n = 0; n < 200; n++) nav.update(10.25, 0, 0.25, 50);
  const end = walk(nav, 5.25, 0, 5.25);
  expect(Math.hypot(end.x - 10.25, end.z - 0.25)).toBeLessThan(1.5);
});

test('the field of a player who is elsewhere at one stroke leads nobody to the old place', () => {
  const nav = field(flat(), 0.25, 0, 0.25);
  let t = 0;
  nav.update(30.25, 0, 0.25, 1, () => t++);
  expect(nav.next(5.25, 0, 5.25, {})).toBe(false);
});
