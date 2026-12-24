import * as THREE from 'three';
import { Capsule } from 'three/addons/math/Capsule.js';
import { CubeOctree } from './octree.js';
import { addToCells, walkCells, segDist2, cellKey } from './grid2.js';
import { setCell } from './destruction.js';

// Breakable window and door glass. Panes come from k16_meta.json `panes` (three.js coordinates; door panes relative
// to the door hinge node) and the `pane__<i>` objects of k16.glb. A break fractures the pane radially from the impact
// point (deterministic from the pane and the impact point), leaves jagged remains in the frame, throws shards as Rapier
// bodies and small pieces as glitter particles (fx). The server stores broken panes and mends them after 300 s.
// A pane has a house (houses.js: ownsPane, a door pane has the house of its door). It has the
// cell of its place in the frame of that house: the holes of that house cut it. The batches and the remains of the
// window panes are children of the group of the house.

const SHARD_T = { glass: 0.004, stair_glass: 0.005 };
const MAX_BODIES_BREAK = 48;
const MAX_BODIES = 160;
const MAX_GLITTER = 120;
const BODY_AREA = 0.003;
const GLITTER_AREA = 0.0003;
const SPLIT_AREA = 0.06;
const SIDE_COLOR = [0.55, 0.75, 0.65];
const GROUP_SHARD = 0x00040011;     // member 0x0004, collides with 0x0001 (static world) and 0x0010 (cars)

