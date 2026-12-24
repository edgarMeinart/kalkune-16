import * as THREE from 'three';

// The marks of the tyres on the ground (vehicles.js calls `roll` for each wheel in each frame). One mesh for all cars: a
// ring of quads, the oldest is used again. A mark is rubber on a hard ground (a wheel that brakes hard, slides sideways,
// is locked by the handbrake or spins at the start), a print in soft ground (each wheel that rolls), and the earth that a
// wheel carries from there onto the road. The numbers are pure functions of the state of the wheel (`markOf`).

const QUADS = 8192;
const STEP = 0.22;                    // m of one quad; shorter where the wheel turns
const LIFE = 180, FADE = 40;          // s
const LIFT = 0.006;                   // m over the ground; the polygon offset does the rest
const EARTH_WAY = 28;                 // m on a hard ground until a wheel has lost its earth
const SOFT = new Set(['grass']);
const NO_MARK = new Set(['tile', 'metal', 'soft']);      // floors of rooms: a car leaves no print there

const smooth = (a, b, x) => { const t = Math.min(1, Math.max(0, (x - a) / (b - a))); return t * t * (3 - 2 * t); };

/**
 * How strong the mark of one wheel is.
 * @param {object} w
 * @param {string} w.surface   the surface class of the ground (fx.js SURFACES)
 * @param {number} w.speed     m/s of the wheel over the ground
 * @param {number} w.side      m/s of it across the wheel
 * @param {number} w.brake     m/s²: how fast the car gets slower with the brake on, 0 without the brake
 * @param {boolean} w.locked   the handbrake holds the wheel
 * @param {boolean} w.spin     the engine turns the wheel faster than the car moves
 * @param {boolean} w.flat     the tyre is flat
 * @param {number} w.earth     0..1: the earth on the tyre
 * @param {number} w.wet       0..1: the wetness of the ground
 * @returns {{ rubber: number, earth: number }} 0..1 each
 */
export function markOf({ surface, speed, side, brake, locked, spin, flat, earth, wet }) {
  if (NO_MARK.has(surface)) return { rubber: 0, earth: 0 };
  let slide = smooth(1.2, 4, Math.abs(side));
  if (speed > 1) slide = Math.max(slide, 0.9 * smooth(5, 8.5, brake), locked ? smooth(1, 4, speed) : 0);
  if (spin) slide = Math.max(slide, 0.8);
  if (SOFT.has(surface)) return { rubber: 0, earth: speed > 0.3 || spin ? 0.35 + 0.65 * slide : 0 };
  if (flat && speed > 0.5) slide = Math.max(slide, 0.3);
  return { rubber: slide * (1 - 0.55 * wet), earth: speed > 0.3 ? 0.55 * earth : 0 };
}

// the tread: 4 ribs with cross grooves, uneven along the way; white, the colour is in the vertices
function treadTexture() {
  const w = 32, h = 128, px = new Uint8Array(w * h * 4);
  let seed = 7;
  const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
  const row = Array.from({ length: h }, () => 0.75 + 0.25 * rnd());
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
    const u = (x + 0.5) / w, edge = Math.min(u, 1 - u) * w;
    const groove = [0.25, 0.5, 0.75].some((g) => Math.abs(u - g) < 0.03) ? 0.45 : 1;
    const lug = (y + (u < 0.5 ? x : w - x)) % 16 < 3 ? 0.7 : 1;
    const a = Math.min(1, edge / 2.5) * groove * lug * row[y] * (0.8 + 0.2 * rnd());
    px.set([255, 255, 255, Math.round(255 * a)], 4 * (y * w + x));
  }
  const t = new THREE.DataTexture(px, w, h);
  t.wrapT = THREE.RepeatWrapping;
  t.magFilter = THREE.LinearFilter;
  t.minFilter = THREE.LinearMipmapLinearFilter;
  t.generateMipmaps = true;
  t.anisotropy = 8;
  t.needsUpdate = true;
  return t;
}

const RUBBER = [0.012, 0.012, 0.013], EARTH = [0.055, 0.038, 0.023];
const _v = new THREE.Vector3(), _across = new THREE.Vector3(), _n = new THREE.Vector3(), _ray = new THREE.Ray();
const DOWN = new THREE.Vector3(0, -1, 0);

/**
 * @param {object} o
 * @param {THREE.Scene} o.scene
 * @param {object} o.world    destruction.world: rayDistance
 * @param {object} o.lights   lights.js: `patch(material)` adds the light of the lamps
 * @param {(ground: THREE.Vector3) => number} o.waterOver   the depth of the water over a point
 */
