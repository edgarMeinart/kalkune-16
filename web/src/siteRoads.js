import * as THREE from 'three';
import { loadModel } from './gltf.js';
import { tuneMaterial } from './detail.js';
import { trisOf } from './cuts.js';

// The measured public roads on the ground of the site (blender/build_site_roads.py, site_roads.glb). That ground is a part
// of k16.glb: the triangles that the new surface replaces go out of its index, and the new meshes, with the same vertices
// at the border, become nodes of the ground: they collide, take craters, grass and rain as the rest of it.

const CELL = 64;      // m: one node for each square, so that the renderer can skip those out of view

/** The triangles `[from, count of the vertices]` of a geometry by square. */
function squares(geo) {
  const pos = geo.attributes.position, idx = geo.index.array, by = new Map();
  for (let t = 0; t < idx.length; t += 3) {
    const mid = (k) => Math.floor((pos.getComponent(idx[t], k) + pos.getComponent(idx[t + 1], k) + pos.getComponent(idx[t + 2], k)) / 3 / CELL);
    const key = `${mid(0)},${mid(2)}`;
    if (!by.has(key)) by.set(key, []);
    by.get(key).push(idx[t], idx[t + 1], idx[t + 2]);
  }
  return by.values();
}

/** A geometry of the triangles `idx` of `src`, with the attributes (and their types) of `like`. */
function piece(src, idx, like) {
  const of = new Map(), index = idx.map((v) => { if (!of.has(v)) of.set(v, of.size); return of.get(v); });
  const geo = new THREE.BufferGeometry();
  for (const [name, ref] of Object.entries(like.attributes)) {
    const from = src.attributes[name], a = new THREE.BufferAttribute(new ref.array.constructor(of.size * ref.itemSize), ref.itemSize, ref.normalized);
    for (const [v, n] of of) for (let k = 0; k < ref.itemSize; k++) a.setComponent(n, k, from ? (k < from.itemSize ? from.getComponent(v, k) : 1) : 0);
    geo.setAttribute(name, a);
  }
  geo.setIndex(new THREE.BufferAttribute(like.index.array.constructor === Uint16Array && of.size < 65536 ? Uint16Array.from(index) : Uint32Array.from(index), 1));
  return geo;
}

/** (x, z) => true over a triangle of the old ground that goes. */
function groundOver(cuts) {
  const cell = 4, grid = new Map(), v = new THREE.Vector3();
  for (const [mesh, cut] of cuts) {
    const idx = mesh.geometry.index.array, pos = mesh.geometry.attributes.position;
    for (const t of trisOf(cut)) {
      const q = [];
      for (let k = 0; k < 3; k++) { v.fromBufferAttribute(pos, idx[t * 3 + k]).applyMatrix4(mesh.matrixWorld); q.push(v.x, v.z); }
      const [ax, az, bx, bz, cx, cz] = q;
      for (let i = Math.floor(Math.min(ax, bx, cx) / cell); i <= Math.floor(Math.max(ax, bx, cx) / cell); i++) {
        for (let j = Math.floor(Math.min(az, bz, cz) / cell); j <= Math.floor(Math.max(az, bz, cz) / cell); j++) {
          const key = `${i},${j}`;
          if (!grid.has(key)) grid.set(key, []);
          grid.get(key).push(q);
        }
      }
    }
  }
  const side = (ax, az, bx, bz, x, z) => (bx - ax) * (z - az) - (bz - az) * (x - ax);
  return (x, z) => (grid.get(`${Math.floor(x / cell)},${Math.floor(z / cell)}`) ?? []).some(([ax, az, bx, bz, cx, cz]) => {
    const a = side(ax, az, bx, bz, x, z), b = side(bx, bz, cx, cz, x, z), c = side(cx, cz, ax, az, x, z);
    return (a >= 0 && b >= 0 && c >= 0) || (a <= 0 && b <= 0 && c <= 0);
  });
}

/** Takes away the triangles of `mesh` (stones that lie on the old ground) whose middle is `over` the new roads. */
function cutOver(mesh, over) {
  const idx = mesh.geometry.index.array, pos = mesh.geometry.attributes.position, v = new THREE.Vector3(), keep = [];
  for (let i = 0; i < idx.length; i += 3) {
    let x = 0, z = 0;
    for (let k = 0; k < 3; k++) { v.fromBufferAttribute(pos, idx[i + k]).applyMatrix4(mesh.matrixWorld); x += v.x / 3; z += v.z / 3; }
    if (!over(x, z)) keep.push(idx[i], idx[i + 1], idx[i + 2]);
  }
  mesh.geometry.setIndex(new THREE.BufferAttribute(idx.constructor.from(keep), 1));
}

/** The mesh of `root` with that node name and material. */
function meshOf(root, name, material) {
  let found = null;
  for (const node of root.children) if (node.name === name) node.traverse((o) => { if (o.isMesh && (!material || o.material.name === material)) found = o; });
  return found;
}

/**
 * Cuts the roads into the ground of the site, before main.js reads the nodes of `root`.
 * @param {THREE.Object3D} root      the scene of k16.glb
 * @param {Promise<object>} parts    detail_parts.glb: its materials
 * @returns {Promise<object | null>} the extras of the file: `clear` = [[x0, z0, x1, z1], ...] where no tree stands
 */
export async function laySiteRoads({ root, gltfLoader, parts, aniso }) {
  const gltf = await loadModel(gltfLoader, 'site_roads.glb'), D = JSON.parse(gltf.scene.getObjectByName('detail_extras').userData.json);
  // all or nothing: the file fits only the k16.glb that it was made for
  const cuts = Object.entries(D.gcut).map(([key, cut]) => [meshOf(root, ...key.split('|')), cut]);
  if (D.ccut) cuts.push([meshOf(root, 'solid__K0_curbs'), D.ccut]);
  if (cuts.some(([mesh, cut]) => mesh?.geometry.index.count !== cut.n)) { console.warn('siteRoads: site_roads.glb is not of this k16.glb'); return null; }
  root.updateMatrixWorld(true);
  const over = groundOver(cuts);
  root.traverse((o) => { if (o.isMesh && o.material.name === 'k16_kv_track') cutOver(o, over); });
  for (const [mesh, cut] of cuts) {
    const gone = trisOf(cut), idx = mesh.geometry.index.array;
    mesh.geometry.setIndex(new THREE.BufferAttribute(idx.filter((_, k) => !gone.has(Math.floor(k / 3))), 1));
  }
  const mats = new Map(), lawn = cuts.map(([m]) => m).find((m) => m.material.name === 'k16_grass') ?? null;
  (await parts).scene.traverse((o) => { if (o.isMesh && !mats.has(o.material.name)) mats.set(o.material.name, o.material); });
  const own = new Map();
  let n = 0;
  gltf.scene.updateMatrixWorld(true);
  gltf.scene.traverse((o) => {
    if (!o.isMesh) return;
    const name = o.material.name, decal = name === 'k16_dt_decal';
    if (!name.startsWith('k16_dt_rd_') && !decal && name !== 'k16_town_grass') return;      // the wires: town.js
    const grass = name === 'k16_town_grass';
    if (!own.has(name)) own.set(name, grass ? lawn.material : tuneMaterial(mats.get(name).clone(), aniso));
    for (const idx of squares(o.geometry)) {
      const mesh = new THREE.Mesh(piece(o.geometry, idx, grass ? lawn.geometry : o.geometry), own.get(name));
      mesh.name = decal ? `deco__K0_marks_${n++}` : `solid__K0_100_${n++}`;
      mesh.userData.flat = decal;
      root.add(mesh);
    }
  });
  return D;
}
