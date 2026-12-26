// The checks of a detail block in the running game (AGENTS.md section 5.2k). `page` functions run in the page with
// ?debug; tools/street/README.md shows how to open it with the GPU.
//
//   import { check } from './play.mjs';
//   const report = await check(tab, { houses: [bid, ...], out: '/path/for/screenshots' });
//
// Doubled faces: two faces in one plane flicker (z-fighting), but only at a distance where the depth buffer cannot tell
// them apart. The test does not wait for that: it draws the distance of the first surface of each pixel, then counts the
// surfaces within `gap` of it. Two or more in an area (not on a line, where two walls meet) are two faces in one plane.
// `control` puts such a face on a wall: the test must find it, else the numbers of the views say nothing.

/** In the page: the doubled faces in the view of the camera: { part, bad, worst: [[x, y], pixels, names] }. */
export async function doubled(extra = null, gap = 0.0015) {
  const k = window.k16, { THREE, renderer, scene, camera } = k;
  const w = 1280, h = 720, was = camera.aspect;
  camera.aspect = w / h;
  camera.updateProjectionMatrix();
  const target = () => new THREE.WebGLRenderTarget(w, h, { type: THREE.FloatType, minFilter: THREE.NearestFilter, magFilter: THREE.NearestFilter });
  const first = target(), count = target();
  const vertexShader = `varying vec3 vP; void main() { vec4 p = vec4(position, 1.0);
    #ifdef USE_INSTANCING
    p = instanceMatrix * p;
    #endif
    vec4 m = modelViewMatrix * p; vP = m.xyz; gl_Position = projectionMatrix * m; }`;
  const near = new THREE.ShaderMaterial({ side: THREE.DoubleSide, vertexShader, fragmentShader: 'varying vec3 vP; void main() { gl_FragColor = vec4(length(vP), 0.0, 0.0, 1.0); }' });
  // abs: 500 m away the depth buffer is 0.15 m coarse, the underside of a roof can win there against the sheet over it; that is no doubled face
  const same = new THREE.ShaderMaterial({
    side: THREE.DoubleSide, vertexShader, depthTest: false, depthWrite: false, transparent: true, blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.OneFactor, blendEquation: THREE.AddEquation,
    uniforms: { tFirst: { value: first.texture }, uGap: { value: gap } },
    fragmentShader: 'uniform sampler2D tFirst; uniform float uGap; varying vec3 vP; void main() { if (abs(length(vP) - texelFetch(tFirst, ivec2(gl_FragCoord.xy), 0).r) > uGap) discard; gl_FragColor = vec4(1.0); }',
  });
  // the houses and the street: not the panes, the backings (a shader hides them), the decals, the water, the wire mesh
  const set = new THREE.Scene(), moved = [];
  set.matrixWorldAutoUpdate = false;
  scene.traverseVisible((o) => {
    if (!o.isMesh || o === extra) return;
    let top = o;
    while (top.parent && top.parent !== scene) top = top.parent;
    if (!/^(tile_|chunk_)/.test(top.name) || !/^k16_(dt|town)_/.test(o.material.name) || /_(glass|blind|decal|window|mesh|wire|shore)$/.test(o.material.name)) return;
    moved.push(o);
  });
  if (extra) moved.push(extra);
  const parents = moved.map((o) => o.parent);
  set.children = moved;
  const clear = renderer.getClearColor(new THREE.Color()), alpha = renderer.getClearAlpha(), auto = renderer.shadowMap.autoUpdate;
  renderer.setClearColor(0x000000, 0);
  for (const [m, t] of [[near, first], [same, count]]) {
    set.overrideMaterial = m;
    renderer.setRenderTarget(t);
    renderer.clear();
    renderer.render(set, camera);
  }
  renderer.setRenderTarget(null);
  renderer.setClearColor(clear, alpha);
  renderer.shadowMap.autoUpdate = auto;
  moved.forEach((o, i) => { o.parent = parents[i]; });
  const n = new Float32Array(w * h * 4), d = new Float32Array(w * h * 4);
  renderer.readRenderTargetPixels(count, 0, 0, w, h, n);
  renderer.readRenderTargetPixels(first, 0, 0, w, h, d);
  for (const x of [first, count, near, same]) x.dispose();
  let bad = 0, all = 0;
  const cells = new Map();
  for (let y = 2; y < h - 2; y++) for (let x = 2; x < w - 2; x++) {
    const i = y * w + x;
    if (d[i * 4] === 0) continue;
    all++;
    let area = true;
    for (let dy = -2; area && dy <= 2; dy++) for (let dx = -2; area && dx <= 2; dx++) area = n[(i + dy * w + dx) * 4] > 1.5;
    if (!area) continue;
    bad++;
    const key = `${x >> 5},${y >> 5}`;
    if (!cells.has(key)) cells.set(key, [0, x, y]);
    cells.get(key)[0]++;
  }
  // what lies there
  const ray = new THREE.Raycaster();
  const worst = [...cells.values()].sort((a, b) => b[0] - a[0]).slice(0, 4).map(([m, x, y]) => {
    ray.setFromCamera({ x: (2 * (x + 0.5)) / w - 1, y: (2 * (y + 0.5)) / h - 1 }, camera);
    const hits = ray.intersectObjects(moved, false);
    const names = hits.filter((t) => t.distance < hits[0].distance + 2 * gap).map((t) => `${t.object.name}:${t.object.material.name}#${t.object.geometry.attributes._feature_id_0?.getX(t.face.a) ?? ''}`);
    return [hits[0]?.point.toArray().map((v) => +v.toFixed(3)), m, names];
  });
  camera.aspect = was;
  camera.updateProjectionMatrix();
  return { part: all ? bad / all : 0, bad, worst };
}

