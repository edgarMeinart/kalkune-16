// A ground for the tests of vehicles.js without a browser: the height `h(x, z)` in quads of 2 m, a surface, some water,
// boxes as walls, and the real physics (Rapier). The effects, the sounds and the lamps are stand-ins.
import { readFileSync } from 'node:fs';
import * as THREE from 'three';

globalThis.location ??= { search: '' };
globalThis.__START_SIZE__ ??= {};
globalThis.__ASSET_HASH__ ??= {};
globalThis.Worker ??= class { postMessage() {} addEventListener() {} terminate() {} };
const nothing = () => {};
const any = () => new Proxy(function () {}, { get: (_, k) => (k === Symbol.toPrimitive || k === 'then' ? undefined : any()), apply: () => null });

const META = JSON.parse(readFileSync(new URL('../public/btr_meta.json', import.meta.url)));

export async function drivingGround({ h = () => 0, surface = 'asphalt', water = () => -Infinity, walls = [], cars = [], btrs = [{ x: 0, z: 0, yaw: 0 }] } = {}) {
  const { createPhysics } = await import('../src/physics.js');
  const { setupVehicles } = await import('../src/vehicles.js');
  const V3 = (x, z) => new THREE.Vector3(x, h(x, z), z);
  const faces = walls.map(([x0, y0, z0, x1, y1, z1]) => new THREE.BoxGeometry(x1 - x0, y1 - y0, z1 - z0).translate((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2).toNonIndexed().attributes.position.array)
    .flatMap((a) => Array.from({ length: a.length / 9 }, (_, i) => new THREE.Triangle(...[0, 3, 6].map((k) => new THREE.Vector3().fromArray(a, i * 9 + k)))));
  const G = 2;
  const octree = {
    getBoxTriangles(box, out) {
      for (let x = Math.floor(box.min.x / G) * G; x < box.max.x; x += G) for (let z = Math.floor(box.min.z / G) * G; z < box.max.z; z += G) {
        const a = V3(x, z), b = V3(x, z + G), c = V3(x + G, z + G), d = V3(x + G, z);
        out.push(new THREE.Triangle(a, b, c), new THREE.Triangle(c, d, a));
      }
      out.push(...faces);
    },
  };
  const physics = await createPhysics(octree);
  const world = {
    rayDistance(ray, max, normal, hit) {
      const { x, y, z } = ray.origin, d = ray.direction;
      let t = max;
      if (Math.abs(d.y) > 0.99) t = Math.max(0, y - h(x, z));
      if (hit) hit.tri = t < max ? { surface } : null;
      return Math.min(t, max);
    },
    capsuleIntersect: () => false,
  };
  const scene = new THREE.Scene(), box = new THREE.Mesh(new THREE.BoxGeometry(1.5, 1, 4).translate(0, 0.8, 0).toNonIndexed());
  box.name = 'ray_shell';
  const car = new THREE.Group();
  car.name = 'car';
  car.add(box);
  car.updateMatrixWorld(true);
  const V = await setupVehicles({
    scene, physics, world, fx: any(), audio: { play: nothing, loop: () => null, blast: nothing, impact: nothing, btrLoops: nothing }, lights: { patch: nothing, patchTree: nothing, flash: () => null },
    lods: { add: nothing }, autumn: { patch: nothing, state: () => ({ wet: 0, day: 1 }) }, town: null, pond: { depth: (x, z, y) => Math.max(0, water(x, z) - y) }, trees: { near: nothing }, occlusion: { hold: nothing },
    gltf: { scene: car }, btrMeta: META, spots: { cars, btrs }, camera: new THREE.PerspectiveCamera(), destruction: { terrain: { surfaceY: h } },
  });
  V.tracks.roll = nothing;
  return {
    V, physics, world,
    /** `s` seconds with the keys `ctl` in vehicle `c`; `each(C, t)` after each step. */
    run(c, s, ctl = {}, each = null) {
      for (let i = 0, n = Math.round(s * 60); i < n; i++) {
        V.setControls(c, { throttle: 0, brake: 0, foot: 0, steer: 0, handbrake: 0, ...ctl });
        physics.step(1 / 60);
        V.update(1 / 60, Infinity);
        if (each?.(V.cars[c], i / 60) === false) return;
      }
    },
  };
}
