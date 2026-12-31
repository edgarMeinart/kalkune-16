import * as THREE from 'three';
import { asset } from './assets.js';
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js';
import { ShaderPass } from 'three/addons/postprocessing/ShaderPass.js';
import { GTAOPass } from 'three/addons/postprocessing/GTAOPass.js';
import { Pass, FullScreenQuad } from 'three/addons/postprocessing/Pass.js';
import { CopyShader } from 'three/addons/shaders/CopyShader.js';
import { OutputShader } from 'three/addons/shaders/OutputShader.js';
import { FXAAShader } from 'three/addons/shaders/FXAAShader.js';
import { createScope } from './scope.js';
import { UnrealBloomPass } from 'three/addons/postprocessing/UnrealBloomPass.js';

// Late October in Latgale (Kalkūni, 55.9° N), +6 °C: yellowed grass and fallen leaves. The clock and the weather
// come from the game server (`setEnv`); without a server the clock starts at 14:30 with drizzle and runs alone.
// The PDF textures stay as they are: wetness, stains and leaves are layered on top in the shaders.

const { degToRad: rad, lerp, smoothstep } = THREE.MathUtils;

/** The layer of the particles and of the full-screen quads of the effect pass (`fxPass`): after the AO, before the arms. */
export const FX_LAYER = 26;
/** The depth of the world for the soft particles (fx.js, destruction.js): x = 1 in the effect pass, (y, z) = near, far. */
export const SOFT = { k16Depth: { value: null }, k16Soft: { value: new THREE.Vector3() } };

// Height fog: the fog of three.js with a density that falls with the height (k16FogH.x base, .y 1 / scale) and a glow
// toward the sun (k16FogH.z). A material without these uniforms reads zeros: the even fog of before.
// The shadows of the sun fade out between these distances from the camera (m). The map reaches at least
// SHADOW_R - SHADOW_GRID * sqrt(2) / 2 = 100 m from it.
const SHADOW_FADE = [70, 100];
const FADE_GLSL = SHADOW_FADE.map((v) => v.toFixed(1)).join(', ');
/** GLSL: the part of the sun shadow that is gone at the distance `d` (0..1). */
export const shadowFade = (d) => `smoothstep(${FADE_GLSL}, ${d})`;
{
  const chunk = THREE.ShaderChunk.lights_fragment_begin;
  const call = /directLight\.color \*= \( directLight\.visible && receiveShadow \) \? (getShadow\( directionalShadowMap\[ i \].*?vDirectionalShadowCoord\[ i \] \)) : 1\.0;/;
  if (!call.test(chunk)) throw new Error('autumn.js: lights_fragment_begin of three.js changed');
  THREE.ShaderChunk.lights_fragment_begin = chunk.replace(call, (_, get) => `if ( directLight.visible && receiveShadow ) {
			float k16Gone = ${shadowFade('length( geometryPosition )')};
			if ( k16Gone < 1.0 ) directLight.color *= mix( ${get}, 1.0, k16Gone );
		}`);
}
/** GLSL: how much of the bank of fog `L` (middle, radius; so many times lower than wide) with the density `k` in its
 * middle lies between the camera and `p`: 0..1. The density falls to 0 at the rim. */
const BANK_GLSL = `uniform vec4 k16FogL; uniform vec4 k16FogLc;
float k16Bank(vec3 p) {
  if (k16FogLc.w <= 0.0) return 0.0;
  vec3 s = vec3(1.0, 1.7, 1.0), a = (cameraPosition - k16FogL.xyz) * s, d = (p - k16FogL.xyz) * s - a;
  float len = length(d), rr = k16FogL.w * k16FogL.w;
  d /= max(len, 1e-3);
  float m = -dot(a, d), b2 = dot(a, a) - m * m;
  if (b2 >= rr) return 0.0;
  float h = sqrt(rr - b2), t0 = clamp(-m, -h, h), t1 = clamp(len - m, -h, h);
  float sum = (1.0 - b2 / rr) * (t1 - t0) - (t1 * t1 * t1 - t0 * t0 * t0) / (3.0 * rr);
  return 1.0 - exp(-k16FogLc.w * sum);
}`;
export const BANK = BANK_GLSL;
THREE.ShaderChunk.fog_pars_vertex = '#ifdef USE_FOG\nvarying float vFogDepth;\nvarying vec3 vFogWorld;\n#endif';
THREE.ShaderChunk.fog_vertex = '#ifdef USE_FOG\nvFogDepth = - mvPosition.z;\nvFogWorld = ((mvPosition - viewMatrix[3]) * viewMatrix).xyz;\n#endif';
THREE.ShaderChunk.fog_pars_fragment = `#ifdef USE_FOG
uniform vec3 fogColor; varying float vFogDepth; varying vec3 vFogWorld;
#ifdef FOG_EXP2
uniform float fogDensity;
#else
uniform float fogNear; uniform float fogFar;
#endif
uniform vec4 k16FogH;
uniform vec3 k16FogSun; uniform vec3 k16FogSunCol;
${BANK_GLSL}
#endif`;
THREE.ShaderChunk.fog_fragment = `#ifdef USE_FOG
#ifdef FOG_EXP2
float k16fd = fogDensity;
if (k16FogH.y > 0.0) {
  float hc = cameraPosition.y - k16FogH.x, hp = vFogWorld.y - k16FogH.x, dh = hp - hc, ec = exp(-hc * k16FogH.y);
  k16fd *= abs(dh) > 0.01 ? (ec - exp(-hp * k16FogH.y)) / (dh * k16FogH.y) : ec;
}
float fogFactor = 1.0 - exp(- k16fd * k16fd * vFogDepth * vFogDepth);
#else
float fogFactor = smoothstep(fogNear, fogFar, vFogDepth);
#endif
vec3 k16fc = fogColor;
if (k16FogH.z > 0.0) k16fc += k16FogSunCol * k16FogH.z * pow(max(dot(normalize(vFogWorld - cameraPosition), k16FogSun), 0.0), 8.0);
gl_FragColor.rgb = mix(gl_FragColor.rgb, k16fc, fogFactor);
gl_FragColor.rgb = mix(gl_FragColor.rgb, k16FogLc.rgb, k16Bank(vFogWorld));
#endif`;
/** The uniforms of the height fog: lights.js, fx.js and destruction.js spread them into their materials. */
export const FOG = { k16FogH: { value: new THREE.Vector4() }, k16FogSun: { value: new THREE.Vector3() }, k16FogSunCol: { value: new THREE.Color() },
  // the bank of an ambush (ambush.js): middle and radius; colour and density
  k16FogL: { value: new THREE.Vector4() }, k16FogLc: { value: new THREE.Vector4() } };

// Screen-space reflections in puddles (option `ssr`): the colour and the half-size depth of the last frame.
const ssrU = { uK16PrevCol: { value: null }, uK16PrevDepth: { value: null }, uK16PrevVP: { value: new THREE.Matrix4() }, uK16PrevNF: { value: new THREE.Vector3() } };

/** The last frame for the water of the lake (pond.js): the same uniforms. */
export const SSR = ssrU;

// The static noise of the weather layers, baked once (0.25 m texels): r = grass, g = leaves, b = puddles.
const WX = { x0: -200, z0: -100, x1: 208, z1: 172, cell: 0.25 };      // 1632 x 1088 texels
export const WXU = { uK16Wx: { value: null }, uK16WxBox: { value: new THREE.Vector4(WX.x0, WX.z0, 1 / (WX.x1 - WX.x0), 1 / (WX.z1 - WX.z0)) } };

/** The kinds of weather; the index is `weather` of the server. `sun` and `hemi` are light intensities by day. */
export const WEATHERS = [
  { id: 'clear', cover: 0.10, sun: 2.2, hemi: 0.75, fog: 0.0016, rain: 0, snow: 0, wet: 0.15, fogH: 120, scatter: 0.6 },
  { id: 'cloudy', cover: 0.50, sun: 1.6, hemi: 0.85, fog: 0.0022, rain: 0, snow: 0, wet: 0.20, fogH: 100, scatter: 0.4 },
  { id: 'overcast', cover: 0.92, sun: 1.1, hemi: 0.90, fog: 0.0034, rain: 0, snow: 0, wet: 0.35, fogH: 70, scatter: 0.15 },
  { id: 'drizzle', cover: 0.92, sun: 1.1, hemi: 0.90, fog: 0.0055, rain: 0.35, snow: 0, wet: 1, fogH: 50, scatter: 0.1 },
  { id: 'rain', cover: 1.00, sun: 0.5, hemi: 0.75, fog: 0.0100, rain: 1, snow: 0, wet: 1, fogH: 40, scatter: 0.05 },
  { id: 'fog', cover: 0.85, sun: 0.45, hemi: 0.85, fog: 0.0500, rain: 0, snow: 0, wet: 0.6, fogH: 14, scatter: 0.25 },
  { id: 'sleet', cover: 1.00, sun: 0.6, hemi: 0.85, fog: 0.0120, rain: 0.25, snow: 1, wet: 1, fogH: 35, scatter: 0.05 },
];
const FIELDS = ['cover', 'sun', 'hemi', 'fog', 'rain', 'snow', 'wet', 'fogH', 'scatter'];
const START_HOUR = 14.5, DAY_RATE = 1 / 300, START_WEATHER = 3;    // as the server (src/game.rs)
const SUN_STEP = 0.05;      // degrees: the sun shadow is drawn again after this turn of the light (about 1 texel at the end of the shadow of a house)
const SHADOW_R = 112, SHADOW_GRID = 16, SHADOW_LOW = -14, SHADOW_TOP = 34;      // m: the area of the sun shadow map (`fitShadow`)
const BLEND_S = 20;         // real seconds from one weather to the next
// a player chose another time or weather: the clock runs there and the clouds race (real seconds; more for more hours)
const RUSH_S = [3.5, 7], RUSH_H = 0.15, RUSH_CLOUDS = 80, RUSH_SUN = 0.6;      // RUSH_SUN: the SUN_STEP of the run
const WET_S = 20, DRY_S = 180;

// The path of the sun: latitude 55.9°, declination -12.5° (late October), noon at 12:00. The azimuth offset turns
// the path so that the sun of 14:30 is 40° from the entrance side (-z) toward +x, 15° high. The moon uses the same
// path with its own declination, 12.6 h later.
const LATITUDE = rad(55.9), SUN_DECL = rad(-12.5), MOON_DECL = rad(15), MOON_LAG_H = 12.6, AZIMUTH_OFFSET = rad(2.1);
/** Direction to the sun (or the moon) at `hour` into `dir`. Returns the elevation (rad). */
function celestial(hour, decl, dir) {
  const H = (hour - 12) * Math.PI / 12;
  const sinEl = Math.sin(LATITUDE) * Math.sin(decl) + Math.cos(LATITUDE) * Math.cos(decl) * Math.cos(H);
  const az = Math.atan2(Math.sin(H), Math.cos(H) * Math.sin(LATITUDE) - Math.tan(decl) * Math.cos(LATITUDE)) + AZIMUTH_OFFSET;
  const c = Math.sqrt(1 - sinEl * sinEl);
  dir.set(Math.sin(az) * c, sinEl, -Math.cos(az) * c);
  return Math.asin(sinEl);
}

// Sky colours: clear and overcast, day and night.
const SKY = {
  dayClear: [new THREE.Color(0x3b6ea8), new THREE.Color(0xa7c3dc)],      // zenith, horizon
  dayOver: [new THREE.Color(0x737f88), new THREE.Color(0xa9b0b3)],
  nightClear: [new THREE.Color(0x04070d), new THREE.Color(0x0a111c)],
  nightOver: [new THREE.Color(0x090b0f), new THREE.Color(0x14161a)],
};
const GROUND_DAY = new THREE.Color(0x6d6a5f), GROUND_NIGHT = new THREE.Color(0x060606);
const HEMI_OVER = new THREE.Color(0xa9b3ba), HEMI_GROUND = new THREE.Color(0x5f584a);
const SUN_LOW = new THREE.Color(0xff9a5a), SUN_HIGH = new THREE.Color(0xf1dfc2), MOON = new THREE.Color(0x9db4d8);

// Dry places: under the roof of a house no rain falls and no surface is wet. A place is a rectangle (x0, z0, x1, z1)
// and the height of its roof. The first place is house 16; `addDry` adds the rectangles of houses 18, 14 and 22 and of
// the water tower (k16_meta.json).
// House 20 is the first place in the frame of house 20: `uK20Dry` = its game point (x, z) and the cosine and the sine
// of its turn (house20.js), `uK20DryUp` = the height of its 1st floor. Before the model is loaded this point is far away.
const DRY_MAX = 36;
const DRY = {
  uK16Dry: { value: new Float32Array(DRY_MAX * 4) },      // flat: three.js copies a list of vectors at each upload
  uK16DryTop: { value: new Float32Array(DRY_MAX) },
  uK16DryCount: { value: 1 },
  uK20Dry: { value: new THREE.Vector4(1e6, 1e6, 1, 0) },
  uK20DryUp: { value: 0 },
};
DRY.uK16Dry.value.set([-0.1, -0.1, 64.1, 9.9]);
DRY.uK16DryTop.value[0] = 15.25;
// `pad` (m) makes each rectangle wider, `up` (m) lifts each roof.
const DRY_GLSL = /* glsl */ `
uniform vec4 uK16Dry[${DRY_MAX}];
uniform float uK16DryTop[${DRY_MAX}];
uniform int uK16DryCount;
uniform vec4 uK20Dry;
uniform float uK20DryUp;
bool k16Dry(vec3 p, float pad, float up) {
  for (int i = 0; i < ${DRY_MAX}; i++) {
    if (i >= uK16DryCount) break;
    vec4 b = uK16Dry[i];
    if (p.x > b.x - pad && p.x < b.z + pad && p.z > b.y - pad && p.z < b.w + pad && p.y < uK16DryTop[i] + up) return true;
  }
  vec2 d = p.xz - uK20Dry.xy;
  vec2 q = vec2(d.x * uK20Dry.z - d.y * uK20Dry.w, d.x * uK20Dry.w + d.y * uK20Dry.z);
  vec4 b = uK16Dry[0];
  return q.x > b.x - pad && q.x < b.z + pad && q.y > b.y - pad && q.y < b.w + pad && p.y < uK16DryTop[0] + uK20DryUp + up;
}
`;
// `places` = { rects, roof } each: `rects` = [x0, z0, x1, z1] each, with the outer wall faces on their edges; `roof` =
// the height of the roof surface above them. An edge moves in by 6 cm, so that the wall face on it is wet. An edge
// that one other rectangle covers moves out instead: no wet strip between the two. `frame20` = the frame of house 20
// (house20.js).
function addDry(places, frame20) {
  DRY.uK20Dry.value.set(frame20.x, frame20.z, frame20.cos, frame20.sin);
  DRY.uK20DryUp.value = frame20.y;
  const M = 0.06, EPS = 0.01;
  const rects = places.flatMap((p) => p.rects);
  const covered = (self, x0, z0, x1, z1) => rects.some((r) => r !== self && r[0] <= x0 + EPS && r[2] >= x1 - EPS && r[1] <= z0 + EPS && r[3] >= z1 - EPS);
  let n = 1;
  for (const place of places) {
    for (const r of place.rects) {
      const [x0, z0, x1, z1] = r;
      const move = (...strip) => (covered(r, ...strip) ? -2 * M : M);     // `strip` = the line 6 cm beyond the edge
      DRY.uK16Dry.value.set([
        x0 + move(x0 - M, z0, x0 - M, z1), z0 + move(x0, z0 - M, x1, z0 - M),
        x1 - move(x1 + M, z0, x1 + M, z1), z1 - move(x0, z1 + M, x1, z1 + M)], n * 4);
      DRY.uK16DryTop.value[n++] = place.roof - 0.05;
    }
  }
  DRY.uK16DryCount.value = n;
}

