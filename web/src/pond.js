import * as THREE from 'three';
import { RAW, BACK, withIndex } from './lod.js';
import { SSR } from './autumn.js';
import { t } from './i18n.js';

// The pond in the yard of house 16 and its willows (blender/build_pond.py; k16_meta.json `pond`).
//
// The build exports the water surface (`pond_water`: a grid at the water level, its vertex colour is the depth of the
// water) and the leaf cards of the willows (`pond_leaves`: 2 faces for each card, one for each side, with the
// normals of a round crown). The bark, the stump, the logs and the bench are static cells of the yard
// (solid__K0_pond): they collide and take bullet holes as the rest of the yard.
//
// The water: a dark, murky late-October pond. Its colour and its alpha come from the depth (clear at the shore), with
// patches of duckweed (thicker at the shore) and floating willow leaves. The wind moves small ripples; the rain makes
// rings. The sky is reflected through the environment map (roughness 0.035). The water does not collide: a player
// wades on the bottom, slower (`slow`).
//
// The willow leaves: alpha-tested cards. The alpha grows with the mip level (as trees.js), so that a far crown keeps
// its leaves. The lower end of a card sways in the wind (vertex shader; the shadow maps keep the cards at rest).

// Straighten a distant willow strand while retaining the original endpoints,
// atlas UVs, winding, wind and both faces. Each of the 8 triangles of a
// connected card contains one of the four corners at v = 0 or v = 1.
// Check the packed topology before replacing the index. A packer that splits
// or mixes cards must keep the original geometry instead.
function farWillowIndex(g) {
  const { uv, position } = g.attributes, src = g.index.array;
  const dst = new src.constructor(src.length / 2);
  let n = 0;
  if (src.length % 24) return null;
  for (let i = 0; i < src.length; i += 24) {
    let a = -1, b = -1, c = -1, d = -1;
    for (let j = i; j < i + 24; j++) {
      const k = src[j], v = uv.getY(k);
      if (v !== 0 && v !== 1) continue;
      const left = v === 0 ? a : c;
      const first = left < 0 || uv.getX(k) === uv.getX(left);
      const old = first ? left : (v === 0 ? b : d);
      if (old >= 0 && old !== k && (uv.getX(k) !== uv.getX(old) ||
          position.getX(k) !== position.getX(old) || position.getY(k) !== position.getY(old) ||
          position.getZ(k) !== position.getZ(old))) return null;
      if (v === 0) { if (first) a = k; else b = k; }
      else { if (first) c = k; else d = k; }
    }
    if (a < 0 || b < 0 || c < 0 || d < 0) return null;
    if (uv.getX(a) !== uv.getX(c)) { const t = c; c = d; d = t; }
    if (uv.getX(a) !== uv.getX(c) || uv.getX(b) !== uv.getX(d)) return null;
    dst[n++] = a; dst[n++] = b; dst[n++] = c;
    dst[n++] = b; dst[n++] = d; dst[n++] = c;
    dst[n++] = a; dst[n++] = c; dst[n++] = b;
    dst[n++] = b; dst[n++] = c; dst[n++] = d;
  }
  return dst;
}

const LEAF_COVER = 0.22;      // more alpha for each mip level of the leaf atlas
const WADE_SLOW = 0.55;       // the speed of a player in water up to the knees is this part lower
const WADE_FULL = 0.6;        // m of water at which the speed is lowest

