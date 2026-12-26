import * as THREE from 'three';
import { AJAR, CLASSES, GATE, groundOnly, leavesOf, partOf, restOf, frameOf, thingId } from './thingKinds.js';

// The things of the streets that fall and open (AGENTS.md section 2v): the panels and posts of the fences, gates and
// wickets, lamp posts, poles, signs, bins, benches. thingKinds.js says what they are; townWorker.js finds them in the
// rows of a tile and makes their collision; this file has their state.
//
// - A thing that stands is a row of the instanced meshes of its tile and some triangles in the collision of the tile. The
//   physics has a box for it only while a body is near (`physics.onCells`): thousands of fences cost nothing.
// - A thing that falls (`knock`) is a rigid body for some seconds, drawn by a mesh of its own. Then its row of the
//   instanced mesh gets the place where it lies. Nothing collides with it any more.
// - The server keeps what fell and which gates are open (game/things.rs, `welcome.town.fell` and `.gate`): it knows
//   numbers only. The page that simulates a car, or that fired the rocket, finds what falls and tells the server. The
//   flight is each page's own; a page that comes later sees the thing on the ground (`lay`).
// - A gate or a wicket is a door of main.js (`doors`): the same key, the same pushing of the player.

const COL = 4;                           // m: the columns of the search, as the cells of physics.js
const LEAF_LAYER = 28;                   // main.js: only rays see the leaves
const FLY_MAX = 32, FLY_S = 7;           // bodies at one time; s: a body leaves the physics at rest or after this time
const FLY_GROUP = 0x00080080;            // physics.js: it falls on the world, not on the other things or the cars
const THICK = 0.08;                      // m: the least half thickness of a box: a slow car stops in front of a thin panel
export const CAR = { x: 0.84, z: 2.14, y0: 0.1, y1: 1.45 };      // the half size of a car, the height of what it hits
export const BTR = { x: 1.5, z: 3.9, y0: 0.35, y1: 2.0 };
const CAR_MIN = 0.4;                     // m/s: a slower car fells nothing
const DIRS = 64, LIST = 48;              // as the server
const WITNESS = [0.4, 1.4];              // s: a page near a blast of another player tells the server what still stands
const V_BLAST = 9;

const _v = new THREE.Vector3(), _w = new THREE.Vector3(), _u = new THREE.Vector3(), _c = new THREE.Vector3();
const _q = new THREE.Quaternion(), _q2 = new THREE.Quaternion(), _m = new THREE.Matrix4(), _m2 = new THREE.Matrix4();
const _box = new THREE.Vector3(), _ray = new THREE.Ray();
const UP = new THREE.Vector3(0, 1, 0);
const ZERO = new THREE.Matrix4().makeScale(0, 0, 0);

/** The direction (rad, from +x to +z) as the number of the wire format, and back. */
export const dirOf = (x, z) => ((Math.round(Math.atan2(z, x) / (2 * Math.PI) * DIRS) % DIRS) + DIRS) % DIRS;
const angleOf = (d) => d / DIRS * 2 * Math.PI;

/** The matrix of a row of `inst` (thingKinds.js `frameOf`). */
function rowMatrix(row, turn = 0) {
  const f = frameOf(row, turn);
  return new THREE.Matrix4().set(
    f.c * f.X, 0, f.n * f.Z, row[0],
    f.rise * f.X, f.Y, 0, row[1],
    -f.n * f.X, 0, f.c * f.Z, row[2],
    0, 0, 0, 1);
}

/** A box of 8 corners (thingKinds.js) as { c, half, q }. */
function solid(k) {
  const p = (i) => new THREE.Vector3().fromArray(k, i * 3);
  const o = p(0), x = p(1).sub(o), y = p(4).sub(o), z = p(3).sub(o);
  const half = new THREE.Vector3(x.length() / 2, y.length() / 2, z.length() / 2);
  const c = p(0).addScaledVector(x, 0.5).addScaledVector(y, 0.5).addScaledVector(z, 0.5);
  x.normalize();
  z.normalize();
  return { c, half, q: new THREE.Quaternion().setFromRotationMatrix(_m.makeBasis(x, new THREE.Vector3().crossVectors(z, x), z)) };
}

/**
 * How deep a turned box (`s`) and the box of a car lie in each other, seen from above: null = apart, else the direction from the
 * car to the thing in which they touch. `car` = { x, z, ux, uz } (its place, its side axis), `size` = its half size.
 */
export function meet(car, s, size = CAR) {
  _u.set(1, 0, 0).applyQuaternion(s.q);
  const l = Math.hypot(_u.x, _u.z) || 1, ax = _u.x / l, az = _u.z / l;
  const dx = s.c.x - car.x, dz = s.c.z - car.z;
  let best = Infinity, nx = 0, nz = 0;
  for (const [x, z] of [[car.ux, car.uz], [-car.uz, car.ux], [ax, az], [-az, ax]]) {
    const reach = size.x * Math.abs(x * car.ux + z * car.uz) + size.z * Math.abs(z * car.ux - x * car.uz)
      + s.half.x * Math.abs(x * ax + z * az) + s.half.z * Math.abs(z * ax - x * az);
    const d = dx * x + dz * z, over = reach - Math.abs(d);
    if (over <= 0) return null;
    if (over < best) { best = over; nx = d < 0 ? -x : x; nz = d < 0 ? -z : z; }
  }
  return { x: nx, z: nz };
}

