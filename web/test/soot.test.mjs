// The soot of a blast (src/soot.js): only where a surface is.
import { expect, test } from 'bun:test';
import * as THREE from 'three';
import { cells, createSoot } from '../src/soot.js';

const area = ({ uv }) => { let a = 0; for (let i = 0; i < uv.length; i += 6) a += Math.abs((uv[i + 2] - uv[i]) * (uv[i + 5] - uv[i + 1]) - (uv[i + 4] - uv[i]) * (uv[i + 3] - uv[i + 1])) / 2; return a; };
const wall = (hole) => (u, v) => (Math.hypot(u, v) < hole ? null : { x: u, y: v, z: 0, nx: 0, ny: 0, nz: 1 });

test('a whole wall has the whole mark, a hole takes its part of it', () => {
  const all = cells(wall(0)), ring = cells(wall(0.3));
  expect(area(all)).toBeCloseTo(1, 6);
  expect(area(ring)).toBeGreaterThan(0.6);
  expect(area(ring)).toBeLessThan(1 - Math.PI * 0.09 + 1e-6);
  for (let i = 0; i < ring.pos.length; i += 3) expect(Math.hypot(ring.pos[i], ring.pos[i + 1])).toBeGreaterThan(0.299);
  expect(cells(() => null).pos.length).toBe(0);
});

test('a mark goes when its wall goes, and loses what a later hole takes', () => {
  // a wall at x = 0 from y = 0 up, with a round hole
  const world = { holeGen: 0, hole: 0, gone: false, rayDistance(ray, max, n) {
    n.set(1, 0, 0);
    return !this.gone && ray.origin.y > 0 && Math.hypot(ray.origin.y - 1, ray.origin.z) > this.hole ? Math.min(max, ray.origin.x) : max;
  } };
  const scene = new THREE.Scene(), soot = createSoot({ scene, world, material: new THREE.MeshBasicMaterial(), tile: (u, v) => [u, v] });
  const count = () => scene.children.reduce((n, m) => n + m.geometry.attributes.position.count, 0);
  soot.add(new THREE.Vector3(0, 1, 0), new THREE.Vector3(1, 0, 0), 2.2);
  soot.update();
  const p = scene.children[0].geometry.attributes.position;
  let low = 9;
  for (let i = 0; i < p.count; i++) low = Math.min(low, p.getY(i));
  expect(low).toBeGreaterThan(0);      // not below the edge of the wall
  world.hole = 0.8;
  world.holeGen++;
  soot.update();
  const q = scene.children[0].geometry.attributes.position;
  for (let i = 0; i < q.count; i++) expect(Math.hypot(q.getY(i) - 1, q.getZ(i))).toBeGreaterThan(0.799);
  world.gone = true;
  soot.changed();
  soot.update();
  expect([soot.count, count()]).toEqual([0, 0]);
});
