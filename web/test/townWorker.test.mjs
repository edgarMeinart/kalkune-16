import assert from 'node:assert/strict';
import test from 'node:test';

// Use a minimal tile so this also runs without the local LiDAR download.
function makeTile() {
  const pos = new Float32Array([0, -3, 0, 3, 4, 0, 0, 0, 2]);
  const json = JSON.stringify({
    asset: { version: '2.0' },
    scenes: [{ nodes: [0, 1] }],
    nodes: [
      { name: 'deco__paint', mesh: 0, translation: [-100, 8, 3] },
      { name: 'solid__wall', mesh: 0, translation: [255, 0, 10] },
    ],
    meshes: [{ primitives: [{ attributes: { POSITION: 0 } }] }],
    buffers: [{ byteLength: pos.byteLength }],
    bufferViews: [{ buffer: 0, byteLength: pos.byteLength }],
    accessors: [{ bufferView: 0, componentType: 5126, count: 3, type: 'VEC3' }],
  });
  const padded = json.padEnd((json.length + 3) & ~3);
  const bytes = 28 + padded.length + pos.byteLength;
  const header = new Uint32Array([0x46546c67, 2, bytes, padded.length, 0x4e4f534a]);
  return new Blob([header, padded, new Uint32Array([pos.byteLength, 0x004e4942]), pos]);
}

test('town worker measures separate mesh bounds and keeps a wall beyond the tile edge collidable', async t => {
  const url = URL.createObjectURL(makeTile());
  let result;
  globalThis.self = { postMessage: value => { result = value; } };
  t.after(() => { delete globalThis.self; URL.revokeObjectURL(url); });
  await import('../src/townWorker.js');
  await self.onmessage({ data: { op: 'chunk', id: 1, url, tile: { x0: 0, z0: 0, size: 256 } } });
  assert.equal(result.op, 'chunk', result.error);
  assert.deepEqual(result.meshes.map(m => m.box), [[-100, 5, 3, -97, 12, 5], [255, -3, 10, 258, 4, 12]]);
  assert.deepEqual([...result.col.bounds], [255, 10, 258, 12]);
  assert.deepEqual([...result.col.meshOf], [0, 1]);
  assert.deepEqual([...result.col.cellTri], [1 << 24]);
  assert.equal(result.col.cellStart[31 * 32 + 2], 1);
});

/** A GLB of meshes [{ name, material, tris }] (tris: [[x, y, z] x 3]) and a node `extras` {name, json}. */
function glb(meshes, extras) {
  const pos = new Float32Array(meshes.flatMap((m) => m.tris.flat(2)));
  let at = 0;
  const views = meshes.map((m) => { const v = { buffer: 0, byteOffset: at, byteLength: m.tris.length * 36 }; at += v.byteLength; return v; });
  const json = JSON.stringify({
    asset: { version: '2.0' }, scenes: [{ nodes: [...meshes.keys(), meshes.length] }],
    nodes: [...meshes.map((m, i) => ({ name: m.name, mesh: i })), { name: extras.name, extras: { json: JSON.stringify(extras.json) } }],
    materials: meshes.map((m) => ({ name: m.material })),
    meshes: meshes.map((m, i) => ({ primitives: [{ attributes: { POSITION: i }, material: i }] })),
    buffers: [{ byteLength: pos.byteLength }], bufferViews: views,
    accessors: meshes.map((m, i) => ({ bufferView: i, componentType: 5126, count: m.tris.length * 3, type: 'VEC3' })),
  });
  const padded = json.padEnd((json.length + 3) & ~3), bytes = 28 + padded.length + pos.byteLength;
  return URL.createObjectURL(new Blob([new Uint32Array([0x46546c67, 2, bytes, padded.length, 0x4e4f534a]), padded, new Uint32Array([pos.byteLength, 0x004e4942]), pos]));
}

test('a water and a road each take their own triangles of the ground, and the bed is the ground of the game', async (t) => {
  // four triangles side by side: number 0 goes to the water, number 2 to the road
  const at = (x, y) => [[x, y, 0], [x, y, 60], [x + 60, y, 0]];
  const urls = [
    glb([{ name: 'solid__W_0_0_ground', material: 'k16_town_grass', tris: [0, 64, 128, 192].map((x) => at(x, 5)) },
      { name: 'water__W_0_0', material: 'k16_pond_water', tris: [at(0, 4)] }, { name: 'water__W_0_0', material: 'k16_lake_water', tris: [at(64, 4)] }],
    { name: 'town_extras', json: { trees: [[0, 10, 5, 10, 0, 1], [0, 70, 5, 10, 0, 1]], reeds: [1, 2, 3, 1.5, 0] } }),
    glb([{ name: 'solid__wt_0_0_mud', material: 'k16_dt_rd_mud', tris: [at(0, 1)] }],
      { name: 'water_extras', json: { cut: { k16_town_grass: { n: 12, r: [0, 1] } }, clear: [[9, 9, 11, 11]], flow: [], reeds: { y0: -3, d: Buffer.from(new Uint16Array([250, 1000, 125, 180 * 4 + 2]).buffer).toString('base64') } } }),
    glb([{ name: 'solid__rd_0_0_dirt', material: 'k16_dt_rd_dirt', tris: [at(128, 5)] }], { name: 'detail_extras', json: { gcut: { k16_town_grass: { n: 12, t: [2] } } } }),
  ];
  let result;
  globalThis.self = { postMessage: (value) => { result = value; } };
  t.after(() => { delete globalThis.self; urls.forEach((u) => URL.revokeObjectURL(u)); });
  await import('../src/townWorker.js?water');
  await self.onmessage({ data: { op: 'load', id: 1, i: 0, j: 0, url: urls[0], water: urls[1], detail: { url: urls[2], drop: [], clear: [], bases: new Map() }, tile: { x0: 0, z0: 0, size: 256 } } });
  assert.equal(result.op, 'tile', result.error);
  const ground = result.meshes.find((m) => m.name === 'solid__W_0_0_ground');
  assert.deepEqual([...ground.idx], [3, 4, 5, 9, 10, 11]);
  assert.deepEqual(result.meshes.map((m) => m.material), ['k16_town_grass', 'k16_lake_water', 'k16_dt_rd_mud', 'k16_dt_rd_dirt']);
  assert.equal(result.hf[2 * 129 + 2], 1);          // 4 m from the corner: the bed
  assert.equal(result.hf[2 * 129 + 66], 5);         // under the new road: the base ground
  assert.equal(result.trees[1], 70);
  assert.deepEqual(result.extras.reeds, [1, 2, 3, 1.5, 0, 2.5, -1.75, 10, 1.8, 2]);
});
