import * as THREE from 'three';
import { setCell } from './destruction.js';
import { asset } from './assets.js';
import { t } from './i18n.js';

// Curtains at the windows of the four houses, as in Soviet flats of the 1970s and 1980s.
//
// A room window has a cornice above it, a white tulle (lace) next to the glass and 2 heavy drapes on the room side.
// A kitchen window has 2 short cotton curtains on a string over its lower half. The places come from
// `curtains` of k16_meta.json (blender/build_k16.py: `curtain_place`), in the frame of their house; house 20 uses the
// places of house 16 below its group. The fabrics are drawn by blender/build_curtains.py (public/curtains/).
//
// A curtain is one tulle, one pair of drapes or one pair of kitchen curtains. Its number is its identity for the
// server: house 16 first, then house 18, house 20, house 14; in a house the order of the meta; a room window has 2 numbers
// (the tulle, then the drapes). State 0 = closed (it covers the window), 1 = open (pushed aside).
//
// Draw cost: all the fabric of a house is in 2 batches (BatchedMesh). The heavy fabrics and the cornices use one
// material, the thin fabrics (tulle, kitchen) another one; each material reads its fabrics from one array texture.
// A panel is one instance with its own pleated geometry. An open panel is the same geometry, made narrow toward its
// fixed edge and deeper: the folds get denser. Only a curtain that moves gets new matrices.

// A texture is `folds` folds wide and `height` m high (0 = the height of the panel). `fold` = the width of a fold of
// a closed panel (m), `amp` = half the depth of its folds, `deep` = the folds of an open panel are this much deeper,
// `z` = the distance of the cloth from the inner wall face, `bundle` = the width of an open panel as [part of its
// closed width, least, most] (the open tulle: see TULLE_SHOWS), `first` = its first layer in the array texture of
// its material.
const FABRIC = {
  tulle: { folds: 4, height: 0.8, fold: 0.2, amp: 0.01, deep: 2.6, z: 0.075, bundle: [0, 0, 0], first: 0, count: 3, thin: true },
  drape: { folds: 4, height: 0.6, fold: 0.18, amp: 0.014, deep: 2.8, z: 0.125, bundle: [0.2, 0.17, 0.3], first: 0, count: 7, thin: false },
  kitchen: { folds: 8, height: 0, fold: 0.09, amp: 0.008, deep: 2.4, z: 0.066, bundle: [0.2, 0.1, 0.16], first: 3, count: 3, thin: true },
};
const FILES = {
  thick: ['drape_1.jpg', 'drape_2.jpg', 'drape_3.jpg', 'drape_4.jpg', 'drape_5.jpg', 'drape_6.jpg', 'drape_7.jpg'],
  thin: ['tulle_1.png', 'tulle_2.png', 'tulle_3.png', 'kitchen_1.png', 'kitchen_2.png', 'kitchen_3.png'],
};
const HARDWARE = FILES.thick.length;     // the layer of the cornices and strings: white enamel (u < 0.5), brown wood
const SIZE = 512;                        // pixels of a fabric texture
const TIME = 0.5;                        // seconds to open or close
const DIFFERENT = 0.15;                  // part of the windows that are not in the usual state by day
const REACH_PAD = 0.03;                  // a curtain is this much wider for the aim (m)
const TULLE_SHOWS = 0.14;                // the open tulle is this much wider than the open drape in front of it (m)
const DRAPE_SHOWS = 0.13;                // an open drape covers this much of the opening: it shows in the facade (m)
const INTERIOR_ENV = 0.35;               // as the interior materials of the building (autumn.js)

// stable random numbers from a text (FNV-1a) and from a seed (mulberry32)
function hash(text) {
  let h = 2166136261;
  for (let i = 0; i < text.length; i++) h = Math.imul(h ^ text.charCodeAt(i), 16777619);
  return h >>> 0;
}
const chance = (text) => hash(text) / 4294967296;
function rng(seed) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = Math.imul(a ^ (a >>> 15), a | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

// ---------------------------------------------------------------- geometry
function finish(position, normal, uv, index, layer) {
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.BufferAttribute(position, 3));
  g.setAttribute('normal', new THREE.BufferAttribute(normal, 3));
  g.setAttribute('uv', new THREE.BufferAttribute(uv, 2));
  g.setAttribute('k16fab', new THREE.BufferAttribute(new Float32Array(position.length / 3).fill(layer), 1));
  g.setIndex(new THREE.BufferAttribute(index, 1));
  return g;
}

