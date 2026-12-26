import * as THREE from 'three';

// The falls of the streams (AGENTS.md section 2w, no. 10): the water that leaves the culvert at the ruin of the mill. The data come
// with the water file of a tile (`falls`, blender/detail_mill.py): the edge, the way of the water, the width and the height.
//
// 4 parts, all in one geometry with one program: the sheet that breaks up on its way down, the foam at the foot, the drops, the
// mist over it. No texture file: the streaks come from a small noise in the shader. The daylight is that of the particles.

const RANGE = 90, FADE = 25;               // m
const ROWS = 14, COLS = 16, DROPS = 90, MIST = 12;

const VERT = /* glsl */`
attribute vec4 a;        // part (0 sheet, 1 foam, 2 drop, 3 mist), 3 random numbers
uniform float t;
varying vec2 vUv;
varying vec3 vA;
varying float vFade;
void main() {
  vUv = uv;
  vec3 p = position;
  float part = a.x, life = 0.0;
  if (part < 0.5) {                      // the sheet shivers more the lower it is
    float k = uv.y;
    p.x += k * (0.030 * sin(uv.x * 23.0 + t * 11.0 + k * 7.0) + 0.022 * sin(uv.x * 51.0 - t * 17.0));
    p.y += k * 0.02 * sin(t * 13.0 + uv.x * 31.0);
  }
  vec4 mv;
  if (part < 1.5) mv = modelViewMatrix * vec4(p, 1.0);
  else {
    // position = the start, uv = the corner, a.yzw = the way
    float size;
    if (part < 2.5) {
      life = fract(t * (1.3 + a.y) + a.w * 7.0);
      float s = life * 0.55;
      p += vec3(0.25 + 1.5 * a.y, 1.0 + 1.6 * a.z, (a.w - 0.5) * 2.2) * s;
      p.y -= 4.9 * s * s;
      size = 0.010 + 0.014 * a.z;
    } else {
      life = fract(t * (0.10 + 0.06 * a.y) + a.w * 5.0);
      p += vec3(0.2 + 0.9 * a.y, 0.35 + 0.8 * a.z, (a.w - 0.5) * 0.9) * life;
      size = 0.30 + 0.75 * life;
    }
    mv = modelViewMatrix * vec4(p, 1.0);
    mv.xy += (uv - 0.5) * 2.0 * size * vec2(1.0, part < 2.5 ? 1.7 : 1.0);
  }
  vA = vec3(part, life, a.w);
  vFade = 1.0 - smoothstep(${(RANGE - FADE).toFixed(1)}, ${RANGE.toFixed(1)}, -mv.z);
  gl_Position = projectionMatrix * mv;
}`;

const FRAG = /* glsl */`
uniform float t;
uniform vec3 light;
varying vec2 vUv;
varying vec3 vA;
varying float vFade;
float h(vec2 p) { p = fract(p * vec2(0.1031, 0.1030)); p += dot(p, p.yx + 33.33); return fract((p.x + p.y) * p.x); }
float n(vec2 p) {
  vec2 i = floor(p), f = fract(p);
  f = f * f * (3.0 - 2.0 * f);
  return mix(mix(h(i), h(i + vec2(1, 0)), f.x), mix(h(i + vec2(0, 1)), h(i + vec2(1, 1)), f.x), f.y);
}
void main() {
  float k;
  vec3 c = vec3(0.50, 0.51, 0.48);
  if (vA.x < 0.5) {
    // the speed grows on the way down: the streaks get longer
    float d = sqrt(vUv.y);
    float s = n(vec2(vUv.x * 26.0, d * 3.2 - t * 2.1)) * 0.6 + n(vec2(vUv.x * 61.0 + 7.0, d * 6.0 - t * 3.7)) * 0.4;
    float body = n(vec2(vUv.x * 7.0 + 3.0, d * 1.3 - t * 0.9));
    float foam = smoothstep(0.62 - 0.42 * vUv.y, 0.92 - 0.34 * vUv.y, s);
    float edge = smoothstep(0.0, 0.10, vUv.x + 0.09 * (body - 0.5)) * smoothstep(1.0, 0.90, vUv.x + 0.09 * (body - 0.5));
    c = mix(vec3(0.17, 0.155, 0.105) * (0.8 + 0.5 * s), c, foam);
    k = mix(0.55, 0.72, foam) * edge * mix(1.0, smoothstep(0.22, 0.52, s * 0.6 + body * 0.5), smoothstep(0.35, 1.0, vUv.y));
  } else if (vA.x < 1.5) {
    vec2 p = vUv * 2.0 - 1.0;            // the foot of the sheet is at the left
    float r = length(p * vec2(0.8, 1.0));
    vec2 w = vec2(p.x * 9.0 - t * 1.6, p.y * 11.0);
    float s = n(w + 1.6 * n(w * 1.7 + t * 0.6)) * 0.62 + n(w * 3.1 - vec2(t * 0.9, 0.0)) * 0.38;
    k = smoothstep(0.22 + 0.42 * r, 0.62 + 0.45 * r, s) * smoothstep(1.0, 0.55, r) * 0.70;
  } else if (vA.x < 2.5) {
    k = smoothstep(1.0, 0.3, length(vUv * 2.0 - 1.0)) * 0.75 * smoothstep(0.0, 0.08, vA.y) * smoothstep(1.0, 0.7, vA.y);
  } else {
    float r = length(vUv * 2.0 - 1.0);
    k = smoothstep(1.0, 0.0, r) * (0.55 + 0.9 * n(vUv * 3.0 + vA.z * 40.0 + t * 0.12)) * 0.16 * smoothstep(0.0, 0.25, vA.y) * smoothstep(1.0, 0.45, vA.y);
  }
  k *= vFade;
  if (k < 0.004) discard;
  gl_FragColor = vec4(c * light, k);
  #include <tonemapping_fragment>
  #include <colorspace_fragment>
}`;

