import * as THREE from 'three';
import { asset } from './assets.js';

// The city on the other bank of the Daugava (tools/build_city.py, AGENTS.md section 2u): 6000 houses with the outlines of
// the map and the heights of the laser scan, the churches, the heating plant, the TV tower, the two bridges.
//
// It is 0.3 to 4 km away, beyond the far plane of the game (1200 m), and the depth buffer of the game (near plane 0.1 m)
// cannot tell two surfaces there apart. So it has a camera and a picture of its own, drawn before the world: the sky
// shader shows it where nothing is in front (autumn.js), and a quad after the world puts the nearer parts of it (the
// bridges) over the water. The haze is in the picture: far things go over into the colour of the horizon.
//
// The river reflects it: the same meshes upside down, at half size; the water reads that picture with its waves.

const NEAR = 15, FAR = 9000, FOOT = 2;      // FOOT: the walls start 2 m under the ground (build_city.py)
const HAZE_CLEAR = 9000;                    // m to 1/e in the clear weather
const MIN_VISIBLE = 0.02;
const MIRROR_M = 700;                       // m from the middle of the river: farther the water has only the sky in it
const _size = new THREE.Vector2(), _c = new THREE.Color();

const COMMON = /* glsl */ `
uniform vec3 uSunDir, uSunCol, uSkyE, uHorizon, uZenith;
uniform float uNight, uHaze, uTime;
varying vec3 vW;
float cHash(vec2 p) { vec3 q = fract(vec3(p.xyx) * 0.1031); q += dot(q, q.yzx + 33.33); return fract((q.x + q.y) * q.z); }
float cNoise(vec2 p) {
  vec2 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f);
  return mix(mix(cHash(i), cHash(i + vec2(1.0, 0.0)), f.x), mix(cHash(i + vec2(0.0, 1.0)), cHash(i + vec2(1.0, 1.0)), f.x), f.y);
}
vec3 cLit(vec3 albedo, vec3 n) {
  vec3 e = uSunCol * max(dot(n, uSunDir), 0.0) + uSkyE * (0.62 + 0.38 * n.y);
  return albedo * e * 0.318;
}
// the haze eats the colour; a light goes farther through it
vec4 cHaze(vec3 col, vec3 glow) {
  float d = distance(vW, cameraPosition), t = exp(-d / uHaze);
  return vec4(mix(uHorizon, col, t) + glow * exp(-d / (uHaze * 1.8)), 1.0);
}
`;
const VERTEX_W = 'vW = (modelMatrix * vec4(position, 1.0)).xyz; gl_Position = projectionMatrix * viewMatrix * vec4(vW, 1.0);';

const HOUSE_VERTEX = /* glsl */ `
attribute vec4 color; attribute vec2 uv1; attribute vec2 uv2; attribute float _feature_id_0;
varying vec3 vW, vN; varying vec4 vC, vF; varying vec2 vU; flat varying float vB;
void main() { vN = normal; vC = color; vF = vec4(uv1, uv2); vU = uv; vB = _feature_id_0; ${VERTEX_W} }`;