/**
 * A pleated panel: x from its fixed edge (0) to `side` * width, y from 0 to height, z from 0 (toward the wall) into
 * the room. The crest of a fold is at 1/4 of its width, as the fold shading of the texture. The folds differ in
 * width, and they are deeper at the lower edge. A fold of a heavy fabric has 4 quads and the normals of a wave. A
 * fold of a thin fabric has 2 quads, from crest to valley, and flat normals: its folds show by the texture.
 */
function panelGeometry(kind, width, height, side, layer, random) {
  const f = FABRIC[kind];
  const n = Math.max(2, Math.round(width / f.fold));
  const seg = f.thin ? 2 : 4, start = f.thin ? 0.25 : 0;
  const widths = Array.from({ length: n }, () => 0.75 + 0.5 * random());
  const scale = width / widths.reduce((a, b) => a + b, 0);
  const cols = seg * n + 1;
  const position = new Float32Array(cols * 6), normal = new Float32Array(cols * 6), uv = new Float32Array(cols * 4);
  const index = new Uint16Array(n * seg * 6);
  const vTop = f.height ? 0 : 1, vLow = f.height ? -height / f.height : 0;
  let x = 0;
  for (let k = 0; k < cols; k++) {
    const fold = Math.min(n - 1, Math.floor(k / seg)), q = k - fold * seg;
    // at the border of two folds the slope is the mean of the two
    const w = (q === 0 && fold > 0 ? (widths[fold] + widths[fold - 1]) / 2 : widths[fold]) * scale;
    if (k > 0) x += widths[Math.min(n - 1, Math.floor((k - 1) / seg))] * scale / seg;
    const turn = 2 * Math.PI * (start + k / seg);
    for (let row = 0; row < 2; row++) {
      const amp = f.amp * (row ? 1.25 : 0.8), o = (k * 2 + row) * 3;
      position[o] = side * x;
      position[o + 1] = row ? 0 : height;
      position[o + 2] = amp * (1 + Math.sin(turn));
      const slope = f.thin ? 0 : side * amp * Math.cos(turn) * 2 * Math.PI / w, len = Math.hypot(slope, 1);
      normal[o] = -slope / len;
      normal[o + 2] = 1 / len;
      uv[(k * 2 + row) * 2] = (start + k / seg) / f.folds;
      uv[(k * 2 + row) * 2 + 1] = row ? vLow : vTop;
    }
    if (k === cols - 1) break;
    // counter-clockwise for a person in the room
    const a = k * 2, b = a + 1, d = a + 3, e = a + 2;
    index.set(side > 0 ? [b, d, e, b, e, a] : [b, e, d, b, a, e], k * 6);
  }
  return finish(position, normal, uv, index, f.first + layer);
}

const BOX_FACES = [[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1]];
/** A box of one colour of the hardware layer (`u`: 0.25 = white enamel, 0.75 = brown wood). */
function boxGeometry(x0, x1, y0, y1, z0, z1, u) {
  const position = new Float32Array(72), normal = new Float32Array(72), uv = new Float32Array(48), index = new Uint16Array(36);
  const lo = [x0, y0, z0], hi = [x1, y1, z1];
  BOX_FACES.forEach((n, f) => {
    const a = n.findIndex((v) => v !== 0), b = (a + 1) % 3, c = (a + 2) % 3;
    for (let k = 0; k < 4; k++) {
      const o = (f * 4 + k) * 3;
      position[o + a] = n[a] > 0 ? hi[a] : lo[a];
      // (b, c) go round counter-clockwise for the face +a, the other way for the face -a
      const sb = k === 1 || k === 2, sc = k >= 2;
      position[o + b] = (n[a] > 0 ? sb : !sb) ? hi[b] : lo[b];
      position[o + c] = sc ? hi[c] : lo[c];
      normal[o + a] = n[a];
      uv[(f * 4 + k) * 2] = u;
      uv[(f * 4 + k) * 2 + 1] = 0.5;
    }
    index.set([f * 4, f * 4 + 1, f * 4 + 2, f * 4, f * 4 + 2, f * 4 + 3], f * 6);
  });
  return finish(position, normal, uv, index, HARDWARE);
}