// Exterior materials of the GLB (names from blender/build_k16.py) and what the weather does to them.
const WEATHER = {
  k16_stone: { macro: 0.16, wet: 1 },
  k16_plinth: { macro: 0.16, wet: 1 },
  k16_insert: { macro: 0.16, wet: 0.9 },
  k16_seam: { wet: 1 },
  k16_screen: { macro: 0.16, wet: 1 },
  k16_concrete: { macro: 0.2, wet: 1, puddles: 1, leaves: 0.25 },
  k16_roof: { wet: 1, puddles: 1 },
  k16_flashing: { wet: 1 },
  k16_metal_dark: { wet: 1 },
  k16_planter: { wet: 1 },
  k16_leaf: { wet: 0.8 },
  k16_drip: { wet: 1 },
  k16_vent: { wet: 1 },
  k16_brick: { macro: 0.16, wet: 0.7 },
  k16_door_planks: { wet: 0.4 },
  k16_porch: { macro: 0.2, wet: 1, puddles: 1, leaves: 0.35 },
  k16_car_body: { wet: 1 },          // the Moskvich-2140 (vehicles.js)
  k16_car_glass: { wet: 1 },
  k16_car_burnt: { wet: 1 },
  k16_moss: { wet: 1 },
  k16_galvanized: { wet: 1 },
  k16_curb: { macro: 0.2, wet: 1, leaves: 0.2 },
  k16_bench_wood: { wet: 1, leaves: 0.15 },
  k16_mat: { wet: 0.6 },
  k16_asphalt: { macro: 0.2, wet: 1, puddles: 1, leaves: 0.3 },
  k16_grass: { macro: 0.2, wet: 0.8, leaves: 1, grass: 1 },
  k16_dirt: { macro: 0.2, wet: 1, puddles: 1, leaves: 0.4 },
  // the pond in the yard of house 16 (build_pond.py; the water has its own shader: pond.js)
  k16_pond_mud: { macro: 0.2, wet: 1, puddles: 1, leaves: 0.7 },
  k16_pond_bark: { wet: 0.8 },
  k16_pond_cut: { wet: 0.8 },
  k16_pond_willow: { wet: 0.5 },
  // the leaf litter of the park behind house 16 (build_park.py)
  k16_park_floor: { macro: 0.2, wet: 0.9, puddles: 0.4, leaves: 1 },
  // house 18
  k16_k18_brick: { macro: 0.16, wet: 0.7 },
  k16_k18_door: { wet: 0.4 },
  k16_k18_panel: { macro: 0.16, wet: 1 },
  k16_k18_infill: { macro: 0.16, wet: 0.8 },
  k16_k18_shield: { macro: 0.16, wet: 0.8 },
  k16_k18_gutter: { wet: 1 },
  // house 14
  k16_k14_brick: { macro: 0.16, wet: 0.7 },
  k16_k14_door: { wet: 0.4 },
  k16_k14_panel: { macro: 0.16, wet: 1 },
  k16_k14_infill: { macro: 0.16, wet: 0.8 },
  k16_k14_base: { macro: 0.16, wet: 1 },
  // house 22
  k16_k22_silicate: { macro: 0.16, wet: 0.7 },
  k16_k22_rainbrick: { macro: 0.16, wet: 0.7 },
  k16_k22_stone: { macro: 0.16, wet: 0.8 },
  k16_k22_cast: { macro: 0.16, wet: 0.9 },
  k16_k22_foundation: { macro: 0.16, wet: 1 },
  k16_k22_closure: { macro: 0.16, wet: 0.8 },
  k16_k22_bitumen: { macro: 0.16, wet: 1, puddles: 1 },
  // the water tower of Randene
  k16_wt_concrete: { macro: 0.16, wet: 1 },
  k16_wt_tank: { macro: 0.16, wet: 1 },
  k16_wt_tank_low: { macro: 0.16, wet: 1 },
  k16_wt_rust: { wet: 1 },
  k16_wt_booth: { macro: 0.16, wet: 1 },
  k16_wt_roof: { wet: 1 },
  k16_wt_door: { wet: 0.8 },
  k16_wt_red: { wet: 0.8 },
  k16_wt_white: { wet: 0.8 },
  // the territory (build_town.py): the ground of the tiles as the site, the walls and the fence as concrete without
  // puddles, the roofs as the roof of house 16
  k16_town_grass: { macro: 0.2, wet: 0.8, leaves: 1, grass: 1 },
  k16_town_asphalt: { macro: 0.2, wet: 1, puddles: 1, leaves: 0.3 },
  k16_town_dirt: { macro: 0.2, wet: 1, puddles: 1, leaves: 0.4 },
  k16_town_pavement: { macro: 0.2, wet: 1, puddles: 1, leaves: 0.3 },
  k16_town_ballast: { macro: 0.2, wet: 1, puddles: 1, leaves: 0.2 },
  // the garages (build_garages.py); their inside has no row: it stays dry
  k16_gar_brick: { macro: 0.16, wet: 0.7 },
  k16_gar_redbrick: { wet: 0.7 },
  k16_gar_door: { macro: 0.1, wet: 0.8 },
  k16_gar_slate: { macro: 0.16, wet: 1, leaves: 0.15 },
  k16_gar_slate_dark: { macro: 0.16, wet: 1, leaves: 0.15 },
  k16_gar_slate_brown: { macro: 0.16, wet: 1, leaves: 0.15 },
  k16_gar_zinc: { wet: 1 },
  k16_gar_white: { wet: 1 },
  k16_gar_blue: { wet: 1 },
  k16_gar_maroon: { wet: 1 },
  k16_gar_felt: { wet: 1, puddles: 1, leaves: 0.25 },
  k16_gar_steel: { wet: 1 },
  k16_gar_redsteel: { wet: 1 },
  k16_gar_rust: { wet: 1 },
  k16_gar_pipe: { wet: 1 },
  k16_gar_black: { wet: 1 },
  k16_gar_wood: { wet: 0.6 },
  k16_gar_concrete: { macro: 0.2, wet: 1, leaves: 0.2 },
  k16_gar_pebble: { macro: 0.16, wet: 0.8 },
  k16_gar_dirt: { macro: 0.2, wet: 1, puddles: 1, leaves: 0.3 },
  // the quarter at Jubilejas iela: the materials that are only outside (export_kvartal.py)
  ...Object.fromEntries(['pink', 'pale', 'yellow', 'white', 'peach', 'orange', 'green', 'hut'].map((n) => [`k16_kv_plaster_${n}`, { macro: 0.16, wet: 0.7 }])),
  k16_kv_brick_white: { macro: 0.16 }, k16_kv_brick_rose: { macro: 0.16 }, k16_kv_brick_redpaint: { macro: 0.12 }, k16_kv_brick_red: { macro: 0.16 }, k16_kv_brick_chimney: { macro: 0.16, wet: 0.7 },
  k16_kv_boulder: { macro: 0.16, wet: 0.8, leaves: 0.15 },
  k16_kv_slate: { macro: 0.16, wet: 1, leaves: 0.15 }, k16_kv_slate_brown: { macro: 0.16, wet: 1, leaves: 0.15 },
  k16_kv_sheet_grey: { wet: 1 }, k16_kv_sheet_green: { wet: 1 }, k16_kv_sheet_white: { wet: 1 }, k16_kv_sheet_red: { wet: 1 },
  // the yards (build_yards.py)
  ...Object.fromEntries(['old', 'log', 'brown', 'green', 'pale'].map((n) => [`k16_kv_wood_${n}`, { macro: 0.16, wet: 0.6 }])),
  k16_kv_brick_old: { macro: 0.2 }, k16_kv_brick_yellow: { macro: 0.2 }, k16_kv_plaster_beige: { macro: 0.2, wet: 0.7 }, k16_kv_plaster_lime: { macro: 0.2, wet: 0.7 },
  k16_kv_pebble: { macro: 0.16, wet: 0.8 }, k16_kv_pebble_dark: { macro: 0.16, wet: 0.8 }, k16_kv_panel_grey: { macro: 0.2, wet: 0.8 },
  k16_kv_slate_old: { macro: 0.2, wet: 1, leaves: 0.15 }, k16_kv_slate_dark: { macro: 0.2, wet: 1, leaves: 0.15 }, k16_kv_door_sub: { macro: 0.16, wet: 0.8 },
  k16_kv_asphalt_lot: { macro: 0.2, wet: 1, puddles: 1, leaves: 0.4 }, k16_kv_soil: { macro: 0.2, wet: 0.9, leaves: 0.2 }, k16_kv_manure: { macro: 0.2, wet: 0.8 }, k16_kv_track: { macro: 0.2, wet: 1, puddles: 1, leaves: 0.4 }, k16_kv_asphalt_old: { macro: 0.2, wet: 1, puddles: 1, leaves: 0.4 },
  k16_kv_sand: { macro: 0.2, wet: 1, puddles: 1, leaves: 0.3 },
  k16_town_curb: { macro: 0.2, wet: 1, leaves: 0.2 },
  k16_town_roof_metal: { wet: 1, puddles: 1 },
  k16_town_roof_slate: { wet: 1, puddles: 1 },
  k16_town_roof_felt: { wet: 1, puddles: 1 },
  k16_town_wall_brick: { macro: 0.2, wet: 1, puddles: 0 },
  k16_town_wall_silicate: { macro: 0.2, wet: 1, puddles: 0 },
  k16_town_wall_plaster: { macro: 0.2, wet: 1, puddles: 0 },
  k16_town_wall_panel: { macro: 0.2, wet: 1, puddles: 0 },
  k16_town_wall_wood: { macro: 0.2, wet: 0.7, puddles: 0 },
  k16_town_plinth: { macro: 0.16, wet: 1 },
  k16_town_door: { wet: 0.4 },
  k16_town_fence: { macro: 0.2, wet: 1, puddles: 0 },
  k16_town_fence_far: { macro: 0.2, wet: 1, puddles: 0 },
  k16_town_far: { macro: 0.2, wet: 1, puddles: 0 },
  k16_town_rail: { wet: 1 },
  k16_lake_sand: { macro: 0.16, wet: 0.7, leaves: 0.25 },
  k16_lake_bed: { macro: 0.2, wet: 0 },
  k16_lake_gravel: { macro: 0.2, wet: 0.8, puddles: 1, leaves: 0.4 },
  k16_sands_sand: { macro: 0.18, wet: 0.6, leaves: 0.2 },
  k16_sands_road: { macro: 0.2, wet: 0.9, puddles: 1, leaves: 0.3 },
  k16_sands_turf: { macro: 0.22, wet: 0.7, leaves: 0.4 },
  k16_sands_cliff: { macro: 0.16, wet: 0.5 },
  k16_sands_concrete: { macro: 0.12, wet: 0.9, paint: 1 },
  k16_lake_soil: { macro: 0.2, wet: 0.9, leaves: 0.5 },
  k16_lake_paint: { macro: 0.1, wet: 0.6, paint: 1 },
  k16_lake_roof: { macro: 0.1, wet: 0.8, paint: 1 },
  k16_lake_solid: { wet: 0.3, paint: 1 },
  k16_town_rail_top: { wet: 0.3 },
  k16_town_sleeper: { wet: 1 },
  k16_town_pole: { macro: 0.16, wet: 1 },
  k16_town_cabinet: { wet: 1 },
  k16_town_barrier: { wet: 0.8 },
  k16_town_sign: { wet: 0.6 },
  // the detailed houses and streets of the territory (detail.js); their rooms have no row: they stay dry
  k16_dt_ex_brick_red: { macro: 0.16, wet: 0.8, paint: 1 },
  k16_dt_ex_brick_old: { macro: 0.10, wet: 0.8, paint: 1 },
  k16_dt_ex_brick_silicate: { macro: 0.16, wet: 0.8, paint: 1 },
  k16_dt_ex_plaster: { macro: 0.16, wet: 0.8, paint: 1 },
  k16_dt_ex_plaster_worn: { macro: 0.16, wet: 0.8, paint: 1 },
  k16_dt_ex_panel: { macro: 0.16, wet: 0.8, paint: 1 },
  k16_dt_ex_boards_h: { macro: 0.16, wet: 0.8, paint: 1 },
  k16_dt_ex_boards_v: { macro: 0.16, wet: 0.8, paint: 1 },
  k16_dt_ex_boards_peel: { macro: 0.16, wet: 0.8, paint: 1 },
  k16_dt_ex_boards_green: { macro: 0.16, wet: 0.8, paint: 1 },
  k16_dt_ex_log: { macro: 0.16, wet: 0.8, paint: 1 },
  k16_dt_ex_plinth: { macro: 0.16, wet: 1, paint: 1 },
  k16_dt_ex_concrete: { macro: 0.16, wet: 1, paint: 1 },
  k16_dt_ex_trim: { wet: 0.6, paint: 1 },
  k16_dt_ex_metal: { wet: 0.6, paint: 1 },
  k16_dt_ex_roof_slate: { macro: 0.16, wet: 1, leaves: 0.1, paint: 1 },
  k16_dt_ex_roof_tile: { macro: 0.16, wet: 1, leaves: 0.1, paint: 1 },
  k16_dt_ex_roof_metal: { macro: 0.16, wet: 1, leaves: 0.1, paint: 1 },
  k16_dt_ex_roof_felt: { macro: 0.16, wet: 1, leaves: 0.1, paint: 1 },
  k16_dt_st_wood: { macro: 0.12, wet: 1, paint: 1 },
  k16_dt_st_concrete: { macro: 0.12, wet: 1, paint: 1 },
  k16_dt_st_brick: { macro: 0.12, wet: 1, paint: 1 },
  k16_dt_st_hay: { macro: 0.12, wet: 1, paint: 1 },
  k16_dt_st_metal: { wet: 0.8, paint: 1 },
  k16_dt_st_film: { wet: 0.8, paint: 1 },
  k16_dt_st_mesh: { wet: 0.8, paint: 1 },
  k16_dt_st_rust: { wet: 0.8, paint: 1 },
  k16_dt_rd_asphalt: { macro: 0.2, wet: 1, puddles: 1, small: 1, leaves: 0.3, paint: 1 },
  k16_dt_rd_asphalt_old: { macro: 0.2, wet: 1, puddles: 1, small: 1, leaves: 0.3, paint: 1 },
  k16_dt_rd_concrete_slab: { macro: 0.2, wet: 1, puddles: 1, small: 1, leaves: 0.3, paint: 1, dust: 1 },
  k16_dt_rd_sett: { macro: 0.2, wet: 1, puddles: 0.35, small: 1, leaves: 0.3, paint: 1, dust: 1 },
  k16_dt_rd_gravel: { macro: 0.2, wet: 0.7, puddles: 0.55, small: 1, leaves: 0.4, paint: 1, loose: 1 },
  k16_dt_rd_dirt: { macro: 0.2, wet: 0.55, puddles: 0.65, small: 1, leaves: 0.4, paint: 1, loose: 0.55 },
  k16_dt_rd_mud: { macro: 0.2, wet: 1, puddles: 1, small: 1, leaves: 0.4, paint: 1 },
  k16_dt_rd_stubble: { macro: 0.2, wet: 0.8, leaves: 0.1, paint: 1 },
  k16_dt_rd_ploughed: { macro: 0.2, wet: 0.8, leaves: 0.1, paint: 1 },
  k16_dt_rd_winter: { macro: 0.2, wet: 0.8, leaves: 0.1, paint: 1 },
  k16_dt_st_shrub: { wet: 0.6, paint: 1 },
  k16_dt_ex_props: { wet: 0.7, paint: 1 },
  k16_dt_rd_tar: { macro: 0.24, wet: 0.8, puddles: 0.9, small: 1, leaves: 0.25, paint: 1, dust: 1, tar: 1 },
  k16_dt_rd_paver: { macro: 0.16, wet: 1, puddles: 0.35, small: 1, leaves: 0.4, paint: 1, dust: 1 },
  k16_dt_rd_curb: { macro: 0.12, wet: 1, leaves: 0.2, paint: 1 },
  k16_dt_st_sign: { wet: 0.5, paint: 1 },
  k16_dt_st_lamp: { wet: 0.5, paint: 1 },
  k16_dt_rd_puddle: { wet: 1, puddles: 1, paint: 1 },
  k16_dt_decal: { wet: 0.8, paint: 1 },
};
const INTERIOR_ENV = 0.35;

