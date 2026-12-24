// The marks of the tyres (src/tracks.js `markOf`): when a wheel leaves rubber, a print or nothing.
import { expect, test } from 'bun:test';
import { markOf } from '../src/tracks.js';

const wheel = (o) => markOf({ surface: 'asphalt', speed: 15, side: 0, brake: 0, locked: false, spin: false, flat: false, earth: 0, wet: 0, ...o });

test('a wheel that only rolls on a clean road leaves nothing', () => {
  expect(wheel({})).toEqual({ rubber: 0, earth: 0 });
  expect(wheel({ brake: 3 }).rubber).toBe(0);      // a gentle stop
});

test('hard braking, a slide, the handbrake and a spinning wheel leave rubber', () => {
  for (const o of [{ brake: 9 }, { side: 5 }, { locked: true }, { speed: 1.5, spin: true }]) expect(wheel(o).rubber).toBeGreaterThan(0.5);
  expect(wheel({ locked: true, speed: 0.2 }).rubber).toBe(0);      // a parked car
});

test('a wet road takes less rubber', () => {
  const wet = wheel({ brake: 9, wet: 1 }).rubber;
  expect(wet).toBeGreaterThan(0);
  expect(wet).toBeLessThan(wheel({ brake: 9 }).rubber);
});

test('soft ground keeps a print of each wheel, deeper in a slide, and never rubber', () => {
  const roll = wheel({ surface: 'grass' }), slide = wheel({ surface: 'grass', side: 5 });
  expect(roll.earth).toBeGreaterThan(0.2);
  expect(slide.earth).toBeGreaterThan(roll.earth);
  expect(slide.rubber).toBe(0);
  expect(wheel({ surface: 'grass', speed: 0 }).earth).toBe(0);
});

test('earth from the field comes onto the road, but not onto the floor of a room', () => {
  expect(wheel({ earth: 1 }).earth).toBeGreaterThan(0.3);
  expect(wheel({ surface: 'tile', earth: 1, side: 5 })).toEqual({ rubber: 0, earth: 0 });
});
