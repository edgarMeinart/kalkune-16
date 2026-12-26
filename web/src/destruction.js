import * as THREE from 'three';
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js';
import { NOISE_GLSL, jag, rng } from './noise.js';
import { CHIPPED, PIT, SITE_RECT, THROWN } from './ground.js';
import { createRubble } from './rubble.js';
import { createTerrain, TERRAIN_GLSL, LOW_UP, toneOf } from './terrain.js';
import { plan14, plan16, plan18, plan22, planWT, planG, planKV, planGlsl } from './plans.js';
import { Capsule } from 'three/addons/math/Capsule.js';
import { FX_LAYER, SOFT, FOG } from './autumn.js';
import { BOOK_GLSL, volumesTexture } from './fx.js';

// Destructible walls of the houses.
//
// Each house (houses.js) has one instance of the logic (`createHouse`), in the frame of that house: house 20 is house
// 16 at another place, so below its group its geometry, its holes and its cells have the coordinates of house 16. The
// plan of a house (plans.js) gives the numbers: the footprint, the stair halls, the slab planes, the cells. All that
// an instance makes (liners, rods, balcony pieces) is a child of the group of its house. The callers use game
// coordinates (`blast`, `setHoles`, `world`): the instance converts at its boundary, also for Rapier, sounds,
// particles and the camera shake. The vertical axis is the same in all frames.
//
// Holes: a blast removes the wall material inside a sphere (server event `boom`/`blast` with `hole` > 0). All clients
// keep the same list of spheres. A 3D texture for each house (made at its first hole) holds their union as a signed
// distance field (metres). The building shaders discard the wall faces inside it (with a jagged edge), darken the
// surfaces near it (soot), and the collision code ignores the wall triangles there. Floor slabs, ceilings, balcony
// slabs and the roof are harder: a hole cuts them only where it is `SLAB_CUT` deep. Liner meshes show the broken wall
// and slab thickness at the edge of a hole, rebar rods stick out of it.
//
// Balconies (houses 16 and 20): when the holes take a large part of a balcony slab or its support at the wall, the
// balcony breaks off. The green channel of the field removes it from the building (no noise: the facade behind it
// stays), and a separate mesh of the balcony tips over, falls as a Rapier body and breaks into pieces at the first
// hard impact. Which balconies break follows from the hole list, so all clients agree; the flight of the pieces is
// each client's own. The balcony and its pieces keep the damage of the break: the shaders cut them with the holes
// that the balcony had then (at their place before the fall), its slab liners and rods go with them, and a piece that
// the holes took nearly all of does not fall.
//
// The garages (plan 'G'): turned rows in one instance. Their walls and roofs have holes; their floors stay. The gates
// are not cut: a gate that a hole reaches flies off (garages.js). The plan 'KV' (the quarter and the yards) has the same rules for
// its parts with `cut`.
//
// Craters and soil: terrain.js (one map for the site, in game coordinates). The building shaders here drop the low
// site faces over changed ground and lay the thrown soil on the ground; the world collision takes the soil from
// terrain.js.
//
// Cells: the static building is in cells (one section or block x one level, see `split_cells` in
// blender/build_k16.py and `objects` in build_k18.py). The cell code of each vertex (`k16cell`) tells the shaders
// how holes cut it. The triangles of the collision tree have the tag of their house (`k16h`, main.js `buildOctree`).

const DECO = 1000;                        // cell code offset: cut every face of the cell (deco, glass), not only walls
const NOCUT = 2000;                       // cell code offset: never cut (rebar)
const SLAB_CUT = -0.35;                   // a hole cuts slabs only this deep inside its sphere (metres)
export const SITE = 8;                    // triangle tag `k16h`: house index, + SITE for the yard (never cut)
const FALL_HOLES = 16;                    // the holes that a broken-off balcony takes with it (the nearest)

// ---------------------------------------------------------------- hole field
const F_CELL = 0.25;

// Two channels: red = distance to the union of the hole spheres, green = distance to the broken-off balconies.
// `min` = the corner of the box in the frame of the house, `n` = the number of cells along x, y, z.
class HoleField {
  constructor({ min, n, cell = F_CELL }) {
    this.cell = cell;
    [this.x0, this.y0, this.z0] = min;
    [this.nx, this.ny, this.nz] = n;
    this.data = new Uint8Array(this.nx * this.ny * this.nz * 2).fill(255);
    this.texture = new THREE.Data3DTexture(this.data, this.nx, this.ny, this.nz);
    this.texture.format = THREE.RGFormat;
    this.texture.type = THREE.UnsignedByteType;
    this.texture.minFilter = this.texture.magFilter = THREE.LinearFilter;
    this.texture.unpackAlignment = 1;
    this.texture.needsUpdate = true;
    this.count = 0;
    this.boxes = 0;
    this.gen = 0;          // changes with every write: caches of cut tests compare it
  }

  // writes min(old, distance) into channel `ch` for the voxels within `pad` of the box lo..hi
  write(ch, lo, hi, pad, dist) {
    const { nx: NX, ny: NY, nz: NZ, x0: X0, y0: Y0, z0: Z0, cell: F_CELL } = this;
    const i0 = (c, m) => Math.max(0, Math.floor((c - pad - m) / F_CELL));
    const i1 = (c, m, n) => Math.min(n - 1, Math.ceil((c + pad - m) / F_CELL));
    for (let k = i0(lo[2], Z0), k1 = i1(hi[2], Z0, NZ); k <= k1; k++) {
      const z = Z0 + (k + 0.5) * F_CELL;
      for (let j = i0(lo[1], Y0), j1 = i1(hi[1], Y0, NY); j <= j1; j++) {
        const y = Y0 + (j + 0.5) * F_CELL;
        const at = NX * (j + NY * k);
        for (let i = i0(lo[0], X0), ie = i1(hi[0], X0, NX); i <= ie; i++) {
          const x = X0 + (i + 0.5) * F_CELL;
          const v = Math.round((Math.min(1, Math.max(-1, dist(x, y, z))) + 1) * 127.5);
          const a = (at + i) * 2 + ch;
          if (v < this.data[a]) this.data[a] = v;
        }
      }
    }
    this.gen++;
    this.texture.needsUpdate = true;
  }

  add(cx, cy, cz, r) {
    this.write(0, [cx - r, cy - r, cz - r], [cx + r, cy + r, cz + r], 1, (x, y, z) => Math.hypot(x - cx, y - cy, z - cz) - r);
    this.count++;
  }

  /** Box lo..hi (exact signed distance: flat faces stay flat after the trilinear filter). */
  addBox(lo, hi) {
    this.write(1, lo, hi, 1, (x, y, z) => {
      const dx = Math.max(lo[0] - x, x - hi[0]), dy = Math.max(lo[1] - y, y - hi[1]), dz = Math.max(lo[2] - z, z - hi[2]);
      return Math.hypot(Math.max(dx, 0), Math.max(dy, 0), Math.max(dz, 0)) + Math.min(Math.max(dx, dy, dz), 0);
    });
    this.boxes++;
  }

  clear() {
    this.data.fill(255);
    this.count = 0;
    this.boxes = 0;
    this.gen++;
    this.texture.needsUpdate = true;
  }

  // channel `ch` in metres (+1 = far, and outside the box of the field), trilinear like the GPU
  read(ch, x, y, z) {
    const NX = this.nx, NY = this.ny, NZ = this.nz, F_CELL = this.cell;
    const gx = (x - this.x0) / F_CELL, gy = (y - this.y0) / F_CELL, gz = (z - this.z0) / F_CELL;
    if (gx < 0 || gx > NX || gy < 0 || gy > NY || gz < 0 || gz > NZ) return 1;
    const fx = Math.min(NX - 1.001, Math.max(0, gx - 0.5));
    const fy = Math.min(NY - 1.001, Math.max(0, gy - 0.5));
    const fz = Math.min(NZ - 1.001, Math.max(0, gz - 0.5));
    const i = Math.floor(fx), j = Math.floor(fy), k = Math.floor(fz);
    const tx = fx - i, ty = fy - j, tz = fz - k;
    const d = this.data, a = (i + NX * (j + NY * k)) * 2 + ch, sx = 2, sy = NX * 2, sz = NX * NY * 2;
    const l = (p, q, t) => p + (q - p) * t;
    const v = l(l(l(d[a], d[a + sx], tx), l(d[a + sy], d[a + sy + sx], tx), ty),
      l(l(d[a + sz], d[a + sz + sx], tx), l(d[a + sz + sy], d[a + sz + sy + sx], tx), ty), tz);
    return v / 127.5 - 1;
  }
}
// the field of a house without holes: one texel, far from every hole
const NO_FIELD = new THREE.Data3DTexture(new Uint8Array([255, 255]), 1, 1, 1);
NO_FIELD.format = THREE.RGFormat;
NO_FIELD.type = THREE.UnsignedByteType;
NO_FIELD.unpackAlignment = 1;
NO_FIELD.needsUpdate = true;

// ---------------------------------------------------------------- shaders
// `k16dPose` = the frame of the house: (x, z) of its origin in the game, cos and sin of its turn; `k16dY` = the game
// height of its origin. vK16dRest is the rest position in the frame of the house: the rules of the plan, the hole
// field and the noise of the edges use it.
const POSE_GLSL = /* glsl */ `
uniform vec4 k16dPose;
uniform float k16dY;
`;
const fieldGlsl = (plan) => /* glsl */ `
uniform highp sampler3D k16dField;
uniform vec3 k16dMin;
uniform vec3 k16dInv;
${POSE_GLSL}
varying vec3 vK16dRest;
varying float vK16dNy;
varying float vK16dCut;
${NOISE_GLSL}
${TERRAIN_GLSL}
uniform float k16tTop;      // terrain.js: the highest base ground of the site + LOW_UP (no low site face above it)
// red: holes, green: broken-off balconies (metres). Outside the box of the field there are none: without this test
// the edge texels reach to infinity.
vec2 k16dField2(vec3 p) {
  vec3 q = (p - k16dMin) * k16dInv;
  vec2 s = texture(k16dField, q).rg * 2.0 - 1.0;
  return any(lessThan(q, vec3(0.0))) || any(greaterThan(q, vec3(1.0))) ? vec2(1.0) : s;
}
// a point of the frame of the house in game coordinates (the crater map)
vec3 k16dGame(vec3 p) {
  return vec3(k16dPose.x + p.x * k16dPose.z + p.z * k16dPose.w, p.y + k16dY, k16dPose.y - p.x * k16dPose.w + p.z * k16dPose.z);
}
${planGlsl(plan)}
#ifdef K16D_FALLEN
// a broken-off balcony: the holes that it had at the break (row = balcony; radius 0 ends the list). A later hole
// does not change it.
uniform highp sampler2D k16dFall;
varying float vK16dFall;
float k16dFallSdf(vec3 p) {
  int row = int(vK16dFall + 0.5);
  float d = 1.0;
  for (int i = 0; i < K16D_FALLEN; i++) {
    vec4 h = texelFetch(k16dFall, ivec2(i, row), 0);
    if (h.w <= 0.0) break;
    d = min(d, length(p - h.xyz) - h.w);
  }
  return max(d, -1.0);
}
#endif
`;

const VERTEX_HEAD = /* glsl */ `
attribute float k16cell;
#ifdef K16D_FALLEN
attribute vec3 k16rest;        // the place in the frame of the house before the fall
attribute float k16fall;       // the balcony
varying float vK16dFall;
#endif
${POSE_GLSL}
varying vec3 vK16dRest;
varying float vK16dNy;
varying float vK16dCut;
`;

// After <batching_vertex>: the position in the frame of the house (a batch, a liner and a door are below the group of
// their house) and the cut kind of the cell code.
const VERTEX_CELL = /* glsl */ `
#ifdef K16D_FALLEN
vK16dRest = k16rest;
vK16dNy = normal.y;            // the hinge frame turns only about y
vK16dCut = 1.0;
vK16dFall = k16fall;
#else
float k16dC = k16cell;
vK16dCut = k16dC < -0.5 || k16dC > ${(NOCUT - 0.5).toFixed(1)} ? 0.0 : (k16dC > ${(DECO - 0.5).toFixed(1)} ? 2.0 : 1.0);
#ifdef USE_BATCHING
  mat4 k16dM = modelMatrix * batchingMatrix;
#else
  mat4 k16dM = modelMatrix;
#endif
vec4 k16dW = k16dM * vec4(position, 1.0);
vec2 k16dD = k16dW.xz - k16dPose.xy;
vK16dRest = vec3(k16dD.x * k16dPose.z - k16dD.y * k16dPose.w, k16dW.y - k16dY, k16dD.x * k16dPose.w + k16dD.y * k16dPose.z);
vK16dNy = normalize(mat3(k16dM) * normal).y;
#endif
`;

const FRAGMENT_CUT = /* glsl */ `
float k16dBurn = 1.0;
// the low site faces (grass, asphalt, curbs, porches, benches) go where the ground changed; thrown soil on the rest
float k16tCover = 0.0;
vec3 k16tP = k16dGame(vK16dRest);
// K16D_CUT: the house has holes, or the site has craters (setCut); without them the cut below discards nothing
#ifdef K16D_CUT
if (k16tP.y < k16tTop && k16tOutside(vK16dRest)) {
  vec4 k16tT = k16tAt(k16tP.xz);
  if (k16tP.y < k16tT.a + ${LOW_UP.toFixed(3)}) {
    if (k16tGone(k16tT, k16tP.xz)) discard;
    if (vK16dNy > 0.5) k16tCover = k16tClods(k16tP, k16tT.b);
  }
}
{
#ifdef K16D_FALLEN
  vec2 k16dF = vec2(k16dFallSdf(vK16dRest), 1.0);
#else
  vec2 k16dF = k16dField2(vK16dRest);
#endif
  // a broken-off balcony goes up to the facade (4 cm of margin for the filtered box edges); the facade stays
  if (vK16dCut > 0.5 && k16dF.y < 0.04 && !k16dIn(vK16dRest.xz, 0.012)) discard;
  float s = k16dF.x;
  if (s < 0.45) {
    s += k16dJag(vK16dRest);
    if (vK16dCut > 0.5 && !k16dStair(vK16dRest)) {
      bool wall = vK16dCut > 1.5 || abs(vK16dNy) < 0.5 || !k16dKeep(vK16dRest);
      if (wall ? s < K16D_BIAS : (s < K16D_SLAB && k16dSlab(vK16dRest))) discard;
    }
    k16dBurn = mix(K16D_SOOT, 1.0, smoothstep(0.0, 0.45, s));
  }
}
#endif
`;
/**
 * Gives a mesh the cell code of its vertices (attribute `k16cell`: see `cellCode`). House 20 uses the meshes of
 * house 16 (k16.glb has each mesh once). A geometry that has a code already is such a mesh: this mesh then gets its
 * own geometry with the same vertex data.
 */
export function setCell(mesh, code) {
  let g = mesh.geometry;
  if (g.hasAttribute('k16cell')) {
    const own = new THREE.BufferGeometry();
    own.index = g.index;
    for (const name in g.attributes) own.setAttribute(name, g.attributes[name]);
    for (const group of g.groups) own.addGroup(group.start, group.count, group.materialIndex);
    own.boundingBox = g.boundingBox;
    own.boundingSphere = g.boundingSphere;
    mesh.geometry = g = own;
  }
  g.setAttribute('k16cell', new THREE.BufferAttribute(new Float32Array(g.attributes.position.count).fill(code), 1));
}

// vertex data that grows: the liners and the rebar of a house (nothing before its first hole)
class Growable {
  constructor(material, parent, centre, radius) {
    this.material = material;
    this.count = 0;
    this.sphere = new THREE.Sphere(centre, radius);
    this.alloc(256);
    parent.add(this.mesh);
  }
  alloc(cap) {
    const old = this.geo;
    this.cap = cap;
    this.geo = new THREE.BufferGeometry();
    for (const [name, size] of [['position', 3], ['normal', 3], ['uv', 2], ['k16cell', 1]]) {
      const a = new THREE.BufferAttribute(new Float32Array(cap * size), size);
      a.setUsage(THREE.DynamicDrawUsage);
      if (old) a.array.set(old.attributes[name].array.subarray(0, this.count * size));
      this.geo.setAttribute(name, a);
    }
    this.geo.boundingSphere = this.sphere;
    this.geo.setDrawRange(0, this.count);
    if (this.mesh) {
      this.mesh.geometry = this.geo;
      old.dispose();
    } else {
      this.mesh = new THREE.Mesh(this.geo, this.material);
      this.mesh.frustumCulled = false;
      this.mesh.receiveShadow = true;
      this.mesh.visible = false;
    }
  }
  push(p, n, uv, cell) {
    if (this.count + 1 > this.cap) this.alloc(this.cap * 2);
    const i = this.count++;
    const a = this.geo.attributes;
    a.position.array.set(p, i * 3);
    a.normal.array.set(n, i * 3);
    a.uv.array[i * 2] = uv[0];
    a.uv.array[i * 2 + 1] = uv[1];
    a.k16cell.array[i] = cell;
  }
  commit() {
    this.geo.setDrawRange(0, this.count);
    for (const a of Object.values(this.geo.attributes)) a.needsUpdate = true;
    this.mesh.visible = this.count > 0;
  }
  clear() {
    this.count = 0;
    this.commit();
  }
}

/**
 * @param {object} o
 * @param {THREE.WebGLRenderer} o.renderer
 * @param {THREE.Scene} o.scene
 * @param {THREE.Camera} o.camera
 * @param {THREE.Object3D} o.root      the loaded building (gltf.scene)
 * @param {Octree} o.octree            collision of the standing houses; each triangle has `k16h` (main.js)
 * @param {object} o.meta              k16_meta.json
 * @param {object[]} o.houses          houses.js: the frame, the group and the materials of each house
 * @param {object} [o.physics]         physics.js: its static world gets the cut (setFilter, refresh)
 * @param {object} o.light             lights.js: `patch(material)` adds the light of the lamps
 * @param {{ value: THREE.Color }} o.ambient   light on smoke and dust (autumn.js `light`)
 */