const houseFragment = (lit) => /* glsl */ `
${COMMON}
${lit}
varying vec3 vN; varying vec4 vC, vF; varying vec2 vU; flat varying float vB;
// the part of a pixel of width w at x that lies in [a, b] of a period of 1
float cSpan(float x, float w, float a, float b) {
  float r = clamp((min(b, x + 0.5 * w) - max(a, x - 0.5 * w)) / w, 0.0, 1.0);
  return mix(r, b - a, smoothstep(0.6, 1.4, w));
}
void main() {
  vec3 n = normalize(vN), albedo = vC.rgb, glow = vec3(0.0);
  float far = distance(vW, cameraPosition);
  albedo *= 0.86 + 0.28 * cNoise(vec2(dot(vW.xz, vec2(0.7, 0.71)) * 0.35, vW.y * 0.3)) * (1.0 - smoothstep(900.0, 2500.0, far));
  if (vF.y > 0.1 && vF.w > 0.5) {
    float bays = max(1.0, floor(vF.x / vF.y + 0.5)), bw = vF.x / bays;
    vec2 q = vec2(vU.x / bw, (vU.y - ${FOOT.toFixed(1)} - 0.5) / vF.z), w = max(fwidth(q), 1e-4), c = floor(q), f = fract(q);
    if (c.y >= 0.0 && c.y < vF.w) {
      float half_ = clamp(0.7 / bw, 0.12, 0.34), tall = vF.z > 5.0 ? 0.78 : 0.68;
      float win = cSpan(f.x, w.x, 0.5 - half_, 0.5 + half_) * cSpan(f.y, w.y, 0.24, tall);
      float frame = cSpan(f.x, w.x, 0.5 - half_ - 0.05, 0.5 + half_ + 0.05) * cSpan(f.y, w.y, 0.19, tall + 0.04) - win;
      float h2, on = k16TownLit(vB, c.x, c.y, h2);
      vec3 glass = mix(vec3(0.02, 0.026, 0.032), uHorizon * 0.35, 0.35 + 0.3 * cHash(c + vB));
      albedo = mix(albedo, albedo * 1.25 + 0.05, frame * 0.6);
      vec3 wall = cLit(albedo, n);
      glow = k16TownGlow(h2) * vec3(1.0, 0.86, 0.66) * on * win * 1.5;
      gl_FragColor = cHaze(mix(wall, glass, win), glow + vC.rgb * vC.a * uNight * vec3(1.0, 0.86, 0.62) * 0.75 * (1.0 - win));
      return;
    }
  }
  // the floodlight of the churches
  gl_FragColor = cHaze(cLit(albedo, n), vC.rgb * vC.a * uNight * vec3(1.0, 0.86, 0.62) * 0.75);
}`;

const GROUND_FRAGMENT = /* glsl */ `
${COMMON}
uniform sampler2D tGround; uniform vec2 uCut;
varying vec3 vN; varying vec2 vU;
void main() {
  if ((vW.y - uCut.x) * uCut.y < 0.0) discard;      // the bed of the river, also in the mirrored city
  vec3 c = texture2D(tGround, vU).rgb;
  c *= 0.8 + 0.4 * cNoise(vW.xz * 0.6);
  gl_FragColor = cHaze(cLit(c * 0.6, normalize(vN)), vec3(1.0, 0.7, 0.4) * 0.004 * uNight);
}`;

// the crowns: one upright card for each tree of the scan, turned to the eye about its axis
const TREE_VERTEX = /* glsl */ `
attribute vec4 aTree;
varying vec3 vW; varying vec2 vU; flat varying vec3 vS;
float tHash(vec2 p) { vec3 q = fract(vec3(p.xyx) * 0.1031); q += dot(q, q.yzx + 33.33); return fract((q.x + q.y) * q.z); }
void main() {
  float a = tHash(aTree.xz), b = tHash(aTree.zx + 3.7);
  vec2 to = normalize(cameraPosition.xz - aTree.xz);
  float kind = a < 0.2 ? 0.0 : a < 0.86 ? 1.0 : 2.0;                    // a spruce, a tree with leaves, a bare one
  float w = aTree.w * (kind < 0.5 ? 0.36 : 0.62 + 0.25 * b);
  vec3 p = aTree.xyz + vec3(-to.y, 0.0, to.x) * position.x * w + vec3(0.0, (position.y + 0.5) * aTree.w * 1.04, 0.0);
  vU = position.xy + 0.5; vS = vec3(kind, b, tHash(aTree.xz + 9.1));
  vW = (modelMatrix * vec4(p, 1.0)).xyz;
  gl_Position = projectionMatrix * viewMatrix * vec4(vW, 1.0);
}`;
const TREE_FRAGMENT = /* glsl */ `
${COMMON}
varying vec2 vU; flat varying vec3 vS;
void main() {
  vec2 p = vU * 2.0 - 1.0;
  float k = cNoise(vU * 7.0 + vS.yz * 40.0), m = cNoise(vU * 17.0 + vS.zy * 60.0), edge;
  if (vS.x < 0.5) edge = (1.0 - vU.y) * 0.95 * (0.7 + 0.3 * fract(vU.y * 7.0)) - abs(p.x) + 0.12 * (m - 0.5);
  else edge = 0.92 - length(vec2(p.x, (p.y - 0.18) * 1.24)) + 0.5 * (k - 0.62) + 0.26 * (m - 0.5);
  float trunk = 0.05 - abs(p.x) + step(0.35, vU.y) * -1.0;
  if (vS.x > 1.5) edge -= 0.26 * smoothstep(0.35, 0.6, m) + 0.05;
  float a = max(edge, trunk);
  if (a < 0.0) discard;
  vec3 leaf = vS.x < 0.5 ? vec3(0.022, 0.036, 0.02) : vS.x > 1.5 ? vec3(0.075, 0.062, 0.048)
    : vS.y < 0.45 ? vec3(0.23, 0.15, 0.035) : vS.y < 0.7 ? vec3(0.13, 0.115, 0.04) : vS.y < 0.88 ? vec3(0.19, 0.075, 0.03) : vec3(0.06, 0.075, 0.03);
  leaf *= (0.55 + 0.6 * vU.y) * (0.7 + 0.6 * k);
  if (edge < trunk) leaf = vec3(0.035, 0.03, 0.025);
  gl_FragColor = cHaze(cLit(leaf, normalize(vec3(uSunDir.x * 0.4, 0.75, uSunDir.z * 0.4))), vec3(0.0));
}`;