/** One fall in its own frame: x = the way of the water, y = up, z = along the edge; the origin is the middle of the edge. */
function geometry({ w, h, run }) {
  const pos = [], uv = [], a = [], index = [];
  const vertex = (x, y, z, u, v, part, q = [0, 0, 0]) => { pos.push(x, y, z); uv.push(u, v); a.push(part, ...q); return pos.length / 3 - 1; };
  const quad = (p, q, r, s) => index.push(p, q, r, p, r, s);
  const rand = (k) => { const s = Math.sin(k * 127.1 + 311.7) * 43758.5453; return s - Math.floor(s); };
  // the foam lies on the pool: it is drawn first
  const low = -h + 0.025, F = 10, foot = [];
  for (let i = 0; i <= F; i++) for (let j = 0; j <= F; j++) foot.push(vertex(run - 0.45 + 2.3 * i / F, low, (j / F - 0.5) * (w + 1.5), 0.25 + 0.75 * i / F, j / F, 1));
  for (let i = 0; i < F; i++) for (let j = 0; j < F; j++) quad(foot[i * (F + 1) + j], foot[i * (F + 1) + j + 1], foot[(i + 1) * (F + 1) + j + 1], foot[(i + 1) * (F + 1) + j]);
  // the sheet: a parabola
  const rows = [];
  for (let i = 0; i <= ROWS; i++) {
    const k = i / ROWS, row = [];
    for (let j = 0; j <= COLS; j++) row.push(vertex(-0.12 + (run + 0.12) * k, 0.015 - (h - 0.0) * k * k, (j / COLS - 0.5) * w * (1 - 0.06 * k), j / COLS, k, 0));
    rows.push(row);
  }
  for (let i = 0; i < ROWS; i++) for (let j = 0; j < COLS; j++) quad(rows[i][j], rows[i][j + 1], rows[i + 1][j + 1], rows[i + 1][j]);
  for (const [count, part] of [[DROPS, 2], [MIST, 3]]) {
    for (let k = 0; k < count; k++) {
      const q = [rand(k * 3 + part), rand(k * 3 + 1 + part), rand(k * 3 + 2 + part)], x = run - 0.1 + 0.3 * rand(k + 900), z = (rand(k + 500) - 0.5) * w;
      quad(...[[0, 0], [1, 0], [1, 1], [0, 1]].map(([u, v]) => vertex(x, low + 0.03, z, u, v, part, q)));
    }
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
  g.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2));
  g.setAttribute('a', new THREE.Float32BufferAttribute(a, 4));
  g.setIndex(index);
  g.boundingSphere = new THREE.Sphere(new THREE.Vector3(run, -h / 2, 0), h + 2.5);
  return g;
}

/** @param {{scene: THREE.Scene, camera: THREE.Camera, light: {value: THREE.Color}}} o */
export function createFalls({ scene, camera, light }) {
  const time = { value: 0 }, tiles = new Map(), at = new THREE.Vector3();
  const material = new THREE.ShaderMaterial({ name: 'falls', vertexShader: VERT, fragmentShader: FRAG, uniforms: { t: time, light }, transparent: true, depthWrite: false, side: THREE.DoubleSide });
  let warm = null;

  function make(f) {
    const m = new THREE.Mesh(geometry(f), material);
    m.name = 'fall';
    m.position.set(f.x, f.y, f.z);
    m.rotation.y = Math.atan2(-f.dz, f.dx);
    m.renderOrder = 3;                     // after the water
    m.castShadow = m.receiveShadow = false;
    scene.add(m);
    return m;
  }
  const drop = (m) => { scene.remove(m); m.geometry.dispose(); };

  return {
    addTile(key, list) { if (list?.length) tiles.set(key, list.map(make)); },
    removeTile(key) {
      tiles.get(key)?.forEach(drop);
      tiles.delete(key);
    },
    update(dt) {
      time.value = (time.value + dt) % 1000;
      camera.getWorldPosition(at);
      for (const list of tiles.values()) for (const m of list) m.visible = m.position.distanceToSquared(at) < RANGE * RANGE;
    },
    warm(p) {
      warm = make({ x: p.x, y: p.feet + 1, z: p.z - 3, dx: 0, dz: 1, w: 1, h: 1, run: 0.4 });
      warm.frustumCulled = false;
    },
    warmEnd() {
      if (warm) drop(warm);
      warm = null;
    },
  };
}
