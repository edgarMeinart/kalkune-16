import * as THREE from 'three';
import { NOISE_GLSL, WXU } from './autumn.js';
import { BOX16 } from './house20.js';
import { NOISE_GLSL as PCG_GLSL, rng } from './noise.js';
import { TERRAIN_GLSL } from './terrain.js';

// The grass round the camera: the lawns at the houses, the park, the fields of the territory.
//
// The blades are opaque geometry (3 triangles near, 1 far), in patches of 4 x 4 m that follow the camera. No alpha
// cards: a `discard` turns the early depth test off, and this game is limited by its fragment shaders. The vertex
// shader does all the work (place, shape, wind, colour, light, fog), the fragment shader writes one colour.
//
// Far from the camera there are fewer blades, each one wider, so the cover stays. A blade has a rank: it grows from
// the ground when the density at its place passes its rank. Thus no blade pops when its patch changes its level: the
// levels are nested subsets of one list of blades, and the ranks that a level leaves out have the height 0 there.
//
// Where grass grows comes from one small map (`bake`): the ground meshes seen from above, round the camera. It has the
// height of the ground, the density and the tallness. A blade takes the colour of the ground material, darker at its
// root: at the end of the range the grass goes into the ground texture without an edge.
//
// The grass has no effect on the game: no collision, no shadow of its own (it takes the shadow of the sun).

const SPAN = 160, TEXELS = 512;      // the map: metres and texels of a side
const MOVE = 12;                     // m: the camera this far from the middle of the map: a new map
const PATCH = 4;                     // m: the side of a patch
const BLADES = [1380, 460, 138];     // blades of a patch at each level (the first ones of the list)
const REACH = [6, 20, 48];           // m: the patches nearer than this have the level
const FULL = 3;                      // m: all blades of the list up to here
const CLUMPS = 48, CLUMP_R = 0.28;
// The ambient occlusion darkens thin blades much more than the ground round them (dark ticks on the lawn): with the
// option `ao` the blades are lighter by this factor near the camera and at the end of the range.
const LIFT_AO = [1.6, 1.15], LIFT = [1, 1];
const RING = Math.ceil(REACH[2] / PATCH) + 1, CELLS = (2 * RING + 1) ** 2;
const DENSITY = { k16_grass: 1, k16_town_grass: 1, k16_park_floor: 0.22, k16_sands_turf: 0.45 };      // the other ground materials: 0
const f = (v) => { const s = String(v); return /[.e]/.test(s) ? s : `${s}.0`; };
const CARS = 4;                      // the nearest cars press the grass down (else it stands in the cabin)
const PART = BLADES.map((n) => f(n / BLADES[0]));

const FIELD_VERTEX = /* glsl */ `
attribute vec3 color;      // the distance to the border of two ground materials (build_site.py, build_town.py)
uniform vec2 uCentre;
varying vec3 vP;
varying float vEdge, vLot;
void main() {
  vP = (modelMatrix * vec4(position, 1.0)).xyz;
  vEdge = color.r;
  vLot = (color.r - color.b) / max(color.r, 0.05);      // 1 on a garden lot (build_lake.py)
  gl_Position = vec4((vP.xz - uCentre) / ${f(SPAN / 2)}, -0.001 * vP.y, 1.0);      // the higher surface is nearer (the water)
}`;
const MOWN = 10;
const FIELD_FRAGMENT = /* glsl */ `
uniform float uDens, uBase, uCraters;
uniform vec4 uMowF[${MOWN}];      // the frame of a mown yard: x, z, cos, sin
uniform vec4 uMowB[${MOWN}];      // its rectangle in this frame
varying vec3 vP;
varying float vEdge, vLot;
${PCG_GLSL}
${TERRAIN_GLSL}
void main() {
  float d = 1e6;
  for (int i = 0; i < ${MOWN}; i++) {
    vec2 q = vP.xz - uMowF[i].xy;
    q = vec2(q.x * uMowF[i].z - q.y * uMowF[i].w, q.x * uMowF[i].w + q.y * uMowF[i].z);
    d = min(d, length(max(max(uMowB[i].xy - q, q - uMowB[i].zw), 0.0)));
  }
  float dens = uDens * smoothstep(0.1, 0.5, vEdge);
  if (uCraters > 0.5) { vec4 t = k16tAt(vP.xz); if (t.g > 0.02) dens = 0.0; }
  gl_FragColor = vec4(vP.y - uBase, dens, smoothstep(14.0, 24.0, d) * (1.0 - 0.8 * clamp(vLot, 0.0, 1.0)), 1.0);
}`;

