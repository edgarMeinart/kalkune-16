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
