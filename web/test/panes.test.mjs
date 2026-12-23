import assert from 'node:assert/strict';
import test from 'node:test';
import * as THREE from 'three';
import { createHouses, partCounts } from '../src/houses.js';
import { mergeKvartal } from '../src/kvartal.js';

function fixture(extraPanes) {
  const frame = { x: 0, y: 0, z: 0, yaw: 0 };
  const meta = {
    k18: {}, k20: frame, k14: {}, wt: frame, k22: {}, gar: {},
    houses: [2, 1, 1, 1, 0, 0, 0].map((panes) => ({ panes })),
    panes: Array.from({ length: 5 }, (_, i) => ({ tag: i })),
    lamps: [], switches: [], trees: { kinds: [], list: [] }, extraPanes,
  };
  const root = new THREE.Group(), quarter = new THREE.Group();
  function add(name, group) {
    const node = new THREE.Object3D();
    node.name = name;
    group.add(node);
  }
  add('pane__v0', quarter);
  for (const { tag } of meta.panes) add('pane__' + tag, root);
  for (let i = 0; i < (extraPanes?.length ?? 0); i++) add('pane__extra' + i, root);
  mergeKvartal(meta, {
    houses: { panes: 1 }, lamps: [], switches: [], panes: [{ tag: 5 }], trees: { clear: [], list: [] },
  }, quarter);
  root.add(...quarter.children);
  const houses = createHouses(meta, root);
  return { meta, root, houses };
}

test('extra panes follow the quarter, retain their owner and leave every old ID in place', () => {
  const original = fixture();
  const extraPanes = [{ tag: 6, h: 1 }, { tag: 7, h: 3 }, { tag: 8, h: 1 }];
  const { meta, root, houses } = fixture(extraPanes);
  assert.deepEqual(meta.panes.slice(0, 6), original.meta.panes);
  assert.deepEqual(houses.map((h) => h.panes), original.houses.map((h) => h.panes));
  const owners = [0, 0, 1, 2, 3, 7, 1, 3, 1];
  for (const [i, id] of owners.entries()) {
    const name = 'pane__' + i;
    assert.ok(root.getObjectByName(name));
    assert.equal(meta.panes[i].tag, i);
    assert.deepEqual(houses.filter((h) => h.owns(name)).map((h) => h.id), [id]);
    assert.deepEqual(houses.filter((h) => h.ownsPane(i)).map((h) => h.id), [id]);
  }
  assert.ok(!houses.some((h) => h.ownsPane(owners.length)));
  const counts = partCounts(original.meta);
  counts[1 * 7 + 1] += 2;
  counts[3 * 7 + 1] += 1;
  assert.deepEqual(partCounts(meta), counts);
});

test('unknown owners cannot silently put glass into house 16', () => {
  assert.throws(() => fixture([{ h: 8 }]), /Invalid extra pane 0/);
});
