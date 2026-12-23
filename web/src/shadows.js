import * as THREE from 'three';

// Cached shadow maps.
//
// three.js draws all casters into the shadow map of a light each time the map changes. Here the casters are of 2
// kinds. The static casters (the houses, the doors, the plants: all below an object with `userData.k16static`) go
// into a second map of the light, the cache, only when the scene or the light changed. The moving casters (players,
// bodies, items, debris: all other objects that cast) are drawn in each frame in which they moved: the cache is copied
// into the map of the light (a copy of the depth, no draw call), then only the moving casters are drawn on top.
// Thus a frame in which a player moves has some draw calls for the shadows, not all doors and walls of 3 houses.
//
// The cache of a light is right only for the shadow camera that made it. The sun moves in each frame, its cache is
// made each SUN_STEP (autumn.js): between two caches the shadow camera of the sun stays as it was for the cache (`pose`).
// Else the shadows of the houses would slide over the ground and jump back.
//
// The rule for the other modules stays:
// - the scene changed (a door moves, a wall breaks, a curtain moves): `renderer.shadowMap.needsUpdate = true`, or
//   `light.shadow.needsUpdate = true` for one light. The static casters of the light are drawn again.
// - only bodies moved: `moved(light)`.
//
// The kind of a caster is a layer: `STATIC_CAST` or `MOVING_CAST`. No camera of the game has these layers; the shadow
// camera gets one of them for one pass (three.js takes the layers of a shadow camera that has more than layer 0).

export const STATIC_CAST = 29, MOVING_CAST = 30;
const STATIC_BIT = 1 << STATIC_CAST, MOVING_BIT = 1 << MOVING_CAST;
const CASTERS = 1 | (1 << 3);      // the layers of the casters before: 0, and 3 (the shadow body of the own player)

/**
 * @param {THREE.WebGLRenderer} renderer
 * @returns {{ moved(light: THREE.Light): void, cached: boolean, state(): object }}
 */
