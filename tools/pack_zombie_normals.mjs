#!/usr/bin/env bun
// gltfpack stores the UASTC normal maps as Zstandard frames in KTX2.
// A stronger setting keeps every block bit for bit and saves enough for
// the six-look family to fit even beside the six original rigs.
import { readFileSync, renameSync, rmSync, writeFileSync } from 'node:fs';

function repack(image) {
  if (image.readUInt32LE(44) !== 2) return image; // KTX_SS_ZSTD
  const head = Buffer.from(image), levels = image.readUInt32LE(40);
  if (!levels) throw Error('Expected mipmaps');
  let length = Number(image.readBigUInt64LE(80 + (levels - 1) * 24));
  let end = 80 + levels * 24;
  // This exporter writes the smallest mip first. Keep the header, level
  // index, data format descriptor and any key/value pairs at their offsets.
  for (let i = levels - 1; i >= 0; --i) {
    const row = 80 + i * 24;
    const start = Number(image.readBigUInt64LE(row));
    const size = Number(image.readBigUInt64LE(row + 8));
    if (start < end || start + size > image.length) throw Error('Invalid KTX2 level order');
    end = start + size;
    const before = image.subarray(start, end);
    let data = before;
    if (size >= 1024) {
      const blocks = Bun.zstdDecompressSync(before);
      if (blocks.length !== Number(image.readBigUInt64LE(row + 16))) throw Error('Invalid KTX2 level size');
      const packed = Bun.zstdCompressSync(blocks, { level: 19 });
      if (packed.length < size) {
        if (Buffer.compare(blocks, Bun.zstdDecompressSync(packed))) throw Error('Changed normal map');
        data = packed;
      }
    }
    head.writeBigUInt64LE(BigInt(length), row);
    head.writeBigUInt64LE(BigInt(data.length), row + 8);
    head.set(data, length);
    length += data.length;
  }
  return head.subarray(0, length);
}

export function compress(file) {
  const end = 20 + file.readUInt32LE(12);
  const doc = JSON.parse(file.toString('utf8', 20, end)), bin = file.subarray(end + 8);
  const pictures = new Set(doc.images.filter(i => i.mimeType === 'image/ktx2').map(i => i.bufferView));
  const chunks = [];
  let length = 0;
  // Physical views of gltfpack's BIN chunk include the Meshopt streams.
  // Leave their uncompressed offsets in the fallback buffer alone.
  for (const [index, view] of doc.bufferViews.entries()) {
    const src = view.extensions?.EXT_meshopt_compression ?? view;
    if (src.buffer !== 0) throw Error('Expected an embedded model');
    const at = src.byteOffset ?? 0;
    let bytes = bin.subarray(at, at + src.byteLength);
    if (bytes.length !== src.byteLength) throw Error('Truncated view');
    if (pictures.has(index)) bytes = repack(bytes);
    src.byteOffset = length;
    src.byteLength = bytes.length;
    const pad = -bytes.length & 3;
    chunks.push(bytes, Buffer.alloc(pad));
    length += bytes.length + pad;
  }
  doc.buffers[0].byteLength = length;
  const json = Buffer.from(JSON.stringify(doc));
  const size = (json.length + 3) & ~3;
  const head = Buffer.alloc(28 + size, 32);
  file.copy(head, 0, 0, 20);
  head.writeUInt32LE(head.length + length, 8);
  head.writeUInt32LE(size, 12);
  json.copy(head, 20);
  head.writeUInt32LE(length, 20 + size);
  head.write('BIN\0', 24 + size);
  const result = Buffer.concat([head, ...chunks]);
  return result.length < file.length ? result : file;
}

if (import.meta.main && typeof Bun.zstdCompressSync === 'function') {
  const path = process.argv[2], temp = path + '.tmp-' + process.pid;
  const input = readFileSync(path), output = compress(input);
  if (output.length < input.length) {
    try {
      writeFileSync(temp, output);
      renameSync(temp, path);
    } finally {
      rmSync(temp, { force: true });
    }
  }
}
