import { test, expect } from 'bun:test';
import { readFileSync } from 'node:fs';
import { compress } from '../../tools/pack_zombie_normals.mjs';

// Compare physical streams and all mip levels, independently of their offsets.
function decoded(file) {
  expect(file.readUInt32LE(8)).toBe(file.length);
  const end = 20 + file.readUInt32LE(12), bin = file.subarray(end + 8);
  const doc = JSON.parse(file.toString('utf8', 20, end));
  expect(file.readUInt32LE(end)).toBe(bin.length);
  expect(doc.buffers[0].byteLength).toBe(bin.length);
  delete doc.buffers[0].byteLength;
  const images = new Set(doc.images.map(i => i.bufferView));
  const blocks = doc.bufferViews.map((view, index) => {
    const src = view.extensions?.EXT_meshopt_compression ?? view;
    const at = src.byteOffset ?? 0;
    expect(at % 4).toBe(0);
    const bytes = bin.subarray(at, at + src.byteLength);
    expect(bytes.length).toBe(src.byteLength);
    delete src.byteOffset;
    delete src.byteLength;
    if (!images.has(index) || bytes.readUInt32LE(44) !== 2) return bytes;
    const count = bytes.readUInt32LE(40), levels = [];
    let first = bytes.length;
    for (let i = 0; i < count; ++i) {
      const row = 80 + i * 24;
      const start = Number(bytes.readBigUInt64LE(row)), length = Number(bytes.readBigUInt64LE(row + 8));
      expect(start + length).toBeLessThanOrEqual(first);
      const data = Bun.zstdDecompressSync(bytes.subarray(start, start + length));
      expect(data.length).toBe(Number(bytes.readBigUInt64LE(row + 16)));
      levels.push(data);
      first = start;
    }
    return [bytes.subarray(0, 80), bytes.subarray(80 + 24 * count, first), ...levels];
  });
  return { doc, blocks };
}

test.skipIf(!Bun.zstdCompressSync)('stronger packing preserves every normal block, mesh and animation', () => {
  const before = readFileSync(new URL('../public/zombies_avg.glb', import.meta.url));
  const after = compress(before);
  expect(after.length).toBeLessThanOrEqual(before.length);
  expect(decoded(after)).toEqual(decoded(before));
}, 30000);