// Interior finishes with a normal map baked from their height field (build_k16.py): the graphics option "bump"
// switches it.
const BUMP = new Set([
  'k16_plaster', 'k16_ceiling', 'k16_whitewash', 'k16_wallpaper', 'k16_wallpaper_hall', 'k16_kitchen_paint',
  'k16_stairpaint', 'k16_tile_wall', 'k16_tile_floor', 'k16_kitchen_floor', 'k16_terrazzo', 'k16_linoleum',
  'k16_parquet', 'k16_boards', 'k16_roof', 'k16_insulation',
]);

export const NOISE_GLSL = /* glsl */ `
float k16hash(vec2 p) { p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); }
float k16noise(vec2 p) {
  vec2 i = floor(p), f = fract(p);
  f = f * f * (3.0 - 2.0 * f);
  return mix(mix(k16hash(i), k16hash(i + vec2(1.0, 0.0)), f.x), mix(k16hash(i + vec2(0.0, 1.0)), k16hash(i + vec2(1.0, 1.0)), f.x), f.y);
}
float k16fbm(vec2 p) {
  float s = 0.0, a = 0.5;
  for (int i = 0; i < 5; i++) { s += a * k16noise(p); p = p * 2.03 + 7.1; a *= 0.5; }
  return s;
}
`;

const SURFACE_GLSL = /* glsl */ `
uniform float uK16Time;
uniform float uK16Rain;
uniform float uK16WetAll;
uniform float uK16Wet;
uniform float uK16Puddles;
uniform float uK16Leaves, uK16Small;
uniform float uK16Grass;
uniform float uK16Macro;
varying vec3 vK16Pos;
varying vec3 vK16Nrm;
${NOISE_GLSL}
${DRY_GLSL}
uniform sampler2D uK16Wx; uniform vec4 uK16WxBox;
vec3 k16Wx(vec2 xz) {
  vec2 uv = (xz - uK16WxBox.xy) * uK16WxBox.zw;
  return texture(uK16Wx, uv).rgb;          // the texture repeats outside its box (the territory, town.js)
}
#ifdef K16_SSR
uniform highp sampler2D uK16PrevCol; uniform highp sampler2D uK16PrevDepth; uniform mat4 uK16PrevVP; uniform vec3 uK16PrevNF;
float k16LinZ(float d) { return uK16PrevNF.x * uK16PrevNF.y / (uK16PrevNF.y - (uK16PrevNF.y - uK16PrevNF.x) * d); }
// a ray march in the picture of the last frame (half-size depth); rgb = the colour, a = the weight
vec4 k16Ssr(vec3 p, vec3 r) {
  if (uK16PrevNF.z < 0.5) return vec4(0.0);
  vec2 res = vec2(textureSize(uK16PrevDepth, 0));
  float t = 0.15, st = 0.15, pt = 0.0;
  for (int i = 0; i < 16; i++) {
    vec4 c = uK16PrevVP * vec4(p + r * t, 1.0);
    if (c.w <= 0.0) break;
    vec2 uv = c.xy / c.w * 0.5 + 0.5;
    if (any(lessThan(uv, vec2(0.0))) || any(greaterThan(uv, vec2(1.0)))) break;
    float sd = texelFetch(uK16PrevDepth, ivec2(uv * res), 0).r;
    float dz = c.w - k16LinZ(sd);
    // a crossing within the last step (its depth change is at most its length), then 4 halvings find the surface
    if (sd < 1.0 && dz > 0.0 && dz < 0.3 + (t - pt)) {
      float a = pt, b = t;
      for (int k = 0; k < 4; k++) {
        float m = 0.5 * (a + b); vec4 cm = uK16PrevVP * vec4(p + r * m, 1.0); vec2 um = clamp(cm.xy / cm.w * 0.5 + 0.5, 0.0, 1.0);
        if (cm.w > k16LinZ(texelFetch(uK16PrevDepth, ivec2(um * res), 0).r)) b = m; else a = m;
      }
      vec4 cb = uK16PrevVP * vec4(p + r * b, 1.0); vec2 ub = cb.xy / cb.w * 0.5 + 0.5; vec2 e = min(ub, 1.0 - ub);
      return vec4(texture(uK16PrevCol, ub).rgb, smoothstep(0.0, 0.08, min(e.x, e.y)) * (1.0 - smoothstep(20.0, 32.0, b)));
    }
    pt = t; st *= 1.3; t += st;
  }
  return vec4(0.0);
}
#endif
// k16hash of whole numbers repeats in rows: the leaves lay on a grid
float k16hash2(vec2 p) { vec3 q = fract(vec3(p.xyx) * vec3(0.1031, 0.1030, 0.0973)); q += dot(q, q.yzx + 33.33); return fract((q.x + q.y) * q.z); }
// one leaf per cell: an ellipse with a random angle, a random autumn colour. Each row of cells has its own shift, and the
// cells lie across the axes of the world; the wind leaves them in drifts
float k16Leaf(vec2 p, float scale, float density, inout vec3 col) {
  vec2 q = mat2(0.848, 0.530, -0.530, 0.848) * mod(p, 1024.0) * scale;
  q.x += 7.0 * k16hash2(vec2(floor(q.y), 5.0));
  density *= 0.35 + 1.3 * k16noise(p * 0.9 + 31.0);
  vec2 c = floor(q);
  vec2 f = fract(q);
  vec2 ctr = vec2(k16hash2(c + 3.1), k16hash2(c + 7.7)) * 0.6 + 0.2;
  float a = k16hash2(c + 11.3) * 6.2832;
  vec2 d = mat2(cos(a), -sin(a), sin(a), cos(a)) * (f - ctr);
  d.y *= 1.9;
  float m = step(1.0 - density, k16hash2(c)) * (1.0 - smoothstep(0.16, 0.21, length(d)));
  float t = k16hash2(c + 1.3);
  vec3 lc = t < 0.35 ? vec3(0.42, 0.11, 0.02) : t < 0.7 ? vec3(0.60, 0.34, 0.03) : t < 0.88 ? vec3(0.17, 0.07, 0.02) : vec3(0.52, 0.42, 0.06);
  col = mix(col, lc, m);
  return m;
}
`;

// The atlas covers only the drive at 16 and its turn at 18. Generated by
// tools/make_drive_wear.py. It follows the world through cuts in the ground.
let driveWear;
function driveMap() {
  if (!driveWear) {
    const map = new THREE.TextureLoader().load(asset('drive-wear.webp'), () => { driveWear.ready.value = 1; });
    map.flipY = false;
    map.anisotropy = 4;
    driveWear = { map, ready: { value: 0 } };
  }
  return driveWear;
}

const DRIVE_WEAR = /* glsl */ `
  // 32 pixels per metre. The second strip follows the road along house 18.
  vec2 p = k16P.xz;
  bool side = p.y > 2.0;
  vec2 uv = (side ? p.yx + vec2(-2.0, -46.0) : p + vec2(27.0, 14.0)) / vec2(112.0, 36.0);
  vec2 lo = side ? vec2(62.0, 2.0) : vec2(-27.0, -14.0);
  vec2 hi = side ? vec2(82.0, 85.0) : vec2(85.0, 2.0);
  vec2 border = min(p - lo, hi - p);
  float mask = uDriveReady * smoothstep(0.0, 1.8, min(border.x, border.y));
  // Keep the tint continuous where the two strips meet.
  float tint = uDriveReady * smoothstep(0.0, 1.8, min(border.x, side ? hi.y - p.y : p.y - lo.y));
  if (!side && p.y > -1.0 && p.x < 62.0) tint *= smoothstep(0.0, 3.0, 2.0 - p.y);
  // Keep the walk at house 18 in the finish of the four porch pads.
  float walk = smoothstep(77.9, 78.05, p.x) * smoothstep(-3.0, -1.0, p.y);
  tint *= 1.0 - walk;
  mask *= 1.0 - walk;
  vec2 dx = dFdx(uv), dy = dFdy(uv);
  if (tint > 0.0) {
    float w = textureGrad(uDriveWear, uv, dx, dy).r;
    float cut = 1.0 - smoothstep(0.04, 0.42, w);
    float paint = smoothstep(0.66, 0.94, w);
    float grit = k16noise(p * 33.0);
    float shoulder = 1.0 - smoothstep(0.0, 0.19, vColor.r);
    float moss = shoulder * smoothstep(0.41, 0.77, k16noise(p * 1.9) + (grit - 0.5) * 0.5);
    vec3 surface = diffuseColor.rgb * vec3(1.59, 1.32, 1.03);
    surface += vec3(0.032, 0.026, 0.018) * (0.50 + grit);
    surface *= 1.0 + mask * (clamp(w * 2.3 - 1.17, -0.75, 0.38) - cut * 0.05);
    surface += mask * vec3(0.17, 0.138, 0.099) * smoothstep(0.69, 0.94, grit) * (0.45 + cut * 0.6 + shoulder);
    surface = mix(surface, vec3(0.078, 0.070, 0.030) * (0.55 + grit), 0.74 * moss);
    surface = mix(surface, vec3(0.48, 0.45, 0.38) * (0.72 + 0.44 * grit), paint * mask);
    diffuseColor.rgb = mix(diffuseColor.rgb, surface, tint);
    roughnessFactor = mix(roughnessFactor, 0.96 - 0.19 * paint, mask * 0.8);
    k16W.b += mask * (0.29 * cut - 0.09 * paint);
    // Signed one-texel gradients in the two directions of the road.
    vec2 stepUV = 1.0 / vec2(3584.0, 1152.0);
    vec2 slope = min(w, 0.48) - min(vec2(
      textureGrad(uDriveWear, uv + vec2(stepUV.x, 0.0), dx, dy).r,
      textureGrad(uDriveWear, uv + vec2(0.0, stepUV.y), dx, dy).r), vec2(0.48));
    driveSlope = (side ? slope.yx : slope) * (1.65 * mask);
  }
`;

// Old asphalt (detail_pave.py `worn`): blue below red = the wear. To 0.5 asphalt of one piece with cracks only, above it the
// asphalt of many repairs: patches over patches in other greys, nets of cracks, seams closed with tar. Nothing repeats.
const TAR_GLSL = /* glsl */ `
vec2 k16hash22(vec2 p) { return vec2(k16hash2(p + 3.7), k16hash2(p.yx + 91.3)); }
// the distance to the nearest border of the Voronoi cells of size 1
float k16Cells(vec2 x) {
  vec2 n = floor(x), f = x - n, mg = vec2(0.0), mr = vec2(0.0);
  float md = 8.0;
  for (int j = -1; j <= 1; j++) for (int i = -1; i <= 1; i++) {
    vec2 g = vec2(float(i), float(j)), r = g + k16hash22(n + g) - f;
    float d = dot(r, r);
    if (d < md) { md = d; mr = r; mg = g; }
  }
  md = 8.0;
  for (int j = -1; j <= 1; j++) for (int i = -1; i <= 1; i++) {
    vec2 g = mg + vec2(float(i), float(j)), r = g + k16hash22(n + g) - f, d = r - mr;
    if (dot(d, d) > 0.0001) md = min(md, dot(0.5 * (mr + r), normalize(d)));
  }
  return md;
}
`;
const OLD_TAR = /* glsl */ `
      {
        float wear = clamp(1.0 - vColor.b / max(vColor.r, 0.02), 0.0, 1.0);
        vec2 p = mod(k16P.xz, 1024.0);
        float px = max(length(fwidth(k16P.xz)) * 0.5, 0.0005);      // m of ground in half a pixel
        if (wear > 0.03) {
          float whole = 1.0, wob = k16noise(p * 3.1), fine = k16noise(mod(p, 89.0) * 9.0), crumb = k16noise(mod(p, 89.0) * 27.0);      // mod: far from the origin the fine grain lay in stripes
          float many = smoothstep(0.45, 0.95, wear);
          // two sizes of patches, the small ones over the large ones; some holes are only filled with gravel
          for (int l = 0; l < 2 && many > 0.0; l++) {
            float size = l == 0 ? 5.2 : 2.1;
            vec2 cell = floor(p / size);
            for (int j = -1; j <= 1; j++) for (int i = -1; i <= 1; i++) {
              vec2 c = cell + vec2(float(i), float(j)) + float(l) * 300.0, h = k16hash22(c), s = k16hash22(c + 41.0);
              if (k16hash2(c + 17.0) > (l == 0 ? 0.62 : 0.55) * many) continue;
              float a = 6.2832 * k16hash2(c + 29.0), t = k16hash2(c + 53.0);
              vec2 half_ = l == 0 ? mix(vec2(1.1, 0.7), vec2(2.9, 1.5), s) : mix(vec2(0.16, 0.13), vec2(0.95, 0.60), s * s);
              vec2 d = mat2(cos(a), -sin(a), sin(a), cos(a)) * (p - (c - float(l) * 300.0 + 0.15 + 0.7 * h) * size);
              vec2 e = d / half_;
              // m outside the edge, which is torn
              float r = (pow(dot(e * e, e * e), 0.25) - 1.0) * min(half_.x, half_.y) + 0.22 * (wob - 0.5) + 0.10 * (fine - 0.5) + 0.03 * (crumb - 0.5), soft = 0.012 + px;
              float in_ = 1.0 - smoothstep(-soft, soft, r);
              if (l == 1 && t > 0.72) {
                vec3 fill = vec3(0.250, 0.182, 0.118) * (0.62 + 0.75 * crumb);
                diffuseColor.rgb = mix(diffuseColor.rgb, fill, in_ * (0.55 + 0.4 * fine));
                diffuseColor.rgb *= 1.0 - 0.35 * (1.0 - smoothstep(0.0, 0.05 + px, abs(r + 0.02)));      // the shade of the rim
              } else {
                diffuseColor.rgb *= mix(1.0, t < 0.45 ? 0.66 + 0.40 * t : 1.04 + 0.30 * (t - 0.45), in_);
                diffuseColor.rgb *= 1.0 - 0.28 * (0.4 + fine) * (1.0 - smoothstep(0.0, 0.012 + px, abs(r))) * min(1.0, 0.014 / px);      // its seam
              }
              whole = mix(whole, t < 0.45 ? 0.25 : 0.8, in_);
            }
          }
          vec2 bent = p + 0.07 * vec2(wob, k16noise(p.yx * 3.1 + 5.0)) + 0.05 * vec2(fine, k16noise(p.yx * 9.0 + 9.0));
          float net = smoothstep(0.0, 0.16, 0.55 * k16noise(p * 0.47 + 71.0) + 0.45 * k16noise(p * 1.6 + 13.0) - (0.98 - 0.46 * wear)) * whole;
          if (net > 0.01) {
            float e = k16Cells(bent * 8.5) / 8.5, w = 0.0015 + 0.0045 * crumb;
            float line = (1.0 - smoothstep(w, w + 0.004 + px, e)) * min(1.0, (w + 0.003) / px) * smoothstep(0.15, 0.6, fine + 0.6 * net - 0.2);
            diffuseColor.rgb *= 1.0 - net * (0.10 + 0.52 * line);
            diffuseColor.rgb *= 1.0 + 0.14 * net * (k16hash2(floor(bent * 8.5)) - 0.5);
          }
          vec2 wide = p + 0.75 * vec2(k16noise(p * 0.9 + 3.0), k16noise(p.yx * 0.9 + 37.0)) + 0.16 * vec2(wob, k16noise(p.yx * 3.1 + 5.0)) + 0.07 * vec2(fine, crumb);
          float e2 = k16Cells(wide * 0.33) / 0.33, on2 = smoothstep(0.0, 0.10, k16noise(p * 0.31 + 23.0) - (0.88 - 0.52 * wear)) * whole;
          float w2 = 0.002 + 0.008 * wob * wob;
          diffuseColor.rgb *= 1.0 - 0.62 * (1.0 - smoothstep(w2, w2 + 0.005 + px, e2)) * min(1.0, (w2 + 0.004) / px) * on2 * smoothstep(0.1, 0.45, k16noise(p * 1.9 + 7.0));
          // a crack closed with tar, dull by now
          float sealed = many * smoothstep(0.70, 0.76, k16noise(p * 0.17 + 59.0)) * (1.0 - smoothstep(0.022, 0.034 + px, e2 + 0.02 * (fine - 0.5))) * min(1.0, 0.04 / px);
          diffuseColor.rgb = mix(diffuseColor.rgb, vec3(0.055, 0.052, 0.048), 0.7 * sealed);
          // the binder is gone: light stones stand out
          float bare = many * smoothstep(0.52, 0.72, k16noise(p * 0.8 + 47.0)) * whole;
          diffuseColor.rgb *= 1.0 + bare * (0.10 + 0.55 * (k16noise(mod(p, 89.0) * 43.0) - 0.45));
        }
      }`;

