import * as THREE from 'three';
import { asset, bytes } from './assets.js';
import { loadModel } from './gltf.js';
import { thingId } from './thingKinds.js';
import { trunkPoint } from './treeFall.js';

// The trees of the site (k16_meta.json `trees`, blender/build_site.py `place_trees`) and of the tiles of the territory
// (town.js `addSet`), in the manner of SpeedTree. The models come from blender/build_trees.py (public/trees.glb: the
// textures, public/trees/trees.bin and trees.json: the geometry).
//
// By the distance d from the main camera to the middle of a tree:
// - near (d < SWAP[1]): a bark mesh (2 levels) and cards that turn to the eye, each with the picture of a twig. From
//   THIN to L0 the cards become fewer and larger. A card has a rank (its place in a random order): it shrinks to
//   nothing when the part of the cards at this distance falls below its rank. Thus no card pops.
// - far: an impostor, one card with a picture of the whole tree from the nearest of 8 directions, lit with a normal
//   map. From SWAP[0] to SWAP[1] the two forms share the pixels by one dither pattern: each pixel has exactly one.
// The light, the wind and the fog are made in the vertex shaders (vertexLight.js), as for the grass: the fragment
// shaders read 1 or 2 textures.
//
// The impostors are static instances in chunks, on the GPU for good. The near parts are filled in each frame
// (`place`). Only the impostors cast shadows, turned to the light: the shadow map does not change with the camera.
//
// A tree in a crater is gone (terrain.dugAt at its foot), and comes back when the ground is rebuilt; a tree that lies
// stays, with its foot in the crater. Bullets go through the trees (no collision triangles: a crater would leave an
// invisible collider), but wear their trunks (`thru`); the player collides with the trunks only (`collide`).
//
// A tree leans, bends and lies by `fall` (`bend`): a turn of all above the height y0, spread over the length L of the
// trunk. A small L is a trunk that broke, a large one a young tree that bows. treeFall.js says when and how far.

const TICK = 0.5;              // seconds between 2 checks of the craters
const CELL = 8;                // m: the cells of the trunk grid
const TRUNK_H = 3;             // m: the height of the trunk cylinder of `collide`
const CHUNK = 128;             // m: the side of a chunk of impostors
const THIN = 10, L0 = 18;      // m: all cards up to THIN; level 0 up to L0
const PART = 0.34;             // the part of the cards from L0 on
const CARDS1 = PART * 1.15;    // the part of the list that level 1 draws (`grow` is 0 beyond it)
const SWAP = [40, 48];         // m: the change to the impostor
const OFF = [-2, -1];          // the same without the near parts (graphics option)
// The trees in the field of a magnifying sight count as nearer. Less than its real 4x: the main view draws them too
const SCOPE_ZOOM = 2;
const MIPS = 5;                // mip levels: the tiles of the atlases do not run together
const COVER = 0.25;            // more alpha for each mip level: a far crown keeps its cover
const CURVE = 0.35;            // the corners of a card lean outward (build_trees.py: the same number)
// The ambient occlusion makes thin cards darker (grass.js LIFT_AO)
const LIFT_AO = { cards: 1.2, impostor: 1.05 };
const IMP_TONE = { spruce: 0.86, pine: 0.76, pinelet: 0.80, other: 0.92 };      // the albedo of the impostor against the near tree
const IMP_COLS = 16, IMP_ROWS = 8, VIEWS = 8, VARIANTS = 4, LEAF_COLS = 8, BARK_W = 256, GUTTER = 8;      // the atlases (build_trees.py)
const CONIFER = new Set(['spruce', 'pine', 'pinelet']);
const f = (v) => { const s = String(+(+v).toFixed(6)); return /[.e]/.test(s) ? s : `${s}.0`; };
const _v = new THREE.Vector3();
const UPRIGHT = [0, 0, 0, 1];


// The dither of the change-over, the alpha rule of the mip levels, the output with and without alpha to coverage
const FRAGMENT_COMMON = /* glsl */ `
float dither(vec2 p) { return fract(52.9829189 * fract(dot(p, vec2(0.06711056, 0.00583715)))); }
float cover(float a, vec2 texels) {
  return a * (1.0 + clamp(log2(max(max(texels.x, texels.y), 1e-6)), 0.0, ${f(MIPS)}) * ${f(COVER)});
}
float cut(float a) {
#ifdef K16_AA
  a = clamp((a - 0.5) / max(fwidth(a), 1e-4) + 0.5, 0.0, 1.0);
  if (a <= 0.0) discard;
  return a;
#else
  if (a < 0.5) discard;
  return 1.0;
#endif
}
`;

/**
 * @param {object} o
 * @param {THREE.Scene} o.scene
 * @param {object} o.meta                    k16_meta.json: `trees` {kinds, list: [[kind, x, y, z, yaw, scale, ...optionalShape]]}, `ground`
 * @param {THREE.PerspectiveCamera} o.camera
 * @param {THREE.WebGLRenderer} o.renderer   the static shadows are drawn again when a tree goes or comes back
 * @param {object} o.terrain                 terrain.js: `dugAt`, `gen`, `baseY`
 * @param {object} o.gltfLoader              gltf.js
 * @param {object} o.light                   vertexLight.js
 * @param {object} o.scope                   scope.js: `active`, `camera`
 */