export function setupDestruction({ renderer, scene, camera, root, octree, meta, houses, audio, physics = null, light, ambient }) {
  const plans = { 14: plan14(meta.k14), 16: plan16(meta), 18: plan18(meta.k18), 22: plan22(meta.k22), WT: planWT(meta.wt), G: planG(meta.gar), KV: planKV(meta.kv.places) };

  // ---------------------------------------------------------------- materials found in the building
  const mats = {};
  root.traverse((o) => {
    if (!o.isMesh) return;
    for (const m of Array.isArray(o.material) ? o.material : [o.material]) mats[m.name] ??= m;
  });
  const fallback = new THREE.MeshStandardMaterial({ color: 0x8a8580, roughness: 0.95 });
  light.patch(fallback);
  const concreteMat = mats.k16_concrete ?? mats.k16_plaster ?? fallback;
  const brickMat = mats.k16_brick ?? fallback;

  // ---------------------------------------------------------------- craters and soil (terrain.js)
  const terrain = createTerrain({
    scene, light, ground: meta.ground, grids: [meta.wt.ground, meta.gar.ground],
    houses: houses.map((h) => {
      const plan = plans[h.plan];
      return { x: h.x, y: h.y, z: h.z, cos: h.cos, sin: h.sin, turned: h.group !== root, group: h.group, out: plan.out, ground: plan.ground, footing: plan.footing, drive: plan.drive };
    }),
  });
  // the garages and the buildings of the quarter
  terrain.addBlocks([...meta.gar.rows.map((r) => r.flat()), ...meta.kv.parts.flatMap(({ x, z, yaw, rects }) => {
    const c = Math.cos(yaw), t = -Math.sin(yaw);
    return rects.map(([x0, y0, x1, y1]) => [[x0, y0], [x1, y0], [x1, y1], [x0, y1]].flatMap(([a, b]) => [x + a * c - b * t, z + a * t + b * c]));
  })]);
  const lowTop = { value: terrain.top + LOW_UP };      // uniform k16tTop
  // the Poly Haven props on the ground (manholes, plants): a crater under them blows them away
  const props = [];
  root.traverse((o) => {
    if (!/^prop_/.test(o.name)) return;
    const b = new THREE.Box3().setFromObject(o);
    if (!b.isEmpty()) props.push({ o, x: (b.min.x + b.max.x) / 2, z: (b.min.z + b.max.z) / 2 });
  });
  function hideProps() {
    for (const p of props) p.o.visible = !terrain.dugAt(p.x, p.z);
  }

  // ---------------------------------------------------------------- world collision (holes and craters), game frame
  const _tris = [];
  const _q = new THREE.Vector3(), _hit = new THREE.Vector3(), _c1 = new THREE.Vector3(), _c2 = new THREE.Vector3();
  const _sphere = new THREE.Sphere();

  function triNormal(t) {
    if (!t.k16n) t.k16n = t.getNormal(new THREE.Vector3());
    return t.k16n;
  }
  // some house has holes: the triangles of the tree need a test
  function changed() {
    for (const H of insts) if (H.cutting) return true;
    return false;
  }
  // a low site face outside its house (grass, asphalt, curb, porch, bench): it goes where the ground changed
  // (on a tile of the territory: its ground, below a deck)
  const groundGone = (t, x, z) => terrain.dugAt(x, z) && (t.k16tile ? t.k16g !== undefined && Math.min(t.a.y, t.b.y, t.c.y) < terrain.groundAt(x, z) + LOW_UP : insts[t.k16h & 7].lowSite(t));
  let detail = null;      // the holes and the broken panes of the detailed houses (detail.js), set by setDetail
  let town = null;        // the collision of the streamed tiles of the territory (townCollide.js), set by setTown
  const SOIL = { surface: 'grass' };     // `hit.tri` of a ray that hits the soil
  const _n1 = new THREE.Vector3();

  const _cap = new Capsule(), _res = { normal: new THREE.Vector3(), depth: 0 }, _sres = { normal: new THREE.Vector3(), depth: 0 };
  let holeGen = 0;      // + 1 at each change of the holes of a house (fx.js: the decal sweep)
  const world = {
    get holeGen() { return holeGen + (detail?.holeGen ?? 0); },
    /**
     * Same result as Octree.capsuleIntersect, without the wall triangles inside holes; with the soil.
     */
    capsuleIntersect(capsule) {
      const cut = changed(), dig = terrain.count > 0;
      const inTown = town !== null && town.touches(capsule);
      if (!cut && !dig && !inTown) return octree.capsuleIntersect(capsule);
      const cap = _cap.copy(capsule);
      _tris.length = 0;
      octree.getCapsuleTriangles(cap, _tris);
      if (inTown) town.gatherCapsule(cap, _tris);
      let hit = false;
      for (const t of _tris) {
        const tag = t.k16h;
        if (cut && tag < SITE) {
          const H = insts[tag];
          if (H.cutting && H.holed(t, cap.radius * 0.85, cap.start, cap.end)) continue;
        }
        if (inTown && detail?.capsulePasses(t, cap)) continue;
        if (dig && groundGone(t, cap.start.x, cap.start.z)) continue;
        const r = octree.triangleCapsuleIntersect(cap, t);
        if (r) {
          hit = true;
          cap.translate(r.normal.multiplyScalar(r.depth));
        }
      }
      // the soil: craters, and the earth behind the basement walls
      for (let i = 0; i < 3; i++) {
        const c = i === 0 ? cap.start : i === 1 ? cap.getCenter(_c1) : cap.end;
        const d = terrain.soilDepth(c, cap.radius, _n1);
        if (d > 0) {
          hit = true;
          cap.translate(_n1.multiplyScalar(d));
        }
      }
      if (!hit) return false;
      const v = cap.getCenter(_c1).sub(capsule.getCenter(_c2));
      _res.depth = v.length();
      _res.normal.copy(v).normalize();
      return _res;      // reused: the callers read it at once
    },
    /**
     * Same result as Octree.sphereIntersect, without the wall triangles inside holes; with the soil.
     */
    sphereIntersect(sphere) {
      const cut = changed(), dig = terrain.count > 0;
      const inTown = town !== null && town.touches(sphere);
      if (!cut && !dig && !inTown) return octree.sphereIntersect(sphere);
      _sphere.copy(sphere);
      _tris.length = 0;
      octree.getSphereTriangles(sphere, _tris);
      if (inTown) town.gatherSphere(sphere, _tris);
      let hit = false;
      for (const t of _tris) {
        const tag = t.k16h;
        if (cut && tag < SITE) {
          const H = insts[tag];
          if (H.cutting && H.holed(t, sphere.radius, _sphere.center)) continue;
        }
        if (inTown && detail?.spherePasses(t, _sphere)) continue;
        if (dig && groundGone(t, _sphere.center.x, _sphere.center.z)) continue;
        const r = octree.triangleSphereIntersect(_sphere, t);
        if (r) {
          hit = true;
          _sphere.center.add(r.normal.multiplyScalar(r.depth));
        }
      }
      const d = terrain.soilDepth(_sphere.center, _sphere.radius, _n1);
      if (d > 0) {
        hit = true;
        _sphere.center.addScaledVector(_n1, d);
      }
      if (!hit) return false;
      const v = _c2.copy(_sphere.center).sub(sphere.center);
      _sres.depth = v.length();
      _sres.normal.copy(v).normalize();
      return _sres;     // reused: the callers read it at once
    },
    /**
     * Distance to the first triangle on the ray, not more than `max`; both sides count (window glass has one side).
     * `normal` (optional) receives the normal of that triangle, turned against the ray; `hit` (optional) gets the
     * triangle in `hit.tri` (null when nothing is in reach; `{ surface: 'grass' }` for the soil). A wire mesh
     * (`seeThrough`, main.js) does not stop a ray.
     */
    rayDistance(ray, max, normal, hit) {
      _tris.length = 0;
      octree.getRayTriangles(ray, _tris);
      if (town !== null) town.gatherRay(ray, max, _tris);
      let best = max * max, bestTri = null;
      const cut = changed(), dig = terrain.count > 0;
      for (const t of _tris) {
        if (t.seeThrough) continue;
        const tag = t.k16h;
        if (!ray.intersectTriangle(t.a, t.b, t.c, false, _hit)) continue;
        const d = _hit.distanceToSquared(ray.origin);
        if (d >= best) continue;
        if (cut && tag < SITE) {
          const H = insts[tag];
          if (H.cutting && (H.brokenOff(t) || H.rayCut(t, _hit.x, _hit.y, _hit.z))) continue;
        }
        if (t.k16dt && detail?.cuts(t, _hit)) continue;
        if (dig && groundGone(t, _hit.x, _hit.z)) continue;
        best = d;
        bestTri = t;
      }
      let dist = Math.sqrt(best);
      if (cut || dig) {
        const s = terrain.raycast(ray, dist, _n1);
        if (s < dist) {
          dist = s;
          bestTri = SOIL;
          normal?.copy(_n1);
        }
      }
      if (normal && bestTri && bestTri !== SOIL) {
        normal.copy(triNormal(bestTri));
        if (normal.dot(ray.direction) > 0) normal.negate();
      }
      if (hit) hit.tri = bestTri;
      return dist;
    },
    /** The triangles that a sphere can touch: the houses (octree) and the loaded tiles of the territory (fx.js decals). */
    sphereTriangles(sphere, out) {
      octree.getSphereTriangles(sphere, out);
      if (town !== null) town.gatherSphere(sphere, out);
    },
    /** The collision of the territory (townCollide.js `TownCollision`), or null. */
    setTown(t) {
      town = t;
    },
    /** The detailed houses of the territory (detail.js). */
    setDetail(d) {
      detail = d;
    },
    /** Signed distance (metres, +1 = far) of a game point to the holes of the houses. */
    sdf(x, y, z) {
      let d = 1;
      for (const H of insts) if (H.holes.length) d = Math.min(d, H.sdfW(x, y, z));
      return detail ? Math.min(d, detail.sdf(x, y, z)) : d;
    },
    /**
     * Rigid-body physics (physics.js): the solid parts of triangle `t` inside the cell `box` as [a, b, c] triples.
     * A big triangle is split to pieces near the cell (so that a new hole rebuilds only the cells near it); near a
     * hole the pieces go down to 0.2 m, and the pieces in the cut go away.
     */
    staticParts(t, box, out) {
      const tag = t.k16h, H = insts[tag & 7];
      let cut = false, depth = NaN;
      if (tag < SITE && H.cutting) {
        depth = H.cutDepth(t);
        cut = (t.k16mix || !Number.isNaN(depth)) && H.nearCut(t);
        if (cut && H.brokenOff(t)) return;
      }
      if (terrain.count && H.lowSite(t) && terrain.near(box.min.x - 0.5, box.min.z - 0.5, box.max.x + 0.5, box.max.z + 0.5)) {
        splitGround(t.a, t.b, t.c, box, out, 0);
        return;
      }
      splitSolid(t.a, t.b, t.c, cut ? depth : NaN, box, out, 0, cut ? t.k16holes : NO_HOLES, cut && t.k16mix ? H : null, t);
    },
    /** Rigid-body physics: the soil faces (changed ground, earth behind the basement walls) inside the cell `box`. */
    soilParts: (box, out) => terrain.staticParts(box, out),
    /** The same for a ground triangle of a tile (townCollide.js): its pieces without the changed ground; false = nothing changed near it. */
    groundParts(t, box, out) {
      if (!terrain.near(box.min.x - 0.5, box.min.z - 0.5, box.max.x + 0.5, box.max.z + 0.5)) return false;
      const x = (t.a.x + t.b.x + t.c.x) / 3, z = (t.a.z + t.b.z + t.c.z) / 3;
      if (Math.min(t.a.y, t.b.y, t.c.y) > terrain.groundAt(x, z) + LOW_UP) return false;      // the slab of a bridge
      splitGround(t.a.clone(), t.b.clone(), t.c.clone(), box, out, 0);
      return true;
    },
  };
  terrain.setTriangles(world.sphereTriangles);
  const NO_HOLES = [];
  const _sb = new THREE.Box3(), _sc = new THREE.Box3();

  // A low site face near changed ground: the pieces in the cell, without the pieces over the changed ground.
  function splitGround(a, b, c, box, out, level) {
    if (!box.intersectsTriangle(_st.set(a, b, c))) return;
    _sb.setFromPoints([a, b, c]);
    const local = _sc.copy(box).expandByScalar(0.5).containsBox(_sb);
    if (local && !terrain.near(_sb.min.x - 0.3, _sb.min.z - 0.3, _sb.max.x + 0.3, _sb.max.z + 0.3)) { out.push([a, b, c]); return; }
    const reach = Math.max(a.distanceTo(b), b.distanceTo(c), c.distanceTo(a));
    if (local && (reach < 0.3 || level > 18)) {
      if (!terrain.dugAt((a.x + b.x + c.x) / 3, (a.z + b.z + c.z) / 3)) out.push([a, b, c]);
      return;
    }
    const ab = a.clone().lerp(b, 0.5), bc = b.clone().lerp(c, 0.5), ca = c.clone().lerp(a, 0.5);
    splitGround(a, ab, ca, box, out, level + 1);
    splitGround(ab, b, bc, box, out, level + 1);
    splitGround(ca, bc, c, box, out, level + 1);
    splitGround(ab, bc, ca, box, out, level + 1);
  }
  // distance to the union of `list` holes (exact spheres, as the field before its clamp to 1 m), game coordinates
  function holeDist(list, x, y, z) {
    let d = Infinity;
    for (const [hx, hy, hz, r] of list) d = Math.min(d, Math.hypot(x - hx, y - hy, z - hz) - r);
    return d;
  }
  const _st = new THREE.Triangle();
  // `H`, `t`: the house and the triangle when the cut rule changes over the triangle (`k16mix`): each small piece
  // then has the rule at its middle
  function splitSolid(a, b, c, depth, box, out, level, list, H = null, t = null) {
    if (!box.intersectsTriangle(_st.set(a, b, c))) return;
    const mx = (a.x + b.x + c.x) / 3, my = (a.y + b.y + c.y) / 3, mz = (a.z + b.z + c.z) / 3;
    // the farthest corner from the centroid bounds the change of the distance over the piece
    const reach = Math.sqrt(Math.max(_q.set(mx, my, mz).distanceToSquared(a), _q.distanceToSquared(b), _q.distanceToSquared(c)));
    const s = holeDist(list, mx, my, mz);
    const local = _sc.copy(box).expandByScalar(1).containsBox(_sb.setFromPoints([a, b, c]));
    if (H) {
      if (local && s - reach > 0) { out.push([a, b, c]); return; }         // near the cell and outside every cut
      if (reach < 0.2 || level > 14) {
        if (!(s < H.depthAtGame(t, mx, my, mz))) out.push([a, b, c]);
        return;
      }
    } else {
      if (local && !(s - reach <= depth)) { out.push([a, b, c]); return; }   // near the cell and outside the cut
      if (s + reach < depth) return;                                         // all of it in the cut
      if (reach < 0.2 || level > 14) {
        if (s >= depth) out.push([a, b, c]);
        return;
      }
    }
    const ab = a.clone().lerp(b, 0.5), bc = b.clone().lerp(c, 0.5), ca = c.clone().lerp(a, 0.5);
    splitSolid(a, ab, ca, depth, box, out, level + 1, list, H, t);
    splitSolid(ab, b, bc, depth, box, out, level + 1, list, H, t);
    splitSolid(ca, bc, c, depth, box, out, level + 1, list, H, t);
    splitSolid(ab, bc, ca, depth, box, out, level + 1, list, H, t);
  }

  // ---------------------------------------------------------------- shared parts of the falling balconies
  // triangles in plain arrays: the slab liners and the rods that a broken-off balcony takes with it
  class Sink {
    constructor() {
      this.p = [];
      this.n = [];
      this.uv = [];
    }
    push(p, n, uv) {
      this.p.push(p[0], p[1], p[2]);
      this.n.push(n[0], n[1], n[2]);
      this.uv.push(uv[0], uv[1]);
    }
  }
  const rodMat = new THREE.MeshStandardMaterial({ color: 0x4b3326, roughness: 0.62, metalness: 0.55 });
  light.patch(rodMat);
  const PIECE_GROUP = 0x00080019;          // physics.js: member 0x0008, collides with the static world, pieces and cars
  const PIECE_LIFE = 9, MAX_BODIES = 160, IMPACT = 3.5;
  const pieces = [];       // of all houses: { obj, body (null: at rest), age, H }
  const _Y = new THREE.Vector3(0, 1, 0), _X = new THREE.Vector3(1, 0, 0), _Z = new THREE.Vector3(0, 0, 1);
  const _zero3 = new THREE.Vector3();
  const boxGeo = ([x0, x1, y0, y1, z0, z1], c = _zero3) => new THREE.BoxGeometry(x1 - x0, y1 - y0, z1 - z0)
    .translate((x0 + x1) / 2 - c.x, (y0 + y1) / 2 - c.y, (z0 + z1) / 2 - c.z);
  const boxCentre = (bx) => new THREE.Vector3((bx[0] + bx[1]) / 2, (bx[2] + bx[3]) / 2, (bx[4] + bx[5]) / 2);
  const merged = (geos) => {
    const g = mergeGeometries(geos.map((x) => x.index ? x.toNonIndexed() : x));
    geos.forEach((x) => x.dispose());
    return g;
  };

  // The parts of a balcony as build_balcony makes them, in the frame of the hinge (slab bottom at the wall): x along
  // the facade, y up, z out of the facade. Boxes [x0, x1, y0, y1, z0, z1].
  function balconyParts(b) {
    const L = b.X1 - b.X0, D = Math.abs((b.front ? b.Z0 : b.Z1) - b.wall), x0 = -L / 2, x1 = L / 2;
    return {
      L, D, x0, x1,
      slab: [x0, x1, 0.16, 0.26, 0, D],
      support: [x0, x1, 0, 0.16, 0, D * 0.2],
      screens: [[x0 + 0.03, -0.025, 0.34, 1.2, D, D + 0.02], [0.025, x1 - 0.03, 0.34, 1.2, D, D + 0.02]],
      sides: [x0, x1].map((xs) => [[xs - 0.015, xs + 0.015, 0.34, 1.2, 0, D], [xs - 0.025, xs + 0.025, 1.265, 1.315, 0, D]]),
      front: [...[x0, 0, x1].map((xp) => [xp - 0.025, xp + 0.025, 0.26, 1.29, D - 0.025, D + 0.025]), [x0, x1, 1.265, 1.315, D - 0.025, D + 0.025]],
    };
  }

  // A convex prism: polygon `poly` ([u, v] pairs, counter-clockwise) in the plane of the axes `a`, `b` (0 = x,
  // 1 = y, 2 = z), from `t0` to `t1` along the third axis. Flat normals, UVs in metres x 0.6.
  function prism(poly, a, b, t0, t1, c) {
    const n = 3 - a - b, pos = [], nrm = [], uv = [];
    const P = (u, v, t) => { const p = [0, 0, 0]; p[a] = u; p[b] = v; p[n] = t; return [p[0] - c.x, p[1] - c.y, p[2] - c.z]; };
    // the right-handed side of the polygon plane
    const sign = ((a + 1) % 3 === b) ? 1 : -1;
    const tri = (p, q, r, nn, uvs) => { pos.push(...p, ...q, ...r); for (let i = 0; i < 3; i++) nrm.push(...nn); uv.push(...uvs); };
    const capN = (s) => { const v = [0, 0, 0]; v[n] = s; return v; };
    for (let i = 1; i < poly.length - 1; i++) {
      const [p0, p1, p2] = [poly[0], poly[i], poly[i + 1]];
      const uvs = [p0, p1, p2].flatMap(([u, v]) => [u * 0.6, v * 0.6]);
      // top (t1) faces +n when the polygon turns counter-clockwise in a right-handed (a, b)
      if (sign > 0) {
        tri(P(...p0, t1), P(...p1, t1), P(...p2, t1), capN(1), uvs);
        tri(P(...p0, t0), P(...p2, t0), P(...p1, t0), capN(-1), [uvs[0], uvs[1], uvs[4], uvs[5], uvs[2], uvs[3]]);
      } else {
        tri(P(...p0, t1), P(...p2, t1), P(...p1, t1), capN(1), [uvs[0], uvs[1], uvs[4], uvs[5], uvs[2], uvs[3]]);
        tri(P(...p0, t0), P(...p1, t0), P(...p2, t0), capN(-1), uvs);
      }
    }
    for (let i = 0; i < poly.length; i++) {
      const [u0, v0] = poly[i], [u1, v1] = poly[(i + 1) % poly.length];
      // outward normal of the edge in the (a, b) plane
      let eu = v1 - v0, ev = -(u1 - u0);
      const l = Math.hypot(eu, ev) || 1;
      eu /= l; ev /= l;
      const nn = [0, 0, 0]; nn[a] = eu; nn[b] = ev;
      const len = Math.hypot(u1 - u0, v1 - v0) * 0.6, h0 = t0 * 0.6, h1 = t1 * 0.6;
      const q0 = P(u0, v0, t0), q1 = P(u1, v1, t0), q2 = P(u1, v1, t1), q3 = P(u0, v0, t1);
      if (sign > 0) {
        tri(q0, q1, q2, nn, [0, h0, len, h0, len, h1]);
        tri(q0, q2, q3, nn, [0, h0, len, h1, 0, h1]);
      } else {
        tri(q0, q2, q1, nn, [0, h0, len, h1, len, h0]);
        tri(q0, q3, q2, nn, [0, h0, 0, h1, len, h1]);
      }
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
    g.setAttribute('normal', new THREE.Float32BufferAttribute(nrm, 3));
    g.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2));
    return g;
  }
  const centroid2 = (poly) => poly.reduce((s, [u, v]) => [s[0] + u / poly.length, s[1] + v / poly.length], [0, 0]);
  const hullOf = (geo) => new Float32Array(geo.attributes.position.array);

  // The pieces of a broken balcony, in the hinge frame: { geo (around c), c, mat, hull | boxes, density, size, rods }
  function shatterParts(b, r) {
    const P = balconyParts(b), out = [];
    const { D, x0, x1, L } = P;
    // the slab: cuts across it, slanting, at random places
    const n = L > 3 ? 4 : 3;
    const cuts = [];
    for (let i = 1; i < n; i++) {
      const x = x0 + L * i / n + (r() - 0.5) * L / n * 0.5;
      cuts.push([x + (r() - 0.5) * 0.35, x + (r() - 0.5) * 0.35]);      // at the wall (z = 0), at the edge (z = D)
    }
    const edges = [[x0, x0], ...cuts, [x1, x1]];
    for (let i = 0; i < n; i++) {
      const [a0, aD] = edges[i], [b0, bD] = edges[i + 1];
      // polygon in (z, x): counter-clockwise for the axes z -> x (y is the thickness)
      const poly = [[0, a0], [D, aD], [D, bD], [0, b0]];
      const [cz, cx] = centroid2(poly);
      const c = new THREE.Vector3(cx, 0.21, cz);
      const geo = prism(poly, 2, 0, 0.16, 0.26, c);
      // bars stick out of the breaks
      const rods = [];
      for (const [k, [e0, eD], dir] of [[i, edges[i], -1], [i + 1, edges[i + 1], 1]]) {
        if (k === 0 || k === n) continue;
        for (let j = 0; j < 3; j++) {
          const t = (j + 0.5 + (r() - 0.5) * 0.5) / 3;
          const len = 0.08 + r() * 0.22;
          const sx = e0 + (eD - e0) * t, sz = D * t;
          const bend = (r() - 0.3) * 0.8;
          const g = new THREE.BoxGeometry(len, 0.012, 0.012).translate(dir * len / 2, 0, 0)
            .rotateZ(-bend * dir).translate(sx - c.x, 0.21 - c.y, sz - c.z);
          rods.push(g);
        }
      }
      // zone: the edges at the wall and at the front; the liners and the rods of the holes in it go with this piece
      out.push({ geo, c, mat: 'concrete', hull: hullOf(geo), density: 2400, rods: rods.length ? merged(rods) : null, flat: 1, zone: [a0, aD, b0, bD] });
    }
    // the support beam in two
    const xs = x0 + L * (0.3 + r() * 0.4);
    for (const bx of [[x0, xs, 0, 0.16, 0, D * 0.2], [xs, x1, 0, 0.16, 0, D * 0.2]]) {
      const c = boxCentre(bx);
      out.push({ geo: boxGeo(bx, c), c, mat: 'concrete', boxes: [bx], density: 2400, flat: 1 });
    }
    // each screen cracks along a slanting line
    for (const [a, cc, y0, y1, z0, z1] of P.screens) {
      const xt = a + (cc - a) * (0.25 + r() * 0.5), xb = a + (cc - a) * (0.25 + r() * 0.5);
      for (const poly of [[[a, y0], [xb, y0], [xt, y1], [a, y1]], [[xb, y0], [cc, y0], [cc, y1], [xt, y1]]]) {
        const [cx, cy] = centroid2(poly);
        const c = new THREE.Vector3(cx, cy, (z0 + z1) / 2);
        const geo = prism(poly, 0, 1, z0, z1, c);
        out.push({ geo, c, mat: 'screen', hull: hullOf(geo), density: 1600, flat: 2 });
      }
    }
    // the frames: in front (posts and rail), at each side
    for (const boxes of [P.front, ...P.sides]) {
      const lo = [Infinity, Infinity, Infinity], hi = [-Infinity, -Infinity, -Infinity];
      for (const bx of boxes) for (let k = 0; k < 3; k++) { lo[k] = Math.min(lo[k], bx[2 * k]); hi[k] = Math.max(hi[k], bx[2 * k + 1]); }
      const c = new THREE.Vector3((lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, (lo[2] + hi[2]) / 2);
      out.push({ geo: merged(boxes.map((bx) => boxGeo(bx, c))), c, mat: 'metal', boxes, density: 600, flat: boxes === P.front ? 2 : 3 });
    }
    return out;
  }

  // a dynamic body for a piece at the game pose (p, q), moving with v, w
  function pieceBody(s, p, q, v, w) {
    const R = physics.RAPIER;
    const body = physics.world.createRigidBody(R.RigidBodyDesc.dynamic().setTranslation(p.x, p.y, p.z)
      .setRotation({ x: q.x, y: q.y, z: q.z, w: q.w }).setLinvel(v.x, v.y, v.z).setAngvel({ x: w.x, y: w.y, z: w.z })
      .setLinearDamping(0.05).setAngularDamping(0.4).setCcdEnabled(true));
    const descs = [];
    if (s.hull) {
      const d = R.ColliderDesc.convexHull(s.hull);
      if (d) descs.push(d);
    }
    for (const bx of s.boxes ?? []) {
      descs.push(R.ColliderDesc.cuboid(Math.max(0.01, (bx[1] - bx[0]) / 2), Math.max(0.01, (bx[3] - bx[2]) / 2), Math.max(0.01, (bx[5] - bx[4]) / 2))
        .setTranslation((bx[0] + bx[1]) / 2 - s.c.x, (bx[2] + bx[3]) / 2 - s.c.y, (bx[4] + bx[5]) / 2 - s.c.z));
    }
    for (const d of descs) physics.world.createCollider(d.setDensity(s.density).setFriction(0.8).setRestitution(0.08).setCollisionGroups(PIECE_GROUP), body);
    physics.track(body);
    return body;
  }

  function freeze(pc) {
    if (!pc.body) return;
    physics.remove(pc.body);
    pc.body = null;
    renderer.shadowMap.needsUpdate = true;
  }

  // pieces in flight follow their bodies (game frame -> the frame of their house); at rest (or old) they leave the
  // physics
  const _mp = new THREE.Vector3(), _mq = new THREE.Quaternion();
  function movePieces(dt) {
    let moving = false;
    for (const pc of pieces) {
      if (!pc.body) continue;
      pc.age += dt;
      const t = pc.body.translation();
      _mp.set(t.x, t.y, t.z);
      physics.ensureStatic(_mp, 2);
      physics.pose(pc.body, _mp, _mq);      // the drawn pose: interpolated between the last 2 steps
      pc.obj.position.copy(pc.H.toLocal(_mp));
      pc.obj.quaternion.copy(pc.H.turnInv).multiply(_mq);
      if (pc.body.isSleeping() || pc.age > PIECE_LIFE || t.y < -30) freeze(pc);
      else moving = true;
    }
    if (moving) renderer.shadowMap.needsUpdate = true;
  }

  // ---------------------------------------------------------------- debris: rigid chunks with simple physics (game frame)
  const rockGeo = (() => {
    const g = new THREE.IcosahedronGeometry(1, 0).toNonIndexed();
    const p = g.attributes.position;
    const r = rng(7);
    const moved = new Map();
    for (let i = 0; i < p.count; i++) {
      const key = `${p.getX(i).toFixed(3)},${p.getY(i).toFixed(3)},${p.getZ(i).toFixed(3)}`;
      if (!moved.has(key)) moved.set(key, [0.65 + r() * 0.5, 0.55 + r() * 0.45, 0.65 + r() * 0.5]);
      const [a, b, c] = moved.get(key);
      p.setXYZ(i, p.getX(i) * a, p.getY(i) * b, p.getZ(i) * c);
    }
    g.computeVertexNormals();
    return g;
  })();
  // a slab, a sett, a splinter
  const slabGeo = rockGeo.clone().scale(1.15, 0.26, 0.95), settGeo = new THREE.BoxGeometry(1.15, 0.95, 1.1).toNonIndexed(), splinterGeo = new THREE.BoxGeometry(0.16, 0.1, 1.9).toNonIndexed();
  slabGeo.computeVertexNormals();
  const DEBRIS_CAP = 1600;
  const soilChunkMat = new THREE.MeshStandardMaterial({ name: 'k16_soil_clod', color: 0x3a2a1d, roughness: 0.95 });
  const plain = (name, color, roughness = 0.9) => new THREE.MeshStandardMaterial({ name: `k16_piece_${name}`, color, roughness });
  // the kinds of the pieces (ground.js `pieces`)
  const debris = Object.fromEntries([['brick', brickMat, rockGeo], ['concrete', concreteMat, rockGeo], ['soil', soilChunkMat, rockGeo], ['asphalt', plain('asphalt', 0x2e2d2c), slabGeo],
    ['sett', plain('sett', 0x857c72, 0.8), settGeo], ['paver', plain('paver', 0x9b958a), slabGeo], ['gravel', plain('gravel', 0x8b8377), rockGeo],
    ['sand', plain('sand', 0xa88f68), rockGeo], ['wood', plain('wood', 0x8d6d4a), splinterGeo]].map(([name, src, geo]) => {
    const m = src.clone();
    m.onBeforeCompile = () => {};
    m.customProgramCacheKey = () => 'k16-debris';
    m.userData = {};
    light.patch(m);
    const mesh = new THREE.InstancedMesh(geo, m, DEBRIS_CAP);
    mesh.count = 0;
    mesh.frustumCulled = false;
    mesh.castShadow = false;
    mesh.receiveShadow = true;
    mesh.instanceMatrix.setUsage(THREE.DynamicDrawUsage);
    scene.add(mesh);
    return [name, { mesh, next: 0, chunks: [] }];
  }));
  const debrisSets = Object.values(debris);
  const rubble = createRubble({ scene, terrain, sets: debris });
  const _m = new THREE.Matrix4(), _qt = new THREE.Quaternion(), _s = new THREE.Vector3(), _e = new THREE.Euler();
  const _dsph = new THREE.Sphere();

  // `owner` = the house of the chunk (null: none): the chunk goes at the rebuild of that house
  function spawnChunk(set, p, v, size, awake = true, owner = null) {
    const i = set.next;
    set.next = (set.next + 1) % DEBRIS_CAP;
    const c = set.chunks[i] ?? (set.chunks[i] = { p: new THREE.Vector3(), v: new THREE.Vector3(), q: new THREE.Quaternion(), w: new THREE.Vector3(), dirty: false });
    c.p.copy(p);
    c.v.copy(v);
    c.q.setFromEuler(_e.set(Math.random() * 6, Math.random() * 6, Math.random() * 6));
    c.w.set(Math.random() - 0.5, Math.random() - 0.5, Math.random() - 0.5).multiplyScalar(14);
    c.size = size;
    c.awake = awake;
    c.age = 0;
    c.owner = owner;
    set.mesh.count = Math.max(set.mesh.count, i + 1);
    c.dirty = true;
  }

  function moveDebris(dt) {
    for (const set of debrisSets) {
      let lo = Infinity, hi = -1;
      for (let i = 0; i < set.mesh.count; i++) {
        const c = set.chunks[i];
        if (c.awake) {
          c.age += dt;
          c.v.y -= 9.81 * dt;
          c.p.addScaledVector(c.v, dt);
          _qt.setFromAxisAngle(_s.copy(c.w).normalize(), c.w.length() * dt);
          c.q.premultiply(_qt);
          _dsph.set(c.p, c.size * 0.8);
          const r = world.sphereIntersect(_dsph);
          if (r) {
            c.p.addScaledVector(r.normal, r.depth);
            const vn = c.v.dot(r.normal);
            if (vn < 0) c.v.addScaledVector(r.normal, -1.35 * vn);
            c.v.multiplyScalar(r.normal.y > 0.5 ? 0.62 : 0.85);
            c.w.multiplyScalar(0.7);
            if (r.normal.y > 0.5 && c.v.lengthSq() < 0.25) c.awake = false;
          }
          if (c.p.y < -30 || c.age > 12) c.awake = false;
          c.dirty = true;
        }
        if (!c.dirty) continue;
        set.mesh.setMatrixAt(i, _m.compose(c.p, c.q, _s.setScalar(c.size)));
        c.dirty = false;
        if (i < lo) lo = i;
        hi = i;
      }
      if (hi >= 0) {
        const a = set.mesh.instanceMatrix;
        a.clearUpdateRanges();
        a.addUpdateRange(lo * 16, (hi - lo + 1) * 16);
        a.needsUpdate = true;
      }
    }
  }

  // the chunks of one house go
  function clearDebris(owner) {
    for (const set of debrisSets) {
      for (let i = 0; i < set.mesh.count; i++) {
        const c = set.chunks[i];
        if (c.owner !== owner) continue;
        c.size = 0;
        c.awake = false;
        c.owner = null;
        c.dirty = true;
      }
    }
  }

  // ---------------------------------------------------------------- particles: fire, smoke, dust (billboards)
  const BOOK_FILL = [1, 1.8, 1.8];      // the size of the quad / the size of the cloud of a book
  // A particle is a flipbook of fx/volumes.png (BOOK_GLSL of fx.js: 0 fireball, 1 smoke, 2 dust; its frame follows the
  // age) or, with the book -1, a soft disc (the flash). The fire layer blends premultiplied: the flame adds its light,
  // the smoke of the fireball covers what is behind it. Smoke and dust blend as normal.
  const volTex = volumesTexture();
  class Particles {
    constructor(cap, fireLayer) {
      this.cap = cap;
      this.n = 0;
      this.live = 0;      // records with t < life
      this.list = [];
      const geo = new THREE.InstancedBufferGeometry();
      geo.setAttribute('position', new THREE.BufferAttribute(new Float32Array([-0.5, -0.5, 0, 0.5, -0.5, 0, 0.5, 0.5, 0, -0.5, 0.5, 0]), 3));
      geo.setIndex([0, 1, 2, 0, 2, 3]);
      const attr = () => new THREE.InstancedBufferAttribute(new Float32Array(cap * 4), 4).setUsage(THREE.DynamicDrawUsage);
      this.off = attr();
      this.col = attr();
      this.bk = attr();
      geo.setAttribute('aOff', this.off);
      geo.setAttribute('aCol', this.col);
      geo.setAttribute('aBook', this.bk);
      geo.instanceCount = 0;
      this.mat = new THREE.ShaderMaterial({
        transparent: true,
        depthWrite: false,
        fog: true,
        defines: fireLayer ? { FIRE: '' } : {},
        // smoke and dust take the light of the day and of the lamps; the flame shines by itself
        uniforms: { ...THREE.UniformsUtils.merge([THREE.UniformsLib.fog]), ...FOG, k16Amb: ambient, vol: { value: volTex },
          k16Depth: SOFT.k16Depth, k16Soft: SOFT.k16Soft, uSoft: { value: fireLayer ? 0.2 : 0.4 } },
        vertexShader: /* glsl */ `
          attribute vec4 aOff;   // centre, size
          attribute vec4 aCol;   // colour, alpha
          attribute vec4 aBook;  // book (-1: a disc), age / life, turn (rad), mirror (+-1)
          varying vec4 vCol;
          varying vec2 vUv;
          varying vec4 vUv2;
          varying float vBlend, vBook, vSize;
          varying float vK16Z;
          ${BOOK_GLSL}
          #include <fog_pars_vertex>
          void main() {
            vSize = aOff.w;
            vec4 mvPosition = modelViewMatrix * vec4(aOff.xyz, 1.0);
            float a = aBook.z;
            vec2 c = mat2(cos(a), -sin(a), sin(a), cos(a)) * position.xy;
            mvPosition.xy += c * aOff.w;
            vK16Z = -mvPosition.z;
            gl_Position = projectionMatrix * mvPosition;
            vCol = aCol;
            vUv = position.xy + 0.5;
            vBook = aBook.x;
            if (vBook > -0.5) k16Book(vBook, aBook.y, vec2(0.5 + position.x * aBook.w, vUv.y), vUv2, vBlend);
            #include <fog_vertex>
          }`,
        fragmentShader: /* glsl */ `
          #include <packing>
          uniform vec3 k16Amb;
          uniform sampler2D vol;
          uniform highp sampler2D k16Depth;
          uniform vec3 k16Soft;
          uniform float uSoft;
          varying float vK16Z;
          varying vec4 vCol;
          varying vec2 vUv;
          varying vec4 vUv2;
          varying float vBlend, vBook, vSize;
          ${BOOK_GLSL}
          #include <fog_pars_fragment>
          void main() {
            // premultiplied: pm = the light that the particle adds, a = the part of the background that it covers
            vec3 pm;
            float a;
            if (vBook < -0.5) {     // a disc of light (a flash): a hot centre, a soft edge
              float r = length(vUv - 0.5) * 2.0;
              float k = vCol.a * exp(-7.0 * r * r) * (1.0 - smoothstep(0.6, 1.0, r));
              #ifdef FIRE
              pm = vCol.rgb * k;
              a = 0.0;
              #else
              pm = vCol.rgb * k16Amb * k;
              a = k;
              #endif
            } else {
              vec3 s = k16BookSample(vol, vUv2, vBlend);       // heat, light x opacity, opacity
              #ifdef FIRE
              // the flame: the heat of the book has hot clumps and cooler gaps (build_fx.py); the colour goes from dark
              // red over deep orange to yellow white with the heat; the strength is heat squared x vCol (above 1 in the
              // hot clumps; a stronger flame turns pale in the tone mapping). The soot of the fireball is near black.
              // The flame fades where the cloud thins out: the outline of a frame does not show as a bright ring.
              pm = (k16HeatColor(s.x) * (s.x * s.x * smoothstep(0.05, 0.6, s.z)) * vCol.rgb
                + vec3(0.05, 0.042, 0.036) * k16Amb * (0.3 * s.z + s.y)) * vCol.a;
              #else
              pm = vCol.rgb * k16Amb * (0.3 * s.z + 0.7 * s.y) * vCol.a;
              #endif
              a = s.z * vCol.a;
            }
            // soft particles: fade where the world is near behind (the depth test is off then: this also hides them)
            if (k16Soft.x > 0.5) {
              float sz = -perspectiveDepthToViewZ(texelFetch(k16Depth, ivec2(gl_FragCoord.xy), 0).r, k16Soft.y, k16Soft.z);
              // a large particle fades over a longer way: no hard line where it meets the ground or a wall
              float f = clamp((sz - vK16Z) / max(uSoft, 0.2 * vSize), 0.0, 1.0);
              pm *= f;
              a *= f;
            }
            if (a < 0.004 && dot(pm, vec3(1.0)) < 0.004) discard;
            gl_FragColor = vec4(0.0, 0.0, 0.0, a);
            #include <fog_fragment>
            #ifdef USE_FOG
            gl_FragColor.rgb = pm * (1.0 - fogFactor) + gl_FragColor.rgb * a;     // the fog in front of the particle
            #else
            gl_FragColor.rgb = pm;
            #endif
          }`,
      });
      this.mat.blending = THREE.CustomBlending;
      this.mat.blendSrc = this.mat.blendSrcAlpha = THREE.OneFactor;
      this.mat.blendDst = this.mat.blendDstAlpha = THREE.OneMinusSrcAlphaFactor;
      this.mesh = new THREE.Mesh(geo, this.mat);
      this.mesh.frustumCulled = false;
      this.mesh.renderOrder = fireLayer ? 7 : 6;      // a fireball has its own smoke: it shows over the smoke puffs
      this.mesh.layers.set(FX_LAYER);
      this.mesh.onBeforeRender = (r, s, cam, g, m) => { m.depthTest = SOFT.k16Soft.value.x < 0.5; };
      scene.add(this.mesh);
    }
    /**
     * `c0`, `c1`: colour at birth and at death (fire: the strength of the flame); `a0`: alpha at birth; sizes in
     * metres (of the cloud: a frame of a smoke or dust book shows its cloud smaller than the quad, BOOK_FILL);
     * `book`: the flipbook (-1 = a soft disc); `from`: the part of the book that is already over at birth.
     */
    add(p, v, life, s0, s1, c0, c1, a0, drag = 1.5, lift = 0, grow = 0.5, book = -1, from = 0) {
      const fill = BOOK_FILL[book] ?? 1;
      s0 *= fill;
      s1 *= fill;
      let q;
      if (this.list.length < this.cap) {
        q = { p: new THREE.Vector3(), v: new THREE.Vector3(), t: 0, life: 0, s0: 0, s1: 0, c0: null, c1: null, a0: 0, drag: 0, lift: 0, grow: 0, book: -1, from: 0, turn: 0, flip: 1 };
        this.list.push(q);
        this.live++;
      } else {
        q = this.list[this.n++ % this.cap];
        if (q.t >= q.life) this.live++;
      }
      q.p.copy(p); q.v.copy(v); q.t = 0; q.life = life; q.s0 = s0; q.s1 = s1; q.c0 = c0; q.c1 = c1; q.a0 = a0;
      q.drag = drag; q.lift = lift; q.grow = grow; q.book = book; q.from = from;
      // a smoke or dust book is lit from above: it turns only a little; a fireball shines by itself (more turn, so
      // the outline of its frames does not repeat); each book can be mirrored left to right
      q.turn = (Math.random() * 2 - 1) * (book < 0 ? Math.PI : book === FIREBALL ? 1.2 : 0.3);
      q.flip = Math.random() < 0.5 ? -1 : 1;
    }
    update(dt) {
      if (!this.live) {
        if (this.mesh.geometry.instanceCount) this.mesh.geometry.instanceCount = 0;
        return;
      }
      let n = 0;
      const off = this.off.array, col = this.col.array, bk = this.bk.array;
      for (const q of this.list) {
        if (q.t >= q.life) continue;
        q.t += dt;
        if (q.t >= q.life) this.live--;
        const k = Math.min(1, q.t / q.life);
        q.v.multiplyScalar(Math.exp(-q.drag * dt));
        q.v.y += q.lift * dt;
        q.p.addScaledVector(q.v, dt);
        const o = n * 4;
        off[o] = q.p.x; off[o + 1] = q.p.y; off[o + 2] = q.p.z;
        off[o + 3] = q.s0 + (q.s1 - q.s0) * k ** q.grow;
        col[o] = q.c0.r + (q.c1.r - q.c0.r) * k;
        col[o + 1] = q.c0.g + (q.c1.g - q.c0.g) * k;
        col[o + 2] = q.c0.b + (q.c1.b - q.c0.b) * k;
        // a flipbook thins out by itself: it fades later than a disc; a puff of smoke from the first frame comes in
        // in 0.15 s (the fireball shows first); a disc (a flash) is at full light in its first frame
        col[o + 3] = q.book < 0 ? q.a0 * (1 - k) : q.a0 * (1 - k * k) * Math.min(1, q.t * (q.book === PUFF && !q.from ? 6.5 : 12));
        bk[o] = q.book; bk[o + 1] = q.from + (1 - q.from) * k; bk[o + 2] = q.turn; bk[o + 3] = q.flip;
        n++;
      }
      this.mesh.geometry.instanceCount = n;
      if (n) {
        for (const a of [this.off, this.col, this.bk]) { a.clearUpdateRanges(); a.addUpdateRange(0, n * 4); a.needsUpdate = true; }
      }
    }
    clear() { this.list.length = 0; this.live = 0; this.n = 0; }
  }
  const fire = new Particles(500, true);
  const smoke = new Particles(3200, false);
  const FIREBALL = 0, PUFF = 1, DUST = 2;      // the books

  const C = (hex, k = 1) => new THREE.Color(hex).multiplyScalar(k);
  const FIRE0 = C(0xffc070, 9), FIRE1 = C(0xa02808, 1.2), SMOKE0 = C(0x4a4642), SMOKE1 = C(0x8d8984);
  // the strength of the flame of a fireball: above 1, but the tone mapping (AgX) makes a stronger orange pale
  const BALL0 = C(0xffffff, 3.5), BALL1 = C(0xffffff, 1.6);
  const BLACK0 = C(0x1f1a16), BLACK1 = C(0x4e4842);           // the soot of a blast of explosive
  const DUST0 = C(0xa49a8a), DUST1 = C(0xc9c2b6), FLASH = C(0xfff0d0, 30);
  const SOIL0 = C(0x3e3126), SOIL1 = C(0x8a7c68);
  const HEAT0 = C(0xfff4dc, 34), HEAT1 = C(0xffb050, 7);
  const SOOT0 = C(0x2e2b29), SOOT1 = C(0x74706b);
  const _v = new THREE.Vector3(), _w = new THREE.Vector3();
  const randDir = (out) => {
    const u = Math.random() * 2 - 1, a = Math.random() * Math.PI * 2, s = Math.sqrt(1 - u * u);
    return out.set(s * Math.cos(a), u, s * Math.sin(a));
  };

  let shake = 0;
  function addShake(p, power) {
    const d = camera.position.distanceTo(p);
    shake = Math.min(1, shake + power / (1 + d * d / (power * 60)));
  }

  // The blast of a shaped charge (PG-7V) that flew along `jet`: a short white flash, a flat ring of dark smoke round
  // the hit, a puff back along the flight and smoke behind the wall. No ball of fire: the charge is small, its force
  // goes into the jet (the jet and the sparks: `blast` in fx.js).
  const _jx = new THREE.Vector3(), _jy = new THREE.Vector3();
  const _dust0 = new THREE.Color(), _dust1 = new THREE.Color();
  // (`dust`: the 2 colours of what it hit: most of the ring and of the puff is that, not soot)
  function heat(p, jet, dust) {
    const soft = (soot, i) => (dust ? soot.clone().lerp(_dust0.set(dust[i]), 0.75) : soot), ring0 = soft(SOOT0, 0), ring1 = soft(SOOT1, 1), puff1 = soft(SMOKE1, 1);
    _jx.set(0, 1, 0);
    if (Math.abs(jet.y) > 0.9) _jx.set(1, 0, 0);
    _jx.cross(jet).normalize();
    _jy.crossVectors(jet, _jx);
    fire.add(p, _v.set(0, 0, 0), 0.07, 0.8, 3.2, HEAT0, HEAT1, 1);
    fire.add(p, _v.copy(jet).multiplyScalar(-3), 0.16, 0.5, 1.6, HEAT1, FIRE1, 0.9, 4);
    for (let i = 0; i < 26; i++) {      // the ring: fast along the wall, soon still
      const a = (i + Math.random()) / 26 * Math.PI * 2;
      _w.copy(_jx).multiplyScalar(Math.cos(a)).addScaledVector(_jy, Math.sin(a)).multiplyScalar(6 + Math.random() * 7)
        .addScaledVector(jet, -1 - Math.random() * 2);
      smoke.add(_v.copy(p).addScaledVector(jet, -0.15), _w, 1.8 + Math.random() * 2.2, 0.45, 1.6 + Math.random() * 1.0, ring0, ring1, 0.5, 4.5, 0.25, 0.5, PUFF, 0.35);
    }
    for (let i = 0; i < (dust ? 5 : 9); i++) {       // the puff back
      randDir(_w).multiplyScalar(1.2).addScaledVector(jet, -(3 + Math.random() * 6));
      smoke.add(_v.copy(p).addScaledVector(jet, -0.2), _w, 2.2 + Math.random() * 2.5, 0.5, 1.9 + Math.random() * 1.3, ring0, puff1, 0.55, 3, 0.4, 0.5, PUFF, 0.25);
    }
    for (let i = 0; i < 8; i++) {       // behind the wall: the jet throws smoke and dust into the room
      randDir(_w).multiplyScalar(1.5).addScaledVector(jet, 4 + Math.random() * 8);
      smoke.add(_v.copy(p).addScaledVector(jet, 0.5), _w, 1.5 + Math.random() * 2, 0.4, 1.3 + Math.random() * 0.8, SMOKE0, DUST1, 0.6, 3.5, 0.2, 0.5, DUST);
    }
  }

  /**
   * Fire, smoke, dust, debris and camera shake of one blast at the game point `p`. `power` 1 = rocket, 3 = C4;
   * `soil` > 0: a new crater in the ground `kind` (ground.js); `surface` = what the blast hit (`surfaceOf`); `jet` = the flight direction of a rocket with a shaped charge (no ball of fire);
   * `owner` = the house of the wall chunks.
   */
  // what flies out of the ground or of a wall that stands: a cloud and pieces of its material. `reach` = the radius of the
  // place that breaks, `n` = the way out of the surface
  const UP = new THREE.Vector3(0, 1, 0);
  function eject(spec, p, power, reach, n) {
    const root = Math.sqrt(power);
    _dust0.set(spec.dust[0]); _dust1.set(spec.dust[1]);
    for (let i = 0; i < 20 * power * spec.cloud; i++) {
      randDir(_w);
      if (_w.dot(n) < 0) _w.reflect(n);
      _w.addScaledVector(n, 0.8 * spec.up + 0.5);
      smoke.add(_v.copy(p).addScaledVector(_w, 0.2), _w.multiplyScalar((1.5 + Math.random() * 4.5) * root * Math.min(1.2, spec.up + 0.2)), 2.5 + Math.random() * 3.5,
        0.6 * power, (1.9 + Math.random() * 1.8) * power * Math.sqrt(spec.cloud), _dust0.clone(), _dust1.clone(), 0.75, 1.5, -0.5, 0.5, DUST);
    }
    for (const [name, count, s0, s1] of spec.pieces) {
      for (let i = 0; i < count * power; i++) {
        randDir(_w);
        _w.addScaledVector(n, -_w.dot(n));      // along the surface
        _v.copy(p).addScaledVector(_w, Math.random() * reach * 0.5).addScaledVector(n, 0.1);
        _w.multiplyScalar(2 + Math.random() * 4).addScaledVector(n, (3 + Math.random() * 8) * root * (0.35 + 0.65 * spec.up));
        if (n.y < 0.5) _w.y += 1 + Math.random() * 2;
        const setts = name === 'sett';      // each one is whole
        spawnChunk(debris[name], _v, _w, s0 + (s1 - s0) * (setts ? Math.random() : Math.random() ** 2 * Math.min(1.3, root)), true, null);
      }
    }
  }

  function explosion(p, power, hole, soil = 0, jet = null, owner = null, kind = 0, surface = null, normal = null) {
    if (soil > 0) eject(THROWN[kind], p, power, soil, UP);
    else if (!(hole > 0) && surface) eject(CHIPPED[surface] ?? CHIPPED.plaster, p, power, 0.4 * power, normal ?? UP);
    const of = soil > 0 ? THROWN[kind] : CHIPPED[surface];
    if (jet) heat(p, jet, of?.dust);
    else {
      // a short hot flash (2 to 3 frames), a few large fireballs that burn out into black soot (the flipbook), then
      // the soot that stays
      fire.add(p, _v.set(0, 0, 0), 0.04, 0.6 * power, 1.7 * power, FLASH, FIRE0, 1);
      const balls = 2 + Math.round(0.7 * power), sp = Math.sqrt(power);
      for (let i = 0; i < balls; i++) {
        randDir(_w);
        _w.y = Math.abs(_w.y) * 0.6;
        // a frame shows its ball below the middle of the quad: the quad is a little higher
        _v.copy(p).addScaledVector(_w, (0.05 + 0.15 * Math.random()) * power);
        _v.y += 0.35 * power;
        const s0 = (1.2 + 0.6 * Math.random()) * power;
        fire.add(_v, _w.multiplyScalar((1 + Math.random() * 2) * sp),
          (0.9 + Math.random() * 0.5) * sp, s0, s0 * (1.6 + 0.7 * Math.random()), BALL0, BALL1, 1, 2.5, 0.6, 0.6, FIREBALL);
      }
      for (let i = 0; i < 12 * power; i++) {
        randDir(_w);
        smoke.add(_v.copy(p).addScaledVector(_w, 0.3 * power), _w.multiplyScalar((1 + Math.random() * 3) * power), 3 + Math.random() * 4,
          0.9 * power, (2.6 + Math.random() * 2) * power, ...(of && i % 2 ? [C(of.dust[0], 0.6), C(of.dust[1], 0.8)] : [BLACK0, BLACK1]), 0.75, 1.2, 0.35, 0.5, PUFF);
      }
    }
    if (hole > 0) {
      const d0 = of ? C(of.dust[0]) : DUST0, d1 = of ? C(of.dust[1]) : DUST1;
      for (let i = 0; i < 12 * power; i++) {
        randDir(_w);
        smoke.add(_v.copy(p).addScaledVector(_w, hole * 0.6), _w.multiplyScalar(1 + Math.random() * 2.5), 4 + Math.random() * 5,
          0.7 * power, (2.2 + Math.random() * 2) * power, d0, d1, 0.6, 0.9, -0.08, 0.5, DUST);
      }
      // chunks from the wall material inside the hole
      const count = Math.round(26 * power);
      for (let i = 0; i < count; i++) {
        randDir(_w);
        _v.copy(p).addScaledVector(_w, Math.random() * hole * 0.7);
        const sx = world.sdf(_v.x, _v.y, _v.z);   // inside the hole, near the old wall
        if (sx > 0) _v.copy(p);
        _w.multiplyScalar(4 + Math.random() * 9 * Math.sqrt(power));
        _w.y += 2 + Math.random() * 3;
        spawnChunk(surface === 'wood' ? debris.wood : Math.random() < 0.55 * (owner?.plan.brickShare ?? 1) ? debris.brick : debris.concrete, _v, _w, 0.04 + Math.random() ** 2 * 0.22 * Math.sqrt(power), true, owner);
      }
    }
    addShake(p, power);
  }

  // ---------------------------------------------------------------- one house
  const RING = 24;
  const REBAR_R = 0.0065, REBAR_SIDES = 4;
  const rebarStep = (R) => (R > 2 ? 0.4 : 0.25);     // a C4 hole shows a coarser mesh: fewer rods, same look
  const QUAD = [[0, 0], [1, 0], [1, 1], [0, 0], [1, 1], [0, 1]];
  // the free length along the rod line: the chord of the hole (the rod reaches at most 45% across it)
  const chord = (h) => Math.max(0, h) * 0.9;

  /**
   * The holes of one house, in the frame of the house.
   * @param {object} site   the house (houses.js)
   * @param {object} plan   its plan (plans.js)
   */
  function createHouse(site, plan) {
    const id = site.id, group = site.group;
    const turned = group !== root;
    group.updateMatrixWorld(true);
    // frame of the house <-> game frame (in place)
    const toGameM = group.matrixWorld.clone(), toLocalM = toGameM.clone().invert();
    const turn = new THREE.Quaternion().setFromRotationMatrix(toGameM), turnInv = turn.clone().invert();
    const toGame = (v) => (turned ? v.applyMatrix4(toGameM) : v);
    const toLocal = (v) => (turned ? v.applyMatrix4(toLocalM) : v);
    const { cos, sin } = site;

    const holes = [];                    // [x, y, z, r] in the order of the server, frame of the house
    const holesW = turned ? [] : holes;  // the same in game coordinates
    let field = null;                    // made at the first hole
    let fieldGen = 0;

    const [FX, FY, FZ] = plan.field.min, [FNX, FNY, FNZ] = plan.field.n, FC = plan.field.cell ?? F_CELL;
    const slabCut = plan.slabCut ?? SLAB_CUT;
    const uniforms = {
      k16dField: { value: NO_FIELD },
      k16dMin: { value: new THREE.Vector3(FX, FY, FZ) },
      k16dInv: { value: new THREE.Vector3(1 / (FNX * FC), 1 / (FNY * FC), 1 / (FNZ * FC)) },
      k16dPose: { value: new THREE.Vector4(site.x, site.z, cos, sin) },
      k16dY: { value: site.y },
      ...terrain.uniforms,               // terrain.js: the changed ground
      k16tTop: lowTop,
    };
    function needField() {
      if (!field) {
        field = new HoleField(plan.field);
        uniforms.k16dField.value = field.texture;
      }
      return field;
    }
    /** Signed distance to the hole union in metres (+1 = far), frame of the house. */
    const sdf = (x, y, z) => (field ? field.read(0, x, y, z) : 1);
    /** Signed distance to the broken-off balconies (< 0 = the balcony is gone there). */
    const boxSdf = (x, y, z) => (field && field.boxes ? field.read(1, x, y, z) : 1);
    /** The same as `sdf` for a game point. */
    const sdfW = turned ? (x, y, z) => {
      const dx = x - site.x, dz = z - site.z;
      return sdf(dx * cos - dz * sin, y - site.y, dx * sin + dz * cos);
    } : sdf;

    /** Adds the hole cut and the soot of this house to a material (keeps earlier patches). */
    // `liner`: a mesh on the edge of a hole (cut only when a later hole takes its edge); `slab`: a liner on a slab
    // edge, at SLAB_CUT; `fallen`: a part of a broken-off balcony (the uniform
    // `k16dFall`), cut by the holes that the balcony had at the break, at its place before the fall (`k16rest`)
    const fragmentHead = fieldGlsl(plan);
    const cutMats = [];     // the patched materials without K16D_FALLEN: K16D_CUT follows setCut
    let cutOn = false;
    function patch(material, { liner = false, slab = false, fallen = null } = {}) {
      if (material.userData.k16d) return;
      material.userData.k16d = true;
      const prev = material.onBeforeCompile, tone = toneOf(material.name);
      const prevKey = material.customProgramCacheKey;
      const lb = (slabCut - 0.06).toFixed(2);
      material.defines = {
        ...material.defines,
        K16D_BIAS: slab ? lb : liner ? '-0.06' : '0.0',
        K16D_SLAB: liner ? lb : slabCut.toFixed(2),
        K16D_SOOT: liner ? '0.7' : '0.36',
      };
      if (fallen) material.defines.K16D_FALLEN = String(FALL_HOLES);
      if (fallen) material.defines.K16D_CUT = plan.key;
      else {
        if (cutOn) material.defines.K16D_CUT = plan.key;
        cutMats.push(material);
      }
      material.onBeforeCompile = (shader, r) => {
        prev.call(material, shader, r);
        Object.assign(shader.uniforms, uniforms, fallen, { k16tTone: tone });
        // A material can switch back to a cached cut program after a rebuild.
        // Keep its uniforms in both variants, but only compile the plan for damage.
        if (material.defines.K16D_CUT === undefined) return;
        shader.vertexShader = VERTEX_HEAD + (plan.vertexHead ?? '') + '\n' + shader.vertexShader
          .replace('#include <batching_vertex>', '#include <batching_vertex>\n' + VERTEX_CELL + (plan.vertexCell ?? ''));
        shader.fragmentShader = fragmentHead + shader.fragmentShader
          .replace('#include <clipping_planes_fragment>', '#include <clipping_planes_fragment>\n' + FRAGMENT_CUT)
          .replace('#include <map_fragment>', '#include <map_fragment>\ndiffuseColor.rgb = mix(diffuseColor.rgb, k16tDirt(k16tP), k16tCover) * k16dBurn;');
      };
      // Three includes the K16D_CUT value in its program key. Undamaged houses
      // can share programs because their shaders contain no plan-specific code.
      material.customProgramCacheKey = () => `${prevKey.call(material)}|k16d${liner ? 'L' : ''}${slab ? 'S' : ''}${fallen ? 'F' : ''}`;
      material.needsUpdate = true;
    }

    // shadows: the same cut in the depth pass (sun) and in the distance pass (lamps)
    const depthMaterial = new THREE.MeshDepthMaterial();
    patch(depthMaterial);
    const distanceMaterial = new THREE.MeshDistanceMaterial();
    patch(distanceMaterial);
    depthMaterial.colorWrite = false;       // PCF reads only the depth texture
    distanceMaterial.colorWrite = false;

    // ---------------------------------------------------------------- the triangles of the collision tree
    // the middle of a triangle in the frame of the house
    function middle(t) {
      if (!t.k16m) {
        const m = _q.set((t.a.x + t.b.x + t.c.x) / 3, (t.a.y + t.b.y + t.c.y) / 3, (t.a.z + t.b.z + t.c.z) / 3);
        toLocal(m);
        t.k16m = [m.x, m.y, m.z];
      }
      return t.k16m;
    }
    // How deep in a hole the shaders cut a face with the normal height `ny` at a point of the frame of the house:
    // 0 for walls (and the sills and wall tops inside the house), SLAB_CUT for floors, ceilings, balcony slabs and
    // the roof, NaN for never (the stair halls, the basement floor, the porches). The twin of the rule in
    // FRAGMENT_CUT.
    function depthAt(ny, x, y, z) {
      if (plan.inStair(x, y, z)) return NaN;
      if (Math.abs(ny) < 0.5) return 0;
      if (!plan.keepHorizontal(x, y, z)) return 0;
      return plan.slabCuttable(x, y, z) ? slabCut : NaN;
    }
    // The rule at the middle of a triangle. `t.k16mix`: the triangle reaches over the edge of a rule (a stair hall;
    // a slab also over the outline of the house or a zone of `keeps`): the shader has the rule of each fragment, so
    // the collision takes the rule at the point (`depthAtGame`). The yard (tag SITE) is never cut: the world does
    // not ask for it.
    const _ca = new THREE.Vector3(), _cb = new THREE.Vector3(), _cc = new THREE.Vector3(), _cq = new THREE.Vector3();
    function cutDepth(t) {
      if (t.k16c === undefined) {
        const n = triNormal(t);
        const [x, y, z] = middle(t);
        t.k16c = depthAt(n.y, x, y, z);
        // the box of the triangle in the frame of the house, against the rectangles of the rules
        toLocal(_ca.copy(t.a)); toLocal(_cb.copy(t.b)); toLocal(_cc.copy(t.c));
        const x0 = Math.min(_ca.x, _cb.x, _cc.x), x1 = Math.max(_ca.x, _cb.x, _cc.x);
        const z0 = Math.min(_ca.z, _cb.z, _cc.z), z1 = Math.max(_ca.z, _cb.z, _cc.z);
        const part = (r) => x1 > r[0] && x0 < r[2] && z1 > r[1] && z0 < r[3] && !(x0 >= r[0] && x1 <= r[2] && z0 >= r[1] && z1 <= r[3]);
        let mix = plan.stairs.some(part);
        if (plan.floorAt) {      // the garages: cut above the floor of the box only
          const y = plan.floorAt(x, z), y0 = Math.min(_ca.y, _cb.y, _cc.y), y1 = Math.max(_ca.y, _cb.y, _cc.y);
          mix = (y0 < y - 0.01 && y1 > y + 0.05) || !!plan.partly?.(x0, y0, z0, x1, y1, z1);
        } else if (!mix && Math.abs(n.y) >= 0.5) {
          const inside = plan.inside(x, z, 0.01);
          mix = plan.keeps.some(part) || plan.inside(x0, z0, 0.01) !== inside || plan.inside(x1, z0, 0.01) !== inside
            || plan.inside(x0, z1, 0.01) !== inside || plan.inside(x1, z1, 0.01) !== inside;
        }
        t.k16mix = mix;
      }
      return t.k16c;
    }
    /** The rule at a game point of a triangle with `k16mix`. */
    function depthAtGame(t, x, y, z) {
      toLocal(_cq.set(x, y, z));
      return depthAt(t.k16n.y, _cq.x, _cq.y, _cq.z);
    }
    // the shaders cut the triangle at the game point (a ray hit)
    function rayCut(t, x, y, z) {
      const s = sdfW(x, y, z);
      if (s >= 0) return false;
      const depth = cutDepth(t);
      return s < (t.k16mix ? depthAtGame(t, x, y, z) : depth);
    }
    // a triangle of a broken-off balcony (not the facade it hung on)
    function brokenOff(t) {
      if (!field || !field.boxes) return false;
      const m = middle(t);
      return !plan.inside(m[0], m[2], 0.03) && field.read(1, m[0], m[1], m[2]) < 0.04;
    }
    // a cuttable triangle; the game points `a` (and `b`), projected on its plane, lie inside a hole by `margin`
    // (a triangle with `k16mix`: its point nearest to `a`, `b`, because the rule is not the same over its plane)
    function holed(t, margin, a, b) {
      const depth = cutDepth(t), mix = t.k16mix;
      if (!mix && Number.isNaN(depth)) return false;
      if (brokenOff(t)) return true;
      const n = t.k16n;
      for (let i = 0; i < 2; i++) {
        const p = i ? b : a;
        if (!p) break;
        if (mix) t.closestPointToPoint(p, _q);
        else {
          const d = n.dot(_q.subVectors(p, t.a));
          _q.copy(p).addScaledVector(n, -d);
        }
        const s = sdfW(_q.x, _q.y, _q.z);
        if (s > -margin) return false;            // not in a hole by `margin`, whatever the rule is
        if (!(s <= (mix ? depthAtGame(t, _q.x, _q.y, _q.z) : depth) - margin)) return false;
      }
      return true;
    }
    // a low face outside the house (grass, asphalt, curb, porch, bench: not higher than LOW_UP above the base
    // ground): it goes where the ground changed
    function lowSite(t) {
      if (t.k16low === undefined) {
        const [x, , z] = middle(t);
        const gx = (t.a.x + t.b.x + t.c.x) / 3, gy = (t.a.y + t.b.y + t.c.y) / 3, gz = (t.a.z + t.b.z + t.c.z) / 3;
        t.k16low = !plan.inside(x, z, 0.03) && gy < terrain.baseY(gx, gz) + LOW_UP;
      }
      return t.k16low;
    }
    // a triangle that a hole may cut (a big slab triangle reaches far out of a physics cell): `t.k16holes` = those
    // holes (game coordinates)
    const _tb = new THREE.Box3();
    function nearCut(t) {
      if (t.k16nearKey !== fieldGen) {
        _tb.setFromPoints([t.a, t.b, t.c]);
        t.k16nearKey = fieldGen;
        t.k16holes = holesW.filter(([x, y, z, r]) => _tb.distanceToPoint(_q.set(x, y, z)) < r);
      }
      return t.k16holes.length > 0 || field.boxes > 0;
    }

    // ---------------------------------------------------------------- liners: the broken wall thickness
    const walls = plan.walls;
    const centre = new THREE.Vector3((plan.bounds[0] + plan.bounds[2]) / 2, 6, (plan.bounds[1] + plan.bounds[3]) / 2);
    const linerMat = (src, shade, slab = false, fallen = null) => {
      const m = src.clone();
      m.name = `${src.name}_${slab ? 'slab_' : ''}liner${fallen ? '_fallen' : ''}`;
      m.color = m.color.clone().multiplyScalar(shade);
      m.side = THREE.DoubleSide;
      m.onBeforeCompile = () => {};
      m.customProgramCacheKey = () => 'k16-liner';      // the maps and the defines are in the key of three.js
      m.userData = { house: id };
      patch(m, { liner: true, slab, fallen });
      light.patch(m);
      return m;
    };
    const liners = {
      brick: new Growable(linerMat(mats[plan.brick] ?? brickMat, 0.8), group, centre, 80),
      concrete: new Growable(linerMat(concreteMat, 0.55), group, centre, 80),
      ...(plan.wood && mats[plan.wood] ? { wood: new Growable(linerMat(mats[plan.wood], 0.75), group, centre, 80) } : {}),
      slab: new Growable(plan.slab && mats[plan.slab] ? linerMat(mats[plan.slab], 0.8, true) : linerMat(concreteMat, 0.55, true), group, centre, 80),
    };

    const _pa = [0, 0, 0], _n = [0, 0, 0];
    // one wall x one hole: rings through the thickness, from the face near the centre to the far face (tube),
    // or to the end of the sphere inside the wall (crater)
    function linerFor(w, cx, cy, cz, R) {
      const dx = cx - w.x0, dz = cz - w.z0;
      const cu = dx * w.ux + dz * w.uz, cw = dx * w.nx + dz * w.nz;
      const half = w.t / 2, rise = w.rise ?? 0;      // the top of a wall under a sloping roof
      if (Math.abs(cw) - half >= R - 0.05 || cu < -R || cu > w.len + R || cy < w.yb - R || cy > w.yt + Math.max(0, rise * w.len) + R) return;
      const side = cw >= 0 ? 1 : -1;
      const wNear = side * half;               // the face on the side of the centre
      const wFar = -wNear;
      const through = Math.abs(wFar - cw) < R - 0.08;
      const depths = [];
      if (through) for (let s = 0; s <= 3; s++) depths.push(wNear + (wFar - wNear) * s / 3);
      else {
        const wEnd = cw - side * (R - 0.02);
        for (let s = 0; s <= 4; s++) depths.push(wNear + (wEnd - wNear) * Math.sin((s / 4) * Math.PI / 2));
      }
      const rings = depths.map((wd, s) => {
        const out = [];
        const last = !through && s === depths.length - 1;
        for (let k = 0; k < RING; k++) {
          const a = (k / RING) * Math.PI * 2, ca = Math.cos(a), sa = Math.sin(a);
          const dw = wd - cw;
          let r = Math.sqrt(Math.max(0, R * R - dw * dw));
          if (!last) {
            for (let it = 0; it < 3; it++) {
              const u = cu + r * ca, y = cy + r * sa;
              const x = w.x0 + w.ux * u + w.nx * wd, z = w.z0 + w.uz * u + w.nz * wd;
              const re = R - jag(x, y, z);
              r = Math.sqrt(Math.max(0, re * re - dw * dw));
            }
          } else r = 0;
          const u = Math.min(w.len - 0.005, Math.max(0.005, cu + r * ca));
          const y = Math.min(w.yt + rise * u - 0.01, Math.max(w.yb + 0.01, cy + r * sa));
          out.push([w.x0 + w.ux * u + w.nx * wd, y, w.z0 + w.uz * u + w.nz * wd, a * R, wd]);
        }
        return out;
      });
      const target = w.brick ? liners.brick : (w.wood && liners.wood) || liners.concrete;
      const axisX = w.x0 + w.ux * cu, axisZ = w.z0 + w.uz * cu;
      const tri = (A, B, C) => {
        // flat normal, turned to the hole axis
        const e1x = B[0] - A[0], e1y = B[1] - A[1], e1z = B[2] - A[2];
        const e2x = C[0] - A[0], e2y = C[1] - A[1], e2z = C[2] - A[2];
        let nx = e1y * e2z - e1z * e2y, ny = e1z * e2x - e1x * e2z, nz = e1x * e2y - e1y * e2x;
        const len = Math.hypot(nx, ny, nz);
        if (len < 1e-7) return;
        nx /= len; ny /= len; nz /= len;
        // the axis point at the same depth as A
        const ax = axisX + w.nx * (A[4]), az = axisZ + w.nz * (A[4]);
        if (nx * (ax - A[0]) + ny * (cy - A[1]) + nz * (az - A[2]) < 0) {
          [B, C] = [C, B];
          nx = -nx; ny = -ny; nz = -nz;
        }
        _n[0] = nx; _n[1] = ny; _n[2] = nz;
        for (const P of [A, B, C]) {
          _pa[0] = P[0]; _pa[1] = P[1]; _pa[2] = P[2];
          target.push(_pa, _n, [P[3] * 0.5, P[4] * 0.5 + P[1] * 0.5], w.cell);
        }
      };
      for (let s = 0; s + 1 < rings.length; s++) {
        const r0 = rings[s], r1 = rings[s + 1];
        for (let k = 0; k < RING; k++) {
          const k1 = (k + 1) % RING;
          tri(r0[k], r0[k1], r1[k1]);
          tri(r0[k], r1[k1], r1[k]);
        }
      }
    }

    // ---------------------------------------------------------------- slabs: floors, the attic floor, balconies
    const balconies = plan.balconies.map((b, i) => {
      const front = b.wall < 5;
      return {
        i, ...b, front,
        // what breaks off: slab, lip, parapet, rails (build_balcony), up to the facade
        lo: [b.X0 - 0.03, b.Y - 0.32, front ? b.Z0 - 0.08 : b.wall + 0.004],
        hi: [b.X1 + 0.03, b.Y + 1.3, front ? b.wall - 0.004 : b.Z1 + 0.08],
        broken: false,
      };
    });
    const slabs = [...plan.slabs];
    for (const b of balconies) slabs.push({ x0: b.X0, x1: b.X1, z0: b.Z0, z1: b.Z1, yt: b.Y - 0.04, yb: b.Y - 0.14, stair: false, balcony: b });
    // a point of a slab that has no liner and no rod: in a stair hall, or in a rectangle that has its slab already
    const slabOff = (sl, x, z) => (sl.stair && plan.inStair(x, (sl.yt + sl.yb) / 2, z)) || (sl.skip !== undefined && sl.skip.some((r) => x > r[0] && x < r[2] && z > r[1] && z < r[3]));

    // one slab x one hole: rings through the thickness (tube) or a crater from the face near the centre
    // `sl.frame` (the roof of a garage): the rectangle is in a turned frame (x along t, z to its left hand), and the slab
    // goes up by `rise` for each metre of z
    function slabLinerFor(sl, gx, gy, gz, R, sink = liners.slab) {
      const Re = R + slabCut, fr = sl.frame, rise = fr ? fr.rise : 0;
      const cx = fr ? (gx - fr.x) * fr.tx + (gz - fr.z) * fr.tz : gx, cz = fr ? (gx - fr.x) * fr.tz - (gz - fr.z) * fr.tx : gz;
      const cy = gy - rise * cz;         // the height against the slope
      if (Re <= 0.1 || cx < sl.x0 - Re || cx > sl.x1 + Re || cz < sl.z0 - Re || cz > sl.z1 + Re) return;
      const dNear = cy > sl.yt ? cy - sl.yt : cy < sl.yb ? sl.yb - cy : 0;
      if (dNear >= Re - 0.05) return;
      const side = cy >= (sl.yt + sl.yb) / 2 ? 1 : -1;
      const near = side > 0 ? sl.yt : sl.yb, far = side > 0 ? sl.yb : sl.yt;
      const through = Math.abs(far - cy) < Re - 0.08;
      const place = (x, y, z) => (fr ? [fr.x + x * fr.tx + z * fr.tz, y + rise * z, fr.z + x * fr.tz - z * fr.tx] : [x, y, z]);
      const depths = [];
      if (through) for (let s = 0; s <= 2; s++) depths.push(near + (far - near) * s / 2);
      else {
        const end = cy - side * (Re - 0.02);
        for (let s = 0; s <= 3; s++) depths.push(near + (end - near) * Math.sin((s / 3) * Math.PI / 2));
      }
      const rings = depths.map((y, s) => {
        const out = [];
        const last = !through && s === depths.length - 1;
        for (let k = 0; k < RING; k++) {
          const a = (k / RING) * Math.PI * 2, ca = Math.cos(a), sa = Math.sin(a);
          const dy = y - cy;
          let r = 0;
          if (!last) {
            r = Math.sqrt(Math.max(0, Re * Re - dy * dy));
            for (let it = 0; it < 3; it++) {
              const [px, py, pz] = place(cx + r * ca, y, cz + r * sa);
              const re = Re - jag(px, py, pz), h = dy + rise * r * sa;
              r = Math.sqrt(Math.max(0, re * re - h * h));
            }
          }
          const x = Math.min(sl.x1 - 0.005, Math.max(sl.x0 + 0.005, cx + r * ca));
          const z = Math.min(sl.z1 - 0.005, Math.max(sl.z0 + 0.005, cz + r * sa));
          out.push([...place(x, y, z), a * Re, y, slabOff(sl, x, z)]);
        }
        return out;
      });
      const cell = plan.cellAt(gx, (sl.yt + sl.yb) / 2, gz);
      const tri = (A, B, C) => {
        if (A[5] || B[5] || C[5]) return;
        const e1x = B[0] - A[0], e1y = B[1] - A[1], e1z = B[2] - A[2];
        const e2x = C[0] - A[0], e2y = C[1] - A[1], e2z = C[2] - A[2];
        let nx = e1y * e2z - e1z * e2y, ny = e1z * e2x - e1x * e2z, nz = e1x * e2y - e1y * e2x;
        const len = Math.hypot(nx, ny, nz);
        if (len < 1e-7) return;
        nx /= len; ny /= len; nz /= len;
        if (nx * (gx - A[0]) + ny * (gy - A[1]) + nz * (gz - A[2]) < 0) {
          [B, C] = [C, B];
          nx = -nx; ny = -ny; nz = -nz;
        }
        _n[0] = nx; _n[1] = ny; _n[2] = nz;
        for (const P of [A, B, C]) {
          _pa[0] = P[0]; _pa[1] = P[1]; _pa[2] = P[2];
          sink.push(_pa, _n, [P[3] * 0.5, P[4] * 0.5], cell);
        }
      };
      for (let s = 0; s + 1 < rings.length; s++) {
        const r0 = rings[s], r1 = rings[s + 1];
        for (let k = 0; k < RING; k++) {
          const k1 = (k + 1) % RING;
          tri(r0[k], r0[k1], r1[k1]);
          tri(r0[k], r1[k1], r1[k]);
        }
      }
    }

    // ---------------------------------------------------------------- rebar: rods out of the broken edges
    // A rod starts in the material at the jagged edge of a hole and sticks into the hole, bent by the blast and by
    // its own weight. It goes away when a later hole takes its base, or with its balcony.
    // A new rod is appended to the mesh; a rod that goes away becomes degenerate triangles until the mesh is compacted.
    const rebarMat = new THREE.MeshStandardMaterial({ color: 0x4b3326, roughness: 0.62, metalness: 0.55 });
    rebarMat.name = 'k16_rebar';
    rebarMat.userData = { house: id };
    patch(rebarMat, { liner: true });
    light.patch(rebarMat);
    const rebar = new Growable(rebarMat, group, centre, 80);
    rebar.mesh.castShadow = false;
    const rods = [];         // { pts: [[x, y, z], ...], base: [x, y, z], depth, cell, anchor, start, n }
    let rebarDirty = false;
    let rebarDead = 0;       // vertices of removed rods still in the mesh
    const _rd = new THREE.Vector3(), _rb = new THREE.Vector3(), _ra = new THREE.Vector3(), _rc = new THREE.Vector3();

    // `B` base on the edge, `d` direction into the hole, `bend` the push of the blast, `maxLen` the free room
    function addRod(r, B, d, bend, maxLen, depth, anchor = false) {
      const L = Math.min(maxLen, 0.1 + r() ** 1.4 * 0.55);
      if (L < 0.06) return;
      // from 5 cm inside the material: three segments, each bent more
      const n = 3, seg = (L + 0.05) / n;
      _rd.copy(d);
      _rb.copy(B).addScaledVector(d, -0.05);
      const pts = [_rb.toArray()];
      const k = 0.25 + r() * 0.6;
      for (let s = 0; s < n; s++) {
        if (s) _rd.addScaledVector(bend, k * (0.5 + s * 0.5)).add(_ra.set(r() - 0.5, r() - 0.5, r() - 0.5).multiplyScalar(0.3)).normalize();
        _rb.addScaledVector(_rd, seg);
        pts.push(_rb.toArray());
      }
      const rod = { pts, base: [B.x, B.y, B.z], depth, cell: NOCUT + plan.cellAt(B.x, B.y, B.z), anchor, start: 0, n: 0 };
      rods.push(rod);
      emitRod(rod);
      rebarDirty = true;
    }

    // a rod whose base a later hole or a broken-off balcony took (the anchors of a balcony stay in the facade)
    function rodGone(rod) {
      const [x, y, z] = rod.base;
      return sdf(x, y, z) + jag(x, y, z) < rod.depth - 0.1 || (!rod.anchor && boxSdf(x, y, z) < 0.02);
    }

    // walls of 14 cm and more: one mesh of bars in the middle plane, horizontal and vertical
    function wallRods(w, cx, cy, cz, R, r) {
      if (w.t < 0.14) return;
      const dx = cx - w.x0, dz = cz - w.z0;
      const cu = dx * w.ux + dz * w.uz, cw = dx * w.nx + dz * w.nz;
      if (Math.abs(cw) >= R - 0.1 || cu < -R || cu > w.len + R || cy < w.yb - R || cy > w.yt + R) return;
      const rc = Math.sqrt(R * R - cw * cw);
      const away = Math.abs(cw) < 0.02 ? (r() < 0.5 ? 1 : -1) : -Math.sign(cw);
      _rc.set(w.nx * away, -0.7, w.nz * away);
      const at = (u, y) => _ra.set(w.x0 + w.ux * u, y, w.z0 + w.uz * u);
      // edge distance from the centre along a line, with the jagged edge of the shaders
      const edge = (u0, y0, du, dy, h) => {
        let t = h;
        for (let it = 0; it < 3; it++) {
          const p = at(u0 + du * t, y0 + dy * t);
          const re = R - jag(p.x, p.y, p.z);
          const h2 = re * re - cw * cw - (du ? (y0 - cy) ** 2 : (u0 - cu) ** 2);
          t = Math.sqrt(Math.max(0, h2));
        }
        return t;
      };
      const st = rebarStep(R);
      const y0 = Math.ceil((Math.max(w.yb + 0.08, cy - rc)) / st) * st;
      for (let y = y0; y < Math.min(w.yt - 0.08, cy + rc); y += st) {
        for (const sg of [-1, 1]) {
          const h = edge(cu, y, sg, 0, Math.sqrt(Math.max(0, rc * rc - (y - cy) ** 2)));
          const u = cu + sg * h;
          if (u < 0.05 || u > w.len - 0.05 || h < 0.05) continue;
          addRod(r, at(u, y).clone(), _rd.set(-sg * w.ux, 0, -sg * w.uz).clone(), _rc, chord(h), 0);
        }
      }
      const u0 = Math.ceil(Math.max(0.05, cu - rc) / st) * st;
      for (let u = u0; u < Math.min(w.len - 0.05, cu + rc); u += st) {
        for (const sg of [-1, 1]) {
          const h = edge(u, cy, 0, sg, Math.sqrt(Math.max(0, rc * rc - (u - cu) ** 2)));
          const y = cy + sg * h;
          if (y < w.yb + 0.03 || y > w.yt - 0.03 || h < 0.05) continue;
          addRod(r, at(u, y).clone(), _rd.set(0, -sg, 0).clone(), _rc, chord(h), 0);
        }
      }
    }

    // slabs: one mesh of bars in the middle plane, along x and along z
    function slabRods(sl, cx, cy, cz, R, r) {
      const Re = R + SLAB_CUT;
      const ym = (sl.yt + sl.yb) / 2, dy = ym - cy;
      if (Re <= 0.1 || Math.abs(dy) >= Re - 0.05 || cx < sl.x0 - Re || cx > sl.x1 + Re || cz < sl.z0 - Re || cz > sl.z1 + Re) return;
      const rc = Math.sqrt(Re * Re - dy * dy);
      _rc.set(0, cy > ym ? -1.1 : 0.2, 0);
      const edge = (x0, z0, dx, dz, h) => {
        let t = h;
        for (let it = 0; it < 3; it++) {
          const re = Re - jag(x0 + dx * t, ym, z0 + dz * t);
          t = Math.sqrt(Math.max(0, re * re - dy * dy - (dx ? (z0 - cz) ** 2 : (x0 - cx) ** 2)));
        }
        return t;
      };
      const ok = (x, z) => x > sl.x0 + 0.04 && x < sl.x1 - 0.04 && z > sl.z0 + 0.04 && z < sl.z1 - 0.04 && !slabOff(sl, x, z);
      const st = rebarStep(R);
      for (let z = Math.ceil(Math.max(sl.z0, cz - rc) / st) * st; z < Math.min(sl.z1, cz + rc); z += st) {
        for (const sg of [-1, 1]) {
          const h = edge(cx, z, sg, 0, Math.sqrt(Math.max(0, rc * rc - (z - cz) ** 2)));
          const x = cx + sg * h;
          if (h < 0.05 || !ok(x, z)) continue;
          addRod(r, new THREE.Vector3(x, ym, z), new THREE.Vector3(-sg, 0, 0), _rc, chord(h), SLAB_CUT);
        }
      }
      for (let x = Math.ceil(Math.max(sl.x0, cx - rc) / st) * st; x < Math.min(sl.x1, cx + rc); x += st) {
        for (const sg of [-1, 1]) {
          const h = edge(x, cz, 0, sg, Math.sqrt(Math.max(0, rc * rc - (x - cx) ** 2)));
          const z = cz + sg * h;
          if (h < 0.05 || !ok(x, z)) continue;
          addRod(r, new THREE.Vector3(x, ym, z), new THREE.Vector3(0, 0, -sg), _rc, chord(h), SLAB_CUT);
        }
      }
    }

    // one rod as a thin tube at the end of the rebar mesh
    const _rp = [0, 0, 0], _rn = [0, 0, 0], _ruv = [0, 0];
    const _rt = new THREE.Vector3(), _rx = new THREE.Vector3(), _ry = new THREE.Vector3(), _rup = new THREE.Vector3();
    function emitRod(rod) {
      rod.start = rebar.count;
      tube(rod.pts, rebar, rod.cell);
      rod.n = rebar.count - rod.start;
    }
    // the tube of the rod line P into `sink`
    function tube(P, sink, cell) {
      for (let i = 0; i + 1 < P.length; i++) {
        _rt.fromArray(P[i + 1]).sub(_ra.fromArray(P[i])).normalize();
        _rup.set(0, 1, 0);
        if (Math.abs(_rt.y) > 0.9) _rup.set(1, 0, 0);
        _rx.crossVectors(_rt, _rup).normalize();
        _ry.crossVectors(_rt, _rx);
        for (let k = 0; k < REBAR_SIDES; k++) {
          for (const [dj, dk] of QUAD) {
            const Q = P[i + dj], ang = ((k + dk) / REBAR_SIDES) * Math.PI * 2, c = Math.cos(ang), s = Math.sin(ang);
            _rn[0] = _rx.x * c + _ry.x * s; _rn[1] = _rx.y * c + _ry.y * s; _rn[2] = _rx.z * c + _ry.z * s;
            _rp[0] = Q[0] + _rn[0] * REBAR_R; _rp[1] = Q[1] + _rn[1] * REBAR_R; _rp[2] = Q[2] + _rn[2] * REBAR_R;
            _ruv[0] = (k + dk) / REBAR_SIDES; _ruv[1] = (i + dj) * 0.1;
            sink.push(_rp, _rn, _ruv, cell);
          }
        }
      }
    }

    // the whole mesh again, without the rods that holes and balconies took
    function buildRebar() {
      let keep = 0;
      for (const rod of rods) if (!rodGone(rod)) rods[keep++] = rod;
      rods.length = keep;
      rebar.count = 0;
      rebarDead = 0;
      for (const rod of rods) emitRod(rod);
      rebar.commit();
      rebarDirty = false;
    }

    // removes the rods that holes and balconies took (their triangles shrink to a point); compacts when half is dead
    function pruneRods() {
      const pos = rebar.geo.attributes.position.array;
      let keep = 0;
      for (const rod of rods) {
        if (!rodGone(rod)) {
          rods[keep++] = rod;
          continue;
        }
        const a = rod.start * 3;
        for (let i = a + 3; i < a + rod.n * 3; i += 3) {
          pos[i] = pos[a]; pos[i + 1] = pos[a + 1]; pos[i + 2] = pos[a + 2];
        }
        rebarDead += rod.n;
      }
      rods.length = keep;
      if (rebarDead > rebar.count / 2) buildRebar();
      else {
        rebar.commit();
        rebarDirty = false;
      }
    }

    // ---------------------------------------------------------------- balconies that break off
    // A broken balcony tips about its hinge at the wall, then falls as one rigid body (Rapier). The first hard impact
    // (the ground, a balcony below, the pieces of another balcony) breaks it: the slab in 3-4 parts with bars at the
    // breaks, the support beam in 2, each screen cracked in 2, the front frame and the two side frames. The pieces
    // collide with the static world and with each other. A piece at rest (or older than PIECE_LIFE) leaves the physics
    // and stays as a mesh. A player who joins later sees the pieces lying in heaps (no simulation).
    // The balcony and its pieces are children of the group of the house; their bodies have game coordinates.
    const falling = [];      // { b, g, phase: wait | tip | fly | done, t, angle, w, tipTo, r, body, prev, flown }

    // ---- the damage that a broken-off balcony takes with it: the holes that it had at the break (the shaders cut its
    // parts at their place before the fall, as the house did), the liners of its slab and its rods. A later hole
    // does not change it.
    let fall = null;       // made at the first break: { data, tex (one row of holes for each balcony), mats, depth, distance }
    function needFall() {
      if (fall) return fall;
      const data = new Float32Array(FALL_HOLES * Math.max(1, balconies.length) * 4);
      const tex = new THREE.DataTexture(data, FALL_HOLES, Math.max(1, balconies.length), THREE.RGBAFormat, THREE.FloatType);
      tex.minFilter = tex.magFilter = THREE.NearestFilter;
      const u = { k16dFall: { value: tex } };
      const own = (src, color) => {
        const m = (src ?? new THREE.MeshStandardMaterial({ color, roughness: 0.8 })).clone();
        m.name = `${m.name}_fallen`;
        m.onBeforeCompile = () => {};
        m.customProgramCacheKey = () => 'k16-fallen';
        m.userData = { house: id };
        patch(m, { fallen: u });
        light.patch(m);
        return m;
      };
      const depth = new THREE.MeshDepthMaterial(), distance = new THREE.MeshDistanceMaterial();
      patch(depth, { fallen: u });
      patch(distance, { fallen: u });
      fall = {
        data, tex, depth, distance,
        mats: { concrete: own(concreteMat), screen: own(mats.k16_screen, 0x9a9a92), metal: own(mats.k16_metal_dark, 0x2c2c2c), liner: linerMat(concreteMat, 0.55, true, u) },
      };
      return fall;
    }
    // For the shader queue: one mesh for each material of a broken-off balcony. No scene has them before the first break.
    function fallSamples() {
      if (!balconies.length) return [];
      const F = needFall(), geo = new THREE.BufferGeometry();
      for (const [name, size] of [['position', 3], ['normal', 3], ['uv', 2], ['k16rest', 3], ['k16fall', 1]]) geo.setAttribute(name, new THREE.BufferAttribute(new Float32Array(3 * size), size));
      return Object.values(F.mats).map((mat) => fallMesh(geo, mat));
    }
    // the hinge frame of a balcony at rest (frame of the house); the front balconies turn half round
    function restMatrix(b) {
      return new THREE.Matrix4().compose(new THREE.Vector3((b.X0 + b.X1) / 2, b.Y - 0.3, b.wall),
        new THREE.Quaternion().setFromAxisAngle(_Y, b.front ? Math.PI : 0), new THREE.Vector3(1, 1, 1));
    }
    const boxGap = (b, x, y, z) => Math.hypot(Math.max(b.lo[0] - x, 0, x - b.hi[0]), Math.max(b.lo[1] - y, 0, y - b.hi[1]), Math.max(b.lo[2] - z, 0, z - b.hi[2]));
    // Call before the house loses the balcony: its rods are still there.
    function takeDamage(b) {
      const F = needFall();
      const near = holes.map((h) => [h, boxGap(b, h[0], h[1], h[2]) - h[3]]).filter(([, d]) => d < 0)
        .sort((p, q) => p[1] - q[1]).slice(0, FALL_HOLES).map(([h]) => h);
      const row = b.i * FALL_HOLES * 4;
      F.data.fill(0, row, row + FALL_HOLES * 4);
      near.forEach((h, k) => F.data.set(h, row + k * 4));
      F.tex.needsUpdate = true;
      const M0 = restMatrix(b);
      const dmg = { M0, inv: M0.clone().invert(), near, liner: new Sink(), rods: [] };
      const sl = slabs.find((s) => s.balcony === b);
      for (const [x, y, z, R] of near) slabLinerFor(sl, x, y, z, R, dmg.liner);
      for (const rod of rods) {
        const [x, y, z] = rod.base;
        if (rod.anchor || boxGap(b, x, y, z) > 0 || rodGone(rod)) continue;
        const s = new Sink();
        tube(rod.pts, s, 0);
        dmg.rods.push({ base: new THREE.Vector3(x, y, z).applyMatrix4(dmg.inv), s });
      }
      return dmg;
    }
    // the frozen holes of a balcony at a point of the frame of the house, as the shader (+ the jagged edge)
    function fallSdf(dmg, x, y, z) {
      let d = 1;
      for (const [hx, hy, hz, R] of dmg.near) d = Math.min(d, Math.hypot(x - hx, y - hy, z - hz) - R);
      return Math.max(d, -1) + jag(x, y, z);
    }
    const _fr = new THREE.Vector3(), _fn = new THREE.Vector3();
    // the attributes of the cut: the place before the fall (hinge frame + c -> frame of the house) and the balcony
    function withRest(geo, f, c = _zero3) {
      const p = geo.attributes.position, rest = new Float32Array(p.count * 3);
      for (let i = 0; i < p.count; i++) _fr.fromBufferAttribute(p, i).add(c).applyMatrix4(f.dmg.M0).toArray(rest, i * 3);
      geo.setAttribute('k16rest', new THREE.BufferAttribute(rest, 3));
      geo.setAttribute('k16fall', new THREE.BufferAttribute(new Float32Array(p.count).fill(f.b.i), 1));
      return geo;
    }
    // triangles of a sink (frame of the house) whose middle (hinge frame x, z) `pick` takes, around c in the hinge frame
    function sinkGeo(src, inv, c, pick, rest, f) {
      const keep = [];
      for (let t = 0; t < src.p.length; t += 9) {
        _fr.set((src.p[t] + src.p[t + 3] + src.p[t + 6]) / 3, (src.p[t + 1] + src.p[t + 4] + src.p[t + 7]) / 3, (src.p[t + 2] + src.p[t + 5] + src.p[t + 8]) / 3).applyMatrix4(inv);
        if (pick(_fr.x, _fr.z)) keep.push(t);
      }
      if (!keep.length) return null;
      const n = keep.length * 3, pos = new Float32Array(n * 3), nrm = new Float32Array(n * 3), uv = new Float32Array(n * 2);
      const at = rest ? new Float32Array(n * 3) : null;
      let o = 0;
      for (const t of keep) {
        for (let v = 0; v < 3; v++, o++) {
          const i = t + v * 3;
          _fr.fromArray(src.p, i);
          if (at) _fr.toArray(at, o * 3);
          _fr.applyMatrix4(inv).sub(c).toArray(pos, o * 3);
          _fn.fromArray(src.n, i).transformDirection(inv).toArray(nrm, o * 3);
          uv[o * 2] = src.uv[(i / 3) * 2];
          uv[o * 2 + 1] = src.uv[(i / 3) * 2 + 1];
        }
      }
      const g = new THREE.BufferGeometry();
      g.setAttribute('position', new THREE.BufferAttribute(pos, 3));
      g.setAttribute('normal', new THREE.BufferAttribute(nrm, 3));
      g.setAttribute('uv', new THREE.BufferAttribute(uv, 2));
      if (at) {
        g.setAttribute('k16rest', new THREE.BufferAttribute(at, 3));
        g.setAttribute('k16fall', new THREE.BufferAttribute(new Float32Array(n).fill(f.b.i), 1));
      }
      return g;
    }
    // a mesh of the fallen balcony that the frozen holes cut (also in its shadow)
    function fallMesh(geo, mat) {
      const m = new THREE.Mesh(geo, mat);
      m.castShadow = m.receiveShadow = true;
      m.customDepthMaterial = fall.depth;
      m.customDistanceMaterial = fall.distance;
      return m;
    }
    // the slab liners and the rods of the holes whose place (hinge frame x, z) `pick` takes, as children of `obj`
    function addDamage(obj, f, c, pick) {
      const liner = sinkGeo(f.dmg.liner, f.dmg.inv, c, pick, true, f);
      if (liner) obj.add(fallMesh(liner, fall.mats.liner));
      const rodSet = f.dmg.rods.filter((rd) => pick(rd.base.x, rd.base.z));
      if (!rodSet.length) return;
      const geo = merged(rodSet.map((rd) => sinkGeo(rd.s, f.dmg.inv, c, () => true, false, f)));
      const m = new THREE.Mesh(geo, rodMat);
      m.castShadow = true;
      obj.add(m);
    }

    // the balcony as it broke off: a group at the hinge, cut by its holes
    function balconyMesh(f) {
      const { b } = f;
      const P = balconyParts(b);
      const g = new THREE.Group();
      const M = fall.mats;
      for (const [geos, mat] of [[[P.slab, P.support], M.concrete], [P.screens, M.screen], [[...P.sides.flat(), ...P.front], M.metal]]) {
        g.add(fallMesh(withRest(merged(geos.map((bx) => boxGeo(bx))), f), mat));
      }
      addDamage(g, f, _zero3, () => true);
      f.dmg.M0.decompose(g.position, g.quaternion, g.scale);
      g.userData.base = g.quaternion.clone();
      group.add(g);
      return g;
    }

    // The share of a piece that its holes left (samples in its box): a piece that is nearly all gone does not fall.
    const _pb = new THREE.Box3();
    function remains(s, f) {
      s.geo.computeBoundingBox();
      _pb.copy(s.geo.boundingBox);
      const depth = s.zone ? SLAB_CUT : 0;
      let kept = 0;
      for (let i = 0; i < 4; i++) for (let j = 0; j < 3; j++) for (let k = 0; k < 4; k++) {
        _fr.set(_pb.min.x + (_pb.max.x - _pb.min.x) * (i + 0.5) / 4, _pb.min.y + (_pb.max.y - _pb.min.y) * (j + 0.5) / 3,
          _pb.min.z + (_pb.max.z - _pb.min.z) * (k + 0.5) / 4).add(s.c).applyMatrix4(f.dmg.M0);
        if (fallSdf(f.dmg, _fr.x, _fr.y, _fr.z) >= depth) kept++;
      }
      return kept / 48;
    }

    // a piece of a shattered balcony, or null when the holes took nearly all of it
    function pieceObject(s, f) {
      if (f.dmg.near.length && remains(s, f) < 0.15) {
        s.geo.dispose();
        s.rods?.dispose();
        return null;
      }
      const m = fallMesh(withRest(s.geo, f, s.c), fall.mats[s.mat]);
      if (s.rods) m.add(new THREE.Mesh(s.rods, rodMat));
      if (s.zone) {
        const [a0, aD, b0, bD] = s.zone, D = balconyParts(f.b).D;
        addDamage(m, f, s.c, (x, z) => {
          const t = Math.min(1, Math.max(0, z / D));
          return x >= a0 + (aD - a0) * t && x < b0 + (bD - b0) * t;
        });
      }
      group.add(m);
      return m;
    }

    // the share of the slab and of its support row at the wall that the holes took
    function balconyDamage(b) {
      let cut = 0, all = 0, sup = 0, supAll = 0;
      const y = b.Y - 0.09;
      for (let i = 0; i < 9; i++) {
        const x = b.X0 + 0.1 + (b.X1 - b.X0 - 0.2) * i / 8;
        for (let j = 0; j < 4; j++) {
          const z = b.Z0 + 0.08 + (b.Z1 - b.Z0 - 0.16) * j / 3;
          const gone = sdf(x, y, z) + jag(x, y, z) < SLAB_CUT;
          all++;
          if (gone) cut++;
          if ((b.front && j === 3) || (!b.front && j === 0)) {
            supAll++;
            if (gone) sup++;
          }
        }
      }
      return { slab: cut / all, support: sup / supAll };
    }

    // Breaks a balcony off: the house loses it, its mesh falls. `instant`: a player who joins later sees it lying.
    function breakBalcony(b, instant, delay = 0) {
      if (b.broken) return;
      b.broken = true;
      const dmg = takeDamage(b);
      needField().addBox(b.lo, b.hi);
      fieldGen = field.gen;
      physics?.refresh(toGame(new THREE.Vector3((b.lo[0] + b.hi[0]) / 2, (b.lo[1] + b.hi[1]) / 2, (b.lo[2] + b.hi[2]) / 2)), 3);
      const r = rng(1000 + b.i);
      // the slab bars stay in the facade, bent down
      const bend = new THREE.Vector3(0, -1.4, 0), d = new THREE.Vector3(0, 0, b.front ? -1 : 1);
      for (let x = b.X0 + 0.12; x < b.X1 - 0.08; x += 0.2) {
        addRod(r, new THREE.Vector3(x, b.Y - 0.09, b.wall), d, bend, 0.75, 0, true);
      }
      rebarDirty = true;
      const f = { b, g: null, dmg, phase: delay > 0 ? 'wait' : 'tip', t: -delay, angle: 0, w: 0, tipTo: 0.35 + r() * 0.5, r, body: null, prev: new THREE.Vector3(), flown: 0 };
      f.g = balconyMesh(f);
      falling.push(f);
      if (instant || !physics) while (f.phase !== 'done') stepFall(f, 1 / 30, false);
    }

    // The pieces of a balcony that fell before (a later joiner): in a heap on the ground under it, no physics.
    const heapTop = new Map();     // 0.5 m ground cell -> top of the heap
    function restPieces(f) {
      const { b, r } = f;
      const out = b.front ? -1 : 1, xm = (b.X0 + b.X1) / 2;
      const base = f.g.userData.base;
      for (const s of shatterParts(b, r)) {
        const obj = pieceObject(s, f);
        if (!obj) continue;
        // lying flat: the slab parts as they are, the screens and the front frame on their back, the side frames on
        // their side
        const q = new THREE.Quaternion().setFromAxisAngle(_Y, (r() - 0.5) * 0.9);
        if (s.flat === 2) q.multiply(_fq.setFromAxisAngle(_X, -Math.PI / 2));
        if (s.flat === 3) q.multiply(_fq.setFromAxisAngle(_Z, Math.PI / 2));
        q.premultiply(base);
        obj.quaternion.copy(q);
        const x = xm + (b.front ? -1 : 1) * s.c.x * (0.9 + r() * 0.3) + (r() - 0.5) * 0.5;
        const z = b.wall + out * (0.7 + r() * 2.2);
        obj.position.set(x, 0, z);
        obj.updateMatrixWorld();
        const box = new THREE.Box3().setFromObject(obj, true).translate(_fc.set(0, -site.y, 0));      // heights of the frame
        toGame(_fray.origin.set(x, b.Y - 0.5, z));
        _fray.direction.set(0, -1, 0);
        const ground = b.Y - 0.5 - world.rayDistance(_fray, 40);
        const key = `${Math.round(x * 2)},${Math.round(z * 2)}`;
        const y0 = Math.max(ground, heapTop.get(key) ?? -Infinity);
        obj.position.y = y0 - box.min.y + 0.005;
        heapTop.set(key, y0 + (box.max.y - box.min.y));
        pieces.push({ obj, body: null, age: 0, H });
      }
    }

    const _fq = new THREE.Quaternion(), _fc = new THREE.Vector3(), _fray = new THREE.Ray(), _fw = new THREE.Vector3();
    const _fp = new THREE.Vector3(), _fv = new THREE.Vector3(), _fwq = new THREE.Quaternion(), _fwp = new THREE.Vector3();
    // the base ground at a point of the frame of the house, as a height in that frame
    const _g = new THREE.Vector3();
    function groundAt(x, z) {
      toGame(_g.set(x, 0, z));
      return terrain.baseY(_g.x, _g.z) - site.y;
    }
    // the ground under a falling balcony; a balcony below it breaks off too (it falls a little later)
    function landingY(f, x, y, z, effects) {
      for (let guard = 0; guard < 8; guard++) {
        toGame(_fray.origin.set(x, y, z));
        _fray.direction.set(0, -1, 0);
        const d = world.rayDistance(_fray, 40);
        const py = y - d;
        const below = balconies.find((o) => !o.broken && x > o.lo[0] && x < o.hi[0] && z > o.lo[2] - 0.3 && z < o.hi[2] + 0.3 && py > o.lo[1] - 0.05 && py < o.hi[1]);
        if (!below) return d >= 40 ? groundAt(x, z) : py;
        breakBalcony(below, !effects, Math.sqrt(Math.max(0, 2 * (y - py) / 9.81)));
      }
      return groundAt(x, z);
    }

    function removeGroup(f) {
      group.remove(f.g);
      f.g.traverse((o) => o.geometry?.dispose());
    }

    // The falling balcony hit something hard: dust, sound, and the pieces fly on from its pose and velocity.
    function shatter(f) {
      const body = f.body;
      const lv = body.linvel(), av = body.angvel(), com = body.worldCom?.() ?? body.translation();
      f.g.updateMatrixWorld();
      const q = f.g.quaternion;
      _fwq.copy(turn).multiply(q);          // the turn of the balcony in the game frame
      let n = 0;
      for (const s of shatterParts(f.b, f.r)) {
        const obj = pieceObject(s, f);
        if (!obj) continue;
        _fp.copy(s.c).applyMatrix4(f.g.matrixWorld);
        obj.position.copy(toLocal(_fwp.copy(_fp)));
        obj.quaternion.copy(q);
        // velocity of that point of the body, a kick apart, a tumble
        _fc.set(_fp.x - com.x, _fp.y - com.y, _fp.z - com.z);
        _fv.set(av.x, av.y, av.z).cross(_fc).add(_fc.set(lv.x, lv.y, lv.z).multiplyScalar(0.55));
        _fv.x += (Math.random() - 0.5) * 2.4; _fv.z += (Math.random() - 0.5) * 2.4; _fv.y += 0.5 + Math.random() * 1.8;
        _fw.set(Math.random() - 0.5, Math.random() - 0.5, Math.random() - 0.5).multiplyScalar(5);
        pieces.push({ obj, body: pieceBody(s, _fp, _fwq, _fv, _fw), age: 0, H });
        n++;
      }
      physics.remove(body);
      f.body = null;
      removeGroup(f);
      // too many bodies: the oldest pieces stop where they are
      let active = pieces.reduce((k, pc) => k + (pc.body ? 1 : 0), 0);
      for (const pc of pieces) {
        if (active <= MAX_BODIES) break;
        if (pc.body) { freeze(pc); active--; }
      }
      const p = _fp.set(com.x, com.y, com.z);
      for (let i = 0; i < 40; i++) {
        randDir(_w);
        _w.y = Math.abs(_w.y) * 0.5;
        smoke.add(_v.set(p.x + (Math.random() - 0.5) * 3, p.y + 0.2, p.z + (Math.random() - 0.5)), _w.multiplyScalar(1 + Math.random() * 2.5),
          3 + Math.random() * 4, 0.7, 2.6 + Math.random() * 1.5, DUST0, DUST1, 0.65, 1.2, 0.1, 0.5, DUST);
        if (i % 2 === 0) spawnChunk(debris.concrete, _v.set(p.x + (Math.random() - 0.5) * 2, p.y + 0.3, p.z + (Math.random() - 0.5)), _w.set((Math.random() - 0.5) * 4, 2 + Math.random() * 3, (Math.random() - 0.5) * 4), 0.04 + Math.random() ** 2 * 0.16, true, H);
      }
      addShake(p, 1.2);
      audio.play('collapse', p, 0.45);
      renderer.shadowMap.needsUpdate = true;
      return n;
    }

    function stepFall(f, dt, effects) {
      f.t += dt;
      if (f.phase === 'wait') {
        if (f.t >= 0) f.phase = 'tip';
        return;
      }
      if (f.phase === 'tip') {
        // the broken support turns about the hinge first: the free edge drops (about local x)
        f.w += 7 * dt;
        f.angle += f.w * dt;
        f.g.quaternion.copy(f.g.userData.base).multiply(_fq.setFromAxisAngle(_X, f.angle));
        if (f.angle < f.tipTo) return;
        // the release. A balcony under it breaks too (it falls a little later): the same on every client.
        const out = f.b.front ? -1 : 1;
        landingY(f, f.g.position.x, f.g.position.y - 0.05, f.g.position.z + out * 0.4, effects);
        if (!effects || !physics) {
          restPieces(f);
          removeGroup(f);
          f.phase = 'done';
          return;
        }
        // one rigid body from here (game frame): the velocity of the turn, a little spin of its own
        const P = balconyParts(f.b);
        const R = physics.RAPIER;
        const p = toGame(_fwp.copy(f.g.position)), q = _fwq.copy(turn).multiply(f.g.quaternion);
        _fw.copy(_X).applyQuaternion(q).multiplyScalar(f.w);
        _fc.set(0, 0.2, P.D / 2).applyQuaternion(q);
        _fv.copy(_fw).cross(_fc);
        f.body = physics.world.createRigidBody(R.RigidBodyDesc.dynamic().setTranslation(p.x, p.y, p.z)
          .setRotation({ x: q.x, y: q.y, z: q.z, w: q.w }).setLinvel(_fv.x, _fv.y, _fv.z)
          .setAngvel({ x: _fw.x * 0.6 + (f.r() - 0.5) * 0.8, y: (f.r() - 0.5) * 0.8, z: _fw.z * 0.6 + (f.r() - 0.5) * 0.8 }).setCcdEnabled(true));
        for (const [bx, density] of [[P.slab, 2400], [P.support, 2400], [[P.x0, P.x1, 0.26, 1.315, P.D - 0.025, P.D + 0.025], 600],
          [[P.x0 - 0.025, P.x0 + 0.025, 0.34, 1.315, 0, P.D], 300], [[P.x1 - 0.025, P.x1 + 0.025, 0.34, 1.315, 0, P.D], 300]]) {
          physics.world.createCollider(R.ColliderDesc.cuboid((bx[1] - bx[0]) / 2, (bx[3] - bx[2]) / 2, (bx[5] - bx[4]) / 2)
            .setTranslation((bx[0] + bx[1]) / 2, (bx[2] + bx[3]) / 2, (bx[4] + bx[5]) / 2)
            .setDensity(density).setFriction(0.7).setRestitution(0.05).setCollisionGroups(PIECE_GROUP), f.body);
        }
        physics.track(f.body);
        f.prev.copy(_fv);
        f.phase = 'fly';
        return;
      }
      if (f.phase === 'fly') {
        const body = f.body;
        const t = body.translation(), v = body.linvel();
        _fwp.set(t.x, t.y, t.z);
        physics.ensureStatic(_fwp, 4);
        physics.pose(body, _fwp, _fwq);       // the drawn pose: interpolated between the last 2 steps
        f.g.position.copy(toLocal(_fwp));
        f.g.quaternion.copy(turnInv).multiply(_fwq);
        f.flown += dt;
        // a hard impact: the velocity changed by more than IMPACT within the frame
        const dv = Math.hypot(v.x - f.prev.x, v.y - f.prev.y - -9.81 * dt, v.z - f.prev.z);
        f.prev.set(v.x, v.y, v.z);
        if ((dv > IMPACT && f.flown > 0.08) || f.flown > 6 || t.y < -30) {
          shatter(f);
          f.phase = 'done';
        }
      }
    }

    function checkBalconies(instant) {
      for (const b of balconies) {
        if (b.broken) continue;
        const dmg = balconyDamage(b);
        if (dmg.slab >= 0.35 || dmg.support >= 0.5) breakBalcony(b, instant);
      }
    }

    function clearBalconies() {
      for (const f of falling) {
        if (f.body) physics.remove(f.body);
        if (f.phase !== 'done') removeGroup(f);
      }
      falling.length = 0;
      let keep = 0;
      for (const pc of pieces) {
        if (pc.H !== H) { pieces[keep++] = pc; continue; }
        if (pc.body) physics.remove(pc.body);
        group.remove(pc.obj);
        pc.obj.traverse((o) => o.geometry?.dispose());
      }
      pieces.length = keep;
      heapTop.clear();
      for (const b of balconies) b.broken = false;
    }

    // wall and slab liners, rods and balconies of one hole (`commit`: upload; `instant`: a past hole, no effects)
    function addLiners(cx, cy, cz, R, commit = true, instant = false) {
      for (const w of walls) linerFor(w, cx, cy, cz, R);
      for (const sl of slabs) if (!sl.balcony?.broken) slabLinerFor(sl, cx, cy, cz, R);
      if (plan.rebar !== false) {
        const r = rng(Math.round(cx * 131 + cy * 17 + cz * 7 + R * 1000));
        for (const w of walls) wallRods(w, cx, cy, cz, R, r);
        for (const sl of slabs) if (!sl.balcony?.broken) slabRods(sl, cx, cy, cz, R, r);
      }
      if (!commit) return;
      checkBalconies(instant);
      for (const l of Object.values(liners)) l.commit();
      pruneRods();
    }

    // ---------------------------------------------------------------- holes
    // one sphere into the list and the field (frame of the house)
    function pushHole(x, y, z, r) {
      if (y - r < plan.ground) terrain.loadTextures();      // the soil behind a basement wall shows
      holes.push([x, y, z, r]);
      if (turned) {
        toGame(_q.set(x, y, z));
        holesW.push([_q.x, _q.y, _q.z, r]);
      }
      needField().add(x, y, z, r);
      fieldGen = field.gen;
    }
    function addHole(x, y, z, r) {
      holeGen++;
      pushHole(x, y, z, r);
      addLiners(x, y, z, r);
      fieldGen = field.gen;
      physics?.refresh(toGame(new THREE.Vector3(x, y, z)), r);
      renderer.shadowMap.needsUpdate = true;
    }
    // no holes, no liners, no rods, whole balconies
    function clearHoles() {
      holes.length = 0;
      holesW.length = 0;
      if (field) {
        field.clear();
        fieldGen = field.gen;
      }
      for (const l of Object.values(liners)) l.clear();
      rods.length = 0;
      buildRebar();
      clearBalconies();
    }
    /** The holes of `welcome` (frame of the house), without effects. */
    function setHoles(list) {
      holeGen++;
      clearHoles();
      for (const [x, y, z, r] of list) pushHole(x, y, z, r);
      for (const [x, y, z, r] of list) addLiners(x, y, z, r, false);
      checkBalconies(true);
      if (field) fieldGen = field.gen;
      for (const l of Object.values(liners)) l.commit();
      buildRebar();
    }

    // The house stands again: no holes, no chunks of it.
    function reset() {
      holeGen++;
      clearHoles();
      clearDebris(H);
    }

    // `material` with the cut while `fn` runs (the shader queue compiles it): the cut of the house does not change
    function withCut(material, fn) {
      if (!material.userData.k16d) { fn(); return; }      // the depth material of three.js
      const was = material.defines.K16D_CUT;
      material.defines.K16D_CUT = plan.key;
      material.needsUpdate = true;
      try {
        fn();
      } finally {
        if (was === undefined) delete material.defines.K16D_CUT;
        material.needsUpdate = true;
      }
    }

    const H = {
      id, site, plan,
      /**
       * The programs with the cut are compiled (main.js `prepareRest`). Before that the holes of this house wait in
       * `waiting`: [x, y, z, r] (frame of the house) in the order of the server; the first `still` of them have no
       * effects (`welcome`).
       */
      ready: false,
      waiting: [],
      still: 0,
      get cutMats() { return cutMats; },
      withCut,
      fallSamples,
      /** The holes of this house, [x, y, z, r] in the frame of the house, in the order of the server. */
      holes,
      holesW,
      /** Holes or broken-off balconies cut the triangles of this house. */
      get cutting() { return !!field && (field.count > 0 || field.boxes > 0); },
      /** Balconies of the meta with their `broken` flag; the number of rebar rods now shown. */
      balconies,
      get rods() { return rods.length; },
      /** Cell index (block x level) of a point of the house, in the frame of the house. */
      cellAt: (x, y, z = 0) => plan.cellAt(x, y, z),
      /**
       * Cell code of a static node of this house: block x level, with `DECO` added for decoration and glass; -1 for
       * its yard (nothing cuts or moves these vertices).
       */
      cellCode(name) {
        if (plan.codeOf) return plan.codeOf(name);
        const m = /^(solid|deco|glass)__([KJTNQ]\d|[A-D])_(\w+)$/.exec(name);
        if (!m) return -1;
        // houses 18 and 14: blocks K1.. and J1..; house 20: K6..K9; the water tower: T1 (the tower), T2 (the booth);
        // house 22: N1..N5; the garages: Q1..Q8 (level `site`; Q9 is their yard)
        const block = m[2].length === 1 ? 'ABCD'.indexOf(m[2]) : plan.key === '16' ? +m[2][1] - 6 : +m[2][1] - 1;
        const level = plan.levels.indexOf(m[3]);
        if (level < 0 || block < 0 || block >= plan.nBlocks) return -1;
        return block * plan.nLevels + level + (m[1] === 'solid' ? 0 : DECO);
      },
      /**
       * The cell code of a mesh of this house (`setCell`). In the garages the fraction of the code of a vertex is the
       * height of the floor of its box: the box at the middle of its triangle, 2 cm behind the face.
       */
      tagCells(mesh, code) {
        setCell(mesh, code);
        if (!plan.floorAt || code < 0) return;
        const { position: pos, k16cell: cell } = mesh.geometry.attributes, index = mesh.geometry.index;
        const n = index ? index.count : pos.count, v = [0, 0, 0];
        for (let i = 0; i < n; i += 3) {
          for (let k = 0; k < 3; k++) {
            v[k] = index ? index.getX(i + k) : i + k;
            toLocal([_ca, _cb, _cc][k].fromBufferAttribute(pos, v[k]).applyMatrix4(mesh.matrixWorld));
          }
          _q.copy(_ca).add(_cb).add(_cc).divideScalar(3);
          _cq.subVectors(_cb, _ca).cross(_cc.sub(_ca)).normalize();
          const at = code + plan.baseCode(plan.floorAt(_q.x - 0.02 * _cq.x, _q.z - 0.02 * _cq.z));
          for (const k of v) cell.array[k] = at;
        }
      },
      patch,
      /** K16D_CUT is on in the materials of this house: the hole and crater cut runs (syncCut). */
      get cut() { return cutOn; },
      setCut(on) {
        if (on === cutOn) return;
        cutOn = on;
        for (const m of cutMats) {
          if (on) m.defines.K16D_CUT = plan.key; else delete m.defines.K16D_CUT;
          m.needsUpdate = true;
        }
        renderer.shadowMap.needsUpdate = true;
      },
      depthMaterial,
      distanceMaterial,
      sdf,
      sdfW,
      toGame,
      toLocal,
      turnInv,
      // for the world: see there
      holed, brokenOff, cutDepth, depthAtGame, rayCut, lowSite, nearCut,
      /** The sphere (frame of the house) reaches the box of the hole field. */
      reaches: (x, y, z, r) => x + r > FX && x - r < FX + FNX * FC && y + r > FY && y - r < FY + FNY * FC && z + r > FZ && z - r < FZ + FNZ * FC && (!plan.near || plan.near(x, z, r)),
      addHole,
      setHoles,
      reset,
      /** Local only (debug): the house stands again, the craters nearest to it go. */
      rebuild: () => rebuildHouse(id),
      /** This house has work in each frame: a balcony falls, rods wait for a prune. */
      get busy() { return rebarDirty || falling.some((f) => f.phase !== 'done'); },
      update(dt) {
        for (const f of falling) {
          if (f.phase === 'done') continue;
          stepFall(f, dt, true);
          renderer.shadowMap.needsUpdate = true;
        }
        if (rebarDirty) pruneRods();
      },
    };
    return H;
  }

  const insts = houses.map((h) => createHouse(h, plans[h.plan]));
  // The cut of the shaders (K16D_CUT) only where it can discard: a house with holes, or craters on the site. Without
  // them the hole field gives s = 1 and the crater map no change: the result is the same.
  function syncCut() {
    const craters = terrain.siteCraters > 0;
    lowTop.value = terrain.top + LOW_UP;
    let later = false;      // the switch looks up the program of each material: one house in a frame where no crater is near
    for (const H of insts) {
      const holed = H.holes.length > 0;
      let on = H.ready && (craters || holed);
      if (on && !H.cut && !holed && H !== insts[0] && !terrain.craters.some(([x, , z]) => nearest(x, z) === H)) {
        on = !later;
        later = true;
      }
      H.setCut(on);
    }
  }

  // the house of a game point: inside its outer walls (`pad` m wider), else null
  function houseAt(x, z, pad = 0) {
    for (const H of insts) {
      const [lx, lz] = H.site.local(x, z);
      if (H.plan.inside(lx, lz, pad)) return H;
    }
    return null;
  }
  // distance of a game point to the footprint of a house (0 inside)
  function footprintDist(H, x, z) {
    const [lx, lz] = H.site.local(x, z);
    let best = Infinity;
    for (const r of H.plan.out) best = Math.min(best, Math.hypot(Math.max(r[0] - lx, 0, lx - r[2]), Math.max(r[1] - lz, 0, lz - r[3])));
    return best;
  }
  /** The house nearest to a game point (ties: the lowest index, as the server). */
  function nearest(x, z) {
    let best = insts[0], d = Infinity;
    for (const H of insts) {
      const e = footprintDist(H, x, z);
      if (e < d) { d = e; best = H; }
    }
    return best;
  }
  // the houses whose hole field the sphere at the game point reaches, each with the point in its frame
  const _lp = new THREE.Vector3();
  function eachReached(x, y, z, r, fn) {
    for (const H of insts) {
      H.toLocal(_lp.set(x, y, z));
      if (H.reaches(_lp.x, _lp.y, _lp.z, r)) fn(H, _lp.x, _lp.y, _lp.z);
    }
  }
  // The first hole of a house and the first crater need programs that the game compiles after the start. Until they are
  // ready, holes wait in their house and craters here: the wall stays whole for the eye and for the collision.
  let waitingCraters = [];
  // the ground of the site has the materials of house 16, the yard those of the nearest house
  const canDig = ([x, , z, r]) => insts[0].ready && terrain.knownRound(x, z, r) && (!onSite(x, z) || nearest(x, z).ready);
  // Two craters that touch need the order of the server: one that can come waits behind an earlier one that cannot
  // (`waiting` = the earlier ones; those of `list` that wait go to its end). Returns the craters that can come.
  const touch = (a, b) => Math.hypot(a[0] - b[0], a[2] - b[2]) < terrain.reachOf(a[3]) + terrain.reachOf(b[3]);
  const sift = (list, waiting) => list.filter((c) => {
    const free = canDig(c) && !waiting.some((w) => touch(w, c));
    if (!free) waiting.push(c);
    return free;
  });
  // craters in tiles that were not loaded: a few in a frame
  let gridsSeen = 0, late = false;
  function digWaiting() {
    if (!waitingCraters.length || !insts[0].ready) return;
    if (gridsSeen !== terrain.grids) { gridsSeen = terrain.grids; late = true; }
    if (!late) return;
    const rest = [], dig = sift(waitingCraters, rest), some = dig.slice(0, 4);
    waitingCraters = some.length < dig.length ? waitingCraters.filter((c) => !some.includes(c)) : rest;
    late = some.length > 0;
    if (!late) return;
    for (const c of some) terrain.crater(...c);
    physics?.refresh();
    renderer.shadowMap.needsUpdate = true;
  }
  const onSite = (x, z) => x > SITE_RECT[0] && x < SITE_RECT[2] && z > SITE_RECT[1] && z < SITE_RECT[3];
  function setCraters(list) {
    waitingCraters = [];
    terrain.set(sift(list, waitingCraters));
  }

  /**
   * The programs of house `h` are ready: its holes and the craters that waited appear, in the order of the server.
   * Returns the holes: [{ p (game point), r, still (without effects) }].
   */
  function markReady(h) {
    const H = insts[h], { waiting, still } = H;
    H.ready = true;
    H.waiting = [];
    H.still = 0;
    if (still) H.setHoles(waiting.slice(0, still));
    for (const c of waiting.slice(still)) H.addHole(...c);
    const rest = [], dig = sift(waitingCraters, rest);
    waitingCraters = rest;
    for (const c of dig) terrain.crater(...c);
    if (waiting.length || dig.length) {
      hideProps();
      physics?.refresh();
      renderer.shadowMap.needsUpdate = true;
    }
    syncCut();
    return waiting.map(([x, y, z, r], i) => ({ p: H.toGame(new THREE.Vector3(x, y, z)), r, still: i < still }));
  }

  // The house `h` stands again. `craters` = the craters that stay (the server sends them); without it the craters
  // go for which this house is the nearest one (the rule of the server).
  function rebuildHouse(h, craters = null) {
    const H = insts[h];
    H.reset();
    H.waiting = [];
    H.still = 0;
    setCraters(craters ?? [...terrain.craters, ...waitingCraters].filter(([x, , z]) => nearest(x, z) !== H));
    hideProps();
    physics?.refresh();
    renderer.shadowMap.needsUpdate = true;
    syncCut();
  }

  return {
    world,
    /** Patches a material for the house `material.userData.house` (house 16 without it). */
    patch: (material, options) => insts[material.userData.house ?? 0].patch(material, options),
    /** The instance of house `h` (0 = house 16, 1 = house 18, 2 = house 20, 3 = house 14, 4 = the water tower, 5 = house 22, 6 = the garages). */
    house: (h) => insts[h],
    houses: insts,
    /** The house (instance) at a game point, inside its outer walls or `pad` m outside them; else null. */
    houseAt,
    nearest,
    // house 16, for the callers that know one house only
    depthMaterial: insts[0].depthMaterial,
    distanceMaterial: insts[0].distanceMaterial,
    holes: insts[0].holes,
    balconies: insts[0].balconies,
    get rods() { return insts[0].rods; },
    cellAt: insts[0].cellAt,
    /**
     * Cell code of a static node (see `cellCode` of a house); -1 for the ground of the site and for the yard of each
     * house.
     */
    cellCode(name) {
      const H = insts.find((x) => x.site.owns(name));
      return H ? H.cellCode(name) : -1;
    },
    /** Calls fn(x, y, z, r) for each hole of each house, in game coordinates. */
    eachHole(fn) {
      for (const H of insts) for (const [x, y, z, r] of H.holesW) fn(x, y, z, r);
    },
    /**
     * A blast at the game point `p`: effects for everyone; a hole and a crater when the server reports them (their
     * radius). The hole goes to each house whose box it reaches. `jet` = the flight direction
     * (Vector3) of a rocket with a shaped charge. The effects start at once; a house that is not ready gets its hole
     * later (`markReady`). `hit` = { surface, normal }: what stood there before the blast. Returns the kind of the ground
     * (ground.js) that the blast dug, or null.
     */
    blast(p, power, hole, crater = 0, jet = null, hit = null) {
      let owner = null;
      if (hole > 0) {
        eachReached(p[0], p[1], p[2], hole, (H, x, y, z) => {
          owner ??= H;
          if (H.ready) H.addHole(x, y, z, hole);
          else H.waiting.push([x, y, z, hole]);
        });
      }
      const c = [p[0], p[1], p[2], crater], later = crater > 0 && !sift([c], waitingCraters).length;
      const dug = crater > 0 && !later && terrain.crater(...c);
      // it comes later: its earth flies now
      const low = later && terrain.digs(...c), kind = dug ? terrain.craters.at(-1).size.kind : low ? terrain.kindAt(p[0], p[2]) : PIT;
      if (dug) {
        hideProps();
        physics?.refresh(new THREE.Vector3().fromArray(p), crater * 2.5);
        renderer.shadowMap.needsUpdate = true;
      }
      const ground = dug || low;
      explosion(new THREE.Vector3().fromArray(p), power, hole, ground ? crater : 0, jet, owner, kind, hit?.surface ?? null, hit?.normal ?? null);
      syncCut();
      return ground ? kind : null;
    },
    /** Holes and craters of `welcome` (game coordinates), without effects. */
    setHoles(list, craters = []) {
      setCraters(craters);
      hideProps();
      const per = insts.map(() => []);
      for (const [x, y, z, r] of list) eachReached(x, y, z, r, (H, lx, ly, lz) => per[H.id].push([lx, ly, lz, r]));
      for (const H of insts) {
        if (!H.ready) {
          H.waiting = per[H.id];
          H.still = H.waiting.length;
        } else if (per[H.id].length || H.holes.length) H.setHoles(per[H.id]);
      }
      physics?.refresh();
      renderer.shadowMap.needsUpdate = true;
      syncCut();
    },
    /** House `h` stands again; `craters` = the craters that stay (game coordinates), from the server. */
    rebuild: (h = 0, craters = null) => rebuildHouse(h, craters),
    markReady,
    /** A hole or a crater waits for house `H`. */
    wanted: (H) => H.waiting.length > 0 || waitingCraters.some(([x, , z]) => H === insts[0] || H === nearest(x, z)),
    /** Debug: the craters that wait for `markReady`. */
    get waitingCraters() { return waitingCraters; },
    /** The ground shakes at the game point `p` (`power` as `addShake`). */
    quake(p, power) { addShake(p, power); },
    /** Camera shake offset for this frame (metres). */
    shake(out) {
      return out.set(Math.random() - 0.5, Math.random() - 0.5, Math.random() - 0.5).multiplyScalar(shake * 0.18);
    },
    update(dt) {
      terrain.update(camera.position.x, camera.position.z);
      digWaiting();
      rubble.update(camera.position);
      syncCut();
      for (const H of insts) if (H.busy) H.update(dt);
      if (pieces.length) movePieces(dt);
      moveDebris(dt);
      fire.update(dt);
      smoke.update(dt);
      shake = Math.max(0, shake - dt * 1.6);
    },
    terrain,
  };
}