/** In the page: `doubled` of the view with a small copy of the nearest wall in its own plane. */
export async function control() {
  const k = window.k16, { THREE, scene, camera } = k;
  const dir = camera.getWorldDirection(new THREE.Vector3()), ray = new THREE.Raycaster(camera.position, dir, 0.1, 15);      // farther the copy is only a few pixels
  const hit = ray.intersectObjects(scene.children.filter((o) => /^(tile_|chunk_)/.test(o.name)), true).find((x) => x.face && !/_(glass|blind|decal)$/.test(x.object.material.name));
  if (!hit || !/^k16_dt_(ex|in)_/.test(hit.object.material.name)) return null;      // no wall in the middle of this view
  const quad = new THREE.Mesh(new THREE.PlaneGeometry(0.4, 0.4, 3, 5), new THREE.MeshBasicMaterial({ name: 'k16_dt_control' }));
  quad.quaternion.setFromUnitVectors(new THREE.Vector3(0, 0, 1), hit.face.normal);
  quad.position.copy(hit.point);
  quad.updateMatrixWorld(true);
  // a frame or a rail is narrower than the copy: the copy must lie on the wall with its corners too
  for (const [a, b] of [[-0.18, -0.18], [0.18, -0.18], [0.18, 0.18], [-0.18, 0.18]]) {
    const p = new THREE.Vector3(a, b, 0).applyMatrix4(quad.matrixWorld), d = p.distanceTo(camera.position);
    ray.set(camera.position, p.sub(camera.position).normalize());
    const t = ray.intersectObject(hit.object, false)[0];
    if (!t || Math.abs(t.distance - d) > 0.002) return null;
  }
  scene.add(quad);
  const r = await doubled(quad);
  r.on = `${hit.object.name} ${hit.object.material.name} ${hit.distance.toFixed(1)} m`;
  scene.remove(quad);
  return r;
}

/** In the page: the detailed houses whose placeholder house is still in the tiles (must be none). */
export function leftovers() {
  const k = window.k16, ids = new Set(k.detail.houses.keys()), found = new Set();
  k.scene.traverse((o) => {
    if (!o.isMesh || !/^k16_town_/.test(o.material.name) || !/_houses$/.test(o.name)) return;
    const f = o.geometry.attributes._feature_id_0, x = o.geometry.index;
    if (f) for (let i = 0; i < x.count; i += 3) if (ids.has(f.getX(x.getX(i)))) found.add(f.getX(x.getX(i)));
  });
  return [...found];
}

/** In the page: a still world for the screenshots. */
export function still(on) {
  const k = window.k16;
  if (on) k.env.setEnv({ hour: 13, rate: 0, weather: 2 }, true);
  k.res.enabled = !on;
  if (on) k.env.setScale(1);
}

/** In the page: the places to look from: the street in front of each house, and the middle of each room (game points). */
export function places(ids) {
  const k = window.k16, out = [];
  for (const id of ids) {
    const h = k.detail.houses.get(id);
    if (!h) continue;
    const [cx, cz, , , W] = h.def.rect, s = h.sin, c = h.cos;
    for (const dir of [-1, 1]) {
      const d = W / 2 + 9, x = cx + dir * s * d, z = cz + dir * c * d;
      out.push({ id, name: dir < 0 ? 'side_a' : 'side_b', x, z, feet: null, yaw: Math.atan2(x - cx, z - cz) });
    }
    for (const [i, r] of h.rooms.entries()) {
      if (!r.r) continue;
      const lx = (r.r[0] + r.r[2]) / 2, lz = (r.r[1] + r.r[3]) / 2;
      const along = r.r[2] - r.r[0] > r.r[3] - r.r[1];
      out.push({ id, name: `room${i}_${r.name}`, x: cx + lx * c + lz * s, z: cz - lx * s + lz * c, feet: r.y, yaw: h.def.rect[2] + (along ? Math.PI / 2 : 0) });
    }
  }
  return out;
}

/**
 * @param {object} tab     a browser tab with the game (`window.k16.game` is there)
 * @param {object} o
 * @param {number[]} o.houses   houses to look at from the street
 * @param {number[]} o.inside   houses to look at from the inside
 * @param {number} [o.limit]    the largest number of doubled pixels of a view
 */