export async function setupTrees({ scene, meta, camera, renderer, terrain, gltfLoader, light, scope }) {
  const [table, bin, gltf] = await Promise.all([
    fetch(asset('trees/trees.json')).then((r) => r.json()),
    bytes('trees/trees.bin'),
    loadModel(gltfLoader, 'trees.glb'),
  ]);
  const mats = {};
  gltf.scene.traverse((o) => { if (o.isMesh) mats[o.material.name] = o.material; });
  const textures = {
    leaf: mats.k16_tree_leaf.map, bark: mats.k16_tree_bark.map, barkN: mats.k16_tree_bark.normalMap,
    imp: mats.k16_tree_impostor.map, impN: mats.k16_tree_impostor.normalMap,
  };
  for (const [name, t] of Object.entries(textures)) {
    if (t.mipmaps.length > MIPS) t.mipmaps.length = MIPS;
    t.wrapS = THREE.ClampToEdgeWrapping;
    t.wrapT = name.startsWith('bark') ? THREE.RepeatWrapping : THREE.ClampToEdgeWrapping;
    t.anisotropy = Math.min(4, renderer.capabilities.getMaxAnisotropy());
    t.needsUpdate = true;
    renderer.initTexture(t);
  }
  const kinds = meta.trees.kinds.map((name) => ({ name, ...table.kinds[name] }));
  const NK = kinds.length;
  const array = (type, get) => `${type}[${NK}](${kinds.map(get).join(', ')})`;
  const pxOf = (t) => [t.image.width, t.image.height];

  // ---------------------------------------------------------------- the shaders
  const uniforms = {
    ...light.uniforms,
    uEye: { value: new THREE.Vector3() }, uFwd: { value: new THREE.Vector3(0, 0, -1) }, uSide: { value: new THREE.Vector3(1, 0, 0) },
    uScoped: { value: 0 }, uSwap: { value: new THREE.Vector2(...SWAP) }, uLift: { value: 1 },
  };
  const VERTEX_COMMON = /* glsl */ `
attribute vec4 aTree;       // the foot, the scale (0 = the tree is in a crater)
attribute vec4 aSpin;       // cos and sin of the yaw, the hash of the tree, near: the distance d, impostor: the kind
attribute vec4 aShape;      // lean in world x,z per unit height, horizontal and vertical scale
uniform vec3 uEye, uFwd, uSide;
uniform float uScoped, uLift;
uniform vec2 uSwap;
const float H[${NK}] = ${array('float', (k) => f(k.h))};
const float R[${NK}] = ${array('float', (k) => f(k.crown.r))};
const float TRANS[${NK}] = ${array('float', (k) => (CONIFER.has(k.name) ? '0.3' : '1.0'))};
attribute vec4 aFall;       // the turn (rad) towards world x and z, the height where it begins, the length of the bow (m)
${light.glsl}
// trunkPoint (JavaScript) is the same rule
vec3 turned(vec3 v, float a) {
  float full = length(aFall.xy);
  if (full < 1e-4) return v;
  vec2 d = aFall.xy / full;
  float q = dot(v.xz, d), c = cos(a) - 1.0, s = sin(a);
  return v + vec3(d.x, 0.0, d.y) * (q * c + v.y * s) + vec3(0.0, v.y * c - q * s, 0.0);
}
float turnAt(float y) { return length(aFall.xy) * clamp((y - aFall.z) / max(aFall.w, 0.01), 0.0, 1.0); }
vec3 bent(vec3 p) {
  float full = length(aFall.xy);
  if (full < 1e-4 || p.y <= aFall.z) return p;
  vec2 d = aFall.xy / full;
  float L = max(aFall.w, 0.01), k = full / L, a = turnAt(p.y), over = max(p.y - aFall.z - L, 0.0), q = dot(p.xz, d);
  float along = (1.0 - cos(a)) / k + over * sin(a) + q * cos(a), up = aFall.z + sin(a) / k + over * cos(a) - q * sin(a);
  return vec3(p.x + d.x * (along - q), up, p.z + d.y * (along - q));
}
vec3 spin(vec3 p) { return vec3(p.x * aSpin.x + p.z * aSpin.y, p.y, p.z * aSpin.x - p.x * aSpin.y); }
// A shear retains a vertical root while its crown leans. The same transform is used by near bark, cards and impostors.
vec3 shapeVector(vec3 p) {
  vec3 q = vec3(p.x * aShape.z, p.y * aShape.w, p.z * aShape.z);
  q.xz += aShape.xy * q.y;
  return q;
}
vec3 shapeNormal(vec3 n) {
  return normalize(vec3(n.x / aShape.z, n.y / aShape.w - dot(n.xz, aShape.xy) / aShape.z, n.z / aShape.z));
}
// the whole tree in the wind; y = the height above the foot, h = the height of the tree
vec2 sway(float y, float h) {
  float t = max(y, 0.0) / h;
  return uWind.xy * uWind.z * 0.25 * t * t * max(0.0, 1.0 - length(aFall.xy)) * sin(uTime * 0.8 + 6.283 * aSpin.z);
}
vec3 lampLight(vec3 p) {      // the lamps of the yard, with the cap of lights.js for a middle albedo
  vec3 lamp = k16YardLight(p) / 3.14159;
  float top = 0.4 * max(lamp.r, max(lamp.g, lamp.b));
  return top > 0.6 ? lamp * (0.6 + 0.6 * (1.0 - exp((0.6 - top) / 0.6))) / top : lamp;
}
vec3 skyAt() { return texelFetch(uSkyIrr, ivec2(0), 0).rgb; }
// each tree has its own tone; a wet tree is darker
vec3 toneOf(float trans) {
  return mix(vec3(1.0), mix(vec3(0.88, 0.92, 0.85), vec3(1.10, 1.05, 1.0), aSpin.z), trans > 0.5 ? 1.0 : 0.5) * (1.0 - 0.2 * uWet);
}
// the light of the sun through the leaves, for an eye that looks against it
float through(vec3 toEye, float trans) { return 0.8 * trans * pow(max(dot(-toEye, uSunDir), 0.0), 3.0); }
const vec3 THROUGH = vec3(1.15, 1.0, 0.45);
// the height fog of autumn.js at the point p: what it adds; w = what it leaves of the colour
vec4 fogOf(vec3 p) {
  vec4 k16c = vec4(0.0);
  float vFogDepth = -(viewMatrix * vec4(p, 1.0)).z;
  vec3 vFogWorld = p;
  float left = 1.0;
  ${THREE.ShaderChunk.fog_fragment.replaceAll('gl_FragColor', 'k16c').replace(/#endif\s*$/, 'left = 1.0 - fogFactor;\n#endif')}
  return vec4(k16c.rgb, left);
}
`;

  const CARD_VERTEX = /* glsl */ `
attribute vec4 aCentre;     // the middle of the card, its size
attribute vec4 aU;          // the axis across, the roll
attribute vec4 aV;          // the axis along the twig, the part that turns to the eye
attribute vec4 aN;          // the normal, shade + 2 x (variant + ${VARIANTS} x kind)
${VERTEX_COMMON}
const float COUNT[${NK}] = ${array('float', (k) => f(k.cards.n))};
const float HANG[${NK}] = ${array('float', (k) => (k.name === 'willow' ? '1.0' : '0.0'))};
varying vec2 vUv;
varying vec3 vLight, vFogAdd;
flat varying float vFade;
// between the axis of the twig and the axis that faces the eye (build_trees.py pose: the same rule)
vec3 axis(vec3 own, vec3 board, float facing) {
  float d = dot(own, board), s = facing < 0.5 ? 1.0 : d / max(abs(d), 0.35 * facing);
  return normalize(mix(own * s, board, facing));
}
void main() {
  vUv = vec2(0.0);
  vLight = vFogAdd = vec3(0.0);
  gl_Position = vec4(2.0, 2.0, 2.0, 1.0);      // outside the view: no card
  float d = aSpin.w, code = floor(aN.w * 0.5), ao = aN.w - 2.0 * code;
  int kind = int(code) / ${VARIANTS};
  vFade = clamp((d - uSwap.x) / (uSwap.y - uSwap.x), 0.0, 1.0);
  float k = d < ${f(THIN)} ? 1.0 : mix(1.0, ${f(PART)}, clamp((d - ${f(THIN)}) / ${f(L0 - THIN)}, 0.0, 1.0));
  float rank = (float(gl_VertexID / 4) + 0.5) / COUNT[kind];
  float grow = clamp((1.15 * k - rank) / (0.15 * k), 0.0, 1.0);
  if (grow <= 0.0) return;
  float s = aTree.w, h = H[kind] * s * aShape.w, size = aCentre.w * s * grow * min(1.6, inversesqrt(k));
  vec3 local = shapeVector(spin(aCentre.xyz)) * s, centre = aTree.xyz + bent(local);
  float turn = turnAt(local.y);
  centre.xz += sway(local.y, h);
  vec3 toEye = normalize(uEye - centre);      // the place of the eye, not its direction: a turn of the head moves no leaf
  vec3 rb = vec3(toEye.z, 0.0, -toEye.x);
  float flat2 = dot(rb, rb);
  rb = flat2 > 1e-4 ? rb * inversesqrt(flat2) : uSide;
  vec3 ub = HANG[kind] > 0.5 ? vec3(0.0, -1.0, 0.0) : cross(toEye, rb);
  float cr = cos(aU.w), sr = sin(aU.w), phase = 6.283 * fract(rank * 97.0 + aSpin.z);
  vec3 right = axis(turned(spin(aU.xyz), turn), rb * cr + ub * sr, aV.w), up = axis(turned(spin(aV.xyz), turn), ub * cr - rb * sr, aV.w);
  // the wind: the card rocks in its plane and turns a little about its axis
  float rock = uWind.z * 0.10 * sin(uTime * 1.7 + phase), c2 = cos(rock), s2 = sin(rock);
  vec3 r2 = right * c2 + up * s2;
  up = up * c2 - right * s2;
  right = r2 * (1.0 - uWind.z * 0.12 * (0.5 + 0.5 * sin(uTime * 2.9 + 1.7 * phase)));
  int id = gl_VertexID & 3;
  vec2 corner = vec2(id == 1 || id == 2 ? 0.5 : -0.5, id > 1 ? 0.5 : -0.5);
  vec3 pos = centre + shapeVector(right * corner.x + up * corner.y) * size;
  vec3 n = shapeNormal(turned(spin(aN.xyz), turn) + ${f(2 * CURVE)} * (right * corner.x + up * corner.y));
  vUv = vec2((float(kind % ${LEAF_COLS}) + corner.x + 0.5) / ${f(LEAF_COLS)}, (float(kind / ${LEAF_COLS} * ${VARIANTS}) + mod(code, ${f(VARIANTS)}) + 0.5 - corner.y) / ${f(VARIANTS * Math.ceil(NK / LEAF_COLS))});
  // the light
  float trans = TRANS[kind], sh = k16SunShadow(centre + 0.5 * uSunDir);
  vec3 sun = uSunCol * mix(0.25, 1.0, sh) * mix(0.6, 1.0, ao) / 3.14159;
  vec3 L = sun * clamp((dot(n, uSunDir) + 0.35) / 1.35, 0.0, 1.0) + ao * (uSkyE * (0.65 + 0.35 * n.y) / 3.14159 + skyAt() + lampLight(centre));
  vec4 fog = fogOf(pos);
  vLight = (L + THROUGH * sun * through(toEye, trans)) * toneOf(trans) * uLift * fog.w;
  vFogAdd = fog.rgb;
  gl_Position = projectionMatrix * viewMatrix * vec4(pos, 1.0);
}`;
  const CARD_FRAGMENT = /* glsl */ `
uniform sampler2D uLeaf;
varying vec2 vUv;
varying vec3 vLight, vFogAdd;
flat varying float vFade;
${FRAGMENT_COMMON}
void main() {
  vec4 c = texture2D(uLeaf, vUv);
  float a = cover(c.a, fwidth(vUv * vec2(${pxOf(textures.leaf).map(f).join(', ')})));
  if (dither(gl_FragCoord.xy) < vFade) discard;
  a = cut(a);
  gl_FragColor = vec4(c.rgb * vLight + vFogAdd, a);
}`;

  const BARK_VERTEX = /* glsl */ `
attribute vec3 position3;
attribute vec3 aNor;
attribute vec3 aDir;        // along the branch
attribute vec3 aTex;        // u round the branch, v along it, tint
attribute vec2 aMore;       // shade, kind
${VERTEX_COMMON}
varying vec2 vUv;
varying vec3 vN, vT, vSun, vSky, vSkyE, vFogAdd, vTone;
flat varying float vFade;
const vec3 TINT[${NK}] = ${array('vec3', (k) => `vec3(${k.tint.map(f).join(', ')})`)};      // a pine above, the boughs of a birch
void main() {
  int kind = int(aMore.y);
  float s = aTree.w;
  vec3 local = shapeVector(spin(position3)) * s, pos = aTree.xyz + bent(local);
  float turn = turnAt(local.y);
  pos.xz += sway(local.y, H[kind] * s * aShape.w);
  vN = turned(shapeNormal(spin(aNor)), turn);
  vT = turned(shapeVector(spin(aDir)), turn);
  vUv = vec2((aMore.y * ${f(BARK_W)} + ${f(GUTTER)} + aTex.x * ${f(BARK_W - 2 * GUTTER)}) / ${f(BARK_W * NK)}, -aTex.y);
  vFade = clamp((aSpin.w - uSwap.x) / (uSwap.y - uSwap.x), 0.0, 1.0);
  vec4 fog = fogOf(pos);
  vSun = uSunCol * k16SunShadow(pos + 0.3 * vN + 0.3 * uSunDir) / 3.14159 * fog.w;
  vSky = (skyAt() + lampLight(pos + 0.1 * vN)) * aMore.x * fog.w;
  vTone = mix(vec3(1.0), TINT[kind], aTex.z) * (1.0 - 0.3 * uWet);
  vFogAdd = fog.rgb;
  vSkyE = uSkyE * aMore.x * fog.w / 3.14159;
  gl_Position = projectionMatrix * viewMatrix * vec4(pos, 1.0);
}`;
  const BARK_FRAGMENT = /* glsl */ `
uniform sampler2D uBark, uBarkN;
uniform vec3 uSunDir;
varying vec2 vUv;
varying vec3 vN, vT, vSun, vSky, vFogAdd, vTone, vSkyE;
flat varying float vFade;
${FRAGMENT_COMMON}
void main() {
#ifdef FADE
  if (dither(gl_FragCoord.xy) < vFade) discard;
#endif
  vec3 n = normalize(vN), t = normalize(vT - n * dot(vT, n)), m = texture2D(uBarkN, vUv).xyz * 2.0 - 1.0;
  n = normalize(cross(t, n) * m.x + t * m.y + n * m.z);
  vec3 L = vSun * max(dot(n, uSunDir), 0.0) + vSkyE * (0.65 + 0.35 * n.y) + vSky;
  gl_FragColor = vec4(texture2D(uBark, vUv).rgb * vTone * L + vFogAdd, 1.0);
}`;

  // The impostor. SHADOW = the caster in a shadow map: turned to the light, at each distance, without the wind.
  const IMPOSTOR_VERTEX = /* glsl */ `
${VERTEX_COMMON}
const float B[${NK}] = ${array('float', (k) => f(k.imp.b))};
const float TONE[${NK}] = ${array('float', (k) => f(IMP_TONE[k.name] ?? IMP_TONE.other))};
const float FOOT[${NK}] = ${array('float', (k) => f(k.imp.foot))};
varying vec2 vIn;               // the place in the tile (0..1, v down)
flat varying vec3 vTile;        // the columns of the 2 views, the row
flat varying float vMix, vFade;
flat varying vec3 vR, vU, vE, vSky, vTone;
flat varying float vBack;
varying vec4 vSun;              // the light of the sun, what the fog leaves
varying vec3 vFogAdd;
void main() {
  gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
  int kind = int(aSpin.w);
  float s = aTree.w, h = H[kind] * s * aShape.w;
  vec3 mid = aTree.xyz + bent(vec3(0.5 * h * aShape.x, 0.5 * h, 0.5 * h * aShape.y)), toEye;
#ifdef SHADOW
  vFade = 1.0;
  toEye = isOrthographic ? vec3(viewMatrix[0][2], viewMatrix[1][2], viewMatrix[2][2]) : normalize(cameraPosition - mid);
#else
  // the distance: the twin of distanceTo in \`place\`
  float d = distance(mid, uEye);
  toEye = (uEye - mid) / max(d, 1e-3);
  float along = d * dot(-toEye, uFwd), room = along * uScoped + R[kind] * s * aShape.z + 0.5 * h * length(aShape.xy);
  if (uScoped > 0.0 && along > 0.0 && d * d - along * along < room * room) d *= ${f(1 / SCOPE_ZOOM)};
  vFade = clamp((d - uSwap.x) / (uSwap.y - uSwap.x), 0.0, 1.0);
#endif
  if (s <= 0.0 || vFade <= 0.0) return;
  // the card stands in the frame of the tree, then it leans with it
  float full = length(aFall.xy);
  vec3 eye = turned(toEye, -full);
  vec2 flat2 = eye.xz;
  float len = length(flat2);
  flat2 = len > 1e-3 ? flat2 / len : vec2(0.0, 1.0);
  vec3 right = vec3(flat2.y, 0.0, -flat2.x), up = normalize(vec3(0.0, 1.0, 0.0) - 0.6 * eye.y * eye);
  vec2 at = vec2((gl_VertexID & 1) == 1 ? 1.0 : 0.0, float(gl_VertexID >> 1) * 0.5);
  float b = B[kind] * s;
  vec3 pos = right * (at.x - 0.5) * b * aShape.z + up * (at.y * 2.0 * b - FOOT[kind] * s) * aShape.w;
  pos.xz += aShape.xy * pos.y;
  // the card turns as one piece: with 3 rows of corners a bow would twist its picture
  vec3 pivot = vec3(0.0, 0.5 * aFall.z + 0.25 * aFall.w, 0.0);
  pos = aTree.xyz + pivot + turned(pos - pivot, full);
  vIn = vec2(at.x, 1.0 - at.y);
  // the 2 nearest of the pictures, by the direction to the eye in the frame of the tree
  float a = atan(flat2.x * aSpin.x - flat2.y * aSpin.y, flat2.x * aSpin.y + flat2.y * aSpin.x) / 6.2831853 * ${f(VIEWS)};
  float v0 = mod(floor(a) + ${f(VIEWS)}, ${f(VIEWS)}), col = float(kind & 1) * ${f(VIEWS)};
  vTile = vec3(col + v0, col + mod(v0 + 1.0, ${f(VIEWS)}), float(kind >> 1));
  vMix = smoothstep(0.3, 0.7, fract(a));
#ifndef SHADOW
  pos.xz += sway(at.y * 2.0 * b * aShape.w, h);
  float trans = TRANS[kind];
  vR = turned(right, full);
  vU = turned(up, full);
  vE = normalize(cross(vR, vU));
  vSky = skyAt() + lampLight(mid);
  vTone = toneOf(trans) * uLift * TONE[kind];
  vBack = through(toEye, trans);
  vec4 fog = fogOf(pos);
  vSun = vec4(uSunCol * mix(0.25, 1.0, k16SunShadow(pos + 0.55 * R[kind] * s * uSunDir)) / 3.14159, fog.w);
  vFogAdd = fog.rgb;
#endif
  gl_Position = projectionMatrix * viewMatrix * vec4(pos, 1.0);
}`;
  const IMPOSTOR_FRAGMENT = /* glsl */ `
uniform sampler2D uImp, uImpN;
uniform vec3 uSunDir, uSkyE;
varying vec2 vIn;
flat varying vec3 vTile;
flat varying float vMix, vFade;
flat varying vec3 vR, vU, vE, vSky, vTone;
flat varying float vBack;
varying vec4 vSun;
varying vec3 vFogAdd;
${FRAGMENT_COMMON}
const vec2 SCALE = vec2(${f(1 / IMP_COLS)}, ${f(1 / IMP_ROWS)});
void main() {
  vec2 dx = dFdx(vIn) * SCALE, dy = dFdy(vIn) * SCALE;
  float col = dither(gl_FragCoord.xy + 37.0) < vMix ? vTile.y : vTile.x;
  vec2 uv = (vec2(col, vTile.z) + vIn) * SCALE;
  vec4 c = textureGrad(uImp, uv, dx, dy);
#ifdef SHADOW
  if (c.a < 0.5) discard;
  gl_FragColor = vec4(1.0);
#else
  float a = cover(c.a, (abs(dx) + abs(dy)) * vec2(${pxOf(textures.imp).map(f).join(', ')}));
  if (dither(gl_FragCoord.xy) >= vFade) discard;
  a = cut(a);
  vec3 m = textureGrad(uImpN, uv, dx, dy).rgb;
  vec2 q = m.xy * 2.0 - 1.0;
  vec3 n = vR * q.x + vU * q.y + vE * sqrt(max(0.0, 1.0 - dot(q, q)));
  vec3 sun = vSun.rgb * mix(0.6, 1.0, m.b);
  vec3 L = sun * (clamp((dot(n, uSunDir) + 0.35) / 1.35, 0.0, 1.0) + vec3(1.15, 1.0, 0.45) * vBack) + m.b * (uSkyE * (0.65 + 0.35 * n.y) / 3.14159 + vSky);
  gl_FragColor = vec4(c.rgb * vTone * L * vSun.w + vFogAdd, a);
#endif
}`;

  const material = (name, vertexShader, fragmentShader, own, defines = {}, side = THREE.DoubleSide) => new THREE.ShaderMaterial({
    name, uniforms: { ...uniforms, ...own }, vertexShader, fragmentShader, side, fog: false, defines: { USE_FOG: '', FOG_EXP2: '', ...defines },
  });
  const liftOf = (v) => ({ value: v });
  const cardLift = liftOf(1), impLift = liftOf(1);
  const cardMat = material('k16_tree_cards', CARD_VERTEX, CARD_FRAGMENT, { uLeaf: { value: textures.leaf }, uLift: cardLift });
  const barkU = { uBark: { value: textures.bark }, uBarkN: { value: textures.barkN } };
  const barkMats = [
    material('k16_tree_bark', BARK_VERTEX, BARK_FRAGMENT, barkU, {}, THREE.FrontSide),
    material('k16_tree_bark_far', BARK_VERTEX, BARK_FRAGMENT, barkU, { FADE: '' }, THREE.FrontSide),
  ];
  const impU = { uImp: { value: textures.imp }, uImpN: { value: textures.impN }, uLift: impLift };
  const impMat = material('k16_tree_impostor', IMPOSTOR_VERTEX, IMPOSTOR_FRAGMENT, impU);
  const castMat = material('k16_tree_shadow', IMPOSTOR_VERTEX, IMPOSTOR_FRAGMENT, impU, { SHADOW: '' });
  let ao = true;
  // the picture in the scope has no ambient occlusion (`render` in autumn.js)
  const lift = (u, v) => (r, s, cam) => { u.value = ao && cam === camera ? v : 1; };

  // ---------------------------------------------------------------- the near parts: for each kind 2 levels of bark and cards
  const ball = new THREE.Sphere(new THREE.Vector3(), 1e6);
  const near = kinds.map((kind, k) => {
    // the cards: 4 vertices each
    const N = kind.cards.n, src = new Float32Array(bin, kind.cards.at, N * 16), card = new Float32Array(N * 64), index = new Uint16Array(N * 6);
    for (let i = 0; i < N; i++) {
      for (let c = 0; c < 4; c++) {
        card.set(src.subarray(i * 16, i * 16 + 16), (i * 4 + c) * 16);
        card[(i * 4 + c) * 16 + 15] += 2 * VARIANTS * k;
      }
      index.set([0, 1, 2, 0, 2, 3].map((v) => v + i * 4), i * 6);
    }
    const cards = new THREE.InterleavedBuffer(card, 16), cardIndex = new THREE.BufferAttribute(index, 1);
    const cardAttrs = { aCentre: [4, 0], aU: [4, 4], aV: [4, 8], aN: [4, 12] };
    const far = Math.ceil(CARDS1 * N);
    const base = kind.base;
    return kind.bark.map((b, level) => {
      const bark = new Float32Array(bin.slice(b.v, b.v + b.nv * 48)), rest = new Float32Array(b.nv * 2);
      for (let i = 0; i < b.nv; i++) {
        // the stem is darker under the crown and in it
        rest[2 * i] = 1 - 0.38 * THREE.MathUtils.smoothstep(bark[12 * i + 1], 0.8 * base, base);
        rest[2 * i + 1] = k;
      }
      const inst = { count: 0, cap: 0, tree: null, spin: null, shape: null, fall: null };
      const meshes = [];
      const make = (part, setup, mat, tris) => {
        const geo = new THREE.InstancedBufferGeometry();
        setup(geo);
        geo.boundingSphere = ball;
        geo.instanceCount = 0;
        const mesh = new THREE.Mesh(geo, mat);
        mesh.name = `tree_${part}_${kind.name}_${level}`;
        mesh.matrixAutoUpdate = false;
        mesh.frustumCulled = false;
        mesh.renderOrder = 1;
        mesh.visible = false;
        mesh.userData.tris = tris;
        scene.add(mesh);
        meshes.push(mesh);
        return mesh;
      };
      make('bark', (geo) => {
        const buf = new THREE.InterleavedBuffer(bark, 12), more = new THREE.InterleavedBuffer(rest, 2);
        geo.setAttribute('position3', new THREE.InterleavedBufferAttribute(buf, 3, 0));
        geo.setAttribute('aNor', new THREE.InterleavedBufferAttribute(buf, 3, 3));
        geo.setAttribute('aDir', new THREE.InterleavedBufferAttribute(buf, 3, 6));
        geo.setAttribute('aTex', new THREE.InterleavedBufferAttribute(buf, 3, 9));
        geo.setAttribute('aMore', new THREE.InterleavedBufferAttribute(more, 2, 0));
        geo.setIndex(new THREE.BufferAttribute(new Uint32Array(bin.slice(b.i, b.i + b.ni * 4)), 1));
      }, barkMats[level], b.ni / 3);
      make('cards', (geo) => {
        for (const [name, [n, at]] of Object.entries(cardAttrs)) geo.setAttribute(name, new THREE.InterleavedBufferAttribute(cards, n, at));
        geo.setIndex(cardIndex);
        geo.setDrawRange(0, 6 * (level ? far : N));
      }, cardMat, 2 * (level ? far : N)).onBeforeRender = lift(cardLift, LIFT_AO.cards);
      inst.meshes = meshes;
      inst.cards = level ? far : N;
      return inst;
    });
  });
  function reserve(inst, n) {
    if (n <= inst.cap) return;
    const old = inst.tree, was = inst.spin, hadShape = inst.shape, hadFall = inst.fall, count = inst.count;
    while (inst.cap < n) inst.cap = inst.cap ? 2 * inst.cap : 128;
    inst.tree = new THREE.InstancedBufferAttribute(new Float32Array(inst.cap * 4), 4).setUsage(THREE.DynamicDrawUsage);
    inst.spin = new THREE.InstancedBufferAttribute(new Float32Array(inst.cap * 4), 4).setUsage(THREE.DynamicDrawUsage);
    inst.shape = new THREE.InstancedBufferAttribute(new Float32Array(inst.cap * 4), 4).setUsage(THREE.DynamicDrawUsage);
    inst.fall = new THREE.InstancedBufferAttribute(new Float32Array(inst.cap * 4), 4).setUsage(THREE.DynamicDrawUsage);
    if (old) {
      inst.tree.array.set(old.array.subarray(0, 4 * count));
      inst.spin.array.set(was.array.subarray(0, 4 * count));
      inst.shape.array.set(hadShape.array.subarray(0, 4 * count));
      inst.fall.array.set(hadFall.array.subarray(0, 4 * count));
    }
    for (const { geometry } of inst.meshes) {
      geometry.dispose();
      geometry.setAttribute('aTree', inst.tree);
      geometry.setAttribute('aSpin', inst.spin);
      geometry.setAttribute('aShape', inst.shape);
      geometry.setAttribute('aFall', inst.fall);
    }
  }
  for (const levels of near) for (const inst of levels) reserve(inst, 1);

  // ---------------------------------------------------------------- the impostors: a mesh for each chunk
  const middle = (t, out) => trunkPoint(t, 0.5 * t.h, out);
  function makeChunk(name, list) {
    const n = list.length, tree = new Float32Array(4 * n), own = new Float32Array(4 * n), shape = new Float32Array(4 * n), fall = new Float32Array(4 * n), box = new THREE.Box3();
    list.forEach((t, i) => {
      tree.set([t.x, t.y, t.z, t.s], 4 * i);
      own.set([Math.cos(t.yaw), Math.sin(t.yaw), t.hash, t.kind], 4 * i);
      shape.set([t.leanX, t.leanZ, t.width, t.height], 4 * i);
      fall.set(t.fall, 4 * i);
      box.expandByPoint(_v.set(t.x, t.y + 0.5 * t.h, t.z));
      t.slot = i;
    });
    const geo = new THREE.InstancedBufferGeometry();
    geo.setAttribute('aTree', new THREE.InstancedBufferAttribute(tree, 4));
    geo.setAttribute('aSpin', new THREE.InstancedBufferAttribute(own, 4));
    geo.setAttribute('aShape', new THREE.InstancedBufferAttribute(shape, 4));
    geo.setAttribute('aFall', new THREE.InstancedBufferAttribute(fall, 4));
    geo.setIndex([0, 1, 3, 0, 3, 2, 2, 3, 5, 2, 5, 4]);
    geo.instanceCount = n;
    geo.boundingSphere = box.getBoundingSphere(new THREE.Sphere());
    geo.boundingSphere.radius += 25;
    const mesh = new THREE.Mesh(geo, impMat);
    mesh.name = name;
    mesh.matrixAutoUpdate = false;
    mesh.renderOrder = 2;
    mesh.castShadow = true;
    mesh.customDepthMaterial = mesh.customDistanceMaterial = castMat;
    mesh.userData.k16static = true;      // shadows.js: a static caster (renderer.shadowMap.needsUpdate when a tree goes)
    mesh.onBeforeRender = lift(impLift, LIFT_AO.impostor);
    scene.add(mesh);
    for (const t of list) t.chunk = mesh;
    return mesh;
  }

  // ---------------------------------------------------------------- the records and the trunk grid
  const ground = meta.ground;
  const inYard = (x, z) => x >= ground.x0 && x <= ground.x0 + (ground.nx - 1) * ground.cell
    && z >= ground.z0 && z <= ground.z0 + (ground.nz - 1) * ground.cell;
  const grid = new Map(), byId = new Map();
  const key = (i, k) => (i + 32768) * 65536 + (k + 32768);
  const cellOf = (t) => key(Math.floor(t.x / CELL), Math.floor(t.z / CELL));
  function record([kind, x, y, z, yaw, s, leanX = 0, leanZ = 0, width = 1, height = 1], yard) {
    const a = Math.sin(x * 12.9898 + z * 78.233) * 43758.5453;
    const t = { id: thingId(x, z), kind, x, y, z, foot: y, fall: [0, 0, 0, 1], down: false, yaw, s, leanX, leanZ, width, height, h: kinds[kind].h * s * height, r: kinds[kind].trunk * s * width, hash: a - Math.floor(a), yard, shown: true, d: 0, chunk: null, slot: 0 };
    const cell = cellOf(t);
    let c = grid.get(cell);
    if (!c) grid.set(cell, c = []);
    c.push(t);
    byId.set(t.id, t);
    return t;
  }
  const trees = meta.trees.list.map((row) => record(row, inYard(row[1], row[3])));
  const yardTrees = trees.filter((t) => t.yard);
  const chunks = new Map();
  for (const t of trees) {
    const id = `${Math.floor(t.x / CHUNK)}_${Math.floor(t.z / CHUNK)}`;
    if (!chunks.has(id)) chunks.set(id, []);
    chunks.get(id).push(t);
  }
  for (const [id, list] of chunks) makeChunk(`trees_site_${id}`, list);

  // the trees of the territory tiles (town.js): each set is one chunk
  const sets = new Map();        // key -> { mesh, trees }
  let wait = 0, gen = -1;
  function addSet(name, rows) {
    if (sets.has(name)) removeSet(name);
    if (!rows.length) return;
    const own = rows.map((row) => record(row, false));
    sets.set(name, { mesh: makeChunk(`trees_${name}`, own), trees: own });
    gen = -1;      // the craters under them
    api.onSet?.(own);
  }
  function* dugTrees() {
    yield* yardTrees;
    for (const s of sets.values()) yield* s.trees;
  }
  function removeSet(name) {
    const set = sets.get(name);
    if (!set) return;
    sets.delete(name);
    scene.remove(set.mesh);
    set.mesh.geometry.dispose();
    for (const t of set.trees) {
      const id = cellOf(t), c = grid.get(id), i = c ? c.indexOf(t) : -1;
      if (i >= 0) c.splice(i, 1);
      if (c && !c.length) grid.delete(id);
      if (byId.get(t.id) === t) byId.delete(t.id);
    }
  }
  function eachNear(x, z, r, fn) {
    const i0 = Math.floor((x - r) / CELL), i1 = Math.floor((x + r) / CELL);
    const k0 = Math.floor((z - r) / CELL), k1 = Math.floor((z + r) / CELL);
    for (let i = i0; i <= i1; i++) {
      for (let k = k0; k <= k1; k++) {
        const c = grid.get(key(i, k));
        if (c) for (const t of c) if (t.shown && (t.x - x) ** 2 + (t.z - z) ** 2 < r * r) fn(t);
      }
    }
  }

  // ---------------------------------------------------------------- the near list of a frame
  let volume = true, warming = null;
  const picked = [], byDistance = (a, b) => a.d - b.d;
  const _vp = new THREE.Matrix4(), _frustum = new THREE.Frustum(), _ball = new THREE.Sphere(), _mid = new THREE.Vector3(), _fwd = new THREE.Vector3();
  const reach = SWAP[1];
  let scoped = 0;      // the tangent of half the field of the sight at the eye, 0 = none (scope.js)
  // the distance of a tree: the twin of the rule in IMPOSTOR_VERTEX. `_mid` = the middle of the tree after the call
  function distanceTo(t) {
    const eye = camera.position, d = middle(t, _mid).distanceTo(eye);
    if (!scoped) return d;
    const along = (_mid.x - eye.x) * _fwd.x + (_mid.y - eye.y) * _fwd.y + (_mid.z - eye.z) * _fwd.z;
    const room = along * scoped + kinds[t.kind].crown.r * t.s * t.width + 0.5 * t.h * Math.hypot(t.leanX, t.leanZ);
    return along > 0 && d * d - along * along < room * room ? d / SCOPE_ZOOM : d;
  }
  function pick(t) {
    if (!t.shown) return;
    const d = distanceTo(t);
    if (d >= reach) return;
    _ball.center.copy(_mid);
    _ball.radius = 0.6 * t.h + 1 + 0.5 * t.h * Math.hypot(t.leanX, t.leanZ);
    if (!_frustum.intersectsSphere(_ball)) return;
    t.d = d;
    picked.push(t);
  }
  function put(inst, t, d) {
    reserve(inst, inst.count + 1);
    const a = inst.tree.array, b = inst.spin.array, c = inst.shape.array, i = 4 * inst.count++;
    a[i] = t.x; a[i + 1] = t.y; a[i + 2] = t.z; a[i + 3] = t.s;
    b[i] = Math.cos(t.yaw); b[i + 1] = Math.sin(t.yaw); b[i + 2] = t.hash; b[i + 3] = d;
    inst.fall.array.set(t.fall ?? UPRIGHT, i);
    c[i] = t.leanX ?? 0; c[i + 1] = t.leanZ ?? 0; c[i + 2] = t.width ?? 1; c[i + 3] = t.height ?? 1;
  }
  /** Once in a frame, with the final camera of the frame, after vertexLight.update. */
  function place() {
    const eye = camera.position, m = camera.matrixWorld.elements;
    scoped = scope.active ? Math.tan(THREE.MathUtils.degToRad(0.55 * scope.camera.fov)) : 0;
    uniforms.uEye.value.copy(eye);
    uniforms.uSide.value.set(m[0], m[1], m[2]);
    uniforms.uFwd.value.copy(_fwd.set(-m[8], -m[9], -m[10]));
    uniforms.uScoped.value = scoped;
    for (const levels of near) for (const inst of levels) inst.count = 0;
    picked.length = 0;
    if (volume) {
      _frustum.setFromProjectionMatrix(_vp.multiplyMatrices(camera.projectionMatrix, camera.matrixWorldInverse));
      if (scoped) {      // the trees in the scope are near up to SCOPE_ZOOM x the distance
        for (const t of trees) pick(t);
        for (const set of sets.values()) for (const t of set.trees) pick(t);
      } else eachNear(eye.x, eye.z, reach, pick);
      picked.sort(byDistance);
      for (const t of picked) put(near[t.kind][t.d < L0 ? 0 : 1], t, t.d);
    }
    if (warming) for (const t of warming) put(near[t.kind][t.d < L0 ? 0 : 1], t, t.d);
    for (const levels of near) {
      for (const inst of levels) {
        for (const mesh of inst.meshes) {
          mesh.visible = inst.count > 0;
          mesh.geometry.instanceCount = inst.count;
        }
        if (!inst.count) continue;
        for (const a of [inst.tree, inst.spin, inst.shape, inst.fall]) {
          a.clearUpdateRanges();
          a.addUpdateRange(0, 4 * inst.count);
          a.needsUpdate = true;
        }
      }
    }
  }

  const _push = { normal: new THREE.Vector3(), depth: 0 }, _c = new THREE.Vector3(), _at = new THREE.Vector3();
  /** The place where the trunk of `t` is at the height `y` over its foot, for a tree that stands or leans. */
  function trunkOver(t, y, out) {
    const [fx, fz, y0, L] = t.fall, full = Math.hypot(fx, fz);
    if (full < 1e-4 || y <= y0) return out.set(t.x + t.leanX * y, t.y + y, t.z + t.leanZ * y);
    const s = Math.max(0, y - y0 - 0.5 * L) * Math.tan(Math.min(full, 1.3)) / full;      // the bow ends about in its middle
    return out.set(t.x + t.leanX * y + fx * s, t.y + y, t.z + t.leanZ * y + fz * s);
  }
  const write = (t, name, i, v) => {
    const a = t.chunk.geometry.attributes[name];
    a.array[4 * t.slot + i] = v;
    a.needsUpdate = true;
  };
  const api = {
    addSet,
    removeSet,
    place,
    /** Calls `fn(t)` for each shown tree within `r` m of (x, z): `t.x`, `t.y` (the ground), `t.z`, `t.kind`, `t.r`. */
    near: eachNear,
    /** Each TICK seconds after a change of the ground: the trees in a crater go, the others come back. */
    update(dt) {
      wait -= dt;
      if (wait > 0) return;
      wait = TICK;
      if (terrain.gen === gen) return;
      gen = terrain.gen;
      let changed = false;
      for (const t of dugTrees()) {
        const dug = terrain.dugAt(t.x, t.z), shown = !dug || t.down, y = dug && t.down ? terrain.surfaceY(t.x, t.z) : t.foot;
        if (shown === t.shown && y === t.y) continue;
        t.shown = shown;
        t.y = y;
        write(t, 'aTree', 1, y);
        write(t, 'aTree', 3, shown ? t.s : 0);
        changed = true;
      }
      if (changed) renderer.shadowMap.needsUpdate = true;
    },
    /**
     * The trunks (sloping cylinders, TRUNK_H high) push a capsule (`start`, `end`, `radius`) out: { normal, depth }
     * (reused) of the deepest contact, or null. The same form as lights.collide.
     */
    collide(cap) {
      let found = false;
      _push.depth = 0;
      const i0 = Math.floor((Math.min(cap.start.x, cap.end.x) - cap.radius - 1) / CELL);
      const i1 = Math.floor((Math.max(cap.start.x, cap.end.x) + cap.radius + 1) / CELL);
      const k0 = Math.floor((Math.min(cap.start.z, cap.end.z) - cap.radius - 1) / CELL);
      const k1 = Math.floor((Math.max(cap.start.z, cap.end.z) + cap.radius + 1) / CELL);
      for (let i = i0; i <= i1; i++) {
        for (let k = k0; k <= k1; k++) {
          const c = grid.get(key(i, k));
          if (!c) continue;
          for (const t of c) {
            if (!t.shown || t.down) continue;
            for (const at of [0, 0.5, 1]) {
              _c.lerpVectors(cap.start, cap.end, at);
              if (_c.y < t.y - cap.radius || _c.y > t.y + TRUNK_H + cap.radius) continue;
              trunkOver(t, Math.max(0, _c.y - t.y), _at);
              const dx = _c.x - _at.x, dz = _c.z - _at.z, d = Math.hypot(dx, dz), depth = cap.radius + t.r - d;
              if (d === 0 || depth <= _push.depth) continue;
              _push.depth = depth;
              _push.normal.set(dx / d, 0, dz / d);
              found = true;
            }
          }
        }
      }
      return found ? _push : null;
    },
    trunkOver,
    /** treeFall.js: the trees of a tile are there; the tree with the number `id`; all trees that are loaded. */
    onSet: null,
    get: (id) => byId.get(id) ?? null,
    all: () => byId.values(),
    /** Tree `t` turns by the vector (x, z) (rad), above y0 (m) over the length L (m). */
    bend(t, x, z, y0, L) {
      [x, z, y0, L].forEach((v, i) => { t.fall[i] = v; write(t, 'aFall', i, v); });
    },
    /** A tree fell or stands again: the test of the craters runs again. */
    recheck() { gen = -1; },
    crown: (t) => ({ y: kinds[t.kind].crown.y * t.s * t.height, r: kinds[t.kind].crown.r * t.s * t.width }),
    conifer: (t) => CONIFER.has(kinds[t.kind].name),
    /** The trunks that the segment (o, d, len) goes through, the nearest first: [{ t, s (m), y (height, m), r }, ...]. */
    thru(o, d, len, out = []) {
      out.length = 0;
      const flat = d.x * d.x + d.z * d.z;
      if (flat < 1e-4) return out;
      eachNear(o.x + 0.5 * len * d.x, o.z + 0.5 * len * d.z, 0.5 * len * Math.sqrt(flat) + 4, (t) => {
        if (t.down) return;
        let s = ((t.x - o.x) * d.x + (t.z - o.z) * d.z) / flat, y = o.y + d.y * s - t.y;
        if (y > 0 && (t.leanX || t.leanZ || t.fall[0] || t.fall[1])) {      // it leans: once more, at the height of the hit
          trunkOver(t, y, _at);
          s = ((_at.x - o.x) * d.x + (_at.z - o.z) * d.z) / flat;
          y = o.y + d.y * s - t.y;
        }
        if (s < 0 || s > len || y < 0 || y > 0.75 * t.h) return;
        trunkOver(t, y, _at);
        const r = Math.max(0.015, t.r * (1 - 0.8 * y / t.h));
        if (Math.hypot(o.x + d.x * s - _at.x, o.z + d.z * s - _at.z) < r) out.push({ t, s, y, r });
      });
      return out.sort((a, b) => a.s - b.s);
    },
    /** The warm-up (main.js): a tree of each kind stands 6 m from `at` in each near form, so their programs compile. */
    warm(at) {
      warming = [];
      kinds.forEach((kind, k) => {
        const x = at.x + 6, z = at.z + (k - (NK - 1) / 2) * 1.5;
        for (const d of [10, 35, 44]) warming.push({ kind: k, x, y: terrain.baseY(x, z), z, yaw: 0, s: 1, hash: 0.5, d });
      });
      renderer.shadowMap.needsUpdate = true;
    },
    warmEnd() {
      warming = null;
      renderer.shadowMap.needsUpdate = true;
    },
    /**
     * `trees`, `shown`, `yard` (trees in the yard), `kinds` (count of each kind); of the last frame: `near` (the near
     * trees of the 2 levels), `cards`, `triangles` (of the near trees, and 4 for each impostor of the site); `chunks`,
     * `sets`, `setTrees` (the trees of the tiles).
     */
    state() {
      const count = {}, levels = [0, 0];
      let shown = 0, cards = 0, triangles = 0, setTrees = 0;
      for (const t of trees) {
        count[kinds[t.kind].name] = (count[kinds[t.kind].name] ?? 0) + 1;
        if (t.shown) shown++;
      }
      for (const kind of near) {
        kind.forEach((inst, l) => {
          levels[l] += inst.count;
          cards += inst.count * inst.cards;
          for (const mesh of inst.meshes) triangles += inst.count * mesh.userData.tris;
        });
      }
      for (const s of sets.values()) setTrees += s.trees.length;
      return { trees: trees.length, shown, yard: yardTrees.length, kinds: count, near: levels, cards, nearTriangles: triangles,
        triangles: triangles + 4 * (shown + setTrees), chunks: chunks.size, sets: sets.size, setTrees };
    },
    /** Graphics option `trees3d`: false = the impostors at each distance. */
    get volume() { return volume; },
    set volume(on) {
      volume = !!on;
      uniforms.uSwap.value.fromArray(volume ? SWAP : OFF);
    },
    /** Graphics option `ao`: see LIFT_AO. */
    get ao() { return ao; },
    set ao(on) { ao = !!on; },
    /** Graphics option `aa` (4 × MSAA of the view): alpha to coverage, smoother edges. */
    get aa() { return cardMat.alphaToCoverage; },
    set aa(on) {
      if (cardMat.alphaToCoverage === !!on) return;
      for (const m of [cardMat, impMat]) {
        m.alphaToCoverage = !!on;
        if (on) m.defines.K16_AA = '';
        else delete m.defines.K16_AA;
        m.needsUpdate = true;
      }
    },
  };
  return api;
}