// ---------------------------------------------------------------- textures and materials
function arrayTexture(layers, fill, anisotropy) {
  const data = new Uint8Array(SIZE * SIZE * 4 * layers);
  for (let i = 0; i < data.length; i += 4) data.set(fill, i);
  const t = new THREE.DataArrayTexture(data, SIZE, SIZE, layers);
  t.format = THREE.RGBAFormat;
  t.type = THREE.UnsignedByteType;
  t.colorSpace = THREE.SRGBColorSpace;
  t.wrapS = t.wrapT = THREE.RepeatWrapping;
  t.magFilter = THREE.LinearFilter;
  t.minFilter = THREE.LinearMipmapLinearFilter;
  t.generateMipmaps = true;
  t.anisotropy = anisotropy;
  t.needsUpdate = true;
  return t;
}

// The files of a material into the layers of its texture; the first row of the data is the lower edge (v = 0).
async function loadLayers(texture, files) {
  const canvas = document.createElement('canvas');
  canvas.width = canvas.height = SIZE;
  const ctx = canvas.getContext('2d', { willReadFrequently: true });
  const images = await Promise.all(files.map(async (name) => createImageBitmap(await (await fetch(asset(`curtains/${name}`))).blob())));
  const data = texture.image.data, row = SIZE * 4;
  images.forEach((image, layer) => {
    ctx.clearRect(0, 0, SIZE, SIZE);
    ctx.drawImage(image, 0, 0, SIZE, SIZE);
    const px = ctx.getImageData(0, 0, SIZE, SIZE).data;
    for (let y = 0; y < SIZE; y++) data.set(px.subarray((SIZE - 1 - y) * row, (SIZE - y) * row), layer * SIZE * row + y * row);
    image.close();
  });
  texture.needsUpdate = true;
}

const VERTEX_HEAD = /* glsl */ `
attribute float k16fab;
varying vec3 vK16cUv;
`;
const FRAGMENT_HEAD = /* glsl */ `
uniform highp sampler2DArray k16cFab;
varying vec3 vK16cUv;
`;
// A thin cloth lets the light through: a lamp in the room lights the tulle for a person in the street, and the sun
// lights it for a person in the room. The shadow test of each light stays as it is.
const THIN_LIGHT = ['float dotNL = saturate( dot( geometryNormal, directLight.direction ) );',
  'float dotNL = dot( geometryNormal, directLight.direction );\n\tdotNL = dotNL < 0.0 ? -0.75 * dotNL : dotNL;'];

/**
 * @param {object} o
 * @param {THREE.WebGLRenderer} o.renderer
 * @param {object} o.meta          k16_meta.json (`curtains`, `houses`)
 * @param {object[]} o.houses      houses.js
 * @param {object} o.destruction   destruction.js: wall holes (`patch`, `house(h)`: `cellAt`, the shadow materials)
 * @param {object} o.world         `sdf(x, y, z)`: the distance to the nearest wall hole (game point)
 * @param {object} o.lights        lights.js: `patch(material)`
 * @param {object} o.glass         glass.js: `firstPane(origin, direction, max)`
 * @param {object} o.audio         audio.js: `play(name, at)`
 */