export async function check(tab, { houses, inside, limit = 0, shots = null }) {
  const src = [doubled, control, leftovers, still, places].map((f) => f.toString()).join('\n');
  return tab.run(async ({ page }, code, ids, rooms, max, dir) => {
    const run = (body, ...args) => page.evaluate(new Function('code', 'args', `return (async () => { const { doubled, control, leftovers, still, places } = new Function(code + '; return { doubled, control, leftovers, still, places };')(); return (${body})(...args); })()`), code, args);
    const report = { views: 0, controls: [], doubled: [], leftovers: [], base: [], failed: 0, unpatched: [], rooms: {} };
    const wait = (ms) => new Promise((f) => setTimeout(f, ms));
    for (const id of ids) {
      // the tile and the interior come first
      await page.evaluate((b) => {
        const k = window.k16, h = k.townMeta.houses.find((q) => q.i === b);
        k.spectateAt = null;
        k.place(h.c[0] + h.r + 4, h.y[0] + 2, h.c[1], 0);
      }, id);
      await page.waitForFunction((b) => {
        const h = window.k16.detail?.houses.get(b);
        return h && [...h.chunks.values()].every((c) => c.state === 'ready' || c.box.distanceToPoint(window.k16.camera.position) > 40);
      }, { timeout: 60000 }, id);
      report.leftovers.push(...await run('() => leftovers()'));
      const list = (await run('(ids) => places(ids)', [id])).filter((p) => p.feet === null || rooms.includes(id));
      await run('() => still(true)');
      for (const p of list) {
        await page.evaluate((q) => {
          const k = window.k16, T = k.THREE;
          const feet = q.feet ?? k.destruction.terrain.surfaceY(q.x, q.z) + 0.05;
          k.place(q.x, feet, q.z, q.yaw);
          k.look(q.yaw, 0);
        }, p);
        await wait(900);
        const f = await run('() => doubled()');
        report.views++;
        report.controls.push({ view: `${id} ${p.name}`, ...(await run('() => control()') ?? { none: true }) });
        // a pair of placeholder houses is a fault of the base tile: it goes when they get their detail
        if (f.bad > max) (f.worst.some(([, , names]) => names.some((s) => s.includes('k16_dt_'))) ? report.doubled : report.base).push({ house: id, view: p.name, ...f });
        if (dir) await page.screenshot({ path: `${dir}/${id}_${p.name}.webp`, type: 'webp', quality: 70 });
      }
      await run('() => still(false)');
      report.rooms[id] = await page.evaluate((b) => window.k16.detail.houses.get(b).rooms.length, id);
    }
    report.missed = report.controls.filter((c) => !c.none && !c.bad).map((c) => [c.view, c.on]);      // must be []: else the test is blind there
    report.controls = report.controls.filter((c) => !c.none).length;
    Object.assign(report, await page.evaluate(() => ({ failed: window.k16.town.state().failed, unpatched: window.k16.lights.unpatched(), detail: window.k16.detail.state() })));
    return report;
  }, { args: [src, houses, inside ?? [], limit, shots], timeout: 290 });
}

/**
 * Pictures of the game from given points, each with the test for doubled faces (the roads: review_roads.py, the harness).
 * @param {object} tab
 * @param {object} o
 * @param {{name: string, x: number, z: number, yaw: number, pitch: number, fov: number}[]} o.points
 * @param {string} o.shots     folder of <name>.webp
 */
export async function look(tab, { points, shots, limit = 0 }) {
  const src = [doubled, still].map((f) => f.toString()).join('\n');
  return tab.run(async ({ page }, code, list, dir, max) => {
    const run = (body) => page.evaluate(new Function('code', `return (async () => { const { doubled, still } = new Function(code + '; return { doubled, still };')(); return (${body})(); })()`), code);
    const report = { views: 0, doubled: [], base: [], failed: 0, unpatched: [] };
    const stand = (p) => page.evaluate((q) => {
      const k = window.k16;
      k.spectateAt = null;
      k.place(q.x, k.destruction.terrain.surfaceY(q.x, q.z) + 0.05, q.z, q.yaw);
      k.look(q.yaw, q.pitch);
    }, p);
    for (const p of list) {
      await stand(p);
      await page.waitForFunction((x, z) => window.k16.town.ready(x, z), { timeout: 60000 }, p.x, p.z);
      await run('() => still(true)');
      await stand(p);
      await new Promise((f) => setTimeout(f, 1500));
      const was = await page.evaluate((q) => { const c = window.k16.camera, v = c.fov; c.fov = q.fov; c.updateProjectionMatrix(); return v; }, p);
      const f = await run('() => doubled()');
      report.views++;
      if (f.bad > max) (f.worst.some(([, , names]) => names.some((s) => s.includes('k16_dt_'))) ? report.doubled : report.base).push({ view: p.name, at: [p.x, p.z], ...f });
      await page.screenshot({ path: `${dir}/${p.name}.webp`, type: 'webp', quality: 80 });
      await page.evaluate((v) => { const c = window.k16.camera; c.fov = v; c.updateProjectionMatrix(); }, was);
      await run('() => still(false)');
    }
    return Object.assign(report, await page.evaluate(() => ({ failed: window.k16.town.state().failed, unpatched: window.k16.lights.unpatched() })));
  }, { args: [src, points, shots, limit], timeout: 290 });
}
