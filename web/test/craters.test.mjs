import { afterAll, beforeAll, describe, expect, spyOn, test } from 'bun:test';
import * as THREE from 'three';
import { ASPHALT, PIT, SETT, SOIL, groundOf } from '../src/ground.js';

globalThis.__START_SIZE__ ??= {};      // vite.config.js gives it to assets.js
const { createTerrain } = await import('../src/terrain.js');

// The crater map without a page: flat ground, asphalt west of `x = EDGE`, earth east of it, far outside the site.
const EDGE = -1500, Z = 900, Y = -20;
const quad = (x0, x1, y, k16g) => {
  const v = (x, z) => new THREE.Vector3(x, y, z), out = [new THREE.Triangle(v(x0, Z - 60), v(x0, Z + 60), v(x1, Z - 60)), new THREE.Triangle(v(x1, Z - 60), v(x0, Z + 60), v(x1, Z + 60))];
  for (const t of out) t.k16g = k16g;
  return out;
};
function world({ blocks = [], loaded = true } = {}) {
  const T = createTerrain({
    scene: new THREE.Scene(), light: { patch() {} }, ground: { x0: -100, z0: -92, cell: 1, nx: 293, nz: 257, h: new Array(293 * 257).fill(-960) },
    houses: [{ x: 0, y: 0, z: 0, cos: 1, sin: 0, turned: false, group: new THREE.Group(), out: [[-0.15, -0.15, 64.15, 9.95]], ground: -0.96, footing: -2.65, drive: null }],
  });
  const tris = [...quad(EDGE - 60, EDGE, Y + 0.04, ASPHALT), ...quad(EDGE, EDGE + 60, Y, SOIL)];
  T.setTriangles((sphere, out) => out.push(...tris));
  T.addBlocks(blocks);
  const load = () => T.addGrid({ x0: EDGE - 128, z0: Z - 128, cell: 2, nx: 129, nz: 129, unit: 'm', h: new Float32Array(129 * 129).fill(Y) });
  if (loaded) load();
  return { T, load };
}
const depth = (T, x, z) => T.groundAt(x, z) - T.surfaceY(x, z);

