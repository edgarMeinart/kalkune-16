import assert from 'node:assert/strict';
import { readFileSync, mkdtempSync, rmSync, readdirSync, statSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import test from 'node:test';
import { fileURLToPath } from 'node:url';
import { sharedTextures } from '../sharedTextures.js';

// Compare full KTX2 payloads including mip levels, and every compressed stream.
function unpack(dir, name) {
  const file = readFileSync(join(dir, name));
  const end = 20 + file.readUInt32LE(12);
  // GLB JSON serialization normalizes negative zero in min/max bounds.
  const json = JSON.parse(file.toString('utf8', 20, end), (_, value) => value === 0 ? 0 : value);
  const bin = file.subarray(end + 8);
  assert.equal(file.readUInt32LE(8), file.length);
  assert.equal(json.buffers[0].byteLength, bin.length);
  const bytes = view => bin.subarray(view.byteOffset, view.byteOffset + view.byteLength);
  const images = json.images.map(({ bufferView, uri, ...info }) => ({
    ...info, payload: uri ? readFileSync(join(dir, uri)) : bytes(json.bufferViews[bufferView]),
  }));
  const streams = json.bufferViews.filter(v => v.buffer === 1);
  const accessors = json.accessors.map(a => ({ ...a, bufferView: a.bufferView - json.bufferViews.length + streams.length }));
  return {
    ...json, images, accessors, buffers: json.buffers.slice(1),
    bufferViews: streams.map(v => {
      const ext = v.extensions.EXT_meshopt_compression;
      const data = bytes(ext);
      ext.byteOffset = 0;
      return { v, data };
    }),
  };
}

test('sharing KTX2 images keeps the packed models intact', t => {
  const dir = fileURLToPath(new URL('../public/', import.meta.url));
  const out = mkdtempSync(join(tmpdir(), 'k16-'));
  t.after(() => rmSync(out, { recursive: true, force: true }));
  const hashes = {};
  sharedTextures(dir, hashes).writeBundle({ dir: out });
  let saved = 0;
  for (const name of Object.keys(hashes)) {
    assert.deepEqual(unpack(out, name), unpack(dir, name), name);
    saved += statSync(join(dir, name)).size - statSync(join(out, name)).size;
  }
  for (const name of readdirSync(join(out, 'shared'))) saved -= statSync(join(out, 'shared', name)).size;
  assert.ok(saved > 0);
  t.diagnostic('GLB and KTX2 bytes saved: ' + saved);
});