/** The speed (m/s) that a car of `mass` kg with the speed `v` keeps when it goes through a thing of class `c`; null = the thing stops it. */
export function through(c, mass, v) {
  const left = v * v - 2000 * CLASSES[c].e / mass;
  return left < 0 ? null : Math.sqrt(left);
}

export function createThings({ scene, renderer, physics, world, audio, fx, camera, grass }) {
  const { RAPIER } = physics;
  const tiles = new Map();                 // "i,j" -> { list, meshes }
  const byId = new Map();                  // the things of the loaded tiles
  const cols = new Map();                  // column -> the things that touch it
  const active = new Map();                // column -> the number of physics cells in it
  const doors = [];                        // the leaves of the gates and wickets: the form of `addDoor` of main.js
  const spans = new Map();                 // thing -> the wires at it
  const flying = new Set();
  // what players changed (also in tiles that are not loaded)
  const fell = new Map(), gates = new Map();
  const group = new THREE.Group();
  group.name = 'things';
  scene.add(group);

  const colKey = (i, k) => i * 100003 + k;
  /** The columns of the tiles that the rectangle touches, at its first use: most tiles only pass by. */
  function wake(x0, z0, x1, z1) {
    for (const tile of tiles.values()) {
      const b = tile.box;
      if (tile.awake || x1 < b[0] || x0 > b[2] || z1 < b[1] || z0 > b[3]) continue;
      tile.awake = true;
      for (const t of tile.list) {
        eachCol(t.x - t.r, t.z - t.r, t.x + t.r, t.z + t.r, (c) => {
          if (!cols.has(c)) cols.set(c, new Set());
          cols.get(c).add(t);
          if (active.has(c)) t.ref++;
        });
        if (t.ref) enter(t);
      }
    }
  }
  function eachCol(x0, z0, x1, z1, fn) {
    for (let i = Math.floor(x0 / COL); i <= Math.floor(x1 / COL); i++) for (let k = Math.floor(z0 / COL); k <= Math.floor(z1 / COL); k++) fn(colKey(i, k));
  }
  /** The things whose columns lie in the circle, each once. */
  const found = new Set();
  function near(x, z, r) {
    wake(x - r, z - r, x + r, z + r);
    found.clear();
    eachCol(x - r, z - r, x + r, z + r, (c) => { for (const t of cols.get(c) ?? []) found.add(t); });
    return found;
  }

  // ---------------------------------------------------------------- the boxes of the things near the bodies
  const place = (col, s) => { col.setTranslation(s.c); col.setRotation(s.q); };
  function enter(t) {
    if (t.down || t.cols?.length) return;
    t.cols = [];
    for (const s of ready(t).solids) {
      const col = physics.world.createCollider(RAPIER.ColliderDesc.cuboid(s.half.x, s.half.y, Math.max(THICK, s.half.z)).setFriction(0.5).setCollisionGroups(physics.GROUP_STATIC));
      place(col, s);
      t.cols.push(col);
    }
  }
  function leave(t) {
    for (const col of t.cols ?? []) physics.world.removeCollider(col, true);
    t.cols = null;
  }
  physics.onCells((ix, iz, on) => {
    if (on) wake(ix * COL, iz * COL, (ix + 1) * COL, (iz + 1) * COL);
    const c = colKey(ix, iz), n = (active.get(c) ?? 0) + (on ? 1 : -1);
    if (n > 0) active.set(c, n); else active.delete(c);
    if (on ? n !== 1 : n !== 0) return;
    for (const t of cols.get(c) ?? []) {
      t.ref += on ? 1 : -1;
      if (t.ref === 1 && on) enter(t);
      if (t.ref === 0) leave(t);
    }
  });

  // ---------------------------------------------------------------- the leaves
  const leafGeo = new Map();
  /** The geometry of leaf `k` of a gate part: its two leaves are one mesh in the file, the middle of the gate parts them. */
  function leafGeometry(src, k, n) {
    if (n === 1) return src.geometry;
    const mid = GATE / 2;
    const key = `${src.uuid}|${k}`;
    let g = leafGeo.get(key);
    if (g) return g;
    const all = src.geometry, idx = all.index.array, pos = all.attributes.position, keep = [];
    for (let i = 0; i < idx.length; i += 3) {
      const x = (_v.fromBufferAttribute(pos, idx[i]).applyMatrix4(src.matrixWorld).x + _v.fromBufferAttribute(pos, idx[i + 1]).applyMatrix4(src.matrixWorld).x + _v.fromBufferAttribute(pos, idx[i + 2]).applyMatrix4(src.matrixWorld).x) / 3;
      if (x < mid === (k === 0)) keep.push(idx[i], idx[i + 1], idx[i + 2]);
    }
    g = new THREE.BufferGeometry();
    for (const [n, a] of Object.entries(all.attributes)) g.setAttribute(n, a);
    g.setIndex(keep);
    leafGeo.set(key, g);
    return g;
  }
  function addLeaf(t, part, k, row, srcs, ims, i) {
    const leaf = leavesOf(part)[k], shape = rowMatrix([0, 0, 0, 0, ...row.slice(4)]);
    const closed = rowMatrix(row, part.kind === 'wicket' ? -AJAR : 0);
    const yaw = row[3] + (part.kind === 'wicket' ? -AJAR : 0);
    const node = new THREE.Group();
    node.rotation.order = 'YXZ';
    node.position.set(leaf.hinge, 0, 0).applyMatrix4(closed);
    // the part in the frame of the hinge
    const hinge = new THREE.Vector3(leaf.hinge, 0, 0).applyMatrix4(shape);
    const rel = shape.clone().premultiply(_m.makeTranslation(-hinge.x, -hinge.y, -hinge.z));
    const box = new THREE.Box3(), [x0, y0, z0, x1, y1, z1] = leaf.box;
    for (const x of [x0, x1]) for (const y of [y0, y1]) for (const z of [z0, z1]) box.expandByPoint(_v.set(x, y, z).applyMatrix4(rel));
    const open = t.open ? leaf.open : 0;
    const door = {
      node, box, thing: t, leaf: k, at: node.position.clone(), yaw, pitch: 0, angle: open, target: open, openAngle: leaf.open, kind: part.kind === 'gate' ? 'fence_gate' : 'wicket',
      fixed: true, hatch: false, broken: false, meshes: [], parts: [], reach: Math.max(box.min.length(), box.max.length()) + 0.05,
      rel, piece: null,
    };
    for (const src of srcs) {
      const mesh = new THREE.Mesh(leafGeometry(src, k, part.boxes.length), src.material);
      mesh.matrixAutoUpdate = false;
      mesh.matrix.multiplyMatrices(rel, src.matrixWorld);
      mesh.layers.set(LEAF_LAYER);
      mesh.userData.door = door;
      node.add(mesh);
      door.meshes.push(mesh);
    }
    door.piece = { rows: ims.map((im) => ({ im, i, m0: new THREE.Matrix4() })), solid: null, body: null, t: 0, v: 0 };
    t.pieces.push(door.piece);
    t.doors.push(door);
    doors.push(door);
    stand(door);
  }
  /** Puts the leaf `door` where its angle says: its row, its box, its box in the physics. */
  function stand(door) {
    const { node, piece, box, thing: t } = door;
    node.rotation.y = door.yaw + door.angle;
    node.updateMatrix();
    node.updateMatrixWorld(true);
    for (const [k, r] of piece.rows.entries()) {
      r.m0.multiplyMatrices(node.matrix, door.meshes[k].matrix);
      if (t.down) continue;
      r.im.setMatrixAt(r.i, r.m0);
      r.im.instanceMatrix.needsUpdate = true;
    }
    const s = piece.solid ??= { c: new THREE.Vector3(), half: box.getSize(new THREE.Vector3()).multiplyScalar(0.5), q: new THREE.Quaternion() };
    box.getCenter(s.c).applyMatrix4(node.matrix);
    s.q.copy(node.quaternion);
    const i = t.solids.indexOf(s);
    if (i < 0) t.solids.push(s);
    else if (t.cols?.[i]) place(t.cols[i], s);
  }

  // ---------------------------------------------------------------- the tiles
  /**
   * The things of a tile. `list` = the things of townWorker.js (the collision has the same objects); `layers` = for each of its lists of
   * instances { inst: part -> rows, ims: part -> [InstancedMesh] (a gate: one list for each leaf), srcs: part -> [Mesh] }; `wires` = the meshes
   * with wires, `ends` = [[ax, az, bx, bz], ...] of their spans.
   */
  function addTile(key, list, layers, wires, ends) {
    const tile = { list, wires: wires.map((mesh) => ({ mesh, all: mesh.geometry.index, of: null })), spans: [], layers, awake: false, box: [Infinity, Infinity, -Infinity, -Infinity] };
    for (const t of list) {
      t.tile = tile;
      t.ref = 0;
      byId.set(t.id, t);
      const b = tile.box;
      b[0] = Math.min(b[0], t.x - t.r); b[1] = Math.min(b[1], t.z - t.r); b[2] = Math.max(b[2], t.x + t.r); b[3] = Math.max(b[3], t.z + t.r);
      if (!t.gate) continue;
      t.open = gates.get(t.id) ?? restOf(t.kind);
      ready(t);
    }
    tiles.set(key, tile);
    // a body is there already
    for (const c of active.keys()) {
      const i = Math.round(c / 100003), k = c - i * 100003;
      wake(i * COL, k * COL, (i + 1) * COL, (k + 1) * COL);
    }
    for (const [ax, az, bx, bz] of tile.wires.length ? ends : []) {
      const s = { tile, ax, az, bx, bz, ids: [thingId(ax, az), thingId(bx, bz)] };
      tile.spans.push(s);
      for (const id of s.ids) {
        if (!spans.has(id)) spans.set(id, new Set());
        spans.get(id).add(s);
      }
    }
    for (const t of list) if (fell.has(t.id)) layDown(t, fell.get(t.id));
    if (tile.spans.some((s) => s.ids.some((id) => fell.has(id)))) cutWires(tile);
  }
  /** The boxes and the pieces of a thing, when something first needs them: a tile can have 3000 things, and most are never touched. */
  function ready(t) {
    if (t.solids) return t;
    t.solids = t.boxes.map(solid);
    t.pieces = [];
    t.doors = [];
    for (const [name, i, layer] of t.parts) {
      const { inst, ims, srcs, brk } = t.tile.layers[layer], own = ims[name];
      if (!own) continue;
      if (t.gate) {
        const part = partOf(name, brk);
        leavesOf(part).forEach((_, k) => addLeaf(t, part, k, inst[name][i], srcs[name], own[k], i));
      } else {
        const piece = { rows: own.map((im) => ({ im, i, m0: new THREE.Matrix4() })), solid: t.solids[0], body: null, t: 0, v: 0 };
        for (const r of piece.rows) r.im.getMatrixAt(i, r.m0);
        t.pieces.push(piece);
      }
    }
    return t;
  }
  function removeTile(key) {
    const tile = tiles.get(key);
    if (!tile) return;
    for (const t of tile.list) {
      for (const p of t.pieces ?? []) endFlight(p);
      leave(t);
      if (tile.awake) eachCol(t.x - t.r, t.z - t.r, t.x + t.r, t.z + t.r, (c) => {
        cols.get(c)?.delete(t);
        if (!cols.get(c)?.size) cols.delete(c);
      });
      if (byId.get(t.id) === t) byId.delete(t.id);
    }
    const gone = new Set(tile.list);
    for (let i = doors.length - 1; i >= 0; i--) if (gone.has(doors[i].thing)) doors.splice(i, 1);
    for (const s of tile.spans) for (const id of s.ids) {
      spans.get(id).delete(s);
      if (!spans.get(id).size) spans.delete(id);
    }
    tiles.delete(key);
    if (tile.list.some((t) => t.down)) lies = true;
  }

  // ---------------------------------------------------------------- the wires
  // The triangles of a span go with its first post that falls.
  function cutWires(tile) {
    for (const w of tile.wires) {
      const { all } = w, pos = w.mesh.geometry.attributes.position, n = all.count / 3;
      if (!w.of) {
        w.of = new Int16Array(n).fill(-1);
        for (let t = 0; t < n; t++) {
          let x = 0, z = 0;
          for (let k = 0; k < 3; k++) { x += pos.getX(all.getX(t * 3 + k)) / 3; z += pos.getZ(all.getX(t * 3 + k)) / 3; }
          let best = 0.6;
          tile.spans.forEach((s, i) => {
            const dx = s.bx - s.ax, dz = s.bz - s.az, l2 = dx * dx + dz * dz, u = ((x - s.ax) * dx + (z - s.az) * dz) / l2;
            if (u < -0.02 || u > 1.02) return;
            const d = Math.abs((x - s.ax) * dz - (z - s.az) * dx) / Math.sqrt(l2);
            if (d < best) { best = d; w.of[t] = i; }
          });
        }
      }
      const cut = tile.spans.map((s) => s.ids.some((id) => fell.has(id)));
      const keep = [];
      for (let t = 0; t < n; t++) if (w.of[t] < 0 || !cut[w.of[t]]) keep.push(all.getX(t * 3), all.getX(t * 3 + 1), all.getX(t * 3 + 2));
      w.mesh.geometry.setIndex(keep.length === n * 3 ? all : new THREE.BufferAttribute(Uint32Array.from(keep), 1));
    }
  }
  const wiresAt = (id) => { for (const tile of new Set([...(spans.get(id) ?? [])].map((s) => s.tile))) cutWires(tile); };

  // ---------------------------------------------------------------- the fall
  const dark = (r) => /lamp/i.test(r.im.material.name);       // the glass of a lamp breaks: its light is gone
  /** The row `r` shows the thing moved by the rigid motion `W` from where it stood. */
  function show(r, W) {
    r.im.setMatrixAt(r.i, dark(r) ? ZERO : _m2.multiplyMatrices(W, r.m0));
    r.im.instanceMatrix.needsUpdate = true;
    r.im.boundingSphere?.expandByPoint(_box.setFromMatrixPosition(_m2));
  }
  // the grass does not grow through what lies: the boxes of all that lies in the loaded tiles
  let lies = false;
  const TRI = [0, 1, 2, 0, 2, 3, 4, 5, 6, 4, 6, 7, 0, 1, 5, 0, 5, 4, 3, 2, 6, 3, 6, 7];
  function flatten() {
    lies = false;
    const pos = [];
    for (const id of fell.keys()) {
      for (const p of byId.get(id)?.pieces ?? []) {
        if (p.body || !p.at0) continue;
        const { c, half, q } = p.solid, k = [];
        for (const y of [-1, 1]) for (const [x, z] of [[-1, -1], [1, -1], [1, 1], [-1, 1]]) k.push(new THREE.Vector3(x * half.x, y * half.y, z * half.z).applyQuaternion(q).add(c).applyMatrix4(p.at0));
        for (const i of TRI) k[i].toArray(pos, pos.length);
      }
    }
    grass.lay(Float32Array.from(pos));
  }
  /** The piece `p` lies where the motion `W` brings it. */
  function rest(p, W) {
    for (const r of p.rows) show(r, W);
    p.at0 = W.clone();
    lies = true;
  }
  function hideRow(r) {
    r.im.setMatrixAt(r.i, ZERO);
    r.im.instanceMatrix.needsUpdate = true;
  }
  function groundY(x, z, y) {
    _ray.origin.set(x, y + 1.6, z);
    _ray.direction.set(0, -1, 0);
    const d = groundOnly(() => world.rayDistance(_ray, 12));
    return d < 12 ? y + 1.6 - d : y;
  }
  /** The motion that lays a thing flat: it turns about its foot, to the side of its face that is nearer to the push. */
  function flat(t, p, d) {
    const s = p.solid, a = angleOf(d);
    _w.set(0, 0, 1).applyQuaternion(s.q).setY(0).normalize();
    if (t.kind === 'post') _w.set(Math.cos(a), 0, Math.sin(a));
    else if (_w.x * Math.cos(a) + _w.z * Math.sin(a) < 0) _w.negate();
    const h = 2 * s.half.y, foot = _c.copy(s.c).setY(t.kind === 'gate' || t.kind === 'wicket' ? s.c.y - s.half.y : t.y);
    const y0 = groundY(foot.x, foot.z, foot.y), y1 = groundY(foot.x + _w.x * h, foot.z + _w.z * h, y0);
    const tilt = Math.PI / 2 - Math.atan2(y1 - y0, h);
    _q.setFromAxisAngle(_u.crossVectors(UP, _w), tilt);
    return new THREE.Matrix4().makeTranslation(foot.x, y0 + s.half.z + 0.02, foot.z).multiply(_m.makeRotationFromQuaternion(_q)).multiply(_m2.makeTranslation(-foot.x, -foot.y, -foot.z));
  }
  function layDown(t, d) {
    ready(t);
    t.down = true;
    leave(t);
    for (const door of t.doors) door.broken = true;
    for (const p of t.pieces) {
      endFlight(p);
      rest(p, flat(t, p, d));
    }
  }
  function endFlight(p) {
    if (!p.body) return;
    physics.remove(p.body);
    p.body = null;
    for (const im of p.meshes) { group.remove(im); im.dispose(); }
    p.meshes = null;
    flying.delete(p);
  }

  /** The piece `p` of thing `t` flies: a body with its box, a mesh of its own. */
  function fly(t, p, x, z, v) {
    const s = p.solid, kg = CLASSES[t.c].kg, h = 2 * s.half.y, tall = h > 3;
    const push = Math.min(14, v) * THREE.MathUtils.clamp(Math.sqrt(60 / kg), 0.25, 1);
    // a post turns about its foot, a panel also flies
    const spin = tall ? 0.7 + 0.12 * push : Math.min(6, 1 + push / h);
    const along = tall ? spin * s.half.y : Math.max(push * 0.9, 1);
    const body = physics.world.createRigidBody(RAPIER.RigidBodyDesc.dynamic().setTranslation(s.c.x, s.c.y + 0.06, s.c.z)
      .setLinvel(x * along, tall ? 0 : 0.8 + 0.16 * push, z * along).setAngvel({ x: z * spin, y: tall ? 0 : (Math.random() - 0.5) * push * 0.3, z: -x * spin })
      .setLinearDamping(0.1).setAngularDamping(0.35).setCcdEnabled(true));
    physics.world.createCollider(RAPIER.ColliderDesc.cuboid(s.half.x * 0.96, s.half.y * 0.98, Math.max(0.03, s.half.z * 0.8)).setRotation(s.q).setMass(kg)
      .setFriction(0.7).setRestitution(0.1).setCollisionGroups(FLY_GROUP), body);
    physics.track(body);
    p.body = body;
    p.t = 0;
    p.v = v;
    p.of = t;
    p.meshes = p.rows.filter((r) => !dark(r)).map((r) => {
      const im = new THREE.InstancedMesh(r.im.geometry, r.im.material, 1);
      if (r.im.instanceColor) im.instanceColor = new THREE.InstancedBufferAttribute(r.im.instanceColor.array.slice(r.i * 3, r.i * 3 + 3), 3);
      im.setMatrixAt(0, r.m0);
      im.castShadow = im.receiveShadow = true;
      im.frustumCulled = false;
      im.matrixAutoUpdate = false;
      im.userData.m0 = r.m0;
      group.add(im);
      return im;
    });
    for (const r of p.rows) hideRow(r);
    flying.add(p);
    physics.ensureStatic(s.c, Math.min(6, s.half.y + 1));
  }
  function motionOf(p, W) {
    physics.pose(p.body, _v, _q);
    return W.makeRotationFromQuaternion(_q).setPosition(_v).multiply(_m.makeTranslation(-p.solid.c.x, -p.solid.c.y, -p.solid.c.z));
  }

  const CHIP = { wood: [4, 0x7a5c3f, 'hit_wood'], metal: [4, 0x8a8f90, 'hit_metal'], brick: [4, 0x8c4a33, 'wall_debris'], concrete: [4, 0xa9a69d, 'wall_debris'] };
  /** Thing `t` falls to (x, z) (unit), pushed with `v` m/s. */
  function knock(t, x, z, v) {
    const cls = CLASSES[t.c], s = ready(t).solids[0], [tile, colour, sound] = CHIP[cls.surface];
    t.down = true;
    leave(t);
    for (const door of t.doors) { door.broken = true; door.target = door.angle; }
    fx.wipe((px, py, pz) => t.solids.some((b) => _v.set(px, py, pz).sub(b.c).applyQuaternion(_q2.copy(b.q).invert()) && Math.abs(_v.x) < b.half.x + 0.1 && Math.abs(_v.y) < b.half.y + 0.1 && Math.abs(_v.z) < b.half.z + 0.1));
    const seen = s.c.distanceToSquared(camera.position) < 150 * 150;
    const lamp = t.pieces.some((p) => p.rows.some(dark));
    for (const p of t.pieces) {
      if (seen && flying.size < FLY_MAX) fly(t, p, x, z, v);
      else rest(p, flat(t, p, dirOf(x, z)));
    }
    if (seen) {
      const loud = THREE.MathUtils.clamp(0.35 + v / 25, 0.35, 1);
      _w.set(x, 0.35, z).multiplyScalar(Math.min(8, 1.5 + v * 0.5));
      if (!cls.thru) fx.particles({ n: cls.surface === 'metal' ? 6 : 18, p: s.c, v: _w, spread: 2.5, jitter: 0.4, tile, color: colour, size: [0.06, 0.05], life: [0.8, 1.6], gravity: 1, drag: 0.4, spin: 10, hold: true });
      if (cls.surface === 'brick' || cls.surface === 'concrete') fx.particles({ n: 10, p: s.c, v: _w, spread: 1.5, jitter: 0.6, tile: 1, color: colour, size: [0.5, 1.8], alpha: 0.35, life: [1.2, 2.4], drag: 1.6 });
      audio.play(sound, s.c, loud);
      if (cls.e > 2) audio.play('car_crash', s.c, loud * (cls.e > 50 ? 0.6 : 0.3));
      if (lamp) {
        const top = _c.set(t.x, t.y + t.h * 0.95, t.z).clone();
        fx.electric(top, UP, { power: 1, life: 0.8, size: 1.2 });
        audio.play('spark', top, 0.9);
        audio.play('glass_break', top, 0.6);
      }
    }
    renderer.shadowMap.needsUpdate = true;
  }

  /** Thing `id` lies now, felled in the direction `d` with `v` m/s. True when it stood before. */
  function down(id, d, v) {
    if (fell.has(id)) return false;
    fell.set(id, d);
    const t = byId.get(id), a = angleOf(d);
    if (t && !t.down) knock(t, Math.cos(a), Math.sin(a), v);
    wiresAt(id);
    return true;
  }
  /** Thing `id` stands again. */
  function up(id) {
    if (!fell.delete(id)) return;
    const t = byId.get(id);
    if (t) {
      t.down = false;
      for (const p of t.pieces) {
        endFlight(p);
        p.at0 = null;
        lies = true;
        for (const r of p.rows) { r.im.setMatrixAt(r.i, r.m0); r.im.instanceMatrix.needsUpdate = true; }
      }
      for (const door of t.doors) {
        door.broken = false;
        door.angle = door.target = t.open ? door.openAngle : 0;
        stand(door);
      }
      if (t.ref) enter(t);
    }
    wiresAt(id);
    renderer.shadowMap.needsUpdate = true;
  }

  // ---------------------------------------------------------------- what fells them
  const told = [];               // [id, direction, ...] for the server
  let toldV = 0;
  function tell(id, d, v) {
    told.push(id, d);
    toldV = Math.max(toldV, v);
  }
  let cars = null;
  // Each step: a car that this page simulates goes through what is weaker than its push; the rest is a wall in the physics.
  physics.beforeStep((dt) => {
    if (!cars) return;
    for (const C of cars.cars) {
      if (!C.body || !cars.isMine(C.c) || C.body.isSleeping()) continue;
      const v = C.body.linvel();
      let speed = Math.hypot(v.x, v.z);
      if (speed < CAR_MIN) continue;
      const p = C.body.translation(), r = C.body.rotation(), mass = C.body.mass();
      _v.set(1, 0, 0).applyQuaternion(_q.set(r.x, r.y, r.z, r.w));
      const l = Math.hypot(_v.x, _v.z);
      if (l < 0.3) continue;                  // it lies on its side
      const car = { x: p.x + v.x * dt * 1.5, z: p.z + v.z * dt * 1.5, ux: _v.x / l, uz: _v.z / l };
      const size = C.kind ? BTR : CAR;
      for (const t of near(car.x, car.z, size.z + 0.46)) {
        if (t.down) continue;
        for (const s of ready(t).solids) {
          if (s.c.y - s.half.y > p.y + size.y1 || s.c.y + s.half.y < p.y + size.y0) continue;
          const n = meet(car, s, size);
          const vn = n ? v.x * n.x + v.z * n.z : 0;
          if (vn < CAR_MIN) continue;
          const left = through(t.c, mass, vn);
          if (left === null) continue;
          speed = Math.hypot(v.x, v.z);
          v.x -= n.x * (vn - left);
          v.z -= n.z * (vn - left);
          C.body.setLinvel(v, true);
          const d = dirOf(v.x || n.x, v.z || n.z);
          if (down(t.id, d, speed)) tell(t.id, d, speed);
          break;
        }
      }
    }
  });
  const waits = [];              // blasts of other players: [time, place, radius]
  let clock = 0;
  function blastNow(p, radius) {
    for (const t of near(p.x, p.z, radius)) {
      if (t.down || fell.has(t.id)) continue;
      const reach = radius * CLASSES[t.c].blast;
      let best = Infinity;
      for (const s of ready(t).solids) {
        _v.copy(p).sub(s.c).applyQuaternion(_q.copy(s.q).invert());
        best = Math.min(best, Math.hypot(Math.max(0, Math.abs(_v.x) - s.half.x), Math.max(0, Math.abs(_v.y) - s.half.y), Math.max(0, Math.abs(_v.z) - s.half.z)));
      }
      if (best > reach) continue;
      const c = t.solids[0].c, d = dirOf(c.x - p.x, c.z - p.z);
      if (down(t.id, d, V_BLAST)) tell(t.id, d, V_BLAST);
    }
  }

  // the box of a solid on a ray: the distance, or null
  function hitSolid(o, d, max, s) {
    _q.copy(s.q).invert();
    _v.copy(o).sub(s.c).applyQuaternion(_q);
    _w.copy(d).applyQuaternion(_q);
    let t0 = 0, t1 = max;
    for (const k of ['x', 'y', 'z']) {
      const h = Math.max(s.half[k], 0.02);
      if (Math.abs(_w[k]) < 1e-9) { if (Math.abs(_v[k]) > h) return null; continue; }
      const a = (-h - _v[k]) / _w[k], b = (h - _v[k]) / _w[k];
      t0 = Math.max(t0, Math.min(a, b));
      t1 = Math.min(t1, Math.max(a, b));
    }
    return t0 <= t1 ? t0 : null;
  }

  return {
    doors,
    /** The geometry of leaf `k` of the `n` leaves of the gate part `src` (detail.js). */
    leaf: leafGeometry,
    addTile, removeTile,
    /** vehicles.js: the cars that fell things. */
    setCars(v) { cars = v; },
    /** The server (game.js): `onFell([[id, direction, ...], speed)`, `onGate(id, open)`. */
    onFell: null, onGate: null,

    // ---- gates (main.js)
    /** The meshes of the leaves that the segment can hit. */
    doorsOn(o, d, len, out) {
      for (const door of doors) {
        if (door.broken) continue;
        const t = THREE.MathUtils.clamp(_v.subVectors(door.at, o).dot(d), 0, len);
        if (_v.copy(o).addScaledVector(d, t).distanceToSquared(door.at) < door.reach * door.reach) out.push(...door.meshes);
      }
      return out;
    },
    /** The own player opens or closes the gate of the leaf `door`. */
    use(door) {
      const t = door.thing, open = t.open ? 0 : 1;
      this.setGate(t.id, open);
      this.onGate?.(t.id, open);
    },
    setGate(id, open) {
      gates.set(id, open);
      const t = byId.get(id);
      if (!t) return;
      t.open = open;
      for (const door of t.doors) if (!door.broken) door.target = open ? door.openAngle : 0;
    },
    /** The leaf turned (main.js `turnDoors`); `was` = its angle before. */
    turned(door, was) {
      stand(door);
      if (door.leaf !== 0) return;
      _c.copy(door.at).y += 0.8;
      const rest = door.angle === door.target, start = was === 0 || was === door.openAngle;
      if (start) audio.play('door_creak', _c, 0.8);
      else if (rest) audio.play(door.angle === 0 ? 'door_close' : 'door_open', _c, 0.5);
    },

    // ---- what fells them
    /** An explosion of the radius `radius` at `p`. `own` = this page tells the server what falls; else it waits for the page that does. */
    blast(p, radius, own) {
      if (own) blastNow(p, radius);
      else waits.push([clock + WITNESS[0] + Math.random() * (WITNESS[1] - WITNESS[0]), p.clone(), radius]);
    },
    /** What bullets fell, on the way `len` from `o` along `d` (they fly through it: wire, mesh, rails): [[id, damage that fells it], ...] into `out`. */
    thru(o, d, len, out) {
      wake(Math.min(o.x, o.x + d.x * len), Math.min(o.z, o.z + d.z * len), Math.max(o.x, o.x + d.x * len), Math.max(o.z, o.z + d.z * len));
      const seen = new Set();
      for (let s = 0; ; s += COL) {
        const at = Math.min(s, len);
        for (const t of cols.get(colKey(Math.floor((o.x + d.x * at) / COL), Math.floor((o.z + d.z * at) / COL))) ?? []) {
          if (seen.has(t) || t.down || out.some(([i]) => i === t.id)) continue;
          seen.add(t);
          const cls = CLASSES[t.c];
          if (cls.thru && ready(t).solids.some((b) => hitSolid(o, d, len, b) !== null)) out.push([t.id, cls.hp]);
        }
        if (at >= len) return out;
      }
    },
    /** The damage by bullets that fells thing `t`, 0 = none does. */
    strength: (t) => CLASSES[t.c].hp,

    // ---- the server (game.js)
    setServer({ fell: f = [], gate = [] }) {
      gates.clear();
      for (const [id, open] of gate) gates.set(id, open);
      for (const door of doors) {
        const t = door.thing;
        t.open = gates.get(t.id) ?? restOf(t.kind);
        if (t.down) continue;
        door.angle = door.target = t.open ? door.openAngle : 0;
        stand(door);
      }
      const lies = new Map();
      for (let k = 0; k < f.length; k += 2) lies.set(f[k], f[k + 1]);
      for (const id of [...fell.keys()]) if (!lies.has(id)) up(id);
      for (const [id, d] of lies) {
        if (fell.has(id)) continue;
        fell.set(id, d);
        const t = byId.get(id);
        if (t) layDown(t, d);
        wiresAt(id);
      }
      told.length = 0;
      renderer.shadowMap.needsUpdate = true;
    },
    fall(f, v) { for (let k = 0; k < f.length; k += 2) down(f[k], f[k + 1], v); },
    raise(ids) { for (const id of ids) up(id); },
    reset() { this.setServer({}); },

    /** The places of what flies (the shadows are drawn again there). */
    casters(out) { for (const p of flying) if (p.at) out.push(p.at); },
    update(dt) {
      clock += dt;
      for (let i = waits.length - 1; i >= 0; i--) if (waits[i][0] <= clock) { const [, p, r] = waits.splice(i, 1)[0]; blastNow(p, r); }
      for (const p of flying) {
        const v = p.body.linvel(), speed = Math.hypot(v.x, v.y, v.z);
        motionOf(p, p.W ??= new THREE.Matrix4());
        p.at = (p.at ?? new THREE.Vector3()).copy(_v);
        for (const im of p.meshes) { im.setMatrixAt(0, _m2.multiplyMatrices(p.W, im.userData.m0)); im.instanceMatrix.needsUpdate = true; }
        physics.ensureStatic(_v, Math.min(6, p.solid.half.y + 1));
        if (p.v - speed > 2) audio.play({ wood: 'hit_wood', metal: 'hit_metal' }[CLASSES[p.of.c].surface] ?? 'wall_debris', p.at, Math.min(1, (p.v - speed) / 6));
        p.v = speed;
        p.t += dt;
        const lost = _v.y < p.solid.c.y - 12;
        if (!lost && !p.body.isSleeping() && p.t < FLY_S) continue;
        // a post that leans on a wall, a panel that stands on its edge: it lies down with the others
        const W = lost ? flat(p.of, p, 0) : p.W;
        endFlight(p);
        rest(p, W);
        renderer.shadowMap.needsUpdate = true;
      }
      while (told.length) this.onFell?.(told.splice(0, LIST * 2), Math.min(40, Math.round(toldV)));
      toldV = 0;
      if (lies) flatten();
    },
    get: (id) => byId.get(id) ?? null,
    near: (x, z, r) => [...near(x, z, r)].filter((t) => Math.hypot(t.x - x, t.z - z) <= r),
    state: () => ({ things: byId.size, doors: doors.length, fell: fell.size, gates: gates.size, flying: flying.size, colliders: [...byId.values()].reduce((n, t) => n + (t.cols?.length ?? 0), 0) }),
  };
}