// gravel and earth: heaps of small stones, pale dry and dark damp patches, single pale stones that one sees from afar
const LOOSE = /* glsl */ `
      {
        vec2 q = mod(k16P.xz, 89.0);
        float px = length(fwidth(k16P.xz)) * 0.5, heap = 0.6 * k16noise(k16P.xz * 0.9 + 5.0) + 0.4 * k16noise(k16P.xz * 3.3 + 19.0);
        diffuseColor.rgb *= 0.80 + 0.42 * heap;
        diffuseColor.rgb = mix(diffuseColor.rgb, diffuseColor.rgb * vec3(0.66, 0.60, 0.54), smoothstep(0.60, 0.74, 0.7 * k16noise(k16P.xz * 0.55 + 83.0) + 0.3 * k16noise(k16P.xz * 2.7)));
        for (int l = 0; l < 2; l++) {
          float size = l == 0 ? 0.048 : 0.125;
          vec2 c = floor(q / size), f = q / size - c, o = vec2(k16hash2(c + 2.0), k16hash2(c.yx + 57.0)) * 0.5 + 0.25;
          float t = k16hash2(c + 23.0), rad = 0.14 + 0.20 * k16hash2(c + 71.0), on = step(1.0 - STONES * (l == 0 ? 0.62 : 0.16) * smoothstep(0.25, 0.65, heap), t);
          float turn = 6.2832 * k16hash2(c + 11.0), aa = px / size;
          vec2 e = mat2(cos(turn), -sin(turn), sin(turn), cos(turn)) * (f - o) * vec2(0.85, 1.35);
          float d = 0.6 * length(e) + 0.5 * max(abs(e.x), abs(e.y)) + 0.10 * (k16noise(q / size * 3.0) - 0.5);      // broken stone, not coins
          float s = on * (1.0 - smoothstep(rad - aa * 0.5, rad + aa, d)) * min(1.0, 1.3 * rad / max(aa, 0.001));
          vec3 stone = mix(vec3(0.50, 0.40, 0.30), vec3(0.24, 0.19, 0.15), k16hash2(c + 37.0));
          diffuseColor.rgb = mix(diffuseColor.rgb * (1.0 - 0.35 * on * (1.0 - smoothstep(rad, rad + 0.18, d)) * min(1.0, 0.3 / max(aa, 0.001))), stone, 0.85 * s);
        }
      }`;

const DUST = /* glsl */ `
      {
        float much = max(vColor.g - vColor.r, 0.0) / max(1.0 - vColor.r, 0.05);
        if (much > 0.01) {
          vec2 q = mod(k16P.xz, 89.0);
          float sort = clamp((vColor.b - vColor.r) / max(vColor.g - vColor.r, 0.002), 0.0, 1.0);
          float grit = k16noise(q * 31.0), lay = 0.42 * k16noise(k16P.xz * 1.7) + 0.33 * k16noise(k16P.xz * 5.3 + 3.0) + 0.25 * k16noise(q * 13.0);
          vec3 soil = sort < 0.5 ? mix(vec3(0.225, 0.150, 0.092), vec3(0.300, 0.192, 0.108), sort * 2.0) : mix(vec3(0.300, 0.192, 0.108), vec3(0.360, 0.256, 0.160), sort * 2.0 - 1.0);
          soil *= 0.74 + 0.30 * k16noise(q * 7.0) + 0.24 * k16noise(k16P.xz * 0.7 + 11.0);
          float film = 0.55 * smoothstep(0.10, 0.75, much + 0.5 * (lay - 0.5));                // dust in the pores of the asphalt
          float bed = smoothstep(0.58, 0.80, much + 1.1 * (lay - 0.5));                         // earth that covers it
          float bits = smoothstep(0.80, 0.90, grit) * smoothstep(0.08, 0.45, much + 0.7 * (lay - 0.5));      // small stones
          k16Sand = max(film, bed);
          diffuseColor.rgb = mix(diffuseColor.rgb, soil, k16Sand);
          diffuseColor.rgb = mix(diffuseColor.rgb, vec3(0.43, 0.36, 0.28), 0.6 * bits);
          roughnessFactor = mix(roughnessFactor, 1.0, k16Sand);
        }
      }`;

function patchSurface(material, cfg, time, rain, wetAll) {
  material.envMapIntensity = 1.0;
  // a photo normal map with the roughness in its blue channel (build_k16.py NR_KEYS): z comes from x and y
  if (material.userData.k16_nr) material.defines = { ...material.defines, USE_PACKED_NORMALMAP: '', K16_NR: '' };
  const edge = !!material.vertexColors && !cfg.paint;      // `paint`: the vertex colour is the paint (build_lake.py); the ground: distance to the border of grass and asphalt (build_site.py)
  const dust = !!material.vertexColors && !!cfg.dust;      // paved ground of the roads: green above red = dust from the earth beside it (detail_pave.py `dust`)
  const drive = edge && material.name === 'k16_asphalt' ? driveMap() : null;
  material.onBeforeCompile = (shader) => {
    if (drive) {
      shader.uniforms.uDriveWear = { value: drive.map };
      shader.uniforms.uDriveReady = drive.ready;
      shader.fragmentShader = 'uniform sampler2D uDriveWear; uniform float uDriveReady;\n' + shader.fragmentShader;
    }
    Object.assign(shader.uniforms, {
      uK16Time: time,
      uK16Rain: rain,
      uK16WetAll: wetAll,
      uK16Wet: { value: cfg.wet ?? 0 },
      uK16Puddles: { value: cfg.puddles ?? 0 },
      uK16Small: { value: cfg.small ?? 0 },
      uK16Leaves: { value: cfg.leaves ?? 0 },
      uK16Grass: { value: cfg.grass ?? 0 },
      uK16Macro: { value: cfg.macro ?? 0 },
      ...DRY,
      ...WXU,
      ...ssrU,
    });
    shader.vertexShader = 'varying vec3 vK16Pos;\nvarying vec3 vK16Nrm;\n' + shader.vertexShader.replace(
      '#include <project_vertex>',
      '#include <project_vertex>\nvK16Pos = (modelMatrix * vec4(transformed, 1.0)).xyz;\nvK16Nrm = normalize(mat3(modelMatrix) * objectNormal);',
    );
    shader.fragmentShader = SURFACE_GLSL + (cfg.tar ? TAR_GLSL : '') + shader.fragmentShader
      .replace('#include <color_fragment>', edge ? '' : cfg.tar ? 'diffuseColor.rgb *= vColor.r * vec3(1.0, min(vColor.g / max(vColor.r, 0.01), 1.0), 0.80);' : dust ? 'diffuseColor.rgb *= vec3(vColor.r, min(vColor.gb, vColor.rr));' : '#include <color_fragment>')
      .replace('#include <roughnessmap_fragment>', /* glsl */ `#include <roughnessmap_fragment>
      #ifdef K16_NR
      roughnessFactor = clamp(roughnessFactor * 2.0 * texture2D(normalMap, vNormalMapUv).b, 0.03, 1.0);
      #endif
      vec3 k16P = vK16Pos;
      vec3 k16N = normalize(vK16Nrm);
      bool k16Out = !k16Dry(k16P, 0.0, 0.0);
      vec3 k16W = (uK16Grass > 0.5 || uK16Leaves > 0.0 || uK16Puddles > 0.0) ? k16Wx(k16P.xz) : vec3(0.0);
      float k16Up = clamp(k16N.y, 0.0, 1.0);
      if (uK16Macro > 0.0 && k16Out) {
        // large-scale tone: no two tiles of a facade or of the ground are the same; dry grime runs down the vertical faces
        float k16Mac = 0.65 * k16noise(k16P.xz * 0.09 + vec2(0.0, k16P.y * 0.21)) + 0.35 * k16noise(k16P.zx * 0.31 + k16P.y * 0.47 + 17.0);
        diffuseColor.rgb *= 1.0 + 2.0 * uK16Macro * (k16Mac - 0.5);
        diffuseColor.rgb *= 1.0 - 0.5 * uK16Macro * (1.0 - abs(k16N.y)) * smoothstep(0.6, 0.95, k16noise(vec2((k16P.x + k16P.z) * 5.5, k16P.y * 0.22)));
      }
      if (uK16Grass > 0.5) {
        // October lawn: tired olive green with straw-coloured patches
        float g = k16W.r;
        diffuseColor.rgb = mix(diffuseColor.rgb * vec3(0.74, 0.72, 0.46), vec3(0.20, 0.16, 0.055), smoothstep(0.32, 0.78, g) * 0.8);
      }
      float k16Sand = 0.0;
      ${cfg.tar ? OLD_TAR : ''}
      ${cfg.loose ? LOOSE.replace('STONES', cfg.loose.toFixed(2)) : ''}
      ${dust ? DUST : ''}
      #ifdef USE_COLOR
      {
        float k16Edge = 1.0 - smoothstep(0.0, 0.3, vColor.r);                      // 1 at the border, 0 from 0.6 m
        float k16Rag = 0.7 * k16noise(k16P.xz * 4.7) + 0.3 * k16noise(k16P.xz * 13.0);
        // a shoulder of a road (detail_pave.py): green above red = sand under grass that thins out; tufts and bare tongues
        float k16S = uK16Grass > 0.5 ? clamp((vColor.g - vColor.r) / max(1.0 - vColor.r, 0.02), 0.0, 1.0) : 0.0;
        if (k16S > 0.01) {
          vec2 q = mod(k16P.xz, 89.0);      // the noise has too few bits for fine grain far from the origin
          float tuft = 0.40 * k16noise(k16P.xz * 1.3) + 0.35 * k16noise(k16P.xz * 4.1 + 3.0) + 0.25 * k16noise(q * 11.0);
          k16Sand = smoothstep(0.40, 0.62, 1.0 - vColor.r + 1.15 * (tuft - 0.5)) * smoothstep(0.0, 0.35, k16S);
          float grit = k16noise(q * 31.0), wear = k16noise(k16P.xz * 0.7 + 11.0);
          vec3 soil = mix(vec3(0.225, 0.150, 0.092), vec3(0.352, 0.250, 0.158), smoothstep(0.64, 0.86, k16S)) * (0.72 + 0.36 * wear + 0.24 * k16noise(q * 7.0));
          soil = mix(soil, vec3(0.43, 0.36, 0.28), mix(0.35, 0.75, smoothstep(0.64, 0.86, k16S)) * smoothstep(0.70, 0.86, grit));      // small stones
          soil = mix(soil, vec3(0.10, 0.085, 0.065), 0.55 * smoothstep(0.74, 0.90, k16noise(q * 17.0 + 5.0)));
          diffuseColor.rgb = mix(diffuseColor.rgb, soil, k16Sand);
        }
        if (uK16Grass > 0.5) diffuseColor.rgb = mix(diffuseColor.rgb, vec3(0.13, 0.11, 0.08), (1.0 - smoothstep(0.0, 0.2, k16S)) * 0.8 * smoothstep(0.35, 0.65, 0.9 * k16Edge + 0.6 * (k16Rag - 0.5)));
        else diffuseColor.rgb *= 1.0 - 0.35 * smoothstep(0.5, 0.8, 0.8 * k16Edge + 0.5 * (k16Rag - 0.5));
      }
      #endif
      ${drive ? 'vec2 driveSlope = vec2(0.0);' : ''}
      #ifdef USE_COLOR
      ${drive ? DRIVE_WEAR : ''}
      #endif
      float k16LeafMask = 0.0;
      if (uK16Leaves > 0.0 && k16Up > 0.7 && k16Out) {
        float dens = uK16Leaves * smoothstep(0.28, 0.8, k16W.g);
        k16LeafMask += k16Leaf(k16P.xz, 4.3, dens * 0.55, diffuseColor.rgb);
        k16LeafMask += k16Leaf(k16P.xz + 0.37, 7.1, dens * 0.45, diffuseColor.rgb);
      }
      float k16Wetness = 0.0;
      float k16Puddle = 0.0;
      if (k16Out && uK16Wet > 0.0) {
        // rain streaks below sills and joints, rising damp near the ground
        float vert = 1.0 - abs(k16N.y);
        float streak = smoothstep(0.55, 0.95, k16noise(vec2((k16P.x + k16P.z) * 5.5, k16P.y * 0.22))) * vert;
        float damp = 1.0 - smoothstep(-0.9, 0.45, k16P.y);
        k16Wetness = uK16Wet * uK16WetAll * clamp(0.42 + 0.58 * k16Up + 0.55 * streak + 0.6 * damp, 0.0, 1.0);
        diffuseColor.rgb *= 1.0 - 0.36 * k16Wetness;
        roughnessFactor = mix(roughnessFactor, roughnessFactor * ${cfg.loose ? '0.85' : '0.42'}, k16Wetness);      // wet earth and gravel do not shine: far away they looked like asphalt
        if (k16Sand > 0.4 && k16Up > 0.95) {      // the wheels left hollows in the sand
          float pn = 0.55 * k16noise(k16P.xz * 0.45) + 0.45 * k16noise(k16P.xz * 1.6 + 7.0);
          k16Puddle = smoothstep(0.66, 0.71, pn) * 0.7 * k16Sand * smoothstep(0.3, 0.8, uK16WetAll);
          roughnessFactor = mix(roughnessFactor, 0.025, k16Puddle);
        }
        if (uK16Puddles > 0.0 && k16Up > 0.95) {
          // a road ("small"): puddles of 1 to 2 m where it is low, else the patches of 20 m of the lawns and yards
          float pn = uK16Small > 0.5 ? 0.62 * k16noise(k16P.xz * 0.33) + 0.38 * k16noise(k16P.xz * 1.1 + 7.0) - 0.04 : k16W.b + 0.22 * k16noise(k16P.xz * 1.9);
          if (uK16Small > 0.5) pn -= 0.12 * (1.0 - uK16Puddles);      // sand drinks: fewer and smaller ones
          k16Puddle = smoothstep(0.64, 0.69, pn) * uK16Puddles * (1.0 - k16LeafMask * 0.7) * smoothstep(0.3, 0.8, uK16WetAll);
          roughnessFactor = mix(roughnessFactor, 0.025, k16Puddle);
        }
      }`)
      .replace('#include <metalnessmap_fragment>', /* glsl */ `#include <metalnessmap_fragment>
      // standing water: a mirror of the grey sky over a dark bottom (faked as a partly metallic grey)
      diffuseColor.rgb = mix(diffuseColor.rgb, vec3(0.3), k16Puddle);
      metalnessFactor = mix(metalnessFactor, 0.5, k16Puddle);`)
      .replace('#include <normal_fragment_begin>', '#include <normal_fragment_begin>\nvec3 k16GeomN = normal;')
      .replace('#include <normal_fragment_maps>', /* glsl */ `#include <normal_fragment_maps>
      ${drive ? 'normal = normalize(normal + mat3(viewMatrix) * vec3(driveSlope.x, 0.0, driveSlope.y));' : ''}
      if (k16Puddle > 0.0) {
        normal = normalize(mix(normal, k16GeomN, k16Puddle));
        // drizzle rings on standing water
        vec2 rp = k16P.xz * 2.6;
        vec2 rc = floor(rp);
        vec2 dv = fract(rp) - (vec2(k16hash(rc), k16hash(rc + 17.0)) * 0.6 + 0.2);
        float ph = fract(uK16Time * 0.9 + k16hash(rc + 5.0));
        float r = length(dv);
        float ring = sin((r - ph * 0.42) * 75.0) * (1.0 - ph) * (1.0 - smoothstep(0.0, 0.07, abs(r - ph * 0.42)));
        vec2 g = dv / max(r, 1e-4) * ring * 0.22 * k16Puddle * uK16Rain;
        normal = normalize(normal + (viewMatrix * vec4(g.x, 0.0, g.y, 0.0)).xyz);
      }`)
      .replace('#include <lights_fragment_maps>', /* glsl */ `#include <lights_fragment_maps>
      #ifdef K16_SSR
      if (k16Puddle > 0.02) {
        vec3 k16Nw = normalize((vec4(normal, 0.0) * viewMatrix).xyz);
        vec3 k16Rw = reflect(normalize(k16P - cameraPosition), k16Nw);
        if (k16Rw.y > 0.0) { vec4 k16S = k16Ssr(k16P + k16Nw * 0.02, k16Rw); radiance = mix(radiance, k16S.rgb, k16S.a * k16Puddle); }
      }
      #endif`);
  };
  material.customProgramCacheKey = () => 'k16-autumn' + (drive ? '-drive' : edge ? '-edge' : cfg.tar ? '-tar' : cfg.loose ? `-loose${cfg.loose}` : dust ? '-dust' : '');
  material.needsUpdate = true;
}