const WATER_GLSL = /* glsl */ `
uniform float uPondTime;
uniform float uPondRain;
uniform float uPondWind;
varying vec3 vPondP;
float pondHash(vec2 p) { p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); }
float pondNoise(vec2 p) {
  vec2 i = floor(p), f = fract(p);
  f = f * f * (3.0 - 2.0 * f);
  return mix(mix(pondHash(i), pondHash(i + vec2(1.0, 0.0)), f.x), mix(pondHash(i + vec2(0.0, 1.0)), pondHash(i + vec2(1.0, 1.0)), f.x), f.y);
}
vec2 pondGrad(vec2 p) {
  const float e = 0.07;
  return vec2(pondNoise(p + vec2(e, 0.0)) - pondNoise(p - vec2(e, 0.0)), pondNoise(p + vec2(0.0, e)) - pondNoise(p - vec2(0.0, e))) / (2.0 * e);
}
// one floating leaf per cell: a narrow willow leaf or a rounder leaf of the yard, turned at random; 1 inside it
float pondLeaf(vec2 p, float scale, float density, inout vec3 col) {
  vec2 q = p * scale, c = floor(q), f = fract(q) - (vec2(pondHash(c + 3.1), pondHash(c + 7.7)) * 0.5 + 0.25);
  float a = pondHash(c + 11.3) * 6.2832, narrow = step(0.35, pondHash(c + 2.9));
  vec2 d = mat2(cos(a), -sin(a), sin(a), cos(a)) * f;
  d.y *= mix(1.8, 4.2, narrow);
  float m = step(1.0 - density, pondHash(c)) * (1.0 - smoothstep(0.13, 0.17, length(d)));
  float t = pondHash(c + 1.3);
  vec3 lc = t < 0.45 ? vec3(0.40, 0.30, 0.035) : t < 0.75 ? vec3(0.22, 0.13, 0.03) : vec3(0.12, 0.10, 0.03);
  col = mix(col, lc, m);
  return m;
}
`;

// The reflection of the lake: a march of the reflected ray in the picture of the last frame (autumn.js `mirror`), with
// long steps far away: a tree on the other bank is 200 m from the surface point that mirrors it.
const LAKE_GLSL = /* glsl */ `
uniform highp sampler2D uK16PrevCol; uniform highp sampler2D uK16PrevDepth; uniform mat4 uK16PrevVP; uniform vec3 uK16PrevNF;
float lakeZ(float d) { return uK16PrevNF.x * uK16PrevNF.y / (uK16PrevNF.y - (uK16PrevNF.y - uK16PrevNF.x) * d); }
vec4 lakeSsr(vec3 p, vec3 r) {
  if (uK16PrevNF.z < 0.5) return vec4(0.0);
  vec2 res = vec2(textureSize(uK16PrevDepth, 0));
  float st = 0.25 + 0.012 * distance(p, cameraPosition), t = st * (0.6 + 0.8 * fract(52.9829189 * fract(dot(gl_FragCoord.xy, vec2(0.06711056, 0.00583715))))), pt = 0.0;
  for (int i = 0; i < 22; i++) {
    vec4 c = uK16PrevVP * vec4(p + r * t, 1.0);
    if (c.w <= 0.0) break;
    vec2 uv = c.xy / c.w * 0.5 + 0.5;
    if (any(lessThan(uv, vec2(0.0))) || any(greaterThan(uv, vec2(1.0)))) break;
    float sd = texelFetch(uK16PrevDepth, ivec2(uv * res), 0).r, dz = c.w - lakeZ(sd);
    if (sd < 1.0 && dz > 0.0 && dz < 1.5 + 2.0 * (t - pt)) {
      float a = pt, b = t;
      for (int k = 0; k < 5; k++) {
        float m = 0.5 * (a + b); vec4 cm = uK16PrevVP * vec4(p + r * m, 1.0); vec2 um = clamp(cm.xy / cm.w * 0.5 + 0.5, 0.0, 1.0);
        if (cm.w > lakeZ(texelFetch(uK16PrevDepth, ivec2(um * res), 0).r)) b = m; else a = m;
      }
      vec4 cb = uK16PrevVP * vec4(p + r * b, 1.0); vec2 ub = cb.xy / cb.w * 0.5 + 0.5; vec2 e = min(ub, 1.0 - ub);
      return vec4(min(texture(uK16PrevCol, ub).rgb, vec3(8.0)), smoothstep(0.0, 0.06, min(e.x * 1.5, e.y)));
    }
    pt = t; st *= 1.27; t += st;
  }
  return vec4(0.0);
}
`;

/**
 * @param {object} o
 * @param {THREE.Object3D} o.root      the scene of k16.glb (the nodes `pond_water`, `pond_leaves` and `pond_leaves_house`)
 * @param {object} o.meta              k16_meta.json: `pond` {water, poly, box, depth}
 * @param {object} o.autumn            autumn.js: `state()` (the rain)
 * @returns {{ update(dt: number): void, slow(x: number, feet: number, z: number): number,
 *   where(x: number, z: number, feet: number): (string | null), depth(x: number, z: number, feet: number): number, state(): object, aa: boolean }}
 */