const BLADE_VERTEX = /* glsl */ `
attribute vec4 aBlade;      // x, z in the patch, rank 0..1, turn 0..1
attribute vec4 aVert;       // side x taper, height 0..1, hash of the clump, hash of the blade
attribute vec2 aPatch;      // the corner of the patch
uniform highp sampler2D uField;
uniform vec3 uBake;         // the middle of the map (x, z) and its base height (y)
uniform vec3 uEye;
uniform vec2 uRight;
uniform float uPx;          // metres of a pixel at 1 m
uniform vec4 uCars[${CARS}];      // the cars near the camera: x, z, the direction of the nose (x, z)
uniform sampler2D uMap;
uniform vec3 uTint;
uniform sampler2D uK16Wx;
uniform vec4 uK16WxBox;
uniform vec2 uLift;         // the tone near and at the end of the range: against the ambient occlusion (LIFT_AO)
varying vec3 vCol;
${NOISE_GLSL}
VERTEX_LIGHT
// the part of the blades at the distance d: at the reach of a level it is the part that the next level has
float keep(float d) {
  return d < ${f(FULL)} ? 1.0 : d < ${f(REACH[0])} ? mix(1.0, ${PART[1]}, (d - ${f(FULL)}) / ${f(REACH[0] - FULL)})
    : d < ${f(REACH[1])} ? mix(${PART[1]}, ${PART[2]}, (d - ${f(REACH[0])}) / ${f(REACH[1] - REACH[0])})
    : max(0.0, mix(${PART[2]}, 0.0, (d - ${f(REACH[1])}) / ${f(REACH[2] - REACH[1])}));
}
void main() {
  vCol = vec3(0.0);
  gl_Position = vec4(2.0, 2.0, 2.0, 1.0);      // outside the view: no blade
  float h0 = k16hash(aPatch * 0.25);
  vec2 p = aBlade.xy - 2.0;                    // one of 8 symmetries: the patches do not repeat
  if (fract(h0 * 7.0) > 0.5) p.x = -p.x;
  if (fract(h0 * 13.0) > 0.5) p = p.yx;
  if (fract(h0 * 29.0) > 0.5) p.y = -p.y;
  vec2 xz = aPatch + 2.0 + p;
  vec4 g = textureLod(uField, (xz - uBake.xz) / ${f(SPAN)} + 0.5, 0.0);
  if (g.a < 0.9) return;
  g.rgb /= g.a;
  vec3 root = vec3(xz.x, uBake.y + g.r - 0.02, xz.y);
  float d = distance(root, uEye), k = keep(d), thin = k * g.g;
  float grow = clamp((thin - aBlade.z) / (0.25 * thin + 1e-4), 0.0, 1.0);
  if (grow <= 0.0) return;
  for (int i = 0; i < ${CARS}; i++) {
    vec2 q = xz - uCars[i].xy;
    if (abs(dot(q, uCars[i].zw)) < 2.1 && abs(q.x * uCars[i].w - q.y * uCars[i].z) < 0.9) return;
  }
  float t = aVert.y, clump = fract(aVert.z + h0), rnd = aVert.w;
  vec3 wx = textureLod(uK16Wx, (xz - uK16WxBox.xy) * uK16WxBox.zw, 0.0).rgb;
  float H = mix(0.10, 0.42, g.b) * (0.6 + 0.8 * clump) * (0.75 + 0.5 * rnd) * (0.75 + 0.5 * wx.g) * grow;
  float W = max(mix(0.012, 0.016, g.b) * pow(1.0 / max(k, 0.02), 0.7), 1.5 * uPx * d) * grow;      // at least 1.5 pixels
  float a = aBlade.w * 6.2832;
  vec2 s = vec2(cos(a), sin(a)), face = vec2(-s.y, s.x);
  s = normalize(mix(s, uRight * (dot(s, uRight) < 0.0 ? -1.0 : 1.0), 0.5));      // never seen on its edge
  // a front that travels downwind, with a lean
  float ph = dot(xz, uWind.xy) * 0.35 - uTime * 1.6;
  float bend = uWind.z * (0.5 + 0.35 * sin(ph) + 0.15 * sin(ph * 2.7 + clump * 6.28) + 0.12 * sin(uTime * 5.0 + rnd * 40.0));
  vec2 off = face * (0.2 + 0.7 * rnd * rnd) + uWind.xy * bend * 0.55;
  vec3 pos = root;
  pos.xz += off * H * t * t + s * aVert.x * W * 0.5;
  pos.y += H * t * (1.0 - 0.25 * t * min(dot(off, off), 1.0));
  // the colour of the ground below (patchSurface in autumn.js: the same rules)
  vec3 base = textureLod(uMap, vec2(0.5), 12.0).rgb * uTint;
  vec3 alb = mix(base * vec3(0.74, 0.72, 0.46), vec3(0.20, 0.16, 0.055), smoothstep(0.32, 0.78, wx.r + (clump - 0.5) * 0.35) * 0.8);
  float mac = 0.65 * k16noise(xz * 0.09 + vec2(0.0, root.y * 0.21)) + 0.35 * k16noise(xz.yx * 0.31 + root.y * 0.47 + 17.0);
  float far = smoothstep(${f(REACH[1])}, ${f(REACH[2] - 2)}, d);      // the tone of the ground at the end of the range
  alb = mix(alb, vec3(0.30, 0.235, 0.10), (1.0 - far) * g.b * t * smoothstep(0.35, 1.0, fract(rnd * 7.0)) * 0.7);      // dry tips in tall grass
  alb *= (1.0 + 0.4 * (mac - 0.5)) * (1.0 - 0.29 * uWet) * mix(uLift.x * mix(0.8, 1.35, t) * (0.85 + 0.3 * rnd), uLift.y, far);
  // the light
  float sh = k16SunShadow(root + vec3(0.0, 0.15, 0.0));
  vec3 E = uSunCol * mix(max(uSunDir.y, 0.0), 0.5, 0.3 * t) * sh + uSkyE;
  vec3 lamp = alb * k16YardLight(root + vec3(0.0, 0.1, 0.0)) / 3.14159;
  float top = max(lamp.r, max(lamp.g, lamp.b));
  if (top > 0.6) lamp *= (0.6 + 0.6 * (1.0 - exp((0.6 - top) / 0.6))) / top;      // the cap of the lamp light (lights.js)
  vec4 mv = viewMatrix * vec4(pos, 1.0);
  vec4 k16c = vec4(alb * (E / 3.14159 + texelFetch(uSkyIrr, ivec2(0), 0).rgb) + lamp, 1.0);
  float vFogDepth = -mv.z;
  vec3 vFogWorld = pos;
  FOG_CHUNK
  vCol = k16c.rgb;
  gl_Position = projectionMatrix * mv;
}`;