// `shared` = the uniforms that the sky of the scene and the sky of the environment map share.
// `city` = the uniforms of the picture of the city on the other bank (city.js), only for the sky of the scene.
function makeSky(time, shared, city = null) {
  const geo = new THREE.SphereGeometry(450, 48, 24);
  const mat = new THREE.ShaderMaterial({
    side: THREE.BackSide,
    depthWrite: false,
    fog: false,
    uniforms: { uTime: time, ...shared, ...city, k16FogL: FOG.k16FogL, k16FogLc: city ? FOG.k16FogLc : { value: new THREE.Vector4() } },
    defines: city ? { K16_CITY: '' } : {},
    vertexShader: /* glsl */ `
      varying vec3 vDir;
      void main() {
        vDir = position;
        vec4 p = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
        gl_Position = p.xyww;
      }`,
    fragmentShader: /* glsl */ `
      uniform float uTime, uCover, uNight, uDusk;
      uniform vec3 uSun, uMoon, uZenith, uHorizon, uGround;
      #ifdef K16_CITY
      uniform sampler2D tCity; uniform float uCityOn; uniform vec2 uCityPx;
      #endif
      varying vec3 vDir;
      ${BANK_GLSL}
      ${NOISE_GLSL}
      void main() {
        vec3 d = normalize(vDir);
        float h = d.y;
        vec3 col = mix(uHorizon, uZenith, smoothstep(0.0, 0.55, h));
        // the band of the sunset above the place of the sun
        vec2 toSun = normalize(uSun.xz + 1e-5);
        col += vec3(1.0, 0.54, 0.235) * uDusk * (1.0 - 0.8 * uCover) * pow(max(dot(normalize(d.xz + 1e-5), toSun), 0.0), 3.0) * (1.0 - smoothstep(0.0, 0.35, h));
        // low stratocumulus drifting from the west: single clouds in a clear sky, a closed deck in an overcast sky
        vec2 uv = d.xz / (max(h, 0.0) + 0.12) * 1.6 + vec2(uTime * 0.012, uTime * 0.004);
        float c = k16fbm(uv);
        float c2 = k16fbm(uv * 2.7 + 11.0);
        float lo = 0.75 - 0.49 * uCover;
        float cover = smoothstep(lo, lo + 0.45, c) * smoothstep(0.0, 0.12, h);
        vec3 lit = mix(uHorizon * 1.7 + 0.01, vec3(0.96, 0.95, 0.93), 1.0 - uNight);
        float clear = 1.0 - cover;
        // stars and the moon between the clouds
        vec2 sq = d.xz / (h + 0.4) * 300.0;
        float sfw = max(fwidth(sq.x), fwidth(sq.y));      // a star is a round dot of a constant size: no flicker when the view turns
        float star = step(0.9985, k16hash(floor(sq))) * step(0.0, h) * (1.0 - smoothstep(0.15, 0.15 + sfw, length(fract(sq) - 0.5))) * min(1.0, 1.0 / max(sfw, 1e-3));
        col += vec3(0.75, 0.8, 0.9) * star * uNight * clear;
        col += vec3(1.5, 1.52, 1.6) * smoothstep(0.9996, 0.9998, dot(d, uMoon)) * uNight * clear;
        col = mix(col, mix(lit, col * vec3(0.80, 0.82, 0.85), uCover), cover);
        col = mix(col, col * 1.12, smoothstep(0.55, 0.9, c2) * cover * 0.6);
        // the sun: a brighter patch through thin cloud, a disc in a clear sky
        float s = max(dot(d, uSun), 0.0);
        float thin = 1.0 - 0.85 * smoothstep(lo + 0.05, lo + 0.5, c);
        col += vec3(1.0, 0.86, 0.66) * (pow(s, 6.0) * 0.18 + pow(s, 64.0) * 0.35 + pow(s, 900.0) * 1.5 * thin) * thin * (1.0 - uNight);
        if (h < 0.0) col = mix(uHorizon, uGround, smoothstep(0.0, -0.25, h));
        #ifdef K16_CITY
        if (uCityOn > 0.5) { vec4 c = texture2D(tCity, gl_FragCoord.xy * uCityPx); col = col * (1.0 - c.a) + c.rgb; }
        #endif
        col = mix(col, k16FogLc.rgb, k16Bank(cameraPosition + d * 400.0));
        gl_FragColor = vec4(col, 1.0);
      }`,
  });
  const sky = new THREE.Mesh(geo, mat);
  sky.frustumCulled = false;
  sky.renderOrder = 1000;      // after all opaque objects: its depth is 1 (xyww), so only the uncovered pixels run the sky shader
  return sky;
}

// Rain streaks and snow flakes in a box round the camera. `u` = { uFog, uLight } of setupAutumn.
const HOUSE_ROWS = 4;                 // the nearest detailed houses of the territory (setHouses)
const DROPS = 16000, ROW_MAX = 72 + HOUSE_ROWS;
function makePrecipitation(u) {
  const N = DROPS;
  const BOX = new THREE.Vector3(46, 22, 46);
  const offsets = new Float32Array(N * 2 * 3);
  const ends = new Float32Array(N * 2);
  for (let i = 0; i < N; i++) {
    const x = Math.random(), y = Math.random(), z = Math.random();
    offsets.set([x, y, z, x, y, z], i * 6);
    ends[i * 2 + 1] = 1;
  }
  const geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.BufferAttribute(offsets, 3));
  geo.setAttribute('aEnd', new THREE.BufferAttribute(ends, 1));
  const mat = new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    uniforms: {
      uCam: { value: new THREE.Vector3() }, uBox: { value: BOX }, uFog: u.uFog, uLight: u.uLight, ...DRY,
      uRow: { value: Array.from({ length: ROW_MAX }, () => new THREE.Vector4()) }, uRowSize: { value: Array.from({ length: ROW_MAX }, () => new THREE.Vector3(0, 0, -1e3)) },
      uFall: { value: new THREE.Vector3() },      // the way that the drops fell since the start (the speed changes with the weather)
      uVel: { value: new THREE.Vector3() }, uLen: { value: 0 }, uAlpha: { value: 0 }, uSnow: { value: 0 },
    },
    vertexShader: /* glsl */ `
      uniform vec3 uCam, uBox, uFall, uVel;
      uniform float uLen, uAlpha;
      attribute float aEnd;
      varying float vA;
      ${DRY_GLSL}
      // turned roofs (setRows): middle, axis, half length and half depth, the height of the roof
      uniform vec4 uRow[${ROW_MAX}];
      uniform vec3 uRowSize[${ROW_MAX}];
      bool inRow(vec3 p) {
        for (int i = 0; i < ${ROW_MAX}; i++) {
          vec2 d = p.xz - uRow[i].xy, a = uRow[i].zw;
          if (abs(dot(d, a)) < uRowSize[i].x && abs(dot(d, vec2(-a.y, a.x))) < uRowSize[i].y && p.y < uRowSize[i].z) return true;
        }
        return false;
      }
      void main() {
        vec3 base = uCam - uBox * 0.5;
        vec3 p = base + mod(position * uBox + uFall - base, uBox);
        p -= uVel * uLen * aEnd;
        // dry under the roof
        bool inside = k16Dry(p, 0.1, 0.45) || inRow(p);
        vec4 mv = modelViewMatrix * vec4(p, 1.0);
        vA = inside ? 0.0 : uAlpha * (1.0 - smoothstep(5.0, 22.0, -mv.z));
        gl_Position = projectionMatrix * mv;
        if (inside) gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
      }`,
    fragmentShader: /* glsl */ `
      uniform vec3 uFog, uLight;
      uniform float uSnow;
      varying float vA;
      void main() { gl_FragColor = vec4(mix(uFog * 1.15, uLight, uSnow), vA); }`,
  });
  const lines = new THREE.LineSegments(geo, mat);
  lines.frustumCulled = false;
  lines.renderOrder = 5;
  return lines;
}

// The final pass: NaN scrub, FXAA (option), the colour grade, vignette, grain, AgX, sRGB and a dither.
const CLEAN_GLSL = /* glsl */ `
vec3 k16Clean(vec3 c) { return (any(isnan(c)) || any(isinf(c))) ? vec3(0.0) : min(c, vec3(65000.0)); }`;
// FXAA of three without its main(); its luma works on HDR input. It declares tDiffuse, resolution, vUv.
const FXAA_GLSL = FXAAShader.fragmentShader.slice(0, FXAAShader.fragmentShader.lastIndexOf('void main()'))
  .replace('dot( Sample( tex2D, uv ).rgb, vec3( 0.3, 0.59, 0.11 ) )', 'k16Luma( Sample( tex2D, uv ).rgb )');
if (!FXAA_GLSL.includes('k16Luma')) throw new Error('FXAAShader of three changed');
const FinalShader = {
  uniforms: { tDiffuse: { value: null }, resolution: { value: new THREE.Vector2(1, 1) }, toneMappingExposure: { value: 1 },
    uTime: { value: 0 }, uOut: { value: new THREE.Vector2(1, 1) } },
  // GLSL ES 3.00 (the FXAA code of three uses array constructors and texture()): the GLSL 1 words of the chunks map to it
  vertexShader: `#define attribute in\n#define varying out\n${OutputShader.vertexShader}`,
  fragmentShader: /* glsl */ `precision highp float;
#define varying in
#define texture2D texture
layout(location = 0) out highp vec4 pc_fragColor;
#define gl_FragColor pc_fragColor
#include <tonemapping_pars_fragment>
#include <colorspace_pars_fragment>
float k16Luma(vec3 c) { float l = dot(c, vec3(0.2126, 0.7152, 0.0722)); return sqrt(l / (1.0 + l)); }
${FXAA_GLSL}
${CLEAN_GLSL}
uniform float uTime;
uniform vec2 uOut;
float h(vec2 p) { return fract(sin(dot(p, vec2(12.9898, 78.233))) * 43758.5453); }
void main() {
#ifdef K16_FXAA
  vec3 c = ApplyFXAA(tDiffuse, resolution, vUv).rgb;
#else
  vec3 c = texture2D(tDiffuse, vUv).rgb;
#endif
  c = k16Clean(c);
  float l = dot(c, vec3(0.2126, 0.7152, 0.0722));
  c = mix(vec3(l), c, 0.8);                                                              // muted October colour
  c *= mix(vec3(0.93, 0.98, 1.05), vec3(1.03, 1.0, 0.95), smoothstep(0.02, 0.5, l));      // cool shadows, warmer lights
  c = mix(c, vec3(l) * vec3(0.98, 1.0, 1.02), 0.04);
  float v = length((vUv - 0.5) * vec2(uOut.x / uOut.y, 1.0));
  c *= mix(1.0, 0.8, smoothstep(0.45, 1.05, v));                                          // vignette
  c += (h(gl_FragCoord.xy + fract(uTime) * 91.7) - 0.5) * 0.012 * (0.4 + l);              // film grain
  gl_FragColor = vec4(c, 1.0);
  gl_FragColor.rgb = AgXToneMapping(gl_FragColor.rgb);
  gl_FragColor = sRGBTransferOETF(gl_FragColor);
  gl_FragColor.rgb += (h(gl_FragCoord.xy * 1.37 + fract(uTime * 0.61) * 57.3) - 0.5) / 255.0;   // dither: no banding
}`,
};
class FinalPass extends Pass {
  constructor() {
    super();
    this.uniforms = THREE.UniformsUtils.clone(FinalShader.uniforms);
    this.material = new THREE.RawShaderMaterial({ name: 'K16Final', glslVersion: THREE.GLSL3, uniforms: this.uniforms, vertexShader: FinalShader.vertexShader,
      fragmentShader: FinalShader.fragmentShader, defines: { AGX_TONE_MAPPING: '', SRGB_TRANSFER: '' } });
    this.quad = new FullScreenQuad(this.material);
    this.source = null;      // a render target to read instead of readBuffer (`view` when no pass runs before)
    this.fxaa = false;
  }
  render(renderer, writeBuffer, readBuffer) {
    this.uniforms.tDiffuse.value = (this.source ?? readBuffer).texture;
    this.uniforms.toneMappingExposure.value = renderer.toneMappingExposure;
    if (('K16_FXAA' in this.material.defines) !== this.fxaa) {
      if (this.fxaa) this.material.defines.K16_FXAA = ''; else delete this.material.defines.K16_FXAA;
      this.material.needsUpdate = true;
    }
    renderer.setRenderTarget(this.renderToScreen ? null : writeBuffer);
    this.quad.render(renderer);
  }
}
// The copy from `view` into the chain (sights blur, bloom): without NaN, so that the bloom never spreads one.
const CleanCopyShader = { uniforms: { tDiffuse: { value: null }, opacity: { value: 1 } }, vertexShader: CopyShader.vertexShader,
  fragmentShader: `uniform sampler2D tDiffuse; varying vec2 vUv; ${CLEAN_GLSL}
void main() { gl_FragColor = vec4(k16Clean(texture2D(tDiffuse, vUv).rgb), 1.0); }` };