describe('craters', () => {
  let warn;      // the textures of the soil need a page
  beforeAll(() => { warn = spyOn(console, 'warn').mockImplementation(() => {}); });
  afterAll(() => warn.mockRestore());

  test('the kinds come from the drawn ground', () => {
    const { T } = world();
    expect(groundOf('k16_dt_rd_sett')).toBe(SETT);
    expect(groundOf('k16_brick')).toBeUndefined();
    expect(T.kindAt(EDGE - 10, Z)).toBe(ASPHALT);
    expect(T.kindAt(EDGE + 10, Z)).toBe(SOIL);
  });

  test('asphalt breaks without a rim, earth rises round the pit', () => {
    const { T } = world();
    for (const x of [EDGE - 20, EDGE + 20]) expect(T.crater(x, Y + 0.05, Z, 1.5)).toBe(true);
    const highest = (x0) => { let h = 0; for (let a = 0; a < 6.3; a += 0.1) for (let r = 0.8; r < 3; r += 0.1) h = Math.max(h, -depth(T, x0 + r * Math.cos(a), Z + r * Math.sin(a))); return h; };
    expect(depth(T, EDGE - 20, Z)).toBeGreaterThan(0.3);
    expect(depth(T, EDGE - 20, Z)).toBeLessThan(depth(T, EDGE + 20, Z));
    expect(highest(EDGE - 20)).toBe(0);
    expect(highest(EDGE + 20)).toBeGreaterThan(0.02);
    expect(T.dugAt(EDGE - 20, Z)).toBe(true);
    expect(T.dugAt(EDGE - 24, Z)).toBe(false);
    expect(T.kindAt(EDGE - 20, Z)).toBe(PIT);
  });

  test('the floor of the pit holds a ball, the ground beside it is that of the triangles', () => {
    const { T } = world(), n = new THREE.Vector3(), x = EDGE - 20;
    T.crater(x, Y + 0.05, Z, 4.5);
    const floor = T.surfaceY(x, Z);
    expect(T.soilDepth(new THREE.Vector3(x, floor + 0.1, Z), 0.3, n)).toBeCloseTo(0.2, 1);
    expect(n.y).toBeGreaterThan(0.8);
    expect(T.soilDepth(new THREE.Vector3(x + 20, Y, Z), 0.3, n)).toBe(0);
    const hit = T.raycast(new THREE.Ray(new THREE.Vector3(x, Y + 5, Z), new THREE.Vector3(0, -1, 0)), 50, n);
    expect(Y + 5 - hit).toBeCloseTo(floor, 1);
  });

  test('no crater in a house, the ground stays round its walls', () => {
    const x = EDGE + 20, { T } = world({ blocks: [[x, Z - 5, x + 10, Z - 5, x + 10, Z + 5, x, Z + 5]] });
    expect(T.crater(x + 5, Y + 0.05, Z, 4.5)).toBe(false);
    expect(T.crater(x - 1.5, Y + 0.05, Z, 4.5)).toBe(true);
    for (const [a, b] of [[0.1, 0], [5, 0], [0.1, 2]]) expect(depth(T, x + a, Z + b)).toBe(0);
    expect(depth(T, x - 1.5, Z)).toBeGreaterThan(0.3);
  });

  test('a blast in the air or over ground that is not there digs nothing', () => {
    const { T, load } = world({ loaded: false });
    expect(T.known(EDGE, Z)).toBe(false);
    load();
    expect(T.known(EDGE, Z)).toBe(true);
    expect(T.crater(EDGE - 20, Y + 1.2, Z, 1.5)).toBe(false);
    expect(T.digs(EDGE - 20, Y + 1.2, Z, 1.5)).toBe(false);
    expect(T.digs(EDGE - 20, Y + 0.1, Z, 1.5)).toBe(true);
    // the bowl of C4 would reach over the border of the loaded tile
    expect(T.digs(EDGE - 120, Y + 0.1, Z, 1.5)).toBe(true);
    expect(T.digs(EDGE - 120, Y + 0.1, Z, 4.5)).toBe(false);
    expect(T.count).toBe(0);
  });

  test('the same list gives the same ground, one by one or at once, with the window anywhere', () => {
    const list = Array.from({ length: 12 }, (_, i) => [EDGE - 6 + i * 1.1, Y + 0.05, Z + Math.sin(i) * 2, i % 5 ? 1.5 : 4.5]);
    const a = world().T, b = world().T;
    a.update(EDGE, Z);
    for (const c of list) a.crater(...c);
    b.set(list);
    b.update(EDGE + 300, Z);
    for (let x = EDGE - 12; x < EDGE + 14; x += 0.37) for (let z = Z - 8; z < Z + 8; z += 0.41) expect(a.surfaceY(x, z)).toBe(b.surfaceY(x, z));
    a.clear();
    expect(a.surfaceY(EDGE - 6, Z)).toBeCloseTo(Y, 5);
    expect(a.dugAt(EDGE - 6, Z)).toBe(false);
  });

  test('the kept mesh and texels are those of a new build', () => {
    const list = Array.from({ length: 14 }, (_, i) => [EDGE - 14 + i * 2.3, Y + 0.05, Z + Math.sin(i) * 6, i % 4 ? 1.5 : 4.5]);
    const picture = (T) => {
      const g = T.surface.geometry, p = g.attributes.position.array, n = g.attributes.normal.array, i = g.index.array, out = [];
      for (let t = 0; t < i.length; t += 3) out.push([0, 1, 2].map((v) => [...p.slice(i[t + v] * 3, i[t + v] * 3 + 3), ...n.slice(i[t + v] * 3, i[t + v] * 3 + 3)].join()).join(' '));
      return [out.sort(), T.uniforms.k16tMap.value.image.data];
    };
    const a = world().T, b = world().T;
    a.update(EDGE, Z);
    b.update(EDGE, Z);
    a.crater(EDGE + 3, Y + 0.05, Z + 3, 4.5);      // goes with `clear`
    a.clear();
    expect(a.surface.visible).toBe(false);
    list.forEach((c, i) => {      // one by one, the window goes away and comes back
      a.crater(...c);
      if (i % 5 === 2) { a.update(EDGE + 900, Z); expect(a.surface.visible).toBe(false); a.update(EDGE, Z); }
    });
    b.set(list);
    const [ma, da] = picture(a), [mb, db] = picture(b);
    expect(ma.length).toBeGreaterThan(1000);
    expect(ma).toEqual(mb);
    // `a` has squares that `b` never made (the first crater): there the ground is unchanged
    let differ = 0;
    for (let t = 0; t < da.length; t += 4) if (da[t] !== db[t] || da[t + 1] !== db[t + 1] || da[t + 2] !== db[t + 2]) differ++;
    expect(differ).toBe(0);
  });

  test('a pit at a basement wall of house 16 stops at its footing', () => {
    const { T } = world();
    for (let i = 0; i < 6; i++) T.crater(30, i ? T.surfaceY(30, -1) + 0.05 : -0.9, -1, 4.5);
    expect(T.surfaceY(30, -0.5)).toBeGreaterThanOrEqual(-2.651);
    expect(T.siteCraters).toBe(6);
  });
});