export function setupShadows(renderer) {
  const gl = renderer.getContext(), state = renderer.state, map = renderer.shadowMap;
  const draw = map.render, clear = renderer.clear;
  const caches = new Map();        // light -> the render target with its static casters
  const moving = new Set();        // the lights whose moving casters changed
  const poses = new Map();         // light (not a lamp: its cube does not turn) -> the projection of its shadow camera in the cache
  const stats = { still: 0, moved: 0, casters: [0, 0], blitPx: 0, movers: 0 };
  const movers = [];               // all meshes of the kind MOVING_CAST
  const rects = new Map();         // flat light -> [x0, y0, x1, y1] (texels) of the moving casters in its last pass
  // the moving pass draws this group, not the scene: its children are the movers that are shown (three.js reads only
  // `children`, `visible` and the layers in the walk; the parents of the movers stay as they are)
  const proxy = new THREE.Group();
  let swept = -Infinity, cached = true;

  // Rebuild from the scene so switched weapons and departed players can be collected. Clones inherit layer
  // bits but need their own entry. Sweep at each cache rebuild, otherwise at most twice a second.
  function sweep(scene, now) {
    const t = performance.now();
    if (!now && t - swept < 500) return;
    swept = t;
    movers.length = 0;
    stats.casters.fill(0);
    scene.traverse((o) => {
      if (!o.isMesh) return;
      o.layers.mask &= ~(STATIC_BIT | MOVING_BIT);
      if (!o.castShadow || !(o.layers.mask & CASTERS)) return;
      let fixed = false;
      for (let n = o; n && !fixed; n = n.parent) fixed = n.userData.k16static === true;
      o.layers.enable(fixed ? STATIC_CAST : MOVING_CAST);
      if (!fixed) movers.push(o);
      stats.casters[fixed ? 0 : 1]++;
    });
  }

  // One pass of three.js for one light, with the casters of the layers `mask`. `pose` = the shadow camera stays as
  // it was in the pass for the cache: three.js does not aim it at the light again, and it has its projection of then.
  function pass(light, scene, camera, mask, pose = null) {
    const shadow = light.shadow, cam = shadow.camera, was = cam.layers.mask;
    cam.layers.mask = mask;
    map.needsUpdate = true;
    shadow.needsUpdate = true;
    if (pose) {
      _proj.copy(cam.projectionMatrix);
      _inv.copy(cam.projectionMatrixInverse);
      cam.projectionMatrix.copy(pose.proj);
      cam.projectionMatrixInverse.copy(pose.inv);
      shadow.updateMatrices = nothing;
    }
    draw.call(map, [light], scene, camera);
    if (pose) {
      delete shadow.updateMatrices;
      cam.projectionMatrix.copy(_proj);
      cam.projectionMatrixInverse.copy(_inv);
    }
    cam.layers.mask = was;
  }
  const _proj = new THREE.Matrix4(), _inv = new THREE.Matrix4();
  // a flat light with `userData.k16BiasM`: its depth bias in metres, for the depth range of its camera now
  function biasOf(light) {
    const bm = light.userData.k16BiasM, c = light.shadow.camera;
    if (bm) light.shadow.bias = -bm / (c.far - c.near);
  }

  // A target for the static casters of a light with a flat map: the same depth, a small colour (three.js makes its
  // own target with 4 bytes of colour for each texel: 64 MB for the map of the sun). The cube of a lamp is small:
  // three.js makes it.
  function makeCache(live) {
    if (live.isWebGLCubeRenderTarget) return null;
    const target = new THREE.WebGLRenderTarget(live.width, live.height, {
      format: THREE.RedFormat, type: THREE.UnsignedByteType, minFilter: THREE.NearestFilter, magFilter: THREE.NearestFilter, generateMipmaps: false,
    });
    target.depthTexture = new THREE.DepthTexture(live.width, live.height, live.depthTexture.type);
    target.depthTexture.format = live.depthTexture.format;
    target.depthTexture.minFilter = target.depthTexture.magFilter = THREE.NearestFilter;
    return target;
  }

  // The live map of a flat light: a depth texture with compare (PCF reads only it), a small colour.
  function makeLive(shadow) {
    const w = shadow.mapSize.x, h = shadow.mapSize.y;
    const target = new THREE.WebGLRenderTarget(w, h, {
      format: THREE.RedFormat, type: THREE.UnsignedByteType, minFilter: THREE.NearestFilter, magFilter: THREE.NearestFilter, generateMipmaps: false,
    });
    target.depthTexture = new THREE.DepthTexture(w, h, THREE.UnsignedIntType);
    target.depthTexture.format = THREE.DepthFormat;
    target.depthTexture.compareFunction = THREE.LessEqualCompare;
    target.depthTexture.minFilter = target.depthTexture.magFilter = THREE.LinearFilter;
    target.texture.name = 'k16.shadowMap';
    return target;
  }

  // The movers that are shown now (all ancestors visible, the chain ends in a Scene). `top` = the ones without a
  // mover above them: the proxy draws them, and their subtrees with them.
  const shown = [], top = [];
  function collect() {
    shown.length = top.length = 0;
    for (const o of movers) {
      let ok = true, under = false, n = o;
      for (; n.parent; n = n.parent) {
        if (!n.visible) { ok = false; break; }
        if (n.parent.layers.mask & MOVING_BIT && n.parent.isMesh) under = true;
      }
      if (!ok || !n.visible || !n.isScene) continue;
      shown.push(o);
      if (!under) top.push(o);
    }
    proxy.children = top;
    stats.movers = top.length;
  }

  // The rectangle (texels) that the shown movers cover in the map of a flat light, as seen by `pose`; null = all.
  const _vp = new THREE.Matrix4(), _sc = new THREE.Vector3(), _ss = new THREE.Sphere();
  function moverRect(light, pose) {
    const shadow = light.shadow, W = shadow.map.width, H = shadow.map.height;
    _vp.multiplyMatrices(pose.proj, shadow.camera.matrixWorldInverse);
    const sx = pose.proj.elements[0] * W / 2, sy = pose.proj.elements[5] * H / 2;
    let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    for (const o of shown) {
      if (!o.castShadow) continue;
      if (o.isSkinnedMesh && !o.frustumCulled) return null;         // a ragdoll: its bones leave the sphere of the mesh
      let s;
      if (o.isInstancedMesh || o.isBatchedMesh) { o.computeBoundingSphere(); s = o.boundingSphere; }
      else { if (!o.geometry.boundingSphere) o.geometry.computeBoundingSphere(); s = o.geometry.boundingSphere; }
      _ss.copy(s).applyMatrix4(o.matrixWorld);
      const r = _ss.radius * 1.5;
      _sc.copy(_ss.center).applyMatrix4(_vp);
      const cx = (_sc.x * 0.5 + 0.5) * W, cy = (_sc.y * 0.5 + 0.5) * H, rx = r * sx + 3, ry = r * sy + 3;
      x0 = Math.min(x0, cx - rx); x1 = Math.max(x1, cx + rx);
      y0 = Math.min(y0, cy - ry); y1 = Math.max(y1, cy + ry);
    }
    const cur = x1 > x0 ? [Math.max(0, Math.floor(x0)), Math.max(0, Math.floor(y0)), Math.min(W, Math.ceil(x1)), Math.min(H, Math.ceil(y1))] : null;
    const last = rects.get(light);
    if (cur && cur[2] > cur[0] && cur[3] > cur[1]) rects.set(light, cur); else rects.delete(light);
    let u = cur && cur[2] > cur[0] && cur[3] > cur[1] ? cur : null;
    if (last) u = u ? [Math.min(u[0], last[0]), Math.min(u[1], last[1]), Math.max(u[2], last[2]), Math.max(u[3], last[3])] : last;
    if (!u) return [0, 0, 0, 0];
    if ((u[2] - u[0]) * (u[3] - u[1]) > 0.5 * W * H) return null;
    return u;
  }

  // The depth of `from` into `to` (the same size and depth format); `rect` = only this rectangle (texels).
  function copy(from, to, rect = null) {
    const a = renderer.properties.get(from).__webglFramebuffer, b = renderer.properties.get(to).__webglFramebuffer;
    state.setScissorTest(false);
    for (let i = 0, n = Array.isArray(a) ? a.length : 1; i < n; i++) {
      state.bindFramebuffer(gl.READ_FRAMEBUFFER, n > 1 ? a[i] : a);
      state.bindFramebuffer(gl.DRAW_FRAMEBUFFER, n > 1 ? b[i] : b);
      if (rect) gl.blitFramebuffer(rect[0], rect[1], rect[2], rect[3], rect[0], rect[1], rect[2], rect[3], gl.DEPTH_BUFFER_BIT, gl.NEAREST);
      else gl.blitFramebuffer(0, 0, from.width, from.height, 0, 0, from.width, from.height, gl.DEPTH_BUFFER_BIT, gl.NEAREST);
    }
    stats.blitPx += rect ? (rect[2] - rect[0]) * (rect[3] - rect[1]) * (Array.isArray(a) ? a.length : 1) : from.width * from.height * (Array.isArray(a) ? a.length : 1);
    // three.js knows the bound framebuffers only through `state`
    state.bindFramebuffer(gl.READ_FRAMEBUFFER, null);
    state.bindFramebuffer(gl.DRAW_FRAMEBUFFER, null);
  }

  // In place of the shadow pass of three.js: it runs at the start of each `renderer.render`, with the lights that
  // cast. It has work only in the first render of a frame.
  map.render = function (lights, scene, camera) {
    if (!map.enabled || !lights.length) return;
    const late = map.needsUpdate;      // set after `lights.update` of this frame, or before the lamps exist
    map.needsUpdate = false;
    let work = late;
    for (const light of lights) work ||= light.shadow.needsUpdate || moving.has(light);
    if (!work) return;
    if (!cached) {
      // as three.js does it: all casters of each light whose map changed
      for (const light of lights) {
        if (!(light.shadow.needsUpdate || moving.has(light) || late)) continue;
        biasOf(light);
        pass(light, scene, camera, light.shadow.camera.layers.mask);
      }
      moving.clear();
      return;
    }
    let fresh = late;      // a cache is made in this frame
    for (const light of lights) fresh ||= light.shadow.needsUpdate || (moving.has(light) && !caches.has(light));
    sweep(scene, fresh);
    collect();
    for (const light of lights) {
      const shadow = light.shadow;
      const still = shadow.needsUpdate || late || !caches.has(light);
      if (!still && !moving.has(light)) continue;
      if (!shadow.map && !light.isPointLight) shadow.map = makeLive(shadow);     // three.js keeps a map that it did not make
      if (!shadow.map) pass(light, scene, camera, MOVING_BIT);      // three.js makes the map of the light
      if (still) {
        const live = shadow.map;
        shadow.map = caches.get(light) ?? makeCache(live);
        biasOf(light);
        pass(light, scene, camera, STATIC_BIT);
        caches.set(light, shadow.map);
        shadow.map = live;
        if (!light.isPointLight) {
          const pose = poses.get(light) ?? { proj: new THREE.Matrix4(), inv: new THREE.Matrix4() };
          pose.proj.copy(shadow.camera.projectionMatrix);
          pose.inv.copy(shadow.camera.projectionMatrixInverse);
          poses.set(light, pose);
        }
        stats.still++;
        rects.delete(light);
        copy(caches.get(light), shadow.map);
        if (!light.isPointLight) moverRect(light, poses.get(light));      // the movers drawn now: the next copy covers them
      } else {
        stats.moved++;
        // only the rectangle of the movers of the last pass and of this pass: the rest of the map is the cache
        const rect = light.isPointLight ? null : moverRect(light, poses.get(light));
        if (rect && rect[2] <= rect[0]) continue;
        copy(caches.get(light), shadow.map, rect);
      }
      renderer.clear = nothing;       // the pass of three.js clears the map first: here it draws on the copy
      pass(light, proxy, camera, MOVING_BIT, poses.get(light));
      renderer.clear = clear;
    }
    shown.length = top.length = 0;      // release the pass's references, including proxy.children
    moving.clear();
  };

  return {
    /** The moving casters in the reach of `light` changed: its map is made again from its cache in the next frame. */
    moved(light) { moving.add(light); },
    /** `false` = all casters are drawn each time, as three.js does it (to compare). */
    get cached() { return cached; },
    set cached(on) {
      cached = on;
      for (const target of caches.values()) {
        target.depthTexture?.dispose();
        target.dispose();
      }
      caches.clear();
      poses.clear();
      rects.clear();
      movers.length = 0;
      stats.casters.fill(0);
      stats.movers = 0;
      map.needsUpdate = true;
    },
    /** Passes since the start (`still` and `moved`), and the static and moving caster counts at the last sweep. */
    state: () => ({ cached, still: stats.still, moved: stats.moved, casters: [...stats.casters], caches: caches.size,
      blitPx: stats.blitPx, movers: stats.movers }),
  };
}

function nothing() {}
