import assert from 'node:assert/strict';
import test from 'node:test';
import * as THREE from 'three';
import { MOVING_CAST, STATIC_CAST, setupShadows } from '../src/shadows.js';

// Run the real cache and proxy with a recording shadow pass. No WebGL context is needed.
function fixture() {
  const scene = new THREE.Scene(), camera = new THREE.PerspectiveCamera();
  const light = new THREE.DirectionalLight();
  light.shadow.camera.layers.enable(3);
  const original = light.shadow.camera.layers.mask;
  const passes = [], blits = [];
  const renderer = {
    clear() {},
    getContext: () => ({ blitFramebuffer: (...args) => blits.push(args) }),
    state: { setScissorTest() {}, bindFramebuffer() {} },
    properties: { get: () => ({}) },
    shadowMap: {
      enabled: true,
      render([sun], root) {
        const { layers } = sun.shadow.camera;
        const names = [];
        root.traverseVisible((o) => {
          if (o.isMesh && o.castShadow && o.layers.test(layers)) names.push(o.name);
        });
        passes.push({ root, names, mask: layers.mask });
        this.needsUpdate = sun.shadow.needsUpdate = false;
      },
    },
  };
  const shadows = setupShadows(renderer);
  const clear = renderer.clear;
  function render(fresh = true) {
    passes.length = blits.length = 0;
    if (fresh) renderer.shadowMap.needsUpdate = true;
    else shadows.moved(light);
    renderer.shadowMap.render([light], scene, camera);
    assert.equal(light.shadow.camera.layers.mask, original);
    assert.equal(renderer.clear, clear);
    for (const p of passes) if (p.root !== scene) assert.equal(p.root.children.length, 0);
    return passes.map((p) => p.names);
  }
  return { scene, render, passes, shadows, blits, original };
}

function caster(name, layer = 0) {
  const o = new THREE.Mesh(new THREE.BoxGeometry());
  o.castShadow = true;
  o.name = name;
  o.layers.set(layer);
  return o;
}

test('cache sweeps discard detached casters and pick up clones and reattached objects', () => {
  const { scene, render, shadows, passes, original } = fixture();
  const house = new THREE.Group(), item = caster('item');
  house.userData.k16static = true;
  house.add(caster('wall'));
  scene.add(house, item, caster('arms', 2), caster('door ray', 28));
  assert.deepEqual(render(), [['wall'], ['item']]);
  assert.deepEqual(passes.map((p) => p.mask), [1 << STATIC_CAST, 1 << MOVING_CAST]);
  item.removeFromParent();
  for (let i = 0; i < 32; i++) {
    const clone = item.clone();
    clone.name = 'copy' + i;
    scene.add(clone);
    assert.deepEqual(render(), [['wall'], [clone.name]]);
    assert.deepEqual(shadows.state().casters, [1, 1]);
    clone.removeFromParent();
  }
  assert.deepEqual(render(), [['wall'], []]);
  assert.deepEqual(shadows.state().casters, [1, 0]);
  house.add(item);
  assert.deepEqual(render(), [['wall', 'item'], []]);
  scene.add(item);
  assert.deepEqual(render(), [['wall'], ['item']]);
  shadows.cached = false;
  assert.equal(shadows.state().caches, 0);
  assert.deepEqual(render(), [['wall', 'item']]);
  assert.equal(passes[0].mask, original);
  shadows.cached = true;
  assert.deepEqual(render(), [['wall'], ['item']]);
});

test('moving passes draw a subtree once and restore the old depth after removal', () => {
  const { scene, render, shadows, blits } = fixture();
  const body = caster('body', 3), weapon = caster('weapon');
  body.add(weapon);
  scene.add(body);
  assert.deepEqual(render(), [[], ['body', 'weapon']]);
  assert.equal(shadows.state().movers, 1);
  assert.deepEqual(render(false), [['body', 'weapon']]);
  body.castShadow = false;
  assert.deepEqual(render(), [[], ['weapon']]);
  body.visible = false;
  assert.deepEqual(render(false), [[]]);
  assert.equal(blits.length, 1);
  assert.equal(shadows.state().movers, 0);
  assert.deepEqual(render(false), []);
  assert.equal(blits.length, 0);
  body.visible = true;
  assert.deepEqual(render(false), [['weapon']]);
  body.removeFromParent();
  assert.deepEqual(render(false), [[]]);
  assert.equal(blits.length, 1);
  assert.deepEqual(render(), [[], []]);
  assert.deepEqual(shadows.state().casters, [0, 0]);
});
