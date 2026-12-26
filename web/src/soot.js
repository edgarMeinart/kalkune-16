import * as THREE from 'three';

// The soot of a blast (AGENTS.md section 2z, no. 10): a mark of some metres lies only where a surface is, never over a hole, past
// the edge of a wall or where a fence stood. A grid of cells over the mark: rays look for the surface behind each corner; a cell
// at an edge is divided down to 1 / FINE of the mark. After each change of the walls the marks are made again, one in a frame.

const CAP = 32, COARSE = 4, FINE = 32;      // marks; cells of a side: always, at most (powers of 2)
const REACH = 0.3;                          // m: the surface is so near to the plane of the mark
const LIFT = 0.004;                         // m over the surface

/**
 * The triangles of a mark: { pos, nrm, uv } (uv 0..1). `at(u, v)` = the point { x, y, z } of the surface there and its normal { nx, ny, nz },
 * or null; u and v = -0.5..0.5.
 */
export function cells(at) {
  const known = new Map(), pos = [], nrm = [], uv = [];
  const look = (i, k) => {
    const key = i * 1000 + k;
    if (!known.has(key)) known.set(key, at(i / (2 * FINE) - 0.5, k / (2 * FINE) - 0.5));
    return known.get(key);
  };
  const cell = (i, k, s) => {               // in half cells of the finest size, so that each cell has a middle
    const c = [[i, k], [i + s, k], [i + s, k + s], [i, k + s]], p = c.map(([a, b]) => look(a, b)), n = p.filter(Boolean).length + (look(i + s / 2, k + s / 2) ? 1 : 0);
    if (n === 5) {
      for (const j of [0, 1, 2, 0, 2, 3]) {
        const q = p[j];
        pos.push(q.x + q.nx * LIFT, q.y + q.ny * LIFT, q.z + q.nz * LIFT);
        nrm.push(q.nx, q.ny, q.nz);
        uv.push(c[j][0] / (2 * FINE), c[j][1] / (2 * FINE));
      }
    } else if (s > 2 && (n || s > 2 * FINE / 8)) {
      const h = s / 2;
      for (const [a, b] of [[0, 0], [h, 0], [0, h], [h, h]]) cell(i + a, k + b, h);
    }
  };
  const s = 2 * FINE / COARSE;
  for (let i = 0; i < COARSE; i++) for (let k = 0; k < COARSE; k++) cell(i * s, k * s, s);
  return { pos, nrm, uv };
}

/** `material` = the material of the marks; `tile(u, v)` = the place in its texture. */
export function createSoot({ scene, world, material, tile }) {
  const marks = [];                         // { p, n, u, v, w, h, mesh }, the oldest first
  const due = new Set();
  const _ray = new THREE.Ray(), _n = new THREE.Vector3(), _hit = {};
  let holeGen = world.holeGen;

  function make(m) {
    if (m.mesh) { scene.remove(m.mesh); m.mesh.geometry.dispose(); m.mesh = null; }
    const { pos, nrm, uv } = cells((a, b) => {
      _ray.origin.copy(m.p).addScaledVector(m.u, a * m.w).addScaledVector(m.v, b * m.h).addScaledVector(m.n, REACH);
      _ray.direction.copy(m.n).negate();
      const d = world.rayDistance(_ray, 2 * REACH, _n, _hit);
      if (d >= 2 * REACH || _n.dot(m.n) < 0.5) return null;
      _ray.origin.addScaledVector(m.n, -d);
      return { ..._ray.origin, nx: _n.x, ny: _n.y, nz: _n.z };
    });
    if (!pos.length) return false;
    const g = new THREE.BufferGeometry();
    for (let i = 0; i < uv.length; i += 2) [uv[i], uv[i + 1]] = tile(uv[i], uv[i + 1]);
    g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
    g.setAttribute('normal', new THREE.Float32BufferAttribute(nrm, 3));
    g.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2));
    m.mesh = new THREE.Mesh(g, material);
    m.mesh.name = 'soot';
    m.mesh.receiveShadow = true;
    m.mesh.renderOrder = 1;
    scene.add(m.mesh);
    return true;
  }
  function drop(m) {
    marks.splice(marks.indexOf(m), 1);
    due.delete(m);
    if (m.mesh) { scene.remove(m.mesh); m.mesh.geometry.dispose(); }
  }
  return {
    /** A mark of w × h metres round `point` on the plane with the normal `normal`; `along` = the direction of its long side (else it is turned at random). */
    add(point, normal, w, h = w, along = null) {
      const n = normal.clone().normalize(), u = new THREE.Vector3();
      if (along) u.copy(along).addScaledVector(n, -along.dot(n));
      const free = u.lengthSq() < 1e-6;
      if (free) u.set(Math.abs(n.y) > 0.9 ? 1 : 0, Math.abs(n.y) > 0.9 ? 0 : 1, 0).cross(n);
      u.normalize();
      if (free) u.applyAxisAngle(n, Math.random() * 2 * Math.PI);
      const m = { p: point.clone(), n, u, v: new THREE.Vector3().crossVectors(n, u), w, h, mesh: null };
      marks.push(m);
      due.add(m);      // in the next frame: the hole is cut then, and the frame of the blast has enough work
      if (marks.length > CAP) drop(marks[0]);
    },
    /** Something that is no wall went (a fence): the marks look again. */
    changed() { for (const m of marks) due.add(m); },
    update() {
      if (world.holeGen !== holeGen) { holeGen = world.holeGen; this.changed(); }
      for (const m of due) { due.delete(m); if (!make(m)) drop(m); break; }
    },
    clear() { while (marks.length) drop(marks[0]); },
    get count() { return marks.length; },
  };
}
