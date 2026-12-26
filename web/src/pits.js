import * as THREE from 'three';
import { asset } from './assets.js';

// The pit of a blast in a hard surface that a blast does not break through: a wall of a closed house, a stair hall, a floor
// slab, a roof, the deck of a bridge. The marks lie on the triangles of the collision themselves (cut to a square round
// the blast), so a pit goes round an edge and never stands out into the air. Atlas fx/pits.webp + fx/pits_n.webp
// (tools/make_pits.py): 2 x 2 tiles.

const TILES = { plaster: 0, tile: 0, asphalt: 0, brick: 1, wood: 2, metal: 3 };
const CAP = 40, LIFT = 0.004;

/**
 * @param {object} o
 * @param {THREE.Scene} o.scene
 * @param {object} o.world   destruction.world: sphereTriangles, sdf, holeGen
 * @param {object} o.light   lights.js: `patch`
 */
export function createPits({ scene, world, light }) {
  const loader = new THREE.TextureLoader();
  const map = loader.load(asset('fx/pits.webp')), normalMap = loader.load(asset('fx/pits_n.webp'));
  map.colorSpace = THREE.SRGBColorSpace;
  map.anisotropy = normalMap.anisotropy = 4;
  const material = new THREE.MeshStandardMaterial({
    name: 'k16_pit', map, normalMap, normalScale: new THREE.Vector2(1.3, 1.3), transparent: true, depthWrite: false, roughness: 0.92,
    polygonOffset: true, polygonOffsetFactor: -3, polygonOffsetUnits: -3,
  });
  light.patch(material);
  const pits = [];      // { mesh, p }, the oldest first
  // hidden: the game compiles the program of the pits after the start (shaderQueue.js), not at the first one
  const sample = new THREE.Mesh(new THREE.PlaneGeometry(0.01, 0.01), material);
  sample.receiveShadow = true;
  sample.visible = false;
  scene.add(sample);
  let holeGen = world.holeGen;

  const _sphere = new THREE.Sphere(), _tris = [], _u = new THREE.Vector3(), _v = new THREE.Vector3(), _t = new THREE.Vector3(), _d = new THREE.Vector3();
  // cuts the polygon `poly` ([u, v, w] around the pit) at the plane s · axis <= 1
  function cut(poly, axis, s) {
    const out = [];
    for (let i = 0; i < poly.length; i++) {
      const a = poly[i], b = poly[(i + 1) % poly.length], da = 1 - s * a[axis], db = 1 - s * b[axis];
      if (da >= 0) out.push(a);
      if ((da >= 0) !== (db >= 0)) { const t = da / (da - db); out.push([0, 1, 2].map((k) => a[k] + (b[k] - a[k]) * t)); }
    }
    return out;
  }

  function add(point, normal, surface, size) {
    const tile = TILES[surface];
    if (tile === undefined) return false;
    // the frame of the pit, turned at random
    _u.set(0, 1, 0);
    if (Math.abs(normal.y) > 0.9) _u.set(1, 0, 0);
    _u.cross(normal).normalize().applyAxisAngle(normal, tile === 2 ? 0 : Math.random() * 6.3);
    _v.crossVectors(normal, _u);
    _tris.length = 0;
    world.sphereTriangles(_sphere.set(point, size * 1.5), _tris);
    const pos = [], nrm = [], uv = [], reach = size * 0.7;
    for (const t of _tris) {
      if (t.seeThrough || t.k16thing) continue;
      t.getNormal(_t);
      if (_t.dot(normal) < 0.35) continue;      // the other side, a face across
      let poly = [t.a, t.b, t.c].map((q) => { _d.subVectors(q, point); return [_d.dot(_u) / size, _d.dot(_v) / size, _d.dot(normal) / reach]; });
      for (const axis of [0, 1, 2]) for (const s of [1, -1]) if (poly.length) poly = cut(poly, axis, s);
      if (poly.length < 3) continue;
      const at = (q) => {
        _d.copy(point).addScaledVector(_u, q[0] * size).addScaledVector(_v, q[1] * size).addScaledVector(normal, q[2] * reach);
        if (world.sdf(_d.x, _d.y, _d.z) < 0) return false;
        pos.push(_d.x + _t.x * LIFT, _d.y + _t.y * LIFT, _d.z + _t.z * LIFT);
        nrm.push(_t.x, _t.y, _t.z);
        uv.push(((tile % 2) + 0.5 + q[0] * 0.49) / 2, (1 - Math.floor(tile / 2) + 0.5 + q[1] * 0.49) / 2);
        return true;
      };
      for (let i = 1; i + 1 < poly.length; i++) {
        const n = pos.length;
        if (![poly[0], poly[i], poly[i + 1]].every(at)) { pos.length = nrm.length = n; uv.length = n / 3 * 2; }
      }
    }
    if (!pos.length) return false;
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
    g.setAttribute('normal', new THREE.Float32BufferAttribute(nrm, 3));
    g.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2));
    const mesh = new THREE.Mesh(g, material);
    mesh.receiveShadow = true;
    mesh.renderOrder = 1;
    scene.add(mesh);
    pits.push({ mesh, p: point.clone(), size });
    if (pits.length > CAP) drop(0);
    return true;
  }
  function drop(i) {
    const [{ mesh }] = pits.splice(i, 1);
    scene.remove(mesh);
    mesh.geometry.dispose();
  }
  return {
    add,
    get count() { return pits.length; },
    clear() { while (pits.length) drop(pits.length - 1); },
    /** A later hole takes the pits that it touches. */
    update() {
      if (world.holeGen === holeGen) return;
      holeGen = world.holeGen;
      for (let i = pits.length - 1; i >= 0; i--) if (world.sdf(pits[i].p.x, pits[i].p.y, pits[i].p.z) < 0.7 * pits[i].size) drop(i);
    },
  };
}