// The format of the HDR targets: R11F_G11F_B10F where it renders (with and without MSAA), else RGBA16F.
function hdrFormat(renderer) {
  const gl = renderer.getContext(), prev = renderer.getRenderTarget(), ok = (samples) => {
    const t = new THREE.WebGLRenderTarget(4, 4, { type: THREE.UnsignedInt101111Type, format: THREE.RGBFormat, samples });
    renderer.setRenderTarget(t);
    renderer.clear();
    const s = gl.checkFramebufferStatus(gl.FRAMEBUFFER) === gl.FRAMEBUFFER_COMPLETE;
    renderer.setRenderTarget(prev);
    t.dispose();
    return s;
  };
  return ok(0) && ok(4) ? { type: THREE.UnsignedInt101111Type, format: THREE.RGBFormat } : { type: THREE.HalfFloatType };
}

function bakeWeather(renderer) {
  const w = Math.round((WX.x1 - WX.x0) / WX.cell), h = Math.round((WX.z1 - WX.z0) / WX.cell);
  const rt = new THREE.WebGLRenderTarget(w, h, { depthBuffer: false, generateMipmaps: true, minFilter: THREE.LinearMipmapLinearFilter, magFilter: THREE.LinearFilter });
  const mat = new THREE.ShaderMaterial({
    vertexShader: 'varying vec2 vUv; void main() { vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }',
    fragmentShader: `${NOISE_GLSL} varying vec2 vUv;
void main() { vec2 xz = vec2(${WX.x0}.0, ${WX.z0}.0) + vUv * vec2(${WX.x1 - WX.x0}.0, ${WX.z1 - WX.z0}.0);
  gl_FragColor = vec4(k16fbm(xz * 0.07), k16fbm(xz * 0.11 + 3.0), k16fbm(xz * 0.17), 1.0); }` });
  const q = new FullScreenQuad(mat), prev = renderer.getRenderTarget();
  renderer.setRenderTarget(rt);
  q.render(renderer);
  renderer.setRenderTarget(prev);
  q.dispose();
  mat.dispose();
  rt.texture.wrapS = rt.texture.wrapT = THREE.RepeatWrapping;
  WXU.uK16Wx.value = rt.texture;
}

// Light shafts from the low sun: the sky pixels (depth 1) on the way from the pixel to the sun, decaying. The output is
// the shafts only: the blending adds them to the picture.
const RaysShader = {
  uniforms: {
    tDepth: { value: null }, uSun: { value: new THREE.Vector2(0.5, 0.5) }, uAspect: { value: 1 },
    uStrength: { value: 0 }, uColor: { value: new THREE.Color(1.0, 0.88, 0.7).multiplyScalar(0.8) },
  },
  fragmentShader: /* glsl */ `
    uniform sampler2D tDepth;
    uniform vec2 uSun;
    uniform float uAspect;
    uniform float uStrength;
    uniform vec3 uColor;
    varying vec2 vUv;
    void main() {
      vec2 delta = (uSun - vUv) / 40.0;
      float jitter = fract(52.9829189 * fract(dot(gl_FragCoord.xy, vec2(0.06711056, 0.00583715))));
      vec2 uv = vUv + delta * jitter;
      float acc = 0.0, w = 1.0;
      for (int i = 0; i < 40; i++) {
        if (uv.x >= 0.0 && uv.x <= 1.0 && uv.y >= 0.0 && uv.y <= 1.0) acc += step(0.99999, texture2D(tDepth, uv).x) * w;
        w *= 0.965;
        uv += delta;
      }
      float fall = 1.0 - smoothstep(0.0, 0.9, length((vUv - uSun) * vec2(uAspect, 1.0)));
      gl_FragColor = vec4(uColor * acc / 40.0 * uStrength * fall, 0.0);
    }`,
};