export function setupCurtains({ renderer, meta, houses, destruction, world, lights, glass, audio }) {
  const places = meta.curtains ?? [];
  const counts = houses.map((_, h) => meta.houses[h].curtains ?? 0);
  const first = counts.map((_, h) => counts.slice(0, h).reduce((a, b) => a + b, 0));      // first number of each house

  // The wall holes of a house (destruction.js). `destruction.house(h)` is the instance of house `h`. A curtain is
  // decoration of its cell (code 1000 + cell): each face is cut by a hole. The point is in the frame of the house
  // (x, height, z).
  const cellCode = (h, x, y, z) => 1000 + destruction.house(h).cellAt(x, y, z);

  // ---------------------------------------------------------------- materials: one thick and one thin for each house
  const anisotropy = Math.min(8, renderer.capabilities.getMaxAnisotropy());
  const textures = {
    thick: arrayTexture(FILES.thick.length + 1, [150, 120, 80, 255], anisotropy),
    thin: arrayTexture(FILES.thin.length, [240, 238, 230, 190], anisotropy),
  };
  {
    // the hardware layer: white enamel and brown wood
    const data = textures.thick.image.data, o = HARDWARE * SIZE * SIZE * 4;
    for (let i = 0; i < SIZE * SIZE; i++) data.set(i % SIZE < SIZE / 2 ? [226, 221, 206, 255] : [92, 61, 37, 255], o + i * 4);
  }
  let loaded = false;
  Promise.all([loadLayers(textures.thick, FILES.thick), loadLayers(textures.thin, FILES.thin)])
    .then(() => { loaded = true; })
    .catch((e) => console.error('curtain textures', e));

  function material(h, thin) {
    const m = new THREE.MeshStandardMaterial({
      name: thin ? 'k16_curtain_thin' : 'k16_curtain_thick', roughness: thin ? 0.9 : 0.96, metalness: 0, side: THREE.DoubleSide,
      transparent: thin, alphaTest: thin ? 0.04 : 0, envMapIntensity: INTERIOR_ENV,
    });
    m.userData.house = h;       // destruction.js and lights.js patch a material for its house
    const fab = { value: thin ? textures.thin : textures.thick };
    m.onBeforeCompile = (shader) => {
      shader.uniforms.k16cFab = fab;
      shader.vertexShader = VERTEX_HEAD + shader.vertexShader.replace('#include <uv_vertex>', '#include <uv_vertex>\nvK16cUv = vec3(uv, k16fab);');
      shader.fragmentShader = FRAGMENT_HEAD + shader.fragmentShader.replace('#include <map_fragment>', 'diffuseColor *= texture(k16cFab, vK16cUv);\n#include <map_fragment>');
      if (thin) {
        shader.fragmentShader = shader.fragmentShader.replace('#include <lights_physical_pars_fragment>',
          THREE.ShaderChunk.lights_physical_pars_fragment.replace(THIN_LIGHT[0], THIN_LIGHT[1]));
      }
    };
    m.customProgramCacheKey = () => (thin ? 'k16c-thin' : 'k16c-thick');
    destruction.patch(m);       // cut by wall holes
    lights.patch(m);            // the light of the lamps; no weather patch: a curtain is never wet
    return m;
  }

  // ---------------------------------------------------------------- flats: one drape, one tulle, one kitchen fabric
  // Each flat takes the first fabric of its own random order that no neighbour flat has. Neighbours: the flats on the
  // same floor with a common wall (their rooms are not more than 0.4 m apart), and for the drapes also the flats
  // above and below (their rooms overlap by 1 m).
  function chooseFabrics(house, list) {
    const levels = { 16: meta.levels, 18: meta.k18.levels, 14: meta.k14.levels }[house.plan];
    const flats = new Map();
    for (const p of list) {
      if (flats.has(p.apt)) continue;
      flats.set(p.apt, { apt: p.apt, floor: +p.lvl.slice(1), rooms: levels[p.lvl].rooms.filter((r) => r.apt === p.apt), fabric: {}, wood: chance(`${house.key}/${p.apt}/wood`) < 0.45 });
    }
    const all = [...flats.values()].sort((a, b) => (a.apt < b.apt ? -1 : 1));
    const near = (a, b, pad) => a.rooms.some((r) => b.rooms.some((q) => r.X0 - pad < q.X1 && q.X0 - pad < r.X1 && r.Y0 - pad < q.Y1 && q.Y0 - pad < r.Y1));
    for (const kind of ['drape', 'tulle', 'kitchen']) {
      const n = FABRIC[kind].count;
      all.forEach((f, at) => {
        const taken = new Set();
        for (let j = 0; j < at; j++) {
          const g = all[j];
          if (g.floor === f.floor ? near(f, g, 0.4) : kind === 'drape' && Math.abs(g.floor - f.floor) === 1 && near(f, g, -1)) taken.add(g.fabric[kind]);
        }
        const random = rng(hash(`${house.key}/${f.apt}/${kind}`));
        const order = Array.from({ length: n }, (_, i) => [random(), i]).sort((a, b) => a[0] - b[0]).map((e) => e[1]);
        f.fabric[kind] = order.find((i) => !taken.has(i)) ?? order[0];
      });
    }
    return flats;
  }

  // ---------------------------------------------------------------- curtains
  const curtains = new Array(first[first.length - 1] + counts[counts.length - 1]);
  const batches = [];
  const _m = new THREE.Matrix4();

  // A panel with the open part `e` (0 = closed .. 1 = open): narrow toward its fixed edge, deeper folds.
  function place(panel, e) {
    const sx = 1 + (panel.bundle / panel.width - 1) * e, sz = 1 + (panel.deep - 1) * e;
    const a = _m.copy(panel.base).elements;
    a[0] *= sx; a[1] *= sx; a[2] *= sx;
    a[8] *= sz; a[9] *= sz; a[10] *= sz;
    panel.batch.setMatrixAt(panel.id, _m);
    panel.now = panel.width * sx;
  }
  const ease = (t) => t * t * (3 - 2 * t);
  function show(c) {
    const e = ease(c.t);
    for (const p of c.panels) place(p, e);
  }

  houses.forEach((house, h) => {
    const source = houses.findIndex((x) => x.plan === house.plan);       // house 20 has the places of house 16
    const list = places.filter((p) => p.h === source);
    if (!list.length) return;
    const flats = chooseFabrics(house, list);
    const items = { thick: [], thin: [] };      // { geometry, panel, cell } of each instance
    const add = (thin, geometry, cell, panel = null) => {
      setCell({ geometry }, cell);
      items[thin ? 'thin' : 'thick'].push({ geometry, panel, cell });
    };
    house.group.updateWorldMatrix(true, false);
    list.forEach((p, n) => {
      const flat = flats.get(p.apt), key = `${house.key}/${n}`;
      const [floor, sill, head, ceil] = p.y;
      // the frame of the window: x along the wall (to the right for a person in the room), y up, z into the room
      const frame = new THREE.Matrix4().makeBasis(new THREE.Vector3(p.d[0], 0, p.d[1]), new THREE.Vector3(0, 1, 0), new THREE.Vector3(p.n[0], 0, p.n[1]))
        .setPosition(p.p[0], 0, p.p[2]);
      const game = new THREE.Matrix4().multiplyMatrices(house.group.matrixWorld, frame);
      const win = { h, place: p, game, inv: game.clone().invert(), floor };
      const cell = cellCode(h, p.p[0], (sill + head) / 2, p.p[2]);
      const random = rng(hash(key));
      const differs = chance(`${key}/state`) < DIFFERENT, variant = Math.floor(chance(`${key}/variant`) * 3);
      const number = first[h] + p.i;
      const curtain = (i, kind, def, y0, y1, z) => {
        const c = { i, h, kind, win, def, a: def, t: def, moving: false, panels: [], y0, y1, z, cast: !FABRIC[kind].thin, fabric: flat.fabric[kind],
          pos: new THREE.Vector3((p.c[1] - p.c[0]) / 2, (y0 + y1) / 2, z).applyMatrix4(game) };
        curtains[i] = c;
        return c;
      };
      // a panel from the fixed edge `x` to the side `side` (+1, -1), `width` wide when it is closed
      const panel = (c, x, side, width, layer) => {
        const f = FABRIC[c.kind];
        const pn = { x, side, width, now: width, deep: f.deep, bundle: Math.min(width, Math.max(f.bundle[1], Math.min(f.bundle[2], f.bundle[0] * width))),
          base: new THREE.Matrix4().makeTranslation(x, c.y0, f.z).premultiply(frame), batch: null, id: -1 };
        c.panels.push(pn);
        add(f.thin, panelGeometry(c.kind, width, c.y1 - c.y0, side, layer, random), cell, pn);
        return pn;
      };
      if (p.k === 'room') {
        const left = -p.c[0], right = p.c[1];
        const top = Math.min(ceil - 0.045, head + 0.2);
        const box = boxGeometry(left, right, top, top + 0.03, 0.04, 0.17, flat.wood ? 0.75 : 0.25);
        add(false, box.applyMatrix4(frame), cell);
        // the tulle goes to one side: away from a loggia door, else to a random side
        const tulle = curtain(number, 'tulle', differs && variant > 0 ? 1 : 0, floor + 0.035, top, FABRIC.tulle.z + FABRIC.tulle.amp);
        const toLeft = p.door ? p.door[0] + p.door[1] > 0 : chance(`${key}/side`) < 0.5;
        const net = panel(tulle, toLeft ? left + 0.015 : right - 0.015, toLeft ? 1 : -1, right - left - 0.03, flat.fabric.tulle);
        const drapes = curtain(number + 1, 'drape', differs && variant !== 1 ? 0 : 1, floor + 0.02, top, FABRIC.drape.z + FABRIC.drape.amp);
        const mid = (left + right) / 2;
        const halves = [panel(drapes, left, 1, mid + 0.02 - left, flat.fabric.drape), panel(drapes, right, -1, right - mid + 0.02, flat.fabric.drape)];
        // an open drape reaches into the opening; the open tulle shows beside it: a player can aim at it
        halves.forEach((half, side) => { half.bundle = Math.min(half.width * 0.45, Math.max(half.bundle, p.c[side] - p.w / 2 + DRAPE_SHOWS)); });
        net.bundle = Math.min(net.width, halves[toLeft ? 0 : 1].bundle + TULLE_SHOWS);
      } else {
        // the kitchen: a string at the middle of the window, 2 short curtains below it
        const left = -Math.min(p.c[0], p.w / 2 + 0.07), right = Math.min(p.c[1], p.w / 2 + 0.07);
        const top = sill + 0.7, z = FABRIC.kitchen.z + FABRIC.kitchen.amp;
        add(false, boxGeometry(left - 0.01, right + 0.01, top - 0.012, top - 0.005, z - 0.004, z + 0.003, 0.25).applyMatrix4(frame), cell);
        const pair = curtain(number, 'kitchen', differs ? 1 : 0, sill - 0.06, top, z);
        const mid = (left + right) / 2;
        panel(pair, left, 1, mid + 0.015 - left, flat.fabric.kitchen);
        panel(pair, right, -1, right - mid + 0.015, flat.fabric.kitchen);
      }
    });
    for (const thin of [false, true]) {
      const set = items[thin ? 'thin' : 'thick'];
      let vertices = 0, indices = 0;
      for (const { geometry } of set) {
        vertices += geometry.attributes.position.count;
        indices += geometry.index.count;
      }
      const batch = new THREE.BatchedMesh(set.length, vertices, indices, material(h, thin));
      batch.name = `curtains__${house.key}_${thin ? 'thin' : 'thick'}`;
      batch.userData.k16static = true;       // shadows.js: `shadowMap.needsUpdate` while a curtain moves
      const cells = batch.userData.cells = new Int16Array(set.length);      // occlusion.js: the occluder of each instance
      for (const { geometry, panel, cell } of set) {
        const id = batch.addInstance(batch.addGeometry(geometry));
        cells[id] = cell < 0 ? -1 : cell % 1000;
        if (panel) Object.assign(panel, { batch, id });
        else batch.setMatrixAt(id, _m.identity());
        geometry.dispose();
      }
      // the heavy fabrics cast the shadow of the sun and of the lamps: a closed drape makes the room dark. The tulle
      // does not. A thin cloth writes its depth: the glass and the smoke behind it are not drawn over it.
      batch.castShadow = !thin;
      batch.receiveShadow = true;
      batch.sortObjects = thin;
      batch.renderOrder = thin ? 1 : 0;
      const w = destruction.house(h);
      batch.customDepthMaterial = w.depthMaterial;
      batch.customDistanceMaterial = w.distanceMaterial;
      house.group.add(batch);
      batches.push(batch);
    }
  });
  for (const c of curtains) show(c);

  // ---------------------------------------------------------------- state
  const moving = [];
  function move(c, a, instant) {
    c.a = a ? 1 : 0;
    if (instant) {
      c.t = c.a;
      show(c);
      if (c.cast) renderer.shadowMap.needsUpdate = true;
    } else if (!c.moving && c.t !== c.a) {
      c.moving = true;
      moving.push(c);
      audio.play('cloth', c.pos);
    }
  }
  function update(dt) {
    for (let k = moving.length - 1; k >= 0; k--) {
      const c = moving[k];
      const step = dt / TIME;
      c.t = Math.abs(c.a - c.t) <= step ? c.a : c.t + Math.sign(c.a - c.t) * step;
      show(c);
      if (c.cast) renderer.shadowMap.needsUpdate = true;
      if (c.t === c.a) {
        c.moving = false;
        moving.splice(k, 1);
      }
    }
  }
  /** The curtains of house `h` as on a new day: tulle closed, drapes open, kitchen closed, some windows differ. */
  function rebuild(h) {
    for (let i = first[h]; i < first[h] + counts[h]; i++) move(curtains[i], curtains[i].def, true);
  }

  // ---------------------------------------------------------------- aim
  let near = [];
  const nearAt = new THREE.Vector3(Infinity, 0, 0);
  const _o = new THREE.Vector3(), _d = new THREE.Vector3(), _p = new THREE.Vector3();
  const _aim = { i: -1, dist: 0, kind: '', open: false, hint: '' };
  /**
   * The curtain on the ray, not farther than `reach`: { i, dist, kind, open, hint } (reused) or null. The ray must
   * come from the room side of the curtain: the frame of a window has no collision, a ray from the street goes
   * through it. A curtain in a wall hole, in a house that falls or behind a whole pane is not found.
   */
  function aim(ray, reach) {
    if (ray.origin.distanceToSquared(nearAt) > 1) {
      nearAt.copy(ray.origin);
      near = curtains.filter((c) => c.pos.distanceToSquared(nearAt) < 49);
    }
    let best = null, dist = reach;
    for (const c of near) {
      const w = c.win;
      _d.copy(ray.direction).transformDirection(w.inv);
      if (_d.z > -1e-4) continue;
      _o.copy(ray.origin).applyMatrix4(w.inv);
      const t = (c.z - _o.z) / _d.z;
      if (t <= 0 || t >= dist) continue;
      const x = _o.x + _d.x * t, y = _o.y + _d.y * t;
      if (y < c.y0 || y > c.y1) continue;
      let on = false;
      for (const p of c.panels) {
        const u = (x - p.x) * p.side;
        if (u > -REACH_PAD && u < p.now + REACH_PAD) on = true;
      }
      if (!on) continue;
      _p.copy(ray.origin).addScaledVector(ray.direction, t);
      if (world.sdf(_p.x, _p.y, _p.z) < 0.05) continue;
      best = c;
      dist = t;
    }
    if (!best || glass.firstPane(ray.origin, ray.direction, dist)) return null;
    _aim.i = best.i;
    _aim.dist = dist;
    _aim.kind = best.kind;
    _aim.open = best.a === 1;
    _aim.hint = t(`curtain.${best.kind}.${best.a ? 'close' : 'open'}`);
    return _aim;
  }

  // The point of a curtain to aim at: the middle of its cloth at the height of the eye; when it is open, the middle
  // of its first panel (of the part of the tulle that shows beside the drape).
  function target(c, out) {
    const p = c.panels[0];
    const x = !c.a ? (c.win.place.c[1] - c.win.place.c[0]) / 2 : p.x + p.side * (c.kind === 'tulle' ? p.bundle - TULLE_SHOWS / 2 : p.bundle / 2);
    return out.set(x, Math.min(c.y1 - 0.1, Math.max(c.y0 + 0.1, c.win.floor + 1.5)), c.z).applyMatrix4(c.win.game);
  }

  return {
    batches,
    count: curtains.length,
    /** The curtains that move now (`pos` = a game point of the curtain, `cast` = a drape: light does not go through it). */
    moving,
    aim,
    update,
    rebuild,
    /** The own player uses curtain `i`: returns its new state (0 = closed, 1 = open). */
    toggle(i) {
      const c = curtains[i];
      move(c, c.a ? 0 : 1, false);
      return c.a;
    },
    /** Curtain `i` from the server or from a test: `a` 0 = closed, 1 = open. */
    set(i, a, instant = false) {
      if (curtains[i]) move(curtains[i], a, instant);
    },
    /** `welcome`: all curtains as on a new day, then the list [[i, a], …] of the server. */
    setServer(list) {
      for (const c of curtains) move(c, c.def, true);
      for (const [i, a] of list) if (curtains[i]) move(curtains[i], a, true);
    },
    /** The game point to aim at for curtain `i`. */
    at: (i) => target(curtains[i], new THREE.Vector3()),
    /**
     * The windows of the rooms and the kitchens (one for each drape or pair of kitchen curtains): `at` = the game
     * point of the middle of the opening, `n` = the unit normal into the room, `kitchen`, `h` = the house.
     */
    windows: () => curtains.filter((c) => c && c.kind !== 'tulle').map((c) => {
      const p = c.win.place;
      return {
        h: c.h, kitchen: c.kind === 'kitchen',
        at: new THREE.Vector3((p.c[1] - p.c[0]) / 2, (p.y[1] + p.y[2]) / 2, 0).applyMatrix4(c.win.game),
        n: new THREE.Vector3(0, 0, 1).transformDirection(c.win.game),
      };
    }),
    /**
     * Curtain `i` for a test: its house, kind, flat, room, fabric (the number of its texture, from 0) and state (`a`,
     * `def` = its state on a new day, `t` = the open part now, `width` = the widths of its panels now), the point
     * `at`, a place `stand` 1.2 m in front of it (x, feet, z) with the `yaw` and `pitch` of a player who looks at
     * `at` from there.
     */
    info(i) {
      const c = curtains[i], p = c.win.place;
      const at = target(c, new THREE.Vector3());
      const n = new THREE.Vector3(0, 0, 1).transformDirection(c.win.game);
      // the floor of the room as a game height: `floor` is a height in the frame of the house (house 20 stands higher)
      const feet = new THREE.Vector3(0, c.win.floor, 0).applyMatrix4(c.win.game).y;
      return {
        i, h: c.h, kind: c.kind, apt: p.apt, room: p.room, lvl: p.lvl, fabric: c.fabric, a: c.a, def: c.def, t: c.t, width: c.panels.map((q) => +q.now.toFixed(3)),
        at: at.toArray(), stand: [at.x + n.x * 1.2, feet, at.z + n.z * 1.2], yaw: Math.atan2(n.x, n.z), pitch: Math.atan2(at.y - feet - 1.65, 1.2),
      };
    },
    /** Counts for each house, the open curtains, the curtains that move now. */
    state() {
      const per = houses.map((house, h) => {
        const own = curtains.slice(first[h], first[h] + counts[h]);
        const of = (kind) => own.filter((c) => c.kind === kind).length;
        return { house: house.key, first: first[h], curtains: own.length, tulle: of('tulle'), drape: of('drape'), kitchen: of('kitchen'), open: own.filter((c) => c.a).length, differ: own.filter((c) => c.a !== c.def).length };
      });
      return { count: curtains.length, houses: per, open: curtains.filter((c) => c.a).map((c) => c.i), moving: moving.length, textures: loaded, batches: batches.length };
    },
  };
}