/**
 * @param {object} o
 * @param {THREE.WebGLRenderer} o.renderer
 * @param {THREE.Scene} o.scene
 * @param {THREE.PerspectiveCamera} o.camera
 * @param {THREE.Object3D} o.root      the scene of k16.glb with the nodes of the ground (before batchCells of main.js)
 * @param {object[]} o.houses          houses.js
 * @param {object} o.meta              k16_meta.json
 * @param {object} o.terrain           terrain.js: `baseY`, `gen`, `count`, `uniform`
 * @param {object} o.autumn            autumn.js: `scale`
 * @param {object} o.light             vertexLight.js: `uniforms`, `glsl`
 * @returns {{ update(cars: object[]): void, addTile(key: string, meshes: THREE.Mesh[]): void, removeTile(key: string): void,
 *   addHouses(list: object[]): void, enabled: boolean, ao: boolean, at(x: number, z: number): object, state(): object }}
 */
export function createGrass({ renderer, scene, camera, root, houses, meta, terrain, autumn, light }) {
  // ---------------------------------------------------------------- the map of the ground
  const field = new THREE.WebGLRenderTarget(TEXELS, TEXELS, {
    type: THREE.HalfFloatType, minFilter: THREE.LinearFilter, magFilter: THREE.LinearFilter, generateMipmaps: false,
  });
  const bakeScene = new THREE.Scene(), bakeCam = new THREE.Camera();
  bakeScene.matrixWorldAutoUpdate = false;
  const centre = new THREE.Vector2(), base = { value: 0 }, craters = { value: 0 };
  const boundsOf = (rects) => new THREE.Vector4(Math.min(...rects.map((b) => b[0])), Math.min(...rects.map((b) => b[1])),
    Math.max(...rects.map((b) => b[2])), Math.max(...rects.map((b) => b[3])));
  const own = () => new THREE.Vector4(0, 0, 1, 0);
  // the mown yards: houses 16, 20, 18, 14 and the water tower. House 22 is unfinished: its yard has tall grass
  // … and at the houses, the shop and the youth centre of the quarter at Jubilejas iela (kvartal.js)
  const quarter = meta.kv.places.filter((p) => ['H7', 'H9', 'H11', 'J2', 'SHOP', 'H10', 'H12', 'H17'].includes(p.id));
  const mowF = [own(), new THREE.Vector4(houses[2].x, houses[2].z, houses[2].cos, houses[2].sin), own(), own(), own(), ...quarter.map((p) => new THREE.Vector4(p.frame.x, p.frame.z, p.frame.cos, p.frame.sin))];
  const mowB = [boundsOf([BOX16]), boundsOf([BOX16]), boundsOf(meta.k18.boxes), boundsOf(meta.k14.boxes), boundsOf([meta.wt.fence]), ...quarter.map((p) => boundsOf(p.rects))];
  const groundMats = new Map();
  function groundMat(density) {
    let m = groundMats.get(density);
    if (!m) {
      m = new THREE.ShaderMaterial({
        name: 'k16_grass_field', vertexShader: FIELD_VERTEX, fragmentShader: FIELD_FRAGMENT,
        uniforms: { uDens: { value: density }, uCentre: { value: centre }, uBase: base, uCraters: craters, uMowF: { value: mowF }, uMowB: { value: mowB }, ...terrain.uniforms, k16tTone: { value: new THREE.Vector3() } },
        side: THREE.DoubleSide, depthFunc: THREE.AlwaysDepth, blending: THREE.NoBlending,
      });
      groundMats.set(density, m);
    }
    return m;
  }
  // what stands on the ground clears the density and keeps the height; the water only where it is above the ground (its
  // outline goes into the banks)
  const blocker = (depthTest) => new THREE.ShaderMaterial({
    name: 'k16_grass_block', uniforms: { uCentre: { value: centre } },
    vertexShader: `uniform vec2 uCentre; void main() { vec3 p = (modelMatrix * vec4(position, 1.0)).xyz; gl_Position = vec4((p.xz - uCentre) / ${f(SPAN / 2)}, -0.001 * p.y, 1.0); }`,
    fragmentShader: 'void main() { gl_FragColor = vec4(1.0, 0.0, 1.0, 1.0); }',
    side: THREE.DoubleSide, depthTest, depthWrite: false, transparent: true,
    blending: THREE.CustomBlending, blendSrc: THREE.ZeroFactor, blendDst: THREE.SrcColorFactor, blendSrcAlpha: THREE.ZeroFactor, blendDstAlpha: THREE.SrcAlphaFactor,
  });
  const blockMat = blocker(false), waterMat = blocker(true);
  const proxies = [];      // { mesh, box: Box3 (game frame) or null = always in the map }
  function addProxy(geometry, material, matrix, box) {
    const mesh = new THREE.Mesh(geometry, material);
    mesh.matrixAutoUpdate = false;
    mesh.frustumCulled = false;
    if (matrix) { mesh.matrix.copy(matrix); mesh.matrixWorld.copy(matrix); }
    bakeScene.add(mesh);
    const p = { mesh, box };
    proxies.push(p);
    return p;
  }
  const densityOf = (name) => DENSITY[name] ?? 0;

  // the site: its ground and what stands on it. The proxies share the vertices of k16.glb. Not the willows (K0_pond,
  // K0_park): their boughs hang over the lawn.
  const GROUND = /^solid__K0_-?\d+_-?\d+$/;
  const BLOCK = /^(solid|deco)__(?!T1).*_site$|^solid__K0_curbs$|^solid__(T1_G0|T2_G0|T2_L1)$/;
  let soil = null;      // the material of the lawn: the colour of the blades
  // the height of the site beyond the grid of `terrain.baseY` (meta.ground), from the vertices of its ground (8 m apart)
  const siteY = new Map(), nodeKey = (x, z) => Math.round(x / 8) * 65536 + Math.round(z / 8);
  const G = meta.ground, inGrid = (x, z) => x >= G.x0 && x <= G.x0 + (G.nx - 1) * G.cell && z >= G.z0 && z <= G.z0 + (G.nz - 1) * G.cell;
  const groundY = (x, z) => (inGrid(x, z) ? undefined : siteY.get(nodeKey(x, z))) ?? terrain.baseY(x, z);
  const _p = new THREE.Vector3();
  root.updateMatrixWorld(true);
  const siteNodes = [];
  // the yards (kvartal.js): their buildings and layers lie on the lawn, the ground is not open under them
  const onLawn = (name) => { const m = /^solid__V(\d\d)_L0$/.exec(name), p = m && meta.kv.parts[+m[1]]; return !!p && (!!p.cut || !!p.yard); };
  root.traverse((o) => { if (GROUND.test(o.name) || BLOCK.test(o.name) || onLawn(o.name)) siteNodes.push(o); });
  for (const node of siteNodes) {
    const ground = GROUND.test(node.name);
    node.traverse((o) => {
      if (!o.isMesh) return;
      const src = o.geometry, geo = new THREE.BufferGeometry();
      geo.setAttribute('position', src.attributes.position);
      if (ground && src.attributes.color) geo.setAttribute('color', src.attributes.color);
      geo.setIndex(src.index);
      if (!src.boundingBox) src.computeBoundingBox();
      addProxy(geo, ground ? groundMat(densityOf(o.material.name)) : blockMat, o.matrixWorld, src.boundingBox.clone().applyMatrix4(o.matrixWorld));
      if (o.material.name === 'k16_grass') soil ??= o.material;
      if (!ground) return;
      for (let i = 0; i < src.attributes.position.count; i++) {
        _p.fromBufferAttribute(src.attributes.position, i).applyMatrix4(o.matrixWorld);
        siteY.set(nodeKey(_p.x, _p.z), _p.y);
      }
    });
  }

  let baked = 0, dirty = true, genBaked = -1;
  const _clear = new THREE.Color();
  function bake() {
    const texel = SPAN / TEXELS, eye = camera.position;
    centre.set(Math.round(eye.x / texel) * texel, Math.round(eye.z / texel) * texel);
    base.value = Math.round(eye.y);
    craters.value = terrain.count > 0 ? 1 : 0;
    const r = SPAN / 2;
    for (const { mesh, box } of proxies) {
      mesh.visible = !box || (box.max.x > centre.x - r && box.min.x < centre.x + r && box.max.z > centre.y - r && box.min.z < centre.y + r);
    }
    const target = renderer.getRenderTarget(), alpha = renderer.getClearAlpha(), auto = renderer.autoClear;
    renderer.getClearColor(_clear);
    renderer.setRenderTarget(field);
    renderer.setClearColor(0, 0);
    renderer.autoClear = true;
    renderer.render(bakeScene, bakeCam);
    renderer.autoClear = auto;
    renderer.setClearColor(_clear, alpha);
    renderer.setRenderTarget(target);
    uniforms.uBake.value.set(centre.x, base.value, centre.y);
    genBaked = terrain.gen;
    dirty = false;
    baked++;
  }

  // ---------------------------------------------------------------- the blades
  const random = rng(0x6b313667);
  const clumps = Array.from({ length: CLUMPS }, () => [random() * PATCH, random() * PATCH, random()]);
  const wrap = (v) => ((v % PATCH) + PATCH) % PATCH;
  const blades = Array.from({ length: BLADES[0] }, (_, i) => {
    const c = clumps[Math.floor(random() * CLUMPS)], r = CLUMP_R * Math.sqrt(random()), a = random() * 2 * Math.PI;
    return { x: wrap(c[0] + r * Math.cos(a)), z: wrap(c[1] + r * Math.sin(a)), rank: i / BLADES[0], yaw: random(), clump: c[2], hash: random() };
  });
  const NEAR_SHAPE = { verts: [[-1, 0], [1, 0], [-0.7, 0.5], [0.7, 0.5], [0, 1]], index: [0, 1, 2, 2, 1, 3, 2, 3, 4] };
  const FAR_SHAPE = { verts: [[-1, 0], [1, 0], [0, 1]], index: [0, 1, 2] };
  const uniforms = {
    ...light.uniforms, ...WXU,
    uField: { value: field.texture }, uBake: { value: new THREE.Vector3() }, uEye: { value: new THREE.Vector3() },
    uCars: { value: Array.from({ length: CARS }, () => new THREE.Vector4(1e6, 1e6, 1, 0)) },
    uRight: { value: new THREE.Vector2(1, 0) }, uPx: { value: 0.001 },
    uLift: { value: new THREE.Vector2(...LIFT_AO) }, uMap: { value: soil.map }, uTint: { value: soil.color },
  };
  const material = new THREE.ShaderMaterial({
    name: 'k16_grass_blades', uniforms, side: THREE.DoubleSide, fog: false,
    defines: { USE_FOG: '', FOG_EXP2: '' },      // for FOG_CHUNK: the height fog of autumn.js
    vertexShader: BLADE_VERTEX.replace('VERTEX_LIGHT', () => light.glsl)
      .replace('FOG_CHUNK', () => THREE.ShaderChunk.fog_fragment.replaceAll('gl_FragColor', 'k16c')),
    fragmentShader: 'varying vec3 vCol; void main() { gl_FragColor = vec4(vCol, 1.0); }',
  });
  let ao = true;
  const levels = BLADES.map((n, level) => {
    const { verts, index } = level === 0 ? NEAR_SHAPE : FAR_SHAPE, V = verts.length;
    const blade = new Float32Array(n * V * 4), vert = new Float32Array(n * V * 4), ix = new Uint16Array(n * index.length);
    for (let i = 0; i < n; i++) {
      const b = blades[i];
      verts.forEach(([side, up], k) => {
        blade.set([b.x, b.z, b.rank, b.yaw], (i * V + k) * 4);
        vert.set([side, up, b.clump, b.hash], (i * V + k) * 4);
      });
      ix.set(index.map((v) => v + i * V), i * index.length);
    }
    const geo = new THREE.InstancedBufferGeometry();
    geo.setAttribute('aBlade', new THREE.BufferAttribute(blade, 4));
    geo.setAttribute('aVert', new THREE.BufferAttribute(vert, 4));
    const patch = new THREE.InstancedBufferAttribute(new Float32Array(CELLS * 2), 2).setUsage(THREE.DynamicDrawUsage);
    geo.setAttribute('aPatch', patch);
    geo.setIndex(new THREE.BufferAttribute(ix, 1));
    geo.boundingSphere = new THREE.Sphere(new THREE.Vector3(), 1e6);      // there is no `position`
    geo.instanceCount = 0;
    const mesh = new THREE.Mesh(geo, material);
    mesh.name = `grass_${level}`;
    mesh.matrixAutoUpdate = false;
    mesh.frustumCulled = false;
    mesh.renderOrder = -1;      // before the ground: the covered ground fails the early depth test
    mesh.visible = false;
    // the picture in the scope has no ambient occlusion (`render` in autumn.js)
    mesh.onBeforeRender = (r, s, cam) => { uniforms.uLift.value.fromArray(ao && cam === camera ? LIFT_AO : LIFT); };
    scene.add(mesh);
    return { mesh, geo, patch, blades: n, tris: index.length / 3, count: 0 };
  });

  // the cells round the cell of the camera, from near to far
  const cells = [];
  for (let i = -RING; i <= RING; i++) for (let k = -RING; k <= RING; k++) cells.push([i, k]);
  cells.sort((a, b) => a[0] ** 2 + a[1] ** 2 - b[0] ** 2 - b[1] ** 2);
  const heights = new Map();      // cell -> the height of the ground at its middle
  const _vp = new THREE.Matrix4(), _frustum = new THREE.Frustum(), _ball = new THREE.Sphere(new THREE.Vector3(), 5), _size = new THREE.Vector2();
  function place() {
    _frustum.setFromProjectionMatrix(_vp.multiplyMatrices(camera.projectionMatrix, camera.matrixWorldInverse));
    const eye = camera.position, ci = Math.floor(eye.x / PATCH), ck = Math.floor(eye.z / PATCH);
    if (heights.size > 4000) heights.clear();
    for (const l of levels) l.count = 0;
    for (const [di, dk] of cells) {
      const i = ci + di, k = ck + dk, x = i * PATCH, z = k * PATCH;
      const flat = Math.hypot(Math.max(x - eye.x, 0, eye.x - x - PATCH), Math.max(z - eye.z, 0, eye.z - z - PATCH));
      if (flat >= REACH[2]) continue;
      const key = i * 65536 + k;
      let y = heights.get(key);
      if (y === undefined) heights.set(key, y = groundY(x + PATCH / 2, z + PATCH / 2));
      const d = Math.hypot(flat, Math.max(0, Math.abs(eye.y - y) - 2));
      if (d >= REACH[2]) continue;
      _ball.center.set(x + PATCH / 2, y, z + PATCH / 2);
      if (!_frustum.intersectsSphere(_ball)) continue;
      const l = levels[d < REACH[0] ? 0 : d < REACH[1] ? 1 : 2], a = l.patch.array;
      a[2 * l.count] = x;
      a[2 * l.count++ + 1] = z;
    }
    for (const l of levels) {
      l.geo.instanceCount = l.count;
      l.mesh.visible = l.count > 0;
      if (!l.count) continue;
      l.patch.clearUpdateRanges();
      l.patch.addUpdateRange(0, 2 * l.count);
      l.patch.needsUpdate = true;
    }
  }

  const _near = [], _nose = new THREE.Vector3();
  function placeCars(cars) {
    const eye = camera.position;
    _near.length = 0;
    for (const c of cars) if (c.pos.distanceToSquared(eye) < REACH[2] ** 2) _near.push(c);
    if (_near.length > CARS) _near.sort((a, b) => a.pos.distanceToSquared(eye) - b.pos.distanceToSquared(eye));
    uniforms.uCars.value.forEach((v, i) => {
      const c = _near[i];
      if (!c) { v.set(1e6, 1e6, 1, 0); return; }
      // the shader has the size of a car: a shorter axis makes it larger (a BTR)
      _nose.set(0, 0, -1).applyQuaternion(c.quat).setY(0).normalize().multiplyScalar(c.kind ? 0.6 : 1);
      v.set(c.pos.x, c.pos.z, _nose.x, _nose.z);
    });
  }

  let enabled = true;
  const tiles = new Map();      // key -> its proxies
  function removeTile(key) {
    const own = tiles.get(key);
    if (!own) return;
    tiles.delete(key);
    for (const p of own) {
      bakeScene.remove(p.mesh);
      proxies.splice(proxies.indexOf(p), 1);
    }
    heights.clear();
    dirty = true;
  }
  let lying = null;             // the fences that lie (things.js)
  return {
    /** `pos` = the triangles (x, y, z) of the fences and posts that lie on the ground: no blades through them. */
    lay(pos) {
      lying ??= addProxy(new THREE.BufferGeometry(), blockMat, null, null);
      lying.mesh.geometry.dispose();
      lying.mesh.geometry = new THREE.BufferGeometry().setAttribute('position', new THREE.BufferAttribute(pos, 3));
      dirty = true;
    },
    /** Once in a frame, with the final camera of the frame, before the picture is drawn. `cars` = the cars of vehicles.js. */
    update(cars) {
      if (!enabled) return;
      const u = uniforms, eye = camera.position;
      if (dirty || genBaked !== terrain.gen || Math.hypot(eye.x - centre.x, eye.z - centre.y) > MOVE) bake();
      place();
      placeCars(cars);
      u.uEye.value.copy(eye);
      const m = camera.matrixWorld.elements;
      u.uRight.value.set(m[0], m[2]).normalize();
      u.uPx.value = 2 / camera.projectionMatrix.elements[5] / (renderer.getDrawingBufferSize(_size).y * autumn.scale);
    },
    /** A tile of the territory (town.js): its ground, and its water (the river bed has the grass material). */
    addTile(key, meshes) {
      removeTile(key);
      const own = [];
      for (const o of meshes) {
        const water = o.name.startsWith('water__') || /^solid__.*_lake$/.test(o.name);      // and the jetties, the boats
        if (!water && !/_ground$|^solid__(rd|wt)_/.test(o.name)) continue;
        own.push(addProxy(o.geometry, water ? waterMat : groundMat(densityOf(o.material.name)), null, o.geometry.boundingBox));
      }
      tiles.set(key, own);
      heights.clear();
      dirty = true;
    },
    /** Before the geometries of the tile are disposed. */
    removeTile,
    /** The placeholder houses (`houses` of town_meta.json): no grass in them (their floors are near the ground). */
    addHouses(list) {
      const pos = [], index = [];
      for (const { p } of list) {
        const first = pos.length / 3, ring = [];
        for (let i = 0; i < p.length; i += 2) {
          ring.push(new THREE.Vector2(p[i] / 10, p[i + 1] / 10));
          pos.push(p[i] / 10, 0, p[i + 1] / 10);
        }
        for (const tri of THREE.ShapeUtils.triangulateShape(ring, [])) for (const v of tri) index.push(first + v);
      }
      const geo = new THREE.BufferGeometry();
      geo.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
      geo.setIndex(index);
      addProxy(geo, blockMat, null, null);
      dirty = true;
    },
    get enabled() { return enabled; },
    set enabled(on) {
      enabled = !!on;
      if (!enabled) for (const l of levels) l.mesh.visible = false;
    },
    /** Graphics option `ao`: see LIFT_AO. */
    get ao() { return ao; },
    set ao(on) { ao = !!on; },
    /** Debug: the map at a game point: `y` (the ground), `density`, `tall`, `valid` (there is ground). */
    at(x, z) {
      const px = Math.floor(((x - centre.x) / SPAN + 0.5) * TEXELS), py = Math.floor(((z - centre.y) / SPAN + 0.5) * TEXELS);
      if (px < 0 || py < 0 || px >= TEXELS || py >= TEXELS) return null;
      const raw = new Uint16Array(4);
      renderer.readRenderTargetPixels(field, px, py, 1, 1, raw);
      const [r, g, b, a] = Array.from(raw, THREE.DataUtils.fromHalfFloat);
      return { y: base.value + r, density: g, tall: b, valid: a > 0.9 };
    },
    state() {
      const shown = levels.map((l) => (l.mesh.visible ? l.count : 0));
      const n = levels.reduce((s, l, i) => s + shown[i] * l.blades, 0);
      return { enabled, patches: shown, blades: n, triangles: levels.reduce((s, l, i) => s + shown[i] * l.blades * l.tris, 0), bakes: baked, tiles: tiles.size };
    },
  };
}
