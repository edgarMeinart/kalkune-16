import * as THREE from 'three';
import { pause } from './pause.js';

// Compiles shader programs in small portions, so that no wait for the driver stops the page for long.
//
// `renderer.compileAsync(scene)` sends the programs of the whole scene to the driver at once and waits only for the last
// program of each material. A frame that draws one of them before then waits for the whole queue of the driver: tasks of
// 17 to 56 s. Here the next portion goes to the driver when the portion before it is ready.

const POLL = 16;      // ms between two looks at the programs of a portion
// WebGLShadowMap: the faces that a material without `shadowSide` draws into a shadow map
const SHADOW_SIDE = { [THREE.FrontSide]: THREE.BackSide, [THREE.BackSide]: THREE.FrontSide, [THREE.DoubleSide]: THREE.DoubleSide };

const drawn = (o) => o.isMesh || o.isPoints || o.isLine || o.isSprite;
// what selects the program of a material besides the material itself
const kindOf = (o) => (o.isBatchedMesh ? (o._colorsTexture ? 'B' : 'b') : '') + (o.isInstancedMesh ? (o.instanceColor ? 'I' : 'i') : '') + (o.isSkinnedMesh ? 's' : '') + (o.geometry.attributes.color?.itemSize === 4 ? 'a' : '')
  + '|' + Object.keys(o.geometry.attributes).sort().join();
/** The object `o` for the compiler only: with one material, without its children. `o` does not change. */
export function sampleOf(o, material) {
  const s = Object.create(o);
  Object.defineProperties(s, { material: { value: material, writable: true }, children: { value: [] } });
  return s;
}

/**
 * @param {object} o
 * @param {THREE.WebGLRenderer} o.renderer
 * @param {THREE.Scene} o.scene      its lights, fog and environment select the programs
 * @param {THREE.Camera} o.camera
 * @param {number} o.unseen          the layers that no camera draws (a mask)
 */
export function createShaderQueue({ renderer, scene, camera, unseen }) {
  const gl = renderer.getContext(), parallel = !!gl.getExtension('KHR_parallel_shader_compile');
  // a render target, as in the passes of the composer: no tone mapping, linear colour
  const target = new THREE.WebGLRenderTarget(1, 1), group = new THREE.Group();
  // the shadow passes have the lights of the scene, but no fog and no environment
  const dark = new THREE.Scene();
  const depths = new Map();      // the variant of a caster without its own depth materials -> [depth, distance]
  const done = new Set();        // the keys of the samples that were compiled
  let pending = 0;

  /**
   * One sample for each program that the objects below `root` need: material, kind of the object, vertex attributes.
   * `hidden` = also the objects that are not visible. Without the samples that `run` compiled before, except `again`.
   */
  function samples(root, hidden, again = false) {
    const out = [], seen = new Set();
    const add = (o) => {
      if (!drawn(o) || !(o.layers.mask & ~unseen)) return;
      const kind = kindOf(o);
      for (const m of Array.isArray(o.material) ? o.material : [o.material]) {
        const key = `${m.uuid}|${kind}`;
        if (seen.has(key) || (!again && done.has(key))) continue;
        seen.add(key);
        const s = sampleOf(o, m);
        s.k16key = key;
        out.push(s);
      }
    };
    if (hidden) root.traverse(add);
    else root.traverseVisible(add);
    return out;
  }

  /** The samples of the shadow passes (sun and lamps) for the casters among the samples `list`. */
  function shadows(list) {
    const out = [], seen = new Set();
    for (const o of list) {
      const m = o.material;
      if (!o.castShadow || !o.isMesh) continue;
      const side = m.shadowSide ?? SHADOW_SIDE[m.side], cut = m.alphaToCoverage ? 0.5 : m.alphaTest;
      const variant = `${kindOf(o)}|${side}|${!!m.map}|${!!m.alphaMap}|${cut > 0}`;
      let own = depths.get(variant);
      if (!own) depths.set(variant, own = [new THREE.MeshDepthMaterial(), new THREE.MeshDistanceMaterial()]);
      for (const d of [o.customDepthMaterial ?? own[0], o.customDistanceMaterial ?? own[1]]) {
        const key = `${d.uuid}|${variant}`;
        if (seen.has(key)) continue;
        seen.add(key);
        const s = sampleOf(o, d);
        // the state that WebGLShadowMap gives the depth material for this caster
        s.k16aim = () => {
          Object.assign(d, { side, map: m.map, alphaMap: m.alphaMap, alphaTest: cut });
          d.needsUpdate = true;
        };
        out.push(s);
      }
    }
    return out;
  }

  // In a hidden tab the browser runs timers once in a second or less: there a portion waits in the driver, nobody sees it.
  const rest = (ms) => (ms > 0 && !document.hidden ? new Promise((r) => setTimeout(r, ms)) : pause());

  /**
   * Compiles the programs of `list` (samples): `size` objects, then a wait for the driver, then `gap` ms of rest.
   * `wrap(fn, sample)` runs round the compile call only. `shadow` = `list` comes from `shadows`.
   */
  async function run(list, { size = 1, gap = 0, onProgress = null, wrap = null, shadow = false } = {}) {
    // without the extension the page waits in the driver: one program at a time
    const step = parallel ? size : 1, programs = renderer.info.programs;
    pending += list.length;
    let left = list.length;
    try {
      for (let i = 0; i < list.length; i += step) {
        const part = list.slice(i, i + step), n = programs.length;
        const compile = () => {
          const before = renderer.getRenderTarget();
          renderer.setRenderTarget(target);
          for (const s of part) s.k16aim?.();
          group.children = part;      // not `add`: the objects keep their parents
          if (shadow) {
            dark.children = [];
            scene.traverseVisible((o) => { if (o.isLight) dark.children.push(o); });
          }
          try {
            renderer.compile(group, camera, shadow ? dark : scene);
          } finally {
            group.children = [];
            renderer.setRenderTarget(before);
          }
          for (const s of part) if (s.k16aim) s.material.needsUpdate = true;      // the next pass selects its own variant
        };
        let fresh = null;      // the new programs
        try {
          if (wrap) wrap(compile, part[0]);
          else compile();
          if (programs.length > n) fresh = programs.slice(n);
          while (fresh && !document.hidden && !gl.isContextLost() && !fresh.every((p) => p.isReady())) await rest(POLL);
          if (gl.isContextLost()) return;
          for (const p of fresh ?? []) {
            p.getUniforms();
            if (!parallel) await rest(POLL);
          }
          if (!wrap) for (const s of part) if (s.k16key) done.add(s.k16key);
        } catch (e) {
          console.error('shaders', part.map((s) => s.material.name || s.material.type), e);
        }
        left -= part.length;
        pending -= part.length;
        onProgress?.((i + part.length) / list.length);
        await rest(fresh ? gap : 0);
      }
    } finally {
      pending -= left;
    }
  }

  return {
    samples, shadows, run,
    /** The number of samples that wait in the running calls of `run`. */
    get pending() { return pending; },
  };
}