function mulberry32(a) {
  return () => {
    a |= 0;
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

// ---------------------------------------------------------------- 2D polygon helpers (pane metres)
function area(poly) {
  let a = 0;
  for (let i = 0, n = poly.length; i < n; i++) {
    const p = poly[i], q = poly[(i + 1) % n];
    a += p[0] * q[1] - q[0] * p[1];
  }
  return a / 2;
}
function centroid(poly) {
  let x = 0, y = 0, a = 0;
  for (let i = 0, n = poly.length; i < n; i++) {
    const p = poly[i], q = poly[(i + 1) % n];
    const c = p[0] * q[1] - q[0] * p[1];
    a += c;
    x += (p[0] + q[0]) * c;
    y += (p[1] + q[1]) * c;
  }
  if (Math.abs(a) < 1e-12) return [poly[0][0], poly[0][1]];
  return [x / (3 * a), y / (3 * a)];
}
// Sutherland-Hodgman against one half-plane: keep points with f(p) >= 0, f linear
function clipHalf(poly, f) {
  const out = [];
  for (let i = 0, n = poly.length; i < n; i++) {
    const p = poly[i], q = poly[(i + 1) % n];
    const fp = f(p), fq = f(q);
    if (fp >= 0) out.push(p);
    if ((fp >= 0) !== (fq >= 0)) {
      const t = fp / (fp - fq);
      out.push([p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t]);
    }
  }
  return out;
}
function clipRect(poly, w, h) {
  let p = poly;
  for (const f of [(v) => v[0], (v) => w - v[0], (v) => v[1], (v) => h - v[1]]) {
    if (p.length < 3) return p;
    p = clipHalf(p, f);
  }
  return p;
}

/**
 * Fracture of a w x h pane hit at (su, sv): radial cracks and concentric rings, jittered, clipped to the pane.
 * Returns cells [{ poly, ring0 }] with CCW polygons.
 */
function fracture(w, h, su, sv, rng) {
  const R = 10 + Math.floor(rng() * 5);
  const th = [];
  for (let i = 0; i < R; i++) th.push((2 * Math.PI * i) / R + (rng() - 0.5) * ((2 * Math.PI) / R) * 0.6);
  const diag = Math.hypot(w, h);
  const radii = [0.018];
  while (radii[radii.length - 1] <= diag) radii.push(radii[radii.length - 1] * (1.55 + rng() * 0.4));
  const grid = radii.map((r) => th.map((t) => {
    const a = t + (rng() - 0.5) * 0.18, rr = r * (1 + (rng() - 0.5) * 0.12);
    return [su + rr * Math.cos(a), sv + rr * Math.sin(a)];
  }));
  const cells = [];
  const push = (poly, ring0) => {
    let p = clipRect(poly, w, h);
    if (p.length < 3) return;
    if (area(p) < 0) p = p.reverse();
    if (Math.abs(area(p)) < 1e-7) return;
    cells.push({ poly: p, ring0 });
  };
  for (let i = 0; i < R; i++) push([[su, sv], grid[0][i], grid[0][(i + 1) % R]], true);
  for (let k = 1; k < radii.length; k++) {
    for (let i = 0; i < R; i++) {
      const j = (i + 1) % R;
      const poly = [grid[k - 1][i], grid[k - 1][j], grid[k][j], grid[k][i]];
      let p = clipRect(poly, w, h);
      if (p.length < 3) continue;
      if (area(p) < 0) p = p.reverse();
      if (area(p) > SPLIT_AREA) {
        // one random chord through the centroid
        const c = centroid(p), a = rng() * Math.PI;
        const nx = -Math.sin(a), ny = Math.cos(a);
        for (const s of [1, -1]) {
          const half = clipHalf(p, (v) => s * ((v[0] - c[0]) * nx + (v[1] - c[1]) * ny));
          if (half.length >= 3 && area(half) > 1e-7) cells.push({ poly: half, ring0: false });
        }
      } else if (area(p) > 1e-7) cells.push({ poly: p, ring0: false });
    }
  }
  return cells;
}

// Appends a prism (thickness 2*ht) of polygon `poly`, shifted by -(cx, cy), to the buffers `b`.
function addPrism(b, poly, cx, cy, ht, uvOf, cell) {
  const base = b.pos.length / 3;
  const n = poly.length;
  for (const [z, nz] of [[ht, 1], [-ht, -1]]) {
    for (const p of poly) {
      b.pos.push(p[0] - cx, p[1] - cy, z);
      b.nor.push(0, 0, nz);
      const [u, v] = uvOf(p[0], p[1]);
      b.uv.push(u, v);
      b.col.push(1, 1, 1);
      b.cell.push(cell);
    }
  }
  const tris = THREE.ShapeUtils.triangulateShape(poly.map((p) => new THREE.Vector2(p[0], p[1])), []);
  for (const [a, c, d] of tris) {
    b.idx.push(base + a, base + c, base + d);
    b.idx.push(base + n + a, base + n + d, base + n + c);
  }
  for (let i = 0; i < n; i++) {
    const p = poly[i], q = poly[(i + 1) % n];
    const ex = q[0] - p[0], ey = q[1] - p[1], len = Math.hypot(ex, ey) || 1;
    const s = b.pos.length / 3;
    for (const [v, z] of [[p, ht], [q, ht], [q, -ht], [p, -ht]]) {
      b.pos.push(v[0] - cx, v[1] - cy, z);
      b.nor.push(ey / len, -ex / len, 0);
      const [u, w] = uvOf(v[0], v[1]);
      b.uv.push(u, w);
      b.col.push(...SIDE_COLOR);
      b.cell.push(cell);
    }
    b.idx.push(s, s + 3, s + 1, s + 1, s + 3, s + 2);
  }
}
const buffers = () => ({ pos: [], nor: [], uv: [], col: [], cell: [], idx: [] });
function toGeometry(b) {
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(b.pos, 3));
  g.setAttribute('normal', new THREE.Float32BufferAttribute(b.nor, 3));
  g.setAttribute('uv', new THREE.Float32BufferAttribute(b.uv, 2));
  g.setAttribute('color', new THREE.Float32BufferAttribute(b.col, 3));
  g.setAttribute('k16cell', new THREE.Float32BufferAttribute(b.cell, 1));
  g.setIndex(b.idx);
  return g;
}

/**
 * @param {object} o
 * @param {THREE.Scene} o.scene
 * @param {object} o.meta            k16_meta.json (panes)
 * @param {THREE.Object3D} o.root    the loaded building (pane__<i> objects)
 * @param {object[]} o.doors         door records of main.js ({ node })
 * @param {object} o.physics         physics.js
 * @param {object} o.fx              fx.js
 * @param {object} o.destruction     destruction.js (shader patch, cells)
 * @param {object} o.world           destruction.world (sdf of holes)
 * @param {object} o.light           lights.js: `patch(material)` adds the light of the lamps
 * @param {(door: object) => void} o.place  main.js placeDoor: the glass of a leaf is in the batches of the doors
 */
export function createGlass({ scene, meta, root, doors, physics, fx, destruction, world, light, place }) {
  const { RAPIER } = physics;
  const doorByName = new Map(doors.map((d) => [d.node.name, d]));
  const batches = [];
  const byMaterial = new Map();       // pane material -> { batch, shardMat }
  root.updateMatrixWorld(true);

  // ---------------------------------------------------------------- pane records
  const panes = (meta.panes ?? []).map((m, i) => {
    const o = new THREE.Vector3().fromArray(m.o), u = new THREE.Vector3().fromArray(m.u), v = new THREE.Vector3().fromArray(m.v);
    const w = u.length(), h = v.length();
    const eu = u.clone().divideScalar(w);
    const n = new THREE.Vector3().crossVectors(u, v).normalize();
    const ev = new THREE.Vector3().crossVectors(n, eu);
    const basis = new THREE.Matrix4().makeBasis(eu, ev, n).setPosition(o);    // pane frame -> node frame
    const door = m.door ? doorByName.get(m.door) ?? null : null;
    let mesh = null;
    const obj = (door ? door.node : root).getObjectByName(`pane__${i}`);
    obj?.traverse((c) => { if (c.isMesh && !mesh) mesh = c; });
    // `H` = the house of the pane (its instance in destruction.js); `cell` = the cell code of its vertices
    const H = door ? destruction.house(door.house) : destruction.houses.find((x) => x.site.ownsPane(i)) ?? destruction.house(0);
    const at = door ? door.node.position : H.toLocal(o.clone().addScaledVector(u, 0.5).addScaledVector(v, 0.5));
    // the pane frame in the frame of the house (window panes: the remains are children of the group of the house)
    const local = new THREE.Matrix4().copy(H.site.group.matrixWorld).invert().multiply(basis);
    return {
      i, w, h, basis, local, door, H, cell: 1000 + H.cellAt(at.x, at.y, at.z), mesh, material: mesh?.material ?? null, mat: m.m, uv: m.uv ?? [0, 1], broken: false, batchId: -1, batch: null, stamp: 0,
      // world frame, refreshed for door panes at test time
      wBasis: basis.clone(), wo: o.clone(), weu: eu.clone(), wev: ev.clone(), wn: n.clone(),
      c: o.clone().addScaledVector(u, 0.5).addScaledVector(v, 0.5), r: Math.hypot(w, h) / 2,
    };
  });

  // the window panes in a grid of 4 m cells (their spheres); the door panes move with their leaf: tested by the hinge
  const PANE_CELL = 4, paneGrid = new Map(), doorPanes = [];
  for (const p of panes) {
    if (p.door) doorPanes.push(p);
    else addToCells(paneGrid, p.c.x, p.c.z, p.r, PANE_CELL, p);
  }
  let paneStamp = 0;
  const _pq = { o: null, d: null, max: 0, out: null };

  function shardMaterial(material) {
    let e = byMaterial.get(material);
    if (!e) byMaterial.set(material, e = { batch: null, shardMat: null, panes: [] });
    if (!e.shardMat) {
      const m = material.clone();
      m.userData = { house: material.userData.house ?? 0 };
      m.vertexColors = true;
      m.side = THREE.DoubleSide;
      destruction.patch(m);
      light.patch(m);
      e.shardMat = m;
    }
    return e.shardMat;
  }

  // window panes: one BatchedMesh per material (each house has its own materials), cut by holes like the building
  // cells
  const _toHouse = new THREE.Matrix4(), _inHouse = new THREE.Matrix4();
  for (const p of panes) {
    if (!p.mesh) continue;
    p.mesh.castShadow = false;
    p.mesh.receiveShadow = true;      // no highlight from a lamp behind a wall
    if (p.door) continue;
    setCell(p.mesh, p.cell);
    if (!byMaterial.has(p.mesh.material)) byMaterial.set(p.mesh.material, { batch: null, shardMat: null, panes: [] });
    byMaterial.get(p.mesh.material).panes.push(p);
  }
  for (const [material, e] of byMaterial) {
    if (!e.panes.length) continue;
    let vertices = 0, indices = 0;
    for (const p of e.panes) {
      vertices += p.mesh.geometry.attributes.position.count;
      indices += p.mesh.geometry.index.count;
    }
    const batch = new THREE.BatchedMesh(e.panes.length, vertices, indices, material);
    const H = e.panes[0].H, group = H.site.group;
    _toHouse.copy(group.matrixWorld).invert();
    for (const p of e.panes) {
      p.batchId = batch.addInstance(batch.addGeometry(p.mesh.geometry));
      batch.setMatrixAt(p.batchId, _inHouse.multiplyMatrices(_toHouse, p.mesh.matrixWorld));
      p.batch = batch;
      const node = /^pane__/.test(p.mesh.name) ? p.mesh : p.mesh.parent;
      node.removeFromParent();
    }
    batch.castShadow = false;
    batch.receiveShadow = true;
    batch.renderOrder = e.panes[0].mesh.renderOrder;
    destruction.patch(material);
    batch.customDepthMaterial = H.depthMaterial;
    batch.name = `panes__${material.name}`;
    batches.push(batch);
    group.add(batch);
    e.batch = batch;
  }

  function refresh(p) {
    if (!p.door) return;
    p.door.node.updateWorldMatrix(true, false);
    p.wBasis.multiplyMatrices(p.door.node.matrixWorld, p.basis);
    p.wBasis.extractBasis(p.weu, p.wev, p.wn);
    p.wo.setFromMatrixPosition(p.wBasis);
    p.c.copy(p.wo).addScaledVector(p.weu, p.w / 2).addScaledVector(p.wev, p.h / 2);
  }

  // ---------------------------------------------------------------- ray tests
  const _d = new THREE.Vector3(), _p = new THREE.Vector3();
  /** Unbroken panes on the ray o + t·d (d unit), t <= max: [{ i, t, point }] sorted by t. */
  function testPane(p, o, d, max, out) {
    if (p.broken) return;
    refresh(p);
    _d.subVectors(p.c, o);
    const tc = _d.dot(d);
    if (tc < -p.r || tc > max + p.r || _d.lengthSq() - tc * tc > p.r * p.r) return;
    const den = d.dot(p.wn);
    if (Math.abs(den) < 1e-6) return;
    const t = _d.subVectors(p.wo, o).dot(p.wn) / den;
    if (t < 0 || t > max) return;
    _p.copy(o).addScaledVector(d, t);
    _d.subVectors(_p, p.wo);
    const x = _d.dot(p.weu), y = _d.dot(p.wev);
    if (x < 0 || x > p.w || y < 0 || y > p.h) return;
    if (world.sdf(_p.x, _p.y, _p.z) < 0) return;      // blown away with its wall
    out.push({ i: p.i, t, point: _p.clone() });
  }
  function visitPaneCell(ix, iz) {
    const list = paneGrid.get(cellKey(ix, iz));
    if (!list) return;
    for (const p of list) {
      if (p.stamp === paneStamp) continue;
      p.stamp = paneStamp;
      testPane(p, _pq.o, _pq.d, _pq.max, _pq.out);
    }
  }
  function rayPanes(o, d, max) {
    const out = [];
    paneStamp++;
    _pq.o = o; _pq.d = d; _pq.max = max; _pq.out = out;
    walkCells(o.x, o.z, o.x + d.x * max, o.z + d.z * max, PANE_CELL, visitPaneCell);
    _pq.o = _pq.d = _pq.out = null;
    for (const p of doorPanes) {
      if (segDist2(p.door.at, o, d, max) > (p.door.reach + 0.1) ** 2) continue;     // door.reach: main.js gridDoors
      testPane(p, o, d, max, out);
    }
    return out.sort((a, b) => a.t - b.t || a.i - b.i);      // ties as the old stable sort (index order)
  }

  // ---------------------------------------------------------------- player collision (window panes)
  const firstExtra = panes.length - (meta.extraPanes?.length ?? 0);
  let glassOctree = null, dirty = true;
  function rebuildOctree() {
    dirty = false;
    glassOctree = null;
    const oct = new CubeOctree();      // the panes of all houses: a flat tree of the site would be slow to build (octree.js)
    let n = 0;
    const a = new THREE.Vector3(), b = new THREE.Vector3(), c = new THREE.Vector3(), d = new THREE.Vector3();
    for (const p of panes) {
      if (p.broken || p.door) continue;
      a.copy(p.wo);
      b.copy(a).addScaledVector(p.weu, p.w);
      d.copy(a).addScaledVector(p.wev, p.h);
      c.copy(b).addScaledVector(p.wev, p.h);
      const left = new THREE.Triangle(a.clone(), b.clone(), c.clone());
      const right = new THREE.Triangle(a.clone(), c.clone(), d.clone());
      oct.addTriangle(left);
      oct.addTriangle(right);
      // The octree tests one side. A loggia enclosure can be reached from inside or outside.
      if (p.i >= firstExtra) {
        oct.addTriangle(new THREE.Triangle(left.a, left.c, left.b));
        oct.addTriangle(new THREE.Triangle(right.a, right.c, right.b));
      }
      n++;
    }
    if (n) glassOctree = oct.build();
  }
  rebuildOctree();
  const _gcap = new Capsule(), _gres = { normal: new THREE.Vector3(), depth: 0 };
  const _tris = [], _c1 = new THREE.Vector3(), _c2 = new THREE.Vector3(), _q = new THREE.Vector3();
  /** Contact of a capsule with the whole window panes: { normal, depth } (as Octree.capsuleIntersect) or null. */
  function collide(capsule) {
    if (!glassOctree) return null;
    const cap = _gcap.copy(capsule);
    _tris.length = 0;
    glassOctree.getCapsuleTriangles(cap, _tris);
    let hit = false;
    for (const t of _tris) {
      const r = glassOctree.triangleCapsuleIntersect(cap, t);
      if (!r) continue;
      t.closestPointToPoint(cap.getCenter(_c1), _q);
      if (world.sdf(_q.x, _q.y, _q.z) < 0) continue;
      hit = true;
      cap.translate(r.normal.multiplyScalar(r.depth));
    }
    if (!hit) return null;
    const v = cap.getCenter(_c1).sub(capsule.getCenter(_c2));
    _gres.depth = v.length();
    _gres.normal.copy(v).normalize();
    return _gres;      // reused: the caller reads it at once
  }

  // ---------------------------------------------------------------- breaking
  const breaks = [];        // { pane, remains, loose, shards, age }
  let liveBodies = 0;
  const _m = new THREE.Matrix4(), _quat = new THREE.Quaternion(), _pos = new THREE.Vector3(), _one = new THREE.Vector3(1, 1, 1);
  const _v = new THREE.Vector3(), _w = new THREE.Vector3();

  function setPaneVisible(p, on) {
    if (p.door) {
      const part = p.door.parts.find((x) => x.mesh === p.mesh);
      if (part) { part.gone = !on; place(p.door); }
    }
    else if (p.batch) p.batch.setVisibleAt(p.batchId, on);
  }

  function freezeShard(s) {
    if (!s.body) return;
    physics.remove(s.body);
    s.body = null;
    liveBodies--;
  }
  function removeBreak(b) {
    for (const s of b.shards) freezeShard(s);
    if (b.remains) {
      b.remains.removeFromParent();
      b.remains.geometry?.dispose();
      if (b.remains.isBatchedMesh) b.remains.dispose();
    }
    if (b.loose) {
      b.loose.removeFromParent();
      b.loose.dispose();
    }
    breaks.splice(breaks.indexOf(b), 1);
  }

  // closest point of pane `p` (world frame refreshed) to `q`
  function closestPoint(p, q, out) {
    _d.subVectors(q, p.wo);
    const x = THREE.MathUtils.clamp(_d.dot(p.weu), 0, p.w), y = THREE.MathUtils.clamp(_d.dot(p.wev), 0, p.h);
    return out.copy(p.wo).addScaledVector(p.weu, x).addScaledVector(p.wev, y);
  }

  /**
   * Breaks pane `i` at the world point `point`; `dir` = shot direction (unit), `power` scales the speeds
   * (bullet 1, blast 3; power >= 3 breaks every shard loose). `point` null: the closest point to `from` (a blast),
   * or the pane centre; `dir` null: from `from` to the point. `still` (welcome): remains only, nothing falls.
   * `clear`: no shard stays in the frame (a blast, a body that goes through).
   */
  function breakPane(i, point, dir, power = 1, from = null, still = false, clear = power >= 3) {
    const p = panes[i];
    if (!p || p.broken) return;
    p.broken = true;
    setPaneVisible(p, false);
    if (!p.door) dirty = true;
    refresh(p);
    if (!point) point = from ? closestPoint(p, from, new THREE.Vector3()) : p.c.clone();
    if (!dir) {
      dir = from ? new THREE.Vector3().subVectors(point, from) : p.wn.clone();
      if (dir.lengthSq() < 1e-8) dir.copy(p.wn);
      dir.normalize();
    }
    const W = p.w, H = p.h;
    _d.subVectors(point, p.wo);
    const su = THREE.MathUtils.clamp(_d.dot(p.weu), 0.01, W - 0.01), sv = THREE.MathUtils.clamp(_d.dot(p.wev), 0.01, H - 0.01);
    const rng = mulberry32(i * 7919 + Math.round(su * 1000) * 31 + Math.round(sv * 1000));
    const cells = fracture(W, H, su, sv, rng);
    const diag = Math.hypot(W, H);
    const ht = (SHARD_T[p.mat] ?? 0.004) / 2;
    const [u0, u1] = p.uv;
    const uvOf = (x, y) => [u0 + (u1 - u0) * x / W, 1 - y / H];
    const all = clear;
    const side = _w.copy(p.wn).multiplyScalar(Math.sign(dir.dot(p.wn)) || 1).clone();
    if (!p.material) return;
    const shardMat = shardMaterial(p.material);
    const cell = p.cell;

    const stuck = buffers();
    const loose = [];       // { poly, c, area, dist, delay, big }
    for (const { poly, ring0 } of cells) {
      const a = area(poly);
      const c = centroid(poly);
      const dist = Math.hypot(c[0] - su, c[1] - sv);
      const border = poly.some((v) => v[0] < 0.01 || v[0] > W - 0.01 || v[1] < 0.01 || v[1] > H - 0.01);
      if (!all && border && dist > 0.35 * diag) {
        if (still || rng() < 0.6) {
          addPrism(stuck, poly, 0, 0, ht, uvOf, cell);
          continue;
        }
        if (!still) loose.push({ poly, c, a, dist, delay: 0.15 + rng() * 1.2, glitter: false });
        continue;
      }
      if (still) continue;
      loose.push({ poly, c, a, dist, delay: border && !all ? 0.15 + rng() * 1.2 : 0, glitter: ring0 || a < GLITTER_AREA });
    }

    const b = { pane: p, remains: null, loose: null, shards: [], age: 0, bodies: 0, glitter: 0, floor: -1e9 };
    if (stuck.idx.length) {
      const g = toGeometry(stuck);
      if (p.door) {
        g.applyMatrix4(p.basis);
        b.remains = new THREE.Mesh(g, shardMat);
        p.door.node.add(b.remains);
      } else {
        g.applyMatrix4(p.local);
        const bm = new THREE.BatchedMesh(1, g.attributes.position.count, g.index.count, shardMat);
        bm.addInstance(bm.addGeometry(g));
        g.dispose();
        b.remains = bm;
        p.H.site.group.add(bm);
      }
      b.remains.renderOrder = 2;
      b.remains.name = `pane_remains__${i}`;
    }
    breaks.push(b);
    if (still) return;

    // loose shards: one BatchedMesh in world space (bodies and delayed falls)
    const geos = [];
    for (const s of loose) {
      if (s.glitter) continue;
      const g = buffers();
      addPrism(g, s.poly, s.c[0], s.c[1], ht, uvOf, -1);
      s.geo = toGeometry(g);
      geos.push(s.geo);
    }
    b.floor = fx.floorUnder(_v.copy(point).addScaledVector(side, 0.3));
    physics.ensureStatic(p.c, 3);
    if (geos.length) {
      let nv = 0, ni = 0;
      for (const g of geos) { nv += g.attributes.position.count; ni += g.index.count; }
      const bm = new THREE.BatchedMesh(geos.length, nv, ni, shardMat);
      bm.renderOrder = 2;
      bm.perObjectFrustumCulled = false;
      bm.frustumCulled = false;
      bm.name = `pane_shards__${i}`;
      scene.add(bm);
      b.loose = bm;
    }
    _quat.setFromRotationMatrix(p.wBasis);
    const impact = _p.copy(p.wo).addScaledVector(p.weu, su).addScaledVector(p.wev, sv).clone();
    for (const s of loose) {
      s.world = p.wo.clone().addScaledVector(p.weu, s.c[0]).addScaledVector(p.wev, s.c[1]);
      // launch velocity
      const v = new THREE.Vector3();
      if (s.dist < 0.12) v.copy(dir).multiplyScalar(4 + rng() * 2);
      else v.copy(dir).multiplyScalar(2.5 * Math.exp(-s.dist / 0.25)).addScaledVector(side, 0.3);
      v.x += (rng() - 0.5) * 0.8; v.y += (rng() - 0.5) * 0.8; v.z += (rng() - 0.5) * 0.8;
      v.multiplyScalar(power);
      if (s.delay > 0) v.copy(side).multiplyScalar(0.3 * rng());
      s.v = v;
      s.w = new THREE.Vector3((rng() - 0.5) * 12, (rng() - 0.5) * 12, (rng() - 0.5) * 12);
      s.big = s.a >= BODY_AREA;
      if (s.glitter) { glitter(b, s); continue; }
      s.id = b.loose.addInstance(b.loose.addGeometry(s.geo));
      s.geo.dispose();
      s.q = _quat.clone();
      b.loose.setMatrixAt(s.id, _m.compose(s.world, s.q, _one));
      s.body = null;
      b.shards.push(s);
      if (s.delay <= 0) launch(b, s);
    }
    fx.particles({ n: 6, p: impact, v: _v.copy(side).multiplyScalar(0.6), spread: 0.5, tile: 1, color: 0xf2f2f0, alpha: 0.45, size: [0.06, 0.3], life: 0.8, drag: 3 });
  }

  function glitter(b, s) {
    const n = Math.min(3, Math.max(1, Math.round(s.a / 0.0001)), MAX_GLITTER - b.glitter);
    if (n <= 0) return;
    b.glitter += n;
    fx.particles({
      n, p: s.world, v: s.v, spread: 0.5, jitter: 0.02, tile: 5, color: 0xe8f4f0, size: [0.008, 0.008], sizeJitter: 0.5,
      life: 22, gravity: 1, drag: 0.4, spin: 20, floor: b.floor, hold: true,
    });
  }

  function launch(b, s) {
    s.delay = 0;
    if (!s.big || b.bodies >= MAX_BODIES_BREAK) {
      s.glitter = true;
      b.loose.setVisibleAt(s.id, false);
      glitter(b, s);
      return;
    }
    // keep the total within the cap: freeze the oldest breaks first
    for (const ob of breaks) {
      if (liveBodies < MAX_BODIES) break;
      for (const os of ob.shards) freezeShard(os);
    }
    const pts = [];
    for (const [x, y] of s.poly) {
      const px = (x - s.c[0]) * 0.92, py = (y - s.c[1]) * 0.92;
      const hz = (SHARD_T[b.pane.mat] ?? 0.004) / 2;
      pts.push(px, py, hz, px, py, -hz);
    }
    const desc = RAPIER.ColliderDesc.convexHull(new Float32Array(pts));
    if (!desc) {
      s.glitter = true;
      b.loose.setVisibleAt(s.id, false);
      glitter(b, s);
      return;
    }
    physics.ensureStatic(s.world, 3);
    const body = physics.world.createRigidBody(RAPIER.RigidBodyDesc.dynamic()
      .setTranslation(s.world.x, s.world.y, s.world.z)
      .setRotation({ x: s.q.x, y: s.q.y, z: s.q.z, w: s.q.w })
      .setLinvel(s.v.x, s.v.y, s.v.z)
      .setAngvel({ x: s.w.x, y: s.w.y, z: s.w.z })
      .setLinearDamping(0.1)
      .setAngularDamping(0.3)
      .setCcdEnabled(true));
    physics.world.createCollider(desc.setDensity(2500).setRestitution(0.15).setFriction(0.6).setCollisionGroups(GROUP_SHARD), body);
    physics.track(body);
    s.body = body;
    s.age = 0;
    b.bodies++;
    liveBodies++;
  }

  // ---------------------------------------------------------------- per frame
  function update(dt) {
    if (dirty) rebuildOctree();
    for (const b of breaks) {
      b.age += dt;
      if (!b.loose) continue;
      for (const s of b.shards) {
        if (s.delay > 0) {
          s.delay -= dt;
          if (s.delay <= 0) launch(b, s);
          continue;
        }
        if (!s.body) continue;
        s.age += dt;
        const t = s.body.translation();
        physics.pose(s.body, _pos, _quat);
        b.loose.setMatrixAt(s.id, _m.compose(_pos, _quat, _one));
        if (t.y < b.floor - 0.3 || t.y < -40) {        // tunnelled through the floor: drop it
          b.loose.setVisibleAt(s.id, false);
          freezeShard(s);
        } else if (s.body.isSleeping() || s.age > 8) freezeShard(s);
      }
    }
  }

  function mendList(list) {
    for (const i of list) {
      const p = panes[i];
      if (!p || !p.broken) continue;
      p.broken = false;
      setPaneVisible(p, true);
      if (!p.door) dirty = true;
      for (const b of breaks.filter((x) => x.pane === p)) removeBreak(b);
    }
  }

  return {
    panes,
    batches,
    rayPanes,
    /** The first unbroken pane on the ray, or null. */
    firstPane: (o, d, max) => rayPanes(o, d, max)[0] ?? null,
    breakPane,
    isBroken: (i) => !!panes[i]?.broken,
    /** The shards that stay in the frame of the broken pane `i` fall out (a body or a barrel goes through). True = there were some. */
    knockOut(i) {
      const b = breaks.find((x) => x.pane === panes[i] && x.remains);
      if (!b) return false;
      const { pane: p } = b;
      b.remains.removeFromParent();
      b.remains.dispose?.();
      b.remains = null;
      fx.particles({ n: 24, p: p.c, v: _v.set(0, -0.5, 0), spread: 0.8, jitter: p.w / 2, tile: 5, color: 0xe8f4f0, size: [0.012, 0.012], sizeJitter: 0.6, life: 6, gravity: 1, drag: 0.4, spin: 20, floor: fx.floorUnder(p.c), hold: true });
      return true;
    },
    /** The window panes (not of doors) whose sphere is within `r` of `p`, whole or broken: { town, i, c, u, n, w, h } into `out`. */
    near(p, r, out) {
      paneStamp++;
      for (let ix = Math.floor((p.x - r) / PANE_CELL); ix <= Math.floor((p.x + r) / PANE_CELL); ix++) {
        for (let iz = Math.floor((p.z - r) / PANE_CELL); iz <= Math.floor((p.z + r) / PANE_CELL); iz++) {
          for (const q of paneGrid.get(cellKey(ix, iz)) ?? []) {
            if (q.stamp === paneStamp) continue;
            q.stamp = paneStamp;
            if (Math.hypot(q.c.x - p.x, q.c.z - p.z) < r + q.r) out.push({ town: false, i: q.i, c: q.c, u: q.weu, n: q.wn, w: q.w, h: q.h });
          }
        }
      }
    },
    /** Unbroken panes whose closest point lies within `radius` of `p` and in sight of `p` (blasts). */
    panesNear(p, radius) {
      const out = [];
      const q = new THREE.Vector3(), ray = new THREE.Ray();
      for (const pane of panes) {
        if (pane.broken || pane.c.distanceTo(p) > radius + pane.r + 3) continue;
        refresh(pane);
        closestPoint(pane, p, q);
        const d = q.distanceTo(p);
        if (d > radius) continue;
        if (world.sdf(q.x, q.y, q.z) < 0) continue;
        // sight line to a point 5 cm inside the pane edge: the frame next to an edge point must not block it
        const s = _w.subVectors(pane.c, q);
        s.multiplyScalar(Math.min(1, 0.05 / (s.length() || 1))).add(q);
        const ds = s.distanceTo(p);
        if (ds > 0.02) {
          ray.set(p, _v.subVectors(s, p).divideScalar(ds));
          if (world.rayDistance(ray, ds) < ds - 0.02) continue;     // a wall between
        }
        out.push(pane.i);
      }
      return out;
    },
    /** Broken panes of `welcome`: remains in the frames only, nothing falls. */
    setBroken(list) {
      mendList(panes.filter((p) => p.broken).map((p) => p.i));
      for (const i of list) {
        const p = panes[i];
        if (!p) continue;
        refresh(p);
        breakPane(i, p.c, p.wn, 1, null, true);
      }
    },
    mend: mendList,
    /** For the shader queue: the shards of each glass material, as `breakPane` makes them. */
    shardSamples() {
      const out = [], seen = new Set(), b = buffers();
      addPrism(b, [[0, 0], [1, 0], [0, 1]], 0, 0, 0.002, () => [0, 0], 0);
      const geo = toGeometry(b);
      for (const p of panes) {
        const key = p.material && `${p.material.uuid}|${!!p.door}`;
        if (!key || seen.has(key)) continue;
        seen.add(key);
        const material = shardMaterial(p.material);
        if (p.door) out.push(new THREE.Mesh(geo, material));
        const batch = new THREE.BatchedMesh(1, geo.attributes.position.count, geo.index.count, material);
        batch.addInstance(batch.addGeometry(geo));
        out.push(batch);
      }
      return out;
    },
    /** Mends the panes of house `h` (its rebuild). */
    mendHouse: (h) => mendList(panes.filter((p) => p.broken && p.H.id === h).map((p) => p.i)),
    collide,
    update,
    brokenCount: () => panes.reduce((n, p) => n + p.broken, 0),
    stats: () => ({
      shards: breaks.reduce((n, b) => n + b.shards.filter((s) => !s.glitter).length + (b.remains ? 1 : 0), 0),
      shardBodies: liveBodies,
      panesBroken: panes.reduce((n, p) => n + p.broken, 0),
    }),
  };
}