const WATER_FRAGMENT = /* glsl */ `
${COMMON}
uniform sampler2D tMirror; uniform vec2 uPx; uniform float uWind;
float wave(vec2 p) { return cNoise(p * 0.55 + uTime * vec2(0.10, 0.05)) + 0.5 * cNoise(p * 1.6 - uTime * vec2(0.16, 0.2)) + 0.25 * cNoise(p * vec2(0.09, 0.09) + uTime * 0.02); }
void main() {
  vec3 v = vW - cameraPosition;
  float d = length(v); v /= d;
  float near = smoothstep(45.0, 130.0, d);
  if (near <= 0.0) discard;
  float e = 0.5, flat_ = 1.0 / (1.0 + d * 0.004);
  vec2 g = vec2(wave(vW.xz + vec2(e, 0.0)) - wave(vW.xz - vec2(e, 0.0)), wave(vW.xz + vec2(0.0, e)) - wave(vW.xz - vec2(0.0, e))) * (0.02 + 0.05 * uWind) * flat_;
  vec2 uv = gl_FragCoord.xy * uPx + vec2(g.x, 0.0) * 0.25;
  // a wave smears a reflection along the view, that is up and down in the picture
  vec4 m = vec4(0.0);
  float s = (0.006 + 0.02 * uWind) * (0.4 + 0.6 * flat_);
  for (int i = 0; i < 7; i++) m += texture2D(tMirror, uv + vec2(0.0, (float(i) - 3.0 + 1.2 * (cHash(gl_FragCoord.xy + float(i)) - 0.5)) * s + g.y * 0.6)) * (1.0 - 0.09 * abs(float(i) - 3.0));
  m /= 5.92;
  float up = max(-v.y, 0.0);
  vec3 sky = mix(uHorizon, uZenith, smoothstep(0.0, 0.55, up));
  float f = 0.04 + 0.96 * pow(1.0 - clamp(-v.y, 0.0, 1.0), 5.0);
  vec3 col = mix(cLit(vec3(0.035, 0.045, 0.045), vec3(0.0, 1.0, 0.0)), sky * (1.0 - m.a) + m.rgb, clamp(f, 0.0, 0.88));
  float t = exp(-d / uHaze);
  gl_FragColor = vec4(mix(uHorizon, col, t), 1.0) * near;
}`;

