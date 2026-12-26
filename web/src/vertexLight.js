import * as THREE from 'three';
import { BANK, FOG, shadowFade } from './autumn.js';

// The light of a vertex shader without the lights of three.js: the grass (grass.js) and the trees (trees.js). The sun
// with its shadow map, the light of the sky, the lamps and flashes of the yard, the height fog, the wind and the clock.
// One set of uniforms for all of them, written once in a frame.

/**
 * @param {object} o
 * @param {THREE.Scene} o.scene
 * @param {object} o.autumn      autumn.js: `sun`, `skyE`, `skyIrr`, `wet`, `state()`
 * @param {object} o.lights      lights.js: `yard`
 * @returns {{ uniforms: object, glsl: string, update(dt: number): void }}
 *   `glsl`: the declarations, `k16YardLight(p)` and `k16SunShadow(p)`. The material needs `defines: { USE_FOG, FOG_EXP2 }`
 *   for the chunk `fog_fragment`.
 */
export function createVertexLight({ scene, autumn, lights }) {
  const sun = autumn.sun;
  const uniforms = {
    ...lights.yard.uniforms, ...FOG,
    uTime: { value: 0 }, uWind: { value: new THREE.Vector3(0.8, 0.6, 0.35) }, uWet: autumn.wet,
    uSunDir: FOG.k16FogSun, uSunCol: { value: new THREE.Color() }, uSkyE: { value: autumn.skyE }, uSkyIrr: { value: autumn.skyIrr },
    uSunMap: { value: null }, uSunMat: { value: sun.shadow.matrix }, uSunBias: { value: 0 }, uSunOn: { value: 0 },
    fogColor: { value: scene.fog.color }, fogDensity: { value: 0 },
  };
  const glsl = /* glsl */ `
uniform float uTime;
uniform vec3 uWind;         // direction (x, z), strength
uniform float uWet;
uniform vec3 uSunDir, uSunCol, uSkyE;
uniform highp sampler2D uSkyIrr;
uniform highp sampler2DShadow uSunMap;
uniform mat4 uSunMat;
uniform float uSunBias, uSunOn;
uniform vec3 fogColor;
uniform float fogDensity;
uniform vec4 k16FogH;
uniform vec3 k16FogSun, k16FogSunCol;
${BANK}
${lights.yard.glsl}
// 1 = the sun shines on the game point p, 0 = it is in the shadow; 1 outside the map
float k16SunShadow(vec3 p) {
  if (uSunOn < 0.5) return 1.0;
  vec4 q = uSunMat * vec4(p, 1.0);
  q.xyz /= q.w;
  if (any(lessThanEqual(q.xyz, vec3(0.0))) || any(greaterThanEqual(q.xyz, vec3(1.0)))) return 1.0;
  return mix(textureLod(uSunMap, vec3(q.xy, q.z + uSunBias), 0.0), 1.0, ${shadowFade('distance(p, cameraPosition)')});
}
`;
  return {
    uniforms,
    glsl,
    /** Once in a frame, before the picture is drawn. */
    update(dt) {
      const u = uniforms;
      u.uTime.value += dt;
      u.uWind.value.z = 0.35 + 0.65 * autumn.state().rain;      // the wind of the pond (pond.js)
      u.uSunCol.value.copy(sun.color).multiplyScalar(sun.intensity);
      u.uSunMap.value = sun.shadow.map?.depthTexture ?? null;
      u.uSunOn.value = u.uSunMap.value && sun.intensity > 0 ? 1 : 0;
      u.uSunBias.value = sun.shadow.bias;
      u.fogDensity.value = scene.fog.density;
    },
  };
}
