import * as THREE from 'three';
import { THROWN } from './ground.js';
import { pcg, rng } from './noise.js';

// The pieces that lie round a crater: slabs of asphalt, setts, stones, clods, as its ground had them (ground.js `lie`).
// They come from the place of the crater, not from the blast: a player who joins later sees the same ones. The pieces in
// flight are those of destruction.js.

const NEAR = 110, MOVE = 30, CAP = 1200;      // m from the camera; m of way to the next choice; pieces of one set

/**
 * @param {object} o
 * @param {THREE.Scene} o.scene
 * @param {object} o.terrain   terrain.js: `craters`, `gen`, `surfaceY`, `free`
 * @param {Object<string, { mesh: THREE.InstancedMesh }>} o.sets   the shapes and materials of destruction.js
 */
export function createRubble({ scene, terrain, sets }) {
  const meshes = new Map(), at = new THREE.Vector2(Infinity, Infinity);
  let gen = 0;
  const _m = new THREE.Matrix4(), _p = new THREE.Vector3(), _q = new THREE.Quaternion(), _e = new THREE.Euler(), _s = new THREE.Vector3();
  function meshOf(name) {
    let mesh = meshes.get(name);
    if (mesh) return mesh;
    const { geometry, material } = sets[name].mesh;
    mesh = new THREE.InstancedMesh(geometry, material, CAP);
    mesh.name = `rubble_${name}`;
    mesh.count = 0;
    mesh.castShadow = false;
    mesh.receiveShadow = true;
    mesh.frustumCulled = false;
    mesh.instanceMatrix.setUsage(THREE.DynamicDrawUsage);
    scene.add(mesh);
    meshes.set(name, mesh);
    return mesh;
  }
  /** Each frame; `eye` = the camera. */
  function update(eye) {
    if (gen === terrain.gen && (!terrain.count || Math.hypot(eye.x - at.x, eye.z - at.y) < MOVE)) return;
    gen = terrain.gen;
    at.set(eye.x, eye.z);
    for (const m of meshes.values()) m.count = 0;
    // the newest craters first: with too many pieces the oldest go
    for (let c = terrain.craters.length - 1; c >= 0; c--) {
      const crater = terrain.craters[c], [x, y, z, r] = crater, { A, kind } = crater.size;
      if (Math.hypot(x - eye.x, z - eye.z) > NEAR) continue;
      const random = rng(pcg(Math.round(x * 100), Math.round(z * 100), Math.round(y * 100))), more = Math.min(2.2, r / 1.5);
      for (const [name, n, s0, s1] of THROWN[kind].lie) {
        const mesh = meshOf(name);
        for (let i = 0; i < n * more; i++) {
          const a = random() * Math.PI * 2, d = A * (0.55 + 1.5 * random() ** 1.6), size = s0 + (s1 - s0) * random() ** 1.7, turn = random() * 7, t1 = random() - 0.5, t2 = random() - 0.5;
          const px = x + Math.cos(a) * d, pz = z + Math.sin(a) * d;
          if (mesh.count >= CAP || !terrain.free(px, pz)) continue;
          _p.set(px, terrain.surfaceY(px, pz) + size * (name === 'asphalt' ? 0.12 : 0.3), pz);
          _q.setFromEuler(_e.set(t1 * 1.1, turn, t2 * 1.1));
          mesh.setMatrixAt(mesh.count++, _m.compose(_p, _q, _s.setScalar(size)));
        }
      }
    }
    for (const m of meshes.values()) { m.visible = m.count > 0; m.instanceMatrix.needsUpdate = true; }
  }
  return { update };
}