const LAMP_VERTEX = /* glsl */ `
attribute vec4 aLamp;
uniform float uPxM;
varying vec3 vW; varying float vI;
void main() {
  vW = (modelMatrix * vec4(aLamp.xyz, 1.0)).xyz;
  gl_Position = projectionMatrix * viewMatrix * vec4(vW, 1.0);
  float px = 1.7 * uPxM / gl_Position.w, size = max(px, 3.0);
  gl_PointSize = min(size, 40.0);
  vI = aLamp.w * mix(0.55, 1.0, min(1.0, px / size));
}`;
const LAMP_FRAGMENT = /* glsl */ `
${COMMON}
uniform vec3 uColour; uniform float uOn;
varying float vI;
void main() {
  vec2 p = gl_PointCoord * 2.0 - 1.0;
  float r = dot(p, p), a = exp(-r * 9.0) * 3.0 + 0.28 * exp(-r * 2.6) * (1.0 - smoothstep(0.7, 1.0, r));
  gl_FragColor = vec4(uColour * a * vI * uOn * exp(-distance(vW, cameraPosition) / (uHaze * 1.8)), 0.0);
}`;

/**
 * @param {object} o
 * @param {THREE.WebGLRenderer} o.renderer
 * @param {GLTFLoader} o.gltfLoader
 * @param {object} o.autumn   autumn.js: `cityLight`, `setCity`
 * @param {string} o.lit      the GLSL of the lit windows (town.js LIT_GLSL)
 * @param {object} o.windows  its uniforms
 */