export function setupPond({ root, meta, autumn }) {
  const P = meta.pond, poly = P.poly;
  const [bx0, bz0, bx1, bz1] = P.box;
  const time = { value: 0 }, rain = { value: 0 }, wind = { value: 0.4 };
  const water = root.getObjectByName('pond_water'), leaves = root.getObjectByName('pond_leaves');
  // the willows behind house 16 (build_pond.py WILLOWS `house_*`): their own mesh with the same material
  const leavesHouse = root.getObjectByName('pond_leaves_house');

  // ---------------------------------------------------------------- the water
  /**
   * The water shader on a MeshStandardMaterial. The pond reads the depth of the water from the vertex colour
   * (build_pond.py); `river` (the water bodies of the territory, town.js) has no vertex colour: the water is deep
   * everywhere, without duckweed and with few leaves. `flow` (blender/detail_water.py): running water, clear and brown over
   * its bed; the vertex colour is (depth / 4 m, 0.5 + the velocity along x and z / 2 m/s).
   */
  function patchWater(wm, kind) {
    const river = kind === 'river', lake = kind === 'lake', flow = kind === 'flow';
    wm.transparent = true;
    wm.depthWrite = true;           // the bottom is drawn before (opaque); rain and smoke under the surface are hidden
    wm.envMapIntensity = 1.0;       // autumn.patch gives a material without weather the light of a room
    wm.metalness = 0;
    const prev = wm.onBeforeCompile;
    wm.onBeforeCompile = (shader, r) => {
    prev.call(wm, shader, r);
    Object.assign(shader.uniforms, { uPondTime: time, uPondRain: rain, uPondWind: wind });
    if (river) shader.defines = { ...shader.defines, K16_RIVER: '' };
    if (flow) shader.defines = { ...shader.defines, K16_FLOW: '' };
    if (lake) { shader.defines = { ...shader.defines, K16_LAKE: '' }; Object.assign(shader.uniforms, SSR); }
    shader.vertexShader = 'varying vec3 vPondP;\n' + shader.vertexShader.replace('#include <project_vertex>',
      '#include <project_vertex>\nvPondP = (modelMatrix * vec4(transformed, 1.0)).xyz;');
    shader.fragmentShader = WATER_GLSL + (lake ? LAKE_GLSL : '') + shader.fragmentShader
      .replace('#include <color_fragment>', /* glsl */ `
        #ifdef K16_RIVER
        float pDepth = 1.0;
        #else
        float pDepth = vColor.r;                       // metres of water (build_pond.py)
        #endif
        #ifdef K16_LAKE
        pDepth = vColor.r * 8.0;                       // build_lake.py DEEP
        #endif
        vec2 pP = vPondP.xz;
        #ifdef K16_FLOW
        pDepth = vColor.r * 4.0;                       // detail_water.py DEEP
        vec2 pVel = (vColor.gb - 0.5) * 2.0;           // m/s
        // the picture runs with the water: two copies, half a period apart; each starts again while the other one shows
        float pPh = fract(uPondTime * 0.3), pPh2 = fract(uPondTime * 0.3 + 0.5), pMix = abs(1.0 - 2.0 * pPh);
        vec2 pA = pP - pVel * (pPh - 0.5) / 0.3, pB = pP - pVel * (pPh2 - 0.5) / 0.3 + 7.31;
        #endif
        // duckweed (the owner's photo): a mat of fronds over half of the water, more at the shore, with gaps of open
        // water; the fronds are a fine noise that fades out far away (no flicker)
        vec2 pR = mat2(0.8, -0.6, 0.6, 0.8) * pP;            // turned: no edges along the axes of the noise
        float pWeed = 0.55 * pondNoise(pP * 0.42 + 3.1) + 0.3 * pondNoise(pR * 1.3 + 9.4) + 0.15 * pondNoise(pR.yx * 3.7);
        pWeed = smoothstep(0.45, 0.55, pWeed + 0.3 * (1.0 - smoothstep(0.04, 0.45, pDepth)));
        #if defined(K16_RIVER) || defined(K16_LAKE) || defined(K16_FLOW)
        pWeed = 0.0;
        #endif
        float pFw = length(fwidth(pP));                       // metres of water in one pixel
        float pFar = smoothstep(0.02, 0.09, pFw);
        float pSpeck = 0.6 * mix(pondNoise(pR * 26.0), 0.5, smoothstep(0.01, 0.03, pFw)) + 0.4 * mix(pondNoise(pP * 61.0), 0.5, smoothstep(0.004, 0.012, pFw));
        // small gaps of open water in the mat
        float pGap = 0.6 * pondNoise(pR * 4.3 + 4.0) + 0.4 * pondNoise(pR.yx * 9.1 + 1.7);
        pWeed *= mix(smoothstep(0.24, 0.34, pGap), 1.0, pFar);
        vec3 pCol = mix(vec3(0.045, 0.040, 0.022), vec3(0.010, 0.014, 0.008), smoothstep(0.0, 0.5, pDepth));
        pCol = mix(pCol, mix(vec3(0.020, 0.030, 0.007), vec3(0.052, 0.062, 0.016), pSpeck), pWeed);
        #ifdef K16_RIVER
        float pLeaf = pondLeaf(pP, 3.1, 0.03 * (1.0 - 0.8 * pFar), pCol);
        #else
        float pLeaf = pondLeaf(pP, 3.1, (0.12 + 0.25 * (1.0 - smoothstep(0.05, 0.6, pDepth))) * (1.0 - 0.8 * pFar), pCol);
        pLeaf = max(pLeaf, pondLeaf(pP + 0.41, 5.3, 0.1 * (1.0 - pFar), pCol));
        #endif
        float pFlat = max(pWeed, pLeaf);
        diffuseColor.rgb = pCol;
        diffuseColor.a = smoothstep(0.0, 0.12, pDepth) * mix(0.93, 1.0, pFlat);
        #ifdef K16_LAKE
        {
          // clear water: the bottom shows through; the way of the view through the water takes the light (red first)
          vec3 pV = normalize(cameraPosition - vPondP);
          float pWay = pDepth / max(0.32, sqrt(1.0 - (1.0 - pV.y * pV.y) / 1.77));      // refracted
          float pMurk = 1.0 - exp(-0.55 * pWay);
          vec3 pBody = mix(vec3(0.052, 0.074, 0.036), vec3(0.006, 0.026, 0.024), smoothstep(0.3, 4.5, pDepth));
          pBody *= 0.85 + 0.3 * pondNoise(pP * 0.021 + 5.0);
          float pLv = pondLeaf(pP, 2.3, 0.10 * (1.0 - smoothstep(0.1, 1.3, pDepth)) * (1.0 - pFar), pBody);
          pFlat = pLv;
          diffuseColor.rgb = pBody;
          diffuseColor.a = max(pLv, smoothstep(0.0, 0.05, pDepth) * mix(0.10, 1.0, pMurk));
        }
        #endif
        #ifdef K16_FLOW
        {
          // brown bog water: the bed shows through where it is shallow
          vec3 pV = normalize(cameraPosition - vPondP);
          float pWay = pDepth / max(0.32, sqrt(1.0 - (1.0 - pV.y * pV.y) / 1.77));      // refracted
          float pMurk = 1.0 - exp(-2.1 * pWay), pV2 = length(pVel);
          vec3 pBody = mix(vec3(0.050, 0.038, 0.018), vec3(0.012, 0.014, 0.009), smoothstep(0.05, 0.9, pDepth));
          // the chambers of the mill (detail_mill.py): silt hangs in the water that stands there
          float pSilt = 1.0 - smoothstep(9.0, 13.0, distance(vPondP.xz, vec2(788.0, -769.0)));
          pBody = mix(pBody, vec3(0.105, 0.088, 0.036), 0.85 * pSilt);
          pMurk = max(pMurk, 0.62 * pSilt);
          // the leaves of the year: they drift with the water and gather where it stands still
          vec3 pC0 = pBody, pC1 = pBody;
          float pStill = 1.0 - smoothstep(0.03, 0.25, pV2), pLd = mix(0.035, 0.16, pStill) * (1.0 - pFar);
          float pL0 = pondLeaf(pA, 4.1, pLd, pC0), pL1 = pondLeaf(pB, 4.1, pLd, pC1);
          pBody = mix(pC0, pC1, pMix);
          pFlat = mix(pL0, pL1, pMix);
          // threads of foam on the quick shallows
          vec2 pDir = pV2 > 0.01 ? pVel / pV2 : vec2(1.0, 0.0);
          vec2 pS0 = vec2(dot(pA, pDir) * 0.9, dot(pA, vec2(-pDir.y, pDir.x)) * 7.0), pS1 = vec2(dot(pB, pDir) * 0.9, dot(pB, vec2(-pDir.y, pDir.x)) * 7.0);
          float pFoam = mix(pondNoise(pS0), pondNoise(pS1), pMix);
          pFoam = smoothstep(0.80, 0.97, pFoam) * smoothstep(0.35, 0.8, pV2) * (1.0 - smoothstep(0.12, 0.45, pDepth)) * (1.0 - pFar) * 0.5;
          pBody = mix(pBody, vec3(0.42, 0.40, 0.34), pFoam);
          diffuseColor.rgb = pBody;
          diffuseColor.a = smoothstep(0.0, 0.03, pDepth) * max(max(pFlat, pFoam), mix(0.12, 1.0, pMurk));
        }
        #endif`)
      .replace('#include <roughnessmap_fragment>', '#include <roughnessmap_fragment>\nroughnessFactor = mix(0.035, 0.92, pFlat);')
      .replace('#include <normal_fragment_maps>', /* glsl */ `#include <normal_fragment_maps>
      {
        // ripples that the wind drives, rain rings; none on the duckweed and the leaves
        float t = uPondTime;
        vec2 g = (pondGrad(pP * 1.4 + vec2(t * 0.30, t * 0.17)) * 0.6 + pondGrad(pP * 3.7 - vec2(t * 0.45, -t * 0.21)) * 0.4) * 0.05 * uPondWind;
        #ifdef K16_LAKE
        // open water: waves that the wind drives over the lake, calm lanes, still water in the shallows
        float lFw = length(fwidth(pP)), lCalm = smoothstep(0.25, 0.7, pondNoise(pP * 0.013 + vec2(t * 0.004, 0.0)));
        g = (pondGrad(pP * 0.55 + vec2(t * 0.42, t * 0.25)) * 0.9 * (1.0 - smoothstep(0.5, 2.0, lFw))
          + pondGrad(pP * 1.7 + vec2(t * 0.75, t * 0.36)) * 0.55 * (1.0 - smoothstep(0.15, 0.6, lFw))
          + pondGrad(pP * 4.9 - vec2(t * 0.9, -t * 0.5)) * 0.3 * (1.0 - smoothstep(0.05, 0.2, lFw)))
          * 0.075 * uPondWind * mix(0.3, 1.0, lCalm) * smoothstep(0.02, 0.9, pDepth);
        #endif
        #ifdef K16_FLOW
        {
          // the surface of running water: ripples stretched along the stream, rougher where it is quick and shallow
          float fw = length(fwidth(pP)), v2 = length(pVel), quick = smoothstep(0.08, 0.7, v2);
          vec2 dir = v2 > 0.01 ? pVel / v2 : vec2(1.0, 0.0), side = vec2(-dir.y, dir.x);
          vec2 qA = vec2(dot(pA, dir) * 1.6, dot(pA, side) * 4.2), qB = vec2(dot(pB, dir) * 1.6, dot(pB, side) * 4.2);
          vec2 s0 = pondGrad(qA) + 0.6 * pondGrad(qA * 2.3 + 3.7), s1 = pondGrad(qB) + 0.6 * pondGrad(qB * 2.3 + 3.7);
          vec2 s2 = mix(s0, s1, pMix) * (1.0 - smoothstep(0.06, 0.35, fw));
          float amp = 0.085 * quick * (0.5 + 0.9 * (1.0 - smoothstep(0.1, 0.6, pDepth)));
          g = g * mix(0.7, 0.35, quick) + (dir * s2.x * 0.5 + side * s2.y) * amp;
          g *= smoothstep(0.0, 0.05, pDepth);
        }
        #endif
        vec2 rp = pP * 2.4, rc = floor(rp);
        vec2 dv = fract(rp) - (vec2(pondHash(rc), pondHash(rc + 17.0)) * 0.6 + 0.2);
        float ph = fract(t * 0.9 + pondHash(rc + 5.0)), r = length(dv);
        float ring = sin((r - ph * 0.42) * 75.0) * (1.0 - ph) * (1.0 - smoothstep(0.0, 0.07, abs(r - ph * 0.42)));
        g += dv / max(r, 1e-4) * ring * 0.25 * uPondRain;
        g *= 1.0 - pFlat;
        normal = normalize(normal + (viewMatrix * vec4(g.x, 0.0, g.y, 0.0)).xyz);
      }`);
    if (lake) {
      shader.fragmentShader = shader.fragmentShader.replace('#include <lights_fragment_maps>', /* glsl */ `#include <lights_fragment_maps>
      {
        // the banks, the reeds and the houses in the water: the picture of the last frame; else the sky
        vec3 lN = normalize((vec4(normal, 0.0) * viewMatrix).xyz), lV = normalize(vPondP - cameraPosition);
        lN = normalize(mix(vec3(0.0, 1.0, 0.0), lN, 0.55));
        vec3 lR = reflect(lV, lN);
        lR.y = max(lR.y, 0.004);
        vec4 lS = lakeSsr(vPondP, normalize(lR));
        radiance = mix(radiance, lS.rgb, lS.a * (1.0 - pFlat));
      }`);
    }
    if (lake || flow) {
      // the mirror of the surface hides the bottom: more alpha where the water reflects
      shader.fragmentShader = shader.fragmentShader.replace('#include <opaque_fragment>', /* glsl */ `
        {
          float lF = 0.02 + 0.98 * pow(1.0 - clamp(dot(normalize(vViewPosition), normal), 0.0, 1.0), 5.0);
          float lA = diffuseColor.a + (1.0 - diffuseColor.a) * lF * smoothstep(0.0, 0.05, pDepth);
          outgoingLight = (outgoingDiffuse(reflectedLight.directDiffuse + reflectedLight.indirectDiffuse) * diffuseColor.a + (reflectedLight.directSpecular + reflectedLight.indirectSpecular) * smoothstep(0.0, 0.05, pDepth)) / max(lA, 1e-3);
          diffuseColor.a = lA;
        }
        #include <opaque_fragment>`)
        .replace('outgoingDiffuse(', '(');
    }
    };
    wm.customProgramCacheKey = () => `k16-${kind}-water`;
    wm.needsUpdate = true;
  }
  const wm = water.material;
  patchWater(wm, 'pond');
  water.renderOrder = 1;
  water.castShadow = false;
  let riverMat = null, lakeMat = null, flowMat = null;

  // ---------------------------------------------------------------- the willow leaves
  const lm = leaves.material;
  lm.side = THREE.FrontSide;      // each card has a face for each side (build_pond.py `cards`)
  lm.envMapIntensity = 1.0;
  const size = lm.map.image ? [lm.map.image.width, lm.map.image.height] : [1024, 1024];
  const prev = lm.onBeforeCompile, prevKey = lm.customProgramCacheKey();
  lm.onBeforeCompile = (shader, r) => {
    prev.call(lm, shader, r);
    Object.assign(shader.uniforms, { uPondTime: time, uPondWind: wind });
    shader.vertexShader = 'uniform float uPondTime;\nuniform float uPondWind;\n' + shader.vertexShader.replace('#include <begin_vertex>', /* glsl */ `#include <begin_vertex>
      {
        // the tip of a card (uv.y 1) sways, its top (uv.y 0, at the twig) stays
        float hang = uv.y * uv.y;
        float ph = dot(position.xz, vec2(0.37, 0.61));
        float s = sin(uPondTime * 1.3 + ph) * 0.6 + sin(uPondTime * 2.9 + ph * 1.7) * 0.25;
        transformed.xz += vec2(0.8, 0.6) * (s * uPondWind * 0.28 * hang);
        transformed.y += abs(s) * uPondWind * 0.04 * hang;
      }`);
    shader.fragmentShader = shader.fragmentShader.replace('#include <alphatest_fragment>', /* glsl */ `
      {
        vec2 k16td = fwidth(vMapUv * vec2(${size[0]}.0, ${size[1]}.0));
        diffuseColor.a *= 1.0 + max(0.0, log2(max(max(k16td.x, k16td.y), 1e-6))) * ${LEAF_COVER.toFixed(2)};
      }
      #include <alphatest_fragment>`);
  };
  lm.customProgramCacheKey = () => `${prevKey}|k16-pond-leaves`;
  lm.needsUpdate = true;

  // Only the leaf strands straighten at distance. Use the same meshes for ambient
  // sampling and leave the bark and its collision intact. A group can reach far
  // beyond its pivot, so use the nearest edge of its world box for the threshold.
  const groups = [leaves, leavesHouse].filter(Boolean).map(mesh => {
    const near = mesh.geometry;
    if (!near.boundingSphere) near.computeBoundingSphere();
    const box = new THREE.Box3().setFromObject(mesh);
    const index = RAW ? null : farWillowIndex(near);
    return { mesh, near, box, far: index ? withIndex(near, index) : null };
  });
  const cards = groups.reduce((n, group) => n + group.near.index.count / 24, 0);

  // ---------------------------------------------------------------- the water for the player
  const inPoly = (x, z) => {
    let hit = false;
    for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
      const [ax, az] = poly[i], [bx, bz] = poly[j];
      if ((az > z) !== (bz > z) && x < ax + (z - az) / (bz - az) * (bx - ax)) hit = !hit;
    }
    return hit;
  };
  /** Water above a game point at the height `feet`: metres (0 outside the water). */
  const depth = (x, z, feet) => (x > bx0 && x < bx1 && z > bz0 && z < bz1 && inPoly(x, z) ? Math.max(0, P.water - feet) : 0);
  const smooth = (a, b, v) => { const t = Math.min(1, Math.max(0, (v - a) / (b - a))); return t * t * (3 - 2 * t); };

  return {
    levels(camera, zoom, renderer) {
      for (const { mesh, near, box, far } of groups) {
        if (!far) continue;
        const limit = 110 * zoom * (mesh.geometry === far ? BACK : 1);
        const level = box.distanceToPoint(camera.position) > limit ? far : near;
        if (mesh.geometry === level) continue;
        mesh.geometry = level;
        if (mesh.castShadow) renderer.shadowMap.needsUpdate = true;
      }
    },
    update(dt) {
      time.value += dt;
      const env = autumn.state();
      rain.value = env.rain;
      wind.value = 0.35 + 0.65 * env.rain;
    },
    /** The factor of the walking speed at a game point: lower in deep water. */
    slow(x, feet, z) {
      return 1 - WADE_SLOW * smooth(0, WADE_FULL, depth(x, z, feet));
    },
    /** The HUD text at a game point in the basin of the pond (in the pond, at the pond), else null. */
    where(x, z, feet) {
      if (x < bx0 || x > bx1 || z < bz0 || z > bz1) return null;
      return `<b>${t('place.yard')}</b> · Kalkūnes iela 16, Kalkūni · ${t(depth(x, z, feet + 0.02) > 0 ? 'place.inPond' : 'place.atPond')}`;
    },
    depth,
    /**
     * The water material of the territory (one shared instance; town.js gives it the patches of the light): the
     * shader of the pond without duckweed, deep everywhere. Call `autumn.patch` before and `lights.patch` after the
     * first call, as main.js does for the pond.
     */
    waterMaterial() {
      if (!riverMat) {
        riverMat = new THREE.MeshStandardMaterial({ name: 'k16_pond_water', color: 0x3b5566, roughness: 0.1, metalness: 0 });
        patchWater(riverMat, 'river');
      }
      return riverMat;
    },
    /** The water of the lake Mičurinieša ezers (build_lake.py: its vertex colour is the depth): clear at the shore, the
     * banks mirrored in it (`autumn.mirror` keeps the last frame for it). */
    lakeMaterial() {
      if (!lakeMat) {
        lakeMat = new THREE.MeshStandardMaterial({ name: 'k16_lake_water', color: 0x3b5566, roughness: 0.05, metalness: 0, vertexColors: true });
        patchWater(lakeMat, 'lake');
      }
      return lakeMat;
    },
    /** The running and the still waters with a real bed (blender/detail_water.py), one shared instance. */
    flowMaterial() {
      if (!flowMat) {
        flowMat = new THREE.MeshStandardMaterial({ name: 'k16_flow_water', color: 0x3b5566, roughness: 0.05, metalness: 0, vertexColors: true });
        patchWater(flowMat, 'flow');
      }
      return flowMat;
    },
    state() {
      const leafTriangles = groups.map(({ mesh }) => mesh.geometry.index.count / 3);
      return { water: P.water, rain: rain.value, wind: wind.value, cards, leafTriangles, waterTriangles: water.geometry.index.count / 3 };
    },
    /** Graphics option `aa` (4 × MSAA): the leaf cards use alpha to coverage, smoother edges. */
    get aa() { return lm.alphaToCoverage; },
    set aa(on) {
      if (lm.alphaToCoverage === !!on) return;
      lm.alphaToCoverage = !!on;
      lm.needsUpdate = true;
    },
  };
}