// The eye focuses on the sights: the edge of the view blurs (12 golden-angle taps).
const AimBlurShader = {
  uniforms: {
    tDiffuse: { value: null }, uAmount: { value: 0 }, uInner: { value: 0.1 }, uOuter: { value: 0.4 }, uAspect: { value: 1 },
    uRes: { value: new THREE.Vector2(1, 1) },
  },
  vertexShader: /* glsl */ `varying vec2 vUv; void main() { vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
  fragmentShader: /* glsl */ `
    uniform sampler2D tDiffuse;
    uniform float uAmount;
    uniform float uInner;
    uniform float uOuter;
    uniform float uAspect;
    uniform vec2 uRes;
    varying vec2 vUv;
    void main() {
      vec4 c0 = texture2D(tDiffuse, vUv);
      float k = uAmount * smoothstep(uInner, uOuter, length((vUv - 0.5) * vec2(uAspect, 1.0)));
      if (k < 0.01) { gl_FragColor = c0; return; }
      vec3 acc = c0.rgb;
      float r = k * 8.0;
      for (int i = 0; i < 12; i++) {
        float a = float(i) * 2.39996;
        float rr = r * sqrt((float(i) + 0.5) / 12.0);
        acc += texture2D(tDiffuse, vUv + vec2(cos(a), sin(a)) * rr / uRes).rgb;
      }
      gl_FragColor = vec4(acc / 13.0, c0.a);
    }`,
};

/**
 * `fpCamera` draws the first-person arms and weapon (objects on layer `fpLayer`) after the world, on a cleared depth
 * buffer: they never cut into a near wall. The lights shine on both layers; sky and drizzle stay on layer 0.
 * The world and the arms have MSAA in one buffer; the ambient occlusion (half size) and the light shafts come from the
 * world depth and are full-screen quads of the arms pass, drawn before the arms. Post-processing after that: the blur
 * of the view edge in the sights, bloom, the colour grade. `setGraphics` switches the options; the SVD scope draws first.
 */
export function setupAutumn(renderer, scene, camera, fpCamera, fpLayer) {
  const time = { value: 0 };
  const rain = { value: 0 };          // rings on the puddles
  const wetAll = { value: WEATHERS[START_WEATHER].wet };
  const light = { value: new THREE.Color(1, 1, 1) };      // the daylight on particles (fx.js, destruction.js)
  renderer.toneMapping = THREE.AgXToneMapping;
  bakeWeather(renderer);
  const HDR = hdrFormat(renderer);

  // ---- clock and weather
  const base = { hour: START_HOUR, t: performance.now() / 1000, rate: DAY_RATE };
  const W = { ...WEATHERS[START_WEATHER] }, from = { ...W };     // the weather now (blended), and at the start of the blend
  let goal = START_WEATHER, blendStart = -Infinity, blendS = BLEND_S, blendK = 1, first = true, lastNow = base.t, wetFrom = W.wet;
  const goalHour = (now) => base.hour + (now - base.t) * base.rate;
  // the run to a chosen time: the shown clock is `lag` hours behind at `t` and has caught up after `s` seconds
  const rush = { lag: 0, t: -Infinity, s: 1 }, cloudTime = { value: 0 };
  const rushK = (now) => Math.min(1, (now - rush.t) / rush.s);
  const absHour = (now) => goalHour(now) - rush.lag * (1 - smoothstep(rushK(now), 0, 1));
  const clockOf = (hour) => {
    const minute = Math.floor((((hour % 24) + 24) % 24) * 60);
    return `${String(Math.floor(minute / 60)).padStart(2, '0')}:${String(minute % 60).padStart(2, '0')}`;
  };
  const st = { abs: START_HOUR, goal: START_HOUR, goalClock: '', rushing: false, hour: START_HOUR, clock: '', weather: '', day: 1, sunEl: 0, rain: 0, wet: 1 };
  let clockMinute = -1;

  const sunDir = new THREE.Vector3(), moonDir = new THREE.Vector3(), shadowDir = new THREE.Vector3();
  const zenith = new THREE.Color(), horizon = new THREE.Color(), ground = new THREE.Color(), _c = new THREE.Color();
  const skyU = {
    uSun: { value: sunDir }, uMoon: { value: moonDir }, uZenith: { value: zenith }, uHorizon: { value: horizon }, uGround: { value: ground },
    uCover: { value: 0 }, uNight: { value: 0 }, uDusk: { value: 0 },
  };
  scene.background = horizon;
  scene.fog = new THREE.FogExp2(0, 0);
  scene.fog.color = horizon;

  // the city on the other bank (city.js): its picture for the sky, and the light of the day for its shaders
  let city = null;
  const cityU = { tCity: { value: null }, uCityOn: { value: 0 }, uCityPx: { value: new THREE.Vector2(1, 1) } };
  const cityLight = {
    uSunDir: { value: new THREE.Vector3() }, uSunCol: { value: new THREE.Color() }, uSkyE: { value: new THREE.Color() },
    uHorizon: skyU.uHorizon, uZenith: skyU.uZenith, uNight: skyU.uNight,
  };
  const sky = makeSky(cloudTime, skyU, cityU);
  scene.add(sky);

  // image-based light from the sky: wet surfaces and glass reflect it. It is made again when the sky changes.
  const envScene = new THREE.Scene();
  envScene.add(makeSky({ value: 0 }, skyU));
  const pmrem = new THREE.PMREMGenerator(renderer);
  // the sky goes into one cube and one PMREM target that are used again: the texture of `scene.environment` stays the
  // same object, so no material goes through the program lookup again
  const envCube = new THREE.WebGLCubeRenderTarget(128, { type: THREE.HalfFloatType });
  const envCam = new THREE.CubeCamera(0.1, 1000, envCube);
  envCam.updateMatrixWorld();
  const env = { target: null, day: -1, k: -1, t: -Infinity };
  scene.environmentIntensity = 1.0;
  // the light of the sky for a shader without the lights of three.js (grass.js): `skyE` = the irradiance of the
  // hemisphere and the ambient light on level ground, `skyIrr` = one texel, the cosine-weighted mean of the environment
  const skyE = new THREE.Color();
  const skyIrr = new THREE.WebGLRenderTarget(1, 1, { type: THREE.HalfFloatType, minFilter: THREE.NearestFilter, magFilter: THREE.NearestFilter, depthBuffer: false });
  const irrQuad = new FullScreenQuad(new THREE.ShaderMaterial({
    uniforms: { tEnv: { value: envCube.texture } },
    vertexShader: 'void main() { gl_Position = vec4(position.xy, 0.0, 1.0); }',
    fragmentShader: /* glsl */ `
      uniform samplerCube tEnv;
      void main() {
        vec3 sum = vec3(0.0);
        for (int i = 0; i < 8; i++) for (int j = 0; j < 8; j++) {
          float u = (float(i) + 0.5) / 8.0, phi = (float(j) + 0.5) / 8.0 * 6.283185;
          sum += texture(tEnv, vec3(sqrt(u) * cos(phi), sqrt(1.0 - u), sqrt(u) * sin(phi))).rgb;
        }
        gl_FragColor = vec4(sum / 64.0, 1.0);
      }`,
    depthTest: false, depthWrite: false,
  }));

  const hemi = new THREE.HemisphereLight(0xa9b3ba, 0x5f584a, 0.9);
  const ambient = new THREE.AmbientLight(0xc8d0d6, 0.22);
  scene.add(hemi, ambient);
  // one directional light: the sun by day, the moon by night
  const sun = new THREE.DirectionalLight(0xf1dfc2, 1.1);
  for (const l of [hemi, ambient, sun]) {
    l.layers.enable(fpLayer);
    l.layers.enable(FX_LAYER);      // the same lights in each pass: else the light state changes between the passes
  }
  const center = new THREE.Vector3();      // the middle of the shadow map on the ground (`aimShadow`)
  const SUN_DIST = 220;             // from `center` to the light: more than the way to the farthest caster + `near`
  sun.target.position.copy(center);
  sun.castShadow = true;
  sun.shadow.mapSize.set(4096, 4096);
  Object.assign(sun.shadow.camera, { near: 20, far: 300 });
  sun.userData.k16BiasM = 0.03;     // depth bias in metres (shadows.js converts it at each static pass)
  sun.shadow.bias = -0.03 / 280;
  sun.shadow.normalBias = 0.04;
  sun.shadow.radius = 2.5;          // soft edges under thin cloud
  // The map is drawn again only when the light moved by SUN_STEP (here) or the scene changed (lights.js).
  sun.shadow.autoUpdate = false;
  // layers 0 and 31: the shadow map does not depend on the camera that draws (main view, scope)
  sun.shadow.camera.layers.enable(31);
  scene.add(sun, sun.target);

  const drops = makePrecipitation({ uFog: skyU.uHorizon, uLight: light });
  const dropU = drops.material.uniforms;
  scene.add(drops);

  // The shadow map covers one area round the camera: a cylinder of SHADOW_R m, from SHADOW_LOW to SHADOW_TOP m over the
  // ground there. Its middle goes in steps of SHADOW_GRID m, and the shadows fade out from SHADOW_FADE[0] to
  // SHADOW_FADE[1] m from the camera (the shader), before the edge of the map: no shadow comes or goes at once.
  // The map has the same size (m) in each direction of the light, and its texels keep their place on the ground.
  let shadowKey = '';
  let groundAt = () => 0;
  function aimShadow() {
    const p = camera.position, x = Math.round(p.x / SHADOW_GRID) * SHADOW_GRID, z = Math.round(p.z / SHADOW_GRID) * SHADOW_GRID;
    const y = Math.round(groundAt(x, z)), key = `${x},${y},${z}`;
    if (key === shadowKey) return;
    shadowKey = key;
    center.set(x, y, z);
    sun.target.position.copy(center);
    sun.target.updateMatrixWorld();
    sun.shadow.needsUpdate = true;
  }
  // `dir` = the direction to the light; the axes of the shadow camera are x = up × dir and y = dir × x.
  const _sx = new THREE.Vector3(), _sy = new THREE.Vector3();
  function fitShadow(dir) {
    const cam = sun.shadow.camera, r = SHADOW_R, flat = Math.hypot(dir.x, dir.z);
    _sx.set(dir.z, 0, -dir.x).normalize();
    _sy.crossVectors(dir, _sx);
    const w = 2 * r / sun.shadow.mapSize.x, h0 = -r * Math.abs(dir.y) + SHADOW_LOW * flat, h1 = r * Math.abs(dir.y) + SHADOW_TOP * flat;
    const h = (h1 - h0) / sun.shadow.mapSize.y;
    const cx = center.dot(_sx), cy = center.dot(_sy), dx = Math.round(cx / w) * w - cx, dy = Math.round(cy / h) * h - cy;
    cam.left = dx - r;
    cam.right = dx + r;
    cam.bottom = h0 + dy;
    cam.top = h1 + dy;
    cam.near = 20;
    cam.far = SUN_DIST + r * flat - Math.min(SHADOW_LOW * dir.y, SHADOW_TOP * dir.y) + 2;      // a finer depth, a bias in metres
    cam.updateProjectionMatrix();
  }

  // All that follows from the clock and the weather. `real` = real seconds since the last call.
  function refresh(now, real) {
    blendK = Math.min(1, (now - blendStart) / blendS);
    const rushing = rushK(now) < 1;
    const to = WEATHERS[goal];
    for (const f of FIELDS) W[f] = lerp(from[f], to[f], blendK);
    if (blendS !== BLEND_S) wetAll.value = lerp(wetFrom, to.wet, blendK);
    else wetAll.value = wetAll.value < to.wet ? Math.min(to.wet, wetAll.value + real / WET_S) : Math.max(to.wet, wetAll.value - real / DRY_S);
    rain.value = W.rain;

    const abs = absHour(now), hour = ((abs % 24) + 24) % 24;
    const el = celestial(hour, SUN_DECL, sunDir), elMoon = celestial(hour + MOON_LAG_H, MOON_DECL, moonDir);
    const dayF = smoothstep(el, rad(-7), rad(5)), lowF = smoothstep(el, rad(-1), rad(9));

    const dir = el > rad(-4) ? sunDir : moonDir;
    if (dir === sunDir) {
      sun.color.lerpColors(SUN_LOW, SUN_HIGH, smoothstep(el, 0, rad(12)));
      sun.intensity = W.sun * lowF;
    } else {
      sun.color.copy(MOON);
      sun.intensity = 0.09 * (1 - W.cover) * smoothstep(elMoon, 0, rad(10)) * smoothstep(-el, rad(4), rad(8));
    }
    aimShadow();      // first the middle, then the light: else the map of a new middle has another direction of the light
    sun.position.copy(center).addScaledVector(dir, SUN_DIST);
    fitShadow(dir);
    if (sun.intensity > 0 && dir.angleTo(shadowDir) > rad(rushing ? RUSH_SUN : SUN_STEP)) {
      shadowDir.copy(dir);
      sun.shadow.needsUpdate = true;
    }

    const over = smoothstep(W.cover, 0.2, 0.8);
    zenith.lerpColors(SKY.nightClear[0], SKY.nightOver[0], over).lerp(_c.lerpColors(SKY.dayClear[0], SKY.dayOver[0], over), dayF);
    horizon.lerpColors(SKY.nightClear[1], SKY.nightOver[1], over).lerp(_c.lerpColors(SKY.dayClear[1], SKY.dayOver[1], over), dayF);
    ground.lerpColors(GROUND_NIGHT, GROUND_DAY, dayF);
    hemi.color.lerpColors(SKY.nightClear[1], SKY.nightOver[1], over).lerp(_c.lerpColors(SKY.dayClear[1], HEMI_OVER, over), dayF);
    hemi.groundColor.lerpColors(GROUND_NIGHT, HEMI_GROUND, dayF);
    hemi.intensity = W.hemi * lerp(0.07, 1, dayF);
    ambient.intensity = 0.22 * lerp(0.25, 1, dayF);
    skyE.copy(hemi.color).multiplyScalar(hemi.intensity).add(_c.copy(ambient.color).multiplyScalar(ambient.intensity));
    renderer.toneMappingExposure = lerp(1.5, 1.15, dayF);
    scene.fog.density = W.fog;
    skyU.uCover.value = W.cover;
    skyU.uNight.value = 1 - dayF;
    skyU.uDusk.value = Math.exp(-((el / rad(5)) ** 2));
    light.value.setScalar(lerp(0.1, 1, dayF));
    FOG.k16FogH.value.set(-1.0, 1 / W.fogH, W.scatter * dayF, 0);
    FOG.k16FogSun.value.copy(dir);
    FOG.k16FogSunCol.value.copy(sun.color).multiplyScalar(sun.intensity * 0.5);
    cityLight.uSunDir.value.copy(dir);
    cityLight.uSunCol.value.copy(sun.color).multiplyScalar(sun.intensity);
    cityLight.uSkyE.value.copy(horizon).add(zenith).multiplyScalar(0.4 * Math.PI).add(skyE);      // the hemisphere and the environment

    if ((Math.abs(dayF - env.day) > 0.04 || Math.abs(blendK - env.k) > 0.08 || (blendK === 1 && env.k !== 1)) && now - env.t >= (rushing ? 0.3 : 1)) {
      envCam.update(renderer, envScene);
      env.target = pmrem.fromCubemap(envCube.texture, env.target);      // the same target after the first call
      const prev = renderer.getRenderTarget();
      renderer.setRenderTarget(skyIrr);
      irrQuad.render(renderer);
      renderer.setRenderTarget(prev);
      if (scene.environment !== env.target.texture) scene.environment = env.target.texture;
      Object.assign(env, { day: dayF, k: blendK, t: now });
    }

    // rain: more and faster drops with `rain`; snow: slow white flakes
    drops.visible = W.rain > 0;
    drops.geometry.setDrawRange(0, 2 * Math.round(DROPS * (0.3 + 0.7 * W.rain)));
    dropU.uVel.value.set(lerp(0.9, 0.6, W.snow), lerp(-6.5 - 4 * W.rain, -2.2, W.snow), lerp(0.5, 0.3, W.snow));
    dropU.uFall.value.addScaledVector(dropU.uVel.value, Math.min(real, 0.1));
    dropU.uLen.value = lerp(0.035 + 0.05 * W.rain, 0.006, W.snow);
    dropU.uAlpha.value = lerp(0.22 * (0.5 + 0.9 * W.rain), 0.8, W.snow);
    dropU.uSnow.value = W.snow;

    st.abs = abs;
    st.goal = goalHour(now);
    st.rushing = rushing;
    st.hour = hour;
    const minute = Math.floor(hour * 60);
    if (minute !== clockMinute) {
      clockMinute = minute;
      st.clock = clockOf(hour);
    }
    st.weather = to.id;
    st.day = dayF;
    st.sunEl = THREE.MathUtils.radToDeg(el);
    st.rain = W.rain;
    st.wet = wetAll.value;
  }
  refresh(base.t, 0);

  const scope = createScope(HDR);
  scope.camera.layers.enable(FX_LAYER);      // the particles; the quads of the effect pass are hidden while the scope draws
  const opts = { ao: true, shadows: true, bump: true, bloom: false, rays: false, dof: true, aa: false, fxaa: false, ssr: false, scale: 100 };
  let scale = 1;      // the 3D picture: scale × the drawing buffer (dynamic resolution, resolution.js)

  // The world and the arms are drawn with MSAA into one buffer (`view`): it is resolved after the world with its
  // depth, then the colour after the effects and after the arms. The other passes are full-screen quads: the buffers
  // of the composer have no MSAA and no depth.
  // Without the option `aa` the buffer has no MSAA and nothing is resolved: `depth` is then the depth buffer of
  // the world itself, and the effect pass and the arms pass are drawn with a depth buffer of their own (`armsDepth`):
  // a shader must not read the depth buffer that it draws to.
  const depth = new THREE.DepthTexture(1, 1);
  const armsDepth = new THREE.DepthTexture(1, 1);
  SOFT.k16Depth.value = depth;
  const view = new THREE.WebGLRenderTarget(1, 1, { ...HDR, samples: opts.aa ? 4 : 0, depthTexture: depth });
  const composer = new EffectComposer(renderer, new THREE.WebGLRenderTarget(1, 1, { ...HDR, depthBuffer: false }));
  const worldPass = new RenderPass(scene, camera);
  const renderScene = worldPass.render.bind(worldPass);
  worldPass.render = (r, writeBuffer, readBuffer, ...rest) => {
    view.resolveDepthBuffer = true;       // the depth of the world: for the AO, the light shafts, the soft particles, SSR
    renderScene(r, writeBuffer, view, ...rest);
  };
  composer.addPass(worldPass);

  // The depth at half size (the nearest of 4 texels): the AO reads it, and SSR in the next frame.
  const halfDepth = new THREE.WebGLRenderTarget(1, 1, { format: THREE.RedFormat, type: THREE.FloatType, minFilter: THREE.NearestFilter, magFilter: THREE.NearestFilter, depthBuffer: false });
  const downQuad = new FullScreenQuad(new THREE.ShaderMaterial({
    uniforms: { tDepth: { value: depth } },
    vertexShader: 'void main() { gl_Position = vec4(position.xy, 0.0, 1.0); }',
    fragmentShader: /* glsl */ `
      uniform highp sampler2D tDepth;
      void main() {
        ivec2 p = ivec2(gl_FragCoord.xy) * 2, m = textureSize(tDepth, 0) - 1;
        float a = texelFetch(tDepth, min(p, m), 0).r, b = texelFetch(tDepth, min(p + ivec2(1, 0), m), 0).r;
        float c = texelFetch(tDepth, min(p + ivec2(0, 1), m), 0).r, d = texelFetch(tDepth, min(p + 1, m), 0).r;
        gl_FragColor = vec4(min(min(a, b), min(c, d)), 0.0, 0.0, 1.0);
      }`,
  }));
  let mirror = false;      // the lake is near: its water reads the last frame (pond.js)
  const depthDown = new Pass();
  depthDown.needsSwap = false;
  depthDown.enabled = opts.ao || opts.ssr || mirror;
  depthDown.render = (r) => {
    r.setRenderTarget(halfDepth);
    downQuad.render(r);
  };
  composer.addPass(depthDown);

  // depth only: the normals come from the depth, so the holes (a shader cut) stay correct.
  // The pass only makes the AO texture, at half size (`resize`), from the half-size depth; `aoQuad` puts it on the picture.
  const gtao = new GTAOPass(scene, camera, 1, 1, { depthTexture: halfDepth.texture },
    { radius: 0.5, distanceExponent: 1, thickness: 1, scale: 1, samples: 8, distanceFallOff: 1, screenSpaceRadius: false },
    { lumaPhi: 10, depthPhi: 2, normalPhi: 3, radius: 4, rings: 1, samples: 4 });
  gtao.output = GTAOPass.OUTPUT.Off;
  gtao.needsSwap = false;
  composer.addPass(gtao);

  // Full-screen quads of the effect pass (layer FX_LAYER), drawn before the particles: the light shafts (added), then
  // the AO (multiplied). The particles come after them: the AO does not darken the smoke.
  const QUAD_VERTEX = 'varying vec2 vUv; void main() { vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }';
  const quadGeo = new THREE.PlaneGeometry(2, 2);
  const screenQuad = (material, order) => {
    const q = new THREE.Mesh(quadGeo, material);
    q.frustumCulled = false;
    q.renderOrder = order;
    q.layers.set(FX_LAYER);
    q.visible = false;
    scene.add(q);
    return q;
  };
  // the light shafts at half size: `raysMaterial` into `raysRT`, then `rays` adds it to the picture
  const raysRT = new THREE.WebGLRenderTarget(1, 1, { ...HDR, depthBuffer: false });
  const raysMaterial = new THREE.ShaderMaterial({
    uniforms: { ...THREE.UniformsUtils.clone(RaysShader.uniforms), tDepth: { value: depth } },
    vertexShader: QUAD_VERTEX, fragmentShader: RaysShader.fragmentShader, depthTest: false, depthWrite: false,
  });
  const raysQuad = new FullScreenQuad(raysMaterial);
  const _clear = new THREE.Color();
  const renderRaysHalf = (r) => {
    r.getClearColor(_clear);
    const a = r.getClearAlpha();
    r.setRenderTarget(raysRT);
    r.setClearColor(0, 0);
    r.clear();
    raysQuad.render(r);
    r.setClearColor(_clear, a);
  };
  const rays = screenQuad(new THREE.ShaderMaterial({
    uniforms: { tDiffuse: { value: raysRT.texture } },
    vertexShader: QUAD_VERTEX, fragmentShader: 'uniform sampler2D tDiffuse; varying vec2 vUv; void main() { gl_FragColor = vec4(texture2D(tDiffuse, vUv).rgb, 0.0); }',
    depthTest: false, depthWrite: false,
    blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.OneFactor, blendSrcAlpha: THREE.ZeroFactor, blendDstAlpha: THREE.OneFactor,
  }), -1001);
  // the AO of the half size, up to the full size with weights by the depth: no dark halo at a silhouette
  const aoQuad = screenQuad(new THREE.ShaderMaterial({
    uniforms: { tAO: { value: gtao.pdRenderTarget.texture }, tHalf: { value: halfDepth.texture }, tDepth: { value: depth },
      uNear: { value: 0.1 }, uFar: { value: 600 }, intensity: { value: 0.85 } },
    vertexShader: QUAD_VERTEX,
    fragmentShader: /* glsl */ `
      #include <packing>
      uniform highp sampler2D tAO; uniform highp sampler2D tHalf; uniform highp sampler2D tDepth;
      uniform float uNear, uFar, intensity;
      float k16Lin(float d) { return -perspectiveDepthToViewZ(d, uNear, uFar); }
      void main() {
        float z = k16Lin(texelFetch(tDepth, ivec2(gl_FragCoord.xy), 0).r);
        ivec2 hs = textureSize(tHalf, 0) - 1;
        vec2 hp = gl_FragCoord.xy * 0.5 - 0.5, f = hp - floor(hp);
        ivec2 b = ivec2(floor(hp));
        float sum = 0.0, wsum = 0.0, best = 1e9, bestAo = 1.0;
        for (int j = 0; j < 2; j++) for (int i = 0; i < 2; i++) {
          ivec2 t = clamp(b + ivec2(i, j), ivec2(0), hs);
          float dz = abs(k16Lin(texelFetch(tHalf, t, 0).r) - z), ao = texelFetch(tAO, t, 0).r;
          float w = (i == 0 ? 1.0 - f.x : f.x) * (j == 0 ? 1.0 - f.y : f.y) * exp(-dz / (0.01 + 0.02 * z));
          sum += w * ao; wsum += w;
          if (dz < best) { best = dz; bestAo = ao; }
        }
        gl_FragColor = vec4(vec3(mix(1.0, wsum > 1e-4 ? sum / wsum : bestAo, intensity)), 1.0);
      }`,
    depthTest: false, depthWrite: false,
    blending: THREE.CustomBlending, blendSrc: THREE.DstColorFactor, blendDst: THREE.ZeroFactor, blendSrcAlpha: THREE.DstAlphaFactor, blendDstAlpha: THREE.ZeroFactor,
  }), -1000);

  // The parts of the city that are nearer than the world behind them (a bridge before the river): the sky shader has the rest
  const cityQuad = screenQuad(new THREE.ShaderMaterial({
    uniforms: { ...cityU, tCityDepth: { value: null }, tDepth: { value: depth }, uNear: { value: new THREE.Vector4() } },
    vertexShader: QUAD_VERTEX,
    fragmentShader: /* glsl */ `
      uniform sampler2D tCity; uniform highp sampler2D tCityDepth, tDepth; uniform vec4 uNear; uniform vec2 uCityPx;
      float lin(float d, float n, float f) { return n * f / (f - (f - n) * d); }
      void main() {
        ivec2 p = ivec2(gl_FragCoord.xy);
        float w = texelFetch(tDepth, p, 0).r, c = texelFetch(tCityDepth, p, 0).r;
        if (w >= 1.0 || c >= 1.0 || lin(c, uNear.z, uNear.w) >= lin(w, uNear.x, uNear.y)) discard;
        gl_FragColor = texelFetch(tCity, p, 0);
      }`,
    depthTest: false, depthWrite: false,
    blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.OneMinusSrcAlphaFactor, blendSrcAlpha: THREE.ZeroFactor, blendDstAlpha: THREE.OneFactor,
  }), -999);

  // The effect pass: the quads and the particles of layer FX_LAYER on the world, with the depth of the world as a
  // texture (soft particles). The lights have this layer too: the same light state as in the world pass.
  const fxPass = new RenderPass(scene, camera);
  fxPass.clear = false;
  const renderFx = fxPass.render.bind(fxPass);
  fxPass.render = (r, writeBuffer, readBuffer, ...rest) => {
    const bg = scene.background, mask = camera.layers.mask;
    scene.background = null;
    camera.layers.set(FX_LAYER);
    SOFT.k16Soft.value.set(1, camera.near, camera.far);
    aoQuad.material.uniforms.uNear.value = camera.near;
    aoQuad.material.uniforms.uFar.value = camera.far;
    if (rays.visible) renderRaysHalf(r);
    view.resolveDepthBuffer = false;
    if (view.samples === 0) view.depthTexture = armsDepth;      // `depth` is read, not attached
    renderFx(r, writeBuffer, view, ...rest);
    view.depthTexture = depth;
    camera.layers.mask = mask;
    scene.background = bg;
  };
  composer.addPass(fxPass);

  // SSR: the picture after the effects, before the arms, at half size, for the puddles of the next frame
  const prevCol = new THREE.WebGLRenderTarget(1, 1, { ...HDR, depthBuffer: false });
  ssrU.uK16PrevCol.value = prevCol.texture;
  ssrU.uK16PrevDepth.value = halfDepth.texture;
  const copyQuad = new FullScreenQuad(new THREE.ShaderMaterial({
    uniforms: { tDiffuse: { value: view.texture }, opacity: { value: 1 } }, vertexShader: CopyShader.vertexShader, fragmentShader: CopyShader.fragmentShader,
    depthTest: false, depthWrite: false,
  }));

  // The arms: a scene with the lights of the scene and the main camera (the arms hang below it), in the same order.
  const armsScene = new THREE.Scene();
  armsScene.matrixWorldAutoUpdate = false;
  const fpPass = new RenderPass(armsScene, fpCamera);
  fpPass.clear = false;
  const renderWorld = fpPass.render.bind(fpPass);
  fpPass.render = (r, writeBuffer, readBuffer, ...rest) => {
    if (opts.ssr || mirror) {
      copyQuad.material.uniforms.tDiffuse.value = view.texture;
      r.setRenderTarget(prevCol);
      copyQuad.render(r);
      ssrU.uK16PrevVP.value.multiplyMatrices(camera.projectionMatrix, camera.matrixWorldInverse);
      ssrU.uK16PrevNF.value.set(camera.near, camera.far, 1);
    }
    const kids = armsScene.children;
    kids.length = 0;
    for (const o of scene.children) if (o.isLight || o === camera) kids.push(o);
    armsScene.environment = scene.environment;
    armsScene.fog = scene.fog;
    view.resolveDepthBuffer = false;      // the depth of the arms goes nowhere
    if (view.samples === 0) view.depthTexture = armsDepth;
    // `clearDepth` of the pass clears the target of the pass before it: here the depth must be that of the arms
    r.setRenderTarget(view);
    r.clearDepth();
    renderWorld(r, writeBuffer, view, ...rest);
    view.depthTexture = depth;
  };
  composer.addPass(fpPass);
  // the picture goes from `view` to the buffers of the composer, only when the sights blur or the bloom runs
  const toChain = new ShaderPass(CleanCopyShader);
  const renderCopy = toChain.render.bind(toChain);
  toChain.render = (r, writeBuffer, readBuffer, ...rest) => renderCopy(r, writeBuffer, view, ...rest);
  composer.addPass(toChain);
  const aimBlur = new ShaderPass(AimBlurShader);
  aimBlur.enabled = false;
  composer.addPass(aimBlur);
  // the glow round the lamps and the lit windows (the frame is HDR: only values above 1 bloom)
  const bloom = new UnrealBloomPass(new THREE.Vector2(innerWidth, innerHeight), 0.3, 0.5, 1.0);
  composer.addPass(bloom);
  const final = new FinalPass();
  composer.addPass(final);
  const chain = () => {
    toChain.enabled = aimBlur.enabled || bloom.enabled;
    final.source = toChain.enabled ? null : view;
  };

  const resize = () => {
    const out = renderer.getDrawingBufferSize(final.uniforms.uOut.value);
    const w = Math.max(1, Math.round(out.x * scale)), h = Math.max(1, Math.round(out.y * scale));
    composer.setPixelRatio(1);
    composer.setSize(w, h);
    // The depth textures get the new size before a pass uses them: `setSize` of three does not change the size of
    // `depth`, and the scope pass samples it (soft particles) before the world pass sets up `view`. An upload at the
    // old size stays (immutable storage): `view` was incomplete, the world black, until the next change of the scale.
    for (const t of [depth, armsDepth]) {
      t.image.width = w;
      t.image.height = h;
    }
    view.setSize(w, h);
    armsDepth.dispose();      // three takes a depth buffer of the size of its target only
    const hw = Math.ceil(w / 2), hh = Math.ceil(h / 2);
    gtao.setSize(hw, hh);
    halfDepth.setSize(hw, hh);
    prevCol.setSize(hw, hh);
    raysRT.setSize(hw, hh);
    ssrU.uK16PrevNF.value.z = 0;      // the last frame has another size
    aimBlur.uniforms.uRes.value.set(w, h);
    final.uniforms.resolution.value.set(1 / w, 1 / h);
    aimBlur.uniforms.uAspect.value = raysMaterial.uniforms.uAspect.value = w / h;
    scope.renderScale = scale;
  };
  resize();
  chain();

  const bumped = [];       // { m, map }: the interior materials with a baked normal map (graphics option "bump")
  const applyBump = () => {
    for (const b of bumped) { b.m.normalMap = opts.bump ? b.map : null; b.m.needsUpdate = true; }
  };
  const ssrMats = [];      // the materials with puddles: SSR (graphics option "ssr")
  const applySsr = (m) => {
    if (opts.ssr === ('K16_SSR' in m.defines)) return;
    if (opts.ssr) m.defines.K16_SSR = ''; else delete m.defines.K16_SSR;
    m.needsUpdate = true;
  };
  const redrawShadows = () => {
    renderer.shadowMap.needsUpdate = true;
    sun.shadow.needsUpdate = true;
  };
  const _sun = new THREE.Vector3(), _fwd = new THREE.Vector3();

  return {
    scope,
    /** The dry places of houses 18 and 14 and of the water tower (`places`) and of house 20: see `addDry`. */
    setDry(places, frame20) { addDry(places, frame20); },
    /** `f(x, z)` = the height of the ground: the middle of the sun shadow map stands on it. */
    setGround(f) { groundAt = f; },
    /** No rain in the garages and under the roofs of the quarter: `rows` = [{ q: 4 corners [x, z], top: height of the roof }]. */
    setRows(rows) {
      if (rows.length > ROW_MAX) throw new Error(`autumn.js ROW_MAX: ${rows.length} roofs`);
      rows.forEach(({ q, top }, i) => {
        const [a, b, c] = q, l = Math.hypot(b[0] - a[0], b[1] - a[1]), d = Math.hypot(c[0] - b[0], c[1] - b[1]);
        dropU.uRow.value[i].set((a[0] + c[0]) / 2, (a[1] + c[1]) / 2, (b[0] - a[0]) / l, (b[1] - a[1]) / l);
        dropU.uRowSize.value[i].set(l / 2, d / 2, top);
      });
    },
    /** No rain in the detailed houses `list` (at most HOUSE_ROWS): { rect: [cx, cz, yaw, L, W], top: height of the eaves }. */
    setHouses(list) {
      for (let k = 0; k < HOUSE_ROWS; k++) {
        const i = ROW_MAX - HOUSE_ROWS + k, h = list[k];
        if (!h) { dropU.uRowSize.value[i].set(0, 0, -1e3); continue; }
        const [cx, cz, yaw, L, W] = h.rect;
        dropU.uRow.value[i].set(cx, cz, Math.cos(yaw), -Math.sin(yaw));
        dropU.uRowSize.value[i].set(L / 2 + 0.1, W / 2 + 0.1, h.top + 0.3);
      }
    },
    /** Keeps the picture of the last frame for the reflections of the lake (town.js: a tile with its water is loaded). */
    mirror(on) {
      if (mirror === on) return;
      mirror = on;
      depthDown.enabled = opts.ao || opts.ssr || mirror;
      if (!on && !opts.ssr) ssrU.uK16PrevNF.value.z = 0;
    },
    /** Weather layers on the exterior materials of the loaded building. */
    patch(root) {
      const done = new Set();
      root.traverse((o) => {
        if (!o.isMesh) return;
        for (const m of Array.isArray(o.material) ? o.material : [o.material]) {
          if (done.has(m)) continue;
          done.add(m);
          const cfg = WEATHER[m.name];
          if (cfg) {
            patchSurface(m, cfg, time, rain, wetAll);
            if (cfg.puddles) {
              m.defines = { ...m.defines };
              ssrMats.push(m);
              applySsr(m);
            }
          } else m.envMapIntensity = /glass/.test(m.name) ? 1.0 : INTERIOR_ENV;
          if (BUMP.has(m.name) && m.normalMap) bumped.push({ m, map: m.normalMap });
        }
      });
      applyBump();
    },
    update(dt) {
      time.value += dt;
      cloudTime.value += dt * (1 + RUSH_CLOUDS * Math.sin(Math.PI * Math.max(0, rushK(performance.now() / 1000))));
      final.uniforms.uTime.value = time.value;
      sky.position.copy(camera.position);
      dropU.uCam.value.copy(camera.position);
      const now = performance.now() / 1000;
      refresh(now, now - lastNow);
      lastNow = now;
      // light shafts only by day, with the view toward the sun
      camera.getWorldDirection(_fwd);
      const facing = smoothstep(_fwd.dot(sunDir), 0, 0.5) * st.day * Math.min(1, sun.intensity);
      rays.visible = opts.rays && facing > 0;
      if (rays.visible) {
        _sun.copy(camera.position).addScaledVector(sunDir, 400).project(camera);
        raysMaterial.uniforms.uSun.value.set(_sun.x * 0.5 + 0.5, _sun.y * 0.5 + 0.5);
        raysMaterial.uniforms.uStrength.value = 0.6 * facing;
      }
    },
    /** `a` = aim down the sights (0..1); `scoped` = a magnifying sight is at the eye (a larger sharp middle: the lens). */
    setAim(a, scoped) {
      aimBlur.uniforms.uAmount.value = a;
      // the scope: sharp to the edge of its eye lens
      aimBlur.uniforms.uInner.value = scoped ? scope.radius + 0.02 : 0.1;
      aimBlur.uniforms.uOuter.value = scoped ? scope.radius + 0.12 : 0.4;
      aimBlur.enabled = opts.dof && a > 0.01;
      chain();
    },
    /** Graphics options: { ao, shadows, bump, bloom, rays, dof, aa, fxaa, ssr } (booleans), `scale` (50..100, main.js / resolution.js). */
    setGraphics(o) {
      const bump = opts.bump;
      Object.assign(opts, o);
      const samples = opts.aa ? 4 : 0;
      if (view.samples !== samples) {
        view.samples = samples;
        view.dispose();      // the buffers are made again at the next frame
      }
      scope.setSamples(samples);
      gtao.enabled = aoQuad.visible = opts.ao;
      depthDown.enabled = opts.ao || opts.ssr || mirror;
      bloom.enabled = opts.bloom;
      final.fxaa = !!opts.fxaa;
      if (!opts.rays) rays.visible = false;
      if (!opts.dof) aimBlur.enabled = false;
      if (opts.bump !== bump) applyBump();
      for (const m of ssrMats) applySsr(m);
      if (!opts.ssr && !mirror) ssrU.uK16PrevNF.value.z = 0;
      chain();
      redrawShadows();      // the casters changed
    },
    /**
     * The clock and the weather of the server: `hour` = game hours since the first midnight (not wrapped at 24),
     * `rate` = game hours in one real second, `weather` = index of WEATHERS. A field that is not given keeps its
     * value. A new weather comes in 20 s; the first call, and a call with `instant`, sets it at once. `fast` (a player
     * chose it): the clock runs from the shown time to the new one, and the weather changes in the same few seconds.
     */
    setEnv({ hour, rate, weather } = {}, instant = false, fast = false) {
      const now = performance.now() / 1000, shown = absHour(now);
      base.hour = hour ?? goalHour(now);
      base.t = now;
      if (rate !== undefined) base.rate = rate;
      if (instant || first) rush.lag = 0, rush.t = -Infinity;
      else if (fast) {
        const lag = Math.max(0, base.hour - shown);
        Object.assign(rush, { lag, t: now, s: THREE.MathUtils.clamp(RUSH_S[0] + RUSH_H * lag, ...RUSH_S) });
      }
      if (WEATHERS[weather] && weather !== goal) {
        Object.assign(from, W);
        wetFrom = wetAll.value;
        goal = weather;
        blendStart = now;
        blendS = fast ? rush.s : BLEND_S;
        env.k = 0;
      }
      if (instant || first) {
        blendStart = -Infinity;
        wetAll.value = WEATHERS[goal].wet;
        env.t = -Infinity;
      }
      first = false;
      st.goalClock = clockOf(base.hour);
      refresh(now, 0);
      lastNow = now;
    },
    /**
     * `abs` = game hours since the first midnight, `hour` = hour of the day, `day` = 1 by day and 0 by night; all as
     * shown now. `goal` = the hours of the server, `goalClock` = its clock at the last `setEnv`, `rushing` = the shown
     * clock or the weather still runs there. The object is reused.
     */
    state: () => st,
    sun,
    light,
    cityLight,
    /** The city on the other bank (city.js): it is drawn before each frame. */
    setCity(c) { city = c; },
    get fog() { return W.fog; },
    /** For grass.js: the wetness of the ground (uniform), the light of the sky on level ground (see `skyE` above). */
    wet: wetAll,
    skyE,
    skyIrr: skyIrr.texture,
    /** Dynamic shadows: the bodies that move have a shadow of the sun or the moon now (lights.js asks for it). */
    get movingShadows() { return opts.shadows && sun.intensity > 0; },
    render() {
      // the scope draws the particles as plain particles, without the quads of the effect pass
      SOFT.k16Soft.value.x = 0;
      const ao = aoQuad.visible, rv = rays.visible;
      aoQuad.visible = rays.visible = cityQuad.visible = false;
      cityU.uCityOn.value = 0;
      scope.beforeRender = !city ? null : (w, h) => {
        if (!city.render(scope.camera, w, h, true)) return;
        cityU.uCityOn.value = 1;
        cityU.tCity.value = city.texture(true);
        cityU.uCityPx.value.set(1 / w, 1 / h);
      };
      scope.render(renderer, scene, camera);
      cityU.uCityOn.value = 0;
      if (city?.render(camera, view.width, view.height)) {
        cityU.uCityOn.value = 1;
        cityU.tCity.value = city.texture();
        cityU.uCityPx.value.set(1 / view.width, 1 / view.height);
        cityQuad.material.uniforms.tCityDepth.value = city.depth();
        cityQuad.material.uniforms.uNear.value.set(camera.near, camera.far, city.near, city.far);
        cityQuad.visible = true;
      }
      aoQuad.visible = ao;
      rays.visible = rv;
      composer.render();
    },
    resize,
    /** The 3D picture at `s` × the drawing buffer (0.5..1), scaled up by the final pass. */
    setScale(s) {
      if (s === scale) return;
      scale = s;
      resize();
    },
    get scale() { return scale; },
    /** Debug: the formats of the HDR targets and of the scope picture. */
    formats: () => ({
      view: HDR.type === THREE.UnsignedInt101111Type ? 'R11F_G11F_B10F' : 'RGBA16F',
      scope: scope.rt.texture.type === THREE.UnsignedInt101111Type ? 'R11F_G11F_B10F' : 'RGBA16F',
      samples: view.samples, scale,
    }),
    FOG,
  };
}