export function createTracks({ scene, world, lights, waterOver }) {
  const geo = new THREE.BufferGeometry();
  const attr = (name, size) => {
    const a = new THREE.BufferAttribute(new Float32Array(QUADS * 4 * size), size).setUsage(THREE.DynamicDrawUsage);
    geo.setAttribute(name, a);
    return a;
  };
  const pos = attr('position', 3), nor = attr('normal', 3), uv = attr('uv', 2), col = attr('color', 4), born = attr('aBorn', 1);
  const idx = new Uint16Array(QUADS * 6);
  for (let q = 0; q < QUADS; q++) idx.set([0, 1, 2, 2, 1, 3].map((k) => 4 * q + k), 6 * q);
  geo.setIndex(new THREE.BufferAttribute(idx, 1));
  const time = { value: 0 };
  const mat = new THREE.MeshStandardMaterial({
    name: 'k16_tracks', map: treadTexture(), vertexColors: true, transparent: true, depthWrite: false, roughness: 0.8,
    polygonOffset: true, polygonOffsetFactor: -3, polygonOffsetUnits: -3,
  });
  mat.onBeforeCompile = (shader) => {
    shader.uniforms.k16TrackT = time;
    shader.vertexShader = 'attribute float aBorn;\nuniform float k16TrackT;\n' + shader.vertexShader
      .replace('#include <color_vertex>', `#include <color_vertex>\nvColor.a *= clamp((${LIFE.toFixed(1)} - (k16TrackT - aBorn)) / ${FADE.toFixed(1)}, 0.0, 1.0);`);
  };
  mat.customProgramCacheKey = () => 'k16tracks';
  lights.patch(mat);
  const mesh = new THREE.Mesh(geo, mat);
  mesh.name = 'tyre_marks';
  mesh.frustumCulled = false;
  mesh.receiveShadow = true;
  mesh.renderOrder = 1;
  mesh.matrixAutoUpdate = false;
  mesh.visible = false;
  geo.setDrawRange(0, 0);
  scene.add(mesh);

  let next = 0, used = 0, last = -Infinity;      // `last` = when the newest quad was made
  let from = QUADS, to = -1;                     // the quads that changed in this frame
  let sentFrom = QUADS, sentTo = -1;             // the range that three.js has to upload (it empties `updateRanges` then)

  function quad(a, b) {
    const q = next;
    next = (next + 1) % QUADS;
    used = Math.max(used, q + 1);
    [a.l, a.r, b.l, b.r].forEach((p, k) => p.toArray(pos.array, 12 * q + 3 * k));
    [a, a, b, b].forEach((e, k) => {
      e.n.toArray(nor.array, 12 * q + 3 * k);
      col.array.set(e.c, 16 * q + 4 * k);
      uv.array[8 * q + 2 * k] = k % 2;
      uv.array[8 * q + 2 * k + 1] = e.way / 0.6;
      born.array[4 * q + k] = time.value;
    });
    from = Math.min(from, q);
    to = Math.max(to, q);
    last = time.value;
  }

  return {
    /** The memory of one wheel for `roll`. */
    wheel: () => ({ at: null, dir: new THREE.Vector3(), end: null, way: 0, earth: 0 }),
    /**
     * One wheel in one frame. `W` = its memory, `hub` = the middle of the wheel (world), `dir` = the way it moves (unit),
     * `state` = the fields of `markOf` without the surface and the earth, `radius` and `width` of the tyre (m).
     */
    roll(W, hub, dir, state, radius, width) {
      if (state.speed < 0.3 && !state.spin) { W.end = null; return; }
      let step = 0;
      if (W.at) {
        step = W.at.distanceTo(hub);
        if (step < STEP && !(step > 0.08 && dir.dot(W.dir) < 0.985)) return;
        if (step > 2.5) { W.end = null; step = 0; }           // the car was put at another place
      }
      W.at = (W.at ?? new THREE.Vector3()).copy(hub);
      W.dir.copy(dir);
      W.way += step;
      _ray.origin.copy(hub);
      _ray.direction.copy(DOWN);
      const hit = { tri: null }, dist = world.rayDistance(_ray, radius + 0.12, _n, hit);
      if (!hit.tri || _n.y < 0.6) { W.end = null; return; }      // in the air
      const surface = hit.tri.surface ?? 'asphalt';
      const ground = _v.copy(hub).addScaledVector(DOWN, dist);
      if (waterOver(ground) > 0.03) { W.end = null; W.earth = 0; return; }
      W.earth = SOFT.has(surface) ? Math.min(1, W.earth + step / 3) : Math.max(0, W.earth - step / EARTH_WAY);
      const m = markOf({ ...state, surface, earth: W.earth });
      const a = 1 - (1 - 0.95 * m.rubber) * (1 - 0.7 * m.earth);
      if (a < 0.03) { W.end = null; return; }
      _across.crossVectors(dir, _n).normalize().multiplyScalar(width / 2);
      ground.addScaledVector(_n, LIFT);
      const k = m.earth * 0.7 / (m.rubber * 0.95 + m.earth * 0.7);
      const e = {
        n: _n.clone(), way: W.way, l: ground.clone().sub(_across), r: ground.clone().add(_across),
        c: [0, 1, 2].map((i) => RUBBER[i] + (EARTH[i] - RUBBER[i]) * k).concat(W.end ? a : 0),      // a mark begins thin
      };
      if (W.end) quad(W.end, e);
      W.end = e;
    },
    /** The ground in the circle is gone (a crater): its marks too. */
    cut(x, z, r) {
      for (let q = 0; q < used; q++) {
        if (Math.hypot(pos.array[12 * q] - x, pos.array[12 * q + 2] - z) > r) continue;
        pos.array.fill(0, 12 * q, 12 * q + 12);
        from = Math.min(from, q);
        to = Math.max(to, q);
      }
    },
    clear() {
      next = used = 0;
      last = -Infinity;
    },
    /** Once a frame, after all wheels. */
    update(dt) {
      time.value += dt;
      if (to >= from) {
        if (pos.updateRanges.length) { from = Math.min(from, sentFrom); to = Math.max(to, sentTo); }
        sentFrom = from;
        sentTo = to;
        for (const a of [pos, nor, uv, col, born]) {
          const n = 4 * a.itemSize;
          a.clearUpdateRanges();
          a.addUpdateRange(from * n, (to - from + 1) * n);
          a.needsUpdate = true;
        }
        from = QUADS;
        to = -1;
      }
      geo.setDrawRange(0, used * 6);
      mesh.visible = used > 0 && time.value - last < LIFE;
      if (!mesh.visible) next = used = 0;
    },
    state: () => ({ quads: used, next, visible: mesh.visible }),
    mesh,
  };
}