export async function createCity({ renderer, gltfLoader, autumn, lit, windows }) {
  const [gltf, meta, bin, ground] = await Promise.all([
    gltfLoader.loadAsync(asset('city.glb')), fetch(asset('city/city.json')).then((r) => r.json()), fetch(asset('city/city.bin')).then((r) => r.arrayBuffer()),
    new THREE.TextureLoader().loadAsync(asset('city/ground.webp')),
  ]);
  ground.colorSpace = THREE.SRGBColorSpace;
  ground.flipY = false;
  ground.anisotropy = 8;

  const light = autumn.cityLight;            // uSunDir, uSunCol, uSkyE, uHorizon, uZenith, uNight
  const own = { uHaze: { value: HAZE_CLEAR }, uTime: { value: 0 }, uWind: { value: 0.4 }, uPxM: { value: 1 }, uOn: { value: 0 } };
  const material = (name, vertexShader, fragmentShader, uniforms = {}, more = {}) =>
    new THREE.ShaderMaterial({ name, vertexShader, fragmentShader, uniforms: { ...light, ...own, ...uniforms }, ...more });
  const cut = { value: new THREE.Vector2(meta.water, 1) };
  const house = material('city_house', HOUSE_VERTEX, houseFragment(lit), windows);
  const land = material('city_ground', `varying vec3 vW, vN; varying vec2 vU; void main() { vN = normal; vU = uv; ${VERTEX_W} }`, GROUND_FRAGMENT, { tGround: { value: ground }, uCut: cut });
  const tree = material('city_tree', TREE_VERTEX, TREE_FRAGMENT, {}, { side: THREE.DoubleSide });
  const scene = new THREE.Scene(), solid = new THREE.Group();
  scene.matrixWorldAutoUpdate = false;
  scene.add(solid);
  const meshes = [];
  gltf.scene.updateMatrixWorld(true);
  gltf.scene.traverse((o) => { if (o.isMesh) meshes.push(o); });
  let triangles = 0;
  for (const o of meshes) {
    const isLand = o.material.name === 'city_ground' || o.name === 'ground';
    const mesh = new THREE.Mesh(o.geometry, isLand ? land : house);
    mesh.name = isLand ? 'ground' : 'houses';
    mesh.applyMatrix4(o.matrixWorld);
    triangles += o.geometry.index.count / 3;
    solid.add(mesh);
  }
  const rows = new Int32Array(bin);
  const take = (at, n) => Float32Array.from(rows.subarray(4 * at, 4 * (at + n)), (v) => v / 10);
  const cards = new THREE.InstancedBufferGeometry();
  {
    const q = new THREE.PlaneGeometry(1, 1);
    cards.index = q.index;
    cards.setAttribute('position', q.attributes.position);
    cards.setAttribute('aTree', new THREE.InstancedBufferAttribute(take(0, meta.trees), 4));
    cards.instanceCount = meta.trees;
  }
  const wood = new THREE.Mesh(cards, tree);
  wood.frustumCulled = false;
  solid.add(wood);
  const points = (at, n, colour, on) => {
    const g = new THREE.BufferGeometry(), v = take(at, n), xyz = new Float32Array(3 * n);
    for (let i = 0; i < n; i++) xyz.set(v.subarray(4 * i, 4 * i + 3), 3 * i);
    g.setAttribute('position', new THREE.BufferAttribute(xyz, 3));
    g.setAttribute('aLamp', new THREE.BufferAttribute(v, 4));
    const m = material('city_lamp', LAMP_VERTEX, LAMP_FRAGMENT, { uColour: { value: colour }, uOn: on },
      { transparent: true, depthWrite: false, blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.OneFactor });
    const p = new THREE.Points(g, m);
    p.renderOrder = 2;
    solid.add(p);
    return p;
  };
  const lamps = points(meta.trees, meta.lamps, new THREE.Color(1.9, 1.05, 0.42), own.uOn);
  const beacons = points(meta.trees + meta.lamps, meta.beacons, new THREE.Color(3.4, 0.16, 0.08), light.uNight);

  // ---- the water, on top of the mirrored city
  const half = new THREE.WebGLRenderTarget(4, 4, { type: THREE.HalfFloatType });
  const shapes = meta.rings.map((r) => { const s = []; for (let i = 0; i < r.length; i += 2) s.push(new THREE.Vector2(r[i], r[i + 1])); return new THREE.Shape(s); });
  const sheet = new THREE.ShapeGeometry(shapes);
  sheet.rotateX(Math.PI / 2);                 // the shape is in (x, z)
  const px = { value: new THREE.Vector2() };
  // drawn a little nearer to the eye than it is: it wins over the water of the tiles, which has no city in it
  const water = new THREE.Mesh(sheet, material('city_water', `varying vec3 vW; void main() { vW = (modelMatrix * vec4(position, 1.0)).xyz; gl_Position = projectionMatrix * viewMatrix * vec4(mix(vW, cameraPosition, 0.006), 1.0); }`,
    WATER_FRAGMENT, { tMirror: { value: half.texture }, uPx: px },
    { side: THREE.DoubleSide, transparent: true, blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.OneMinusSrcAlphaFactor, blendSrcAlpha: THREE.OneFactor, blendDstAlpha: THREE.OneMinusSrcAlphaFactor }));
  water.position.y = meta.water;
  water.renderOrder = 1;
  water.frustumCulled = false;
  scene.add(water);
  scene.updateMatrixWorld(true);

  // ---- the pictures
  const target = () => {
    const depthTexture = new THREE.DepthTexture(4, 4);
    return new THREE.WebGLRenderTarget(4, 4, { type: THREE.HalfFloatType, samples: 4, depthTexture });
  };
  const main = target(), sight = target();      // `sight` = the picture in the scope
  const eye = new THREE.PerspectiveCamera(60, 1, NEAR, FAR);
  eye.matrixAutoUpdate = false;
  const flip = new THREE.Matrix4().makeScale(1, -1, 1).setPosition(0, 2 * meta.water, 0);
  let visible = 1, drawn = 0;
  const box = new THREE.Box3(new THREE.Vector3(meta.box[0], -40, meta.box[1]), new THREE.Vector3(meta.box[2], 220, meta.box[3]));
  const frustum = new THREE.Frustum(), _pv = new THREE.Matrix4();

  let mirrored = true;
  function draw(camera, rt, w, h, mirror, scope) {
    camera.getWorldPosition(eye.position);
    eye.matrixWorld.copy(camera.matrixWorld);
    eye.matrixWorldInverse.copy(camera.matrixWorld).invert();
    eye.matrix.copy(eye.matrixWorld);
    eye.matrixWorldAutoUpdate = false;
    eye.fov = camera.fov;
    eye.aspect = camera.aspect;
    eye.zoom = camera.zoom;
    eye.updateProjectionMatrix();
    if (!frustum.setFromProjectionMatrix(_pv.multiplyMatrices(eye.projectionMatrix, eye.matrixWorldInverse)).intersectsBox(box)) return false;
    if (rt.width !== w || rt.height !== h) rt.setSize(w, h);
    const prev = renderer.getRenderTarget(), alpha = renderer.getClearAlpha(), auto = renderer.shadowMap.autoUpdate, need = renderer.shadowMap.needsUpdate;
    renderer.getClearColor(_c);
    renderer.setClearColor(0x000000, 0);
    renderer.shadowMap.autoUpdate = renderer.shadowMap.needsUpdate = false;
    if (mirror) {
      const hw = Math.ceil(w / 2), hh = Math.ceil(h / 2);
      if (half.width !== hw || half.height !== hh) half.setSize(hw, hh);
      // the city upside down under the water level
      solid.matrixAutoUpdate = false;
      solid.matrix.copy(flip);
      solid.updateMatrixWorld(true);
      cut.value.y = -1;
      water.visible = false;
      own.uPxM.value = hh / 2 * eye.projectionMatrix.elements[5];
      renderer.setRenderTarget(half);
      renderer.clear();
      renderer.render(scene, eye);
      solid.matrix.identity();
      solid.updateMatrixWorld(true);
      water.visible = true;
    } else if (mirrored && !scope) {
      renderer.setRenderTarget(half);
      renderer.clear();
    }
    if (!scope) mirrored = mirror;
    cut.value.y = 1;
    px.value.set(1 / w, 1 / h);
    own.uPxM.value = h / 2 * eye.projectionMatrix.elements[5];
    renderer.setRenderTarget(rt);
    renderer.clear();
    renderer.render(scene, eye);
    renderer.setRenderTarget(prev);
    renderer.setClearColor(_c, alpha);
    renderer.shadowMap.autoUpdate = auto;
    renderer.shadowMap.needsUpdate = need;
    drawn++;
    return true;
  }

  const nearest = (p) => Math.max(200, box.distanceToPoint(p));
  const _line = new THREE.Line3(), _at = new THREE.Vector3();
  function atRiver(p) {
    for (let i = 0; i + 1 < meta.river.length; i++) {
      _line.start.set(meta.river[i][0], p.y, meta.river[i][1]);
      _line.end.set(meta.river[i + 1][0], p.y, meta.river[i + 1][1]);
      if (_line.closestPointToPoint(p, true, _at).distanceToSquared(p) < MIRROR_M * MIRROR_M) return true;
    }
    return false;
  }
  const api = {
    enabled: true,
    near: NEAR, far: FAR,
    /** Before the world of `camera` is drawn at w x h: true = the picture in `texture(scope)` is of this frame. */
    render(camera, w, h, scope = false) {
      if (!api.enabled) return false;
      camera.getWorldPosition(eye.position);
      visible = Math.exp(-nearest(eye.position) / own.uHaze.value);
      if (visible < MIN_VISIBLE) return false;
      return draw(camera, scope ? sight : main, w, h, !scope && atRiver(eye.position), scope);
    },
    texture: (scope = false) => (scope ? sight : main).texture,
    depth: () => main.depthTexture,
    /** `env` = autumn.state(); `fog` = the density of the fog of the weather. */
    update(dt, env, fog, wind) {
      own.uTime.value = (own.uTime.value + dt) % 3600;
      own.uHaze.value = HAZE_CLEAR * Math.pow(0.0016 / fog, 1.2);
      own.uWind.value = wind;
      const H = ((env.hour % 24) + 24) % 24;
      own.uOn.value = H >= 16.6667 || H < 7.3333 ? light.uNight.value : 0;
      lamps.visible = own.uOn.value > 0;
      beacons.visible = light.uNight.value > 0;
    },
    state: () => ({ houses: meshes.length, triangles, trees: meta.trees, lamps: meta.lamps, haze: Math.round(own.uHaze.value), visible: +visible.toFixed(3), drawn, size: [main.width, main.height] }),
    scene,
  };
  // its programs for the target they draw to; `compileAsync` takes the target that is set when it is called
  {
    const prev = renderer.getRenderTarget();
    renderer.setRenderTarget(main);
    const ready = renderer.compileAsync(scene, eye);
    renderer.setRenderTarget(prev);
    await ready;
  }
  autumn.setCity(api);
  return api;
}
