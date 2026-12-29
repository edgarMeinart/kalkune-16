#!/usr/bin/env bun
// Convert already unpacked, live rigs to Blender-readable GLB. Keep every
// animation, accessor and node. Only transcode KTX2 level 0 to PNG for Cycles.
// bun tools/zombie_reference.mjs data/glb/zombies-live data/glb/zombies/old
import { mkdirSync, readdirSync } from 'node:fs';
import { join, resolve } from 'node:path';
import { createRequire } from 'node:module';

const [src, dest] = process.argv.slice(2);
if (!src || !dest || resolve(src) === resolve(dest)) throw Error('Expected separate input and output directories');
const dir = resolve(import.meta.dir, '../web/node_modules/three/examples/jsm/libs/basis');
const file = join(dir, 'basis_transcoder.js');
const factory = Function('require', '__dirname', '__filename', await Bun.file(file).text() + '\nreturn BASIS;');
const basis = await factory(createRequire(import.meta.url), dir, file)({ wasmBinary: await Bun.file(join(dir, 'basis_transcoder.wasm')).bytes() });
basis.initializeBasis();

function png(bytes) {
  const img = new basis.KTX2File(bytes);
  try {
    const w = img.getWidth(), h = img.getHeight(), buffer = new Uint8Array(4 * w * h);
    // Basis Universal's cTFRGBA32 output is format 13.
    if (!img.startTranscoding() || !img.transcodeImage(buffer, 0, 0, 0, 13, 0, -1, -1))
      throw Error('Cannot transcode ' + w + ' x ' + h);
    const process = Bun.spawnSync(['magick', '-size', w + 'x' + h, '-depth', '8', 'rgba:-', 'png32:-'], { stdin: buffer });
    if (process.exitCode) throw Error(process.stderr.toString());
    return process.stdout;
  } finally {
    img.close(); img.delete();
  }
}

function unpack(input) {
  const length = input.readUInt32LE(12);
  const model = JSON.parse(input.subarray(20, 20 + length));
  const chunks = [input.subarray(28 + length)];
  let cursor = chunks[0].length;
  for (const image of model.images) {
    if (image.mimeType !== 'image/ktx2') continue;
    const v = model.bufferViews[image.bufferView], offset = v.byteOffset || 0;
    const pixels = png(chunks[0].subarray(offset, offset + v.byteLength));
    image.mimeType = 'image/png';
    v.byteOffset = cursor;
    v.byteLength = pixels.length;
    const padding = -pixels.length & 3;
    chunks.push(pixels, Buffer.alloc(padding));
    cursor += pixels.length + padding;
  }
  for (const tex of model.textures) {
    if (!tex.extensions?.KHR_texture_basisu) continue;
    tex.source = tex.extensions.KHR_texture_basisu.source;
    delete tex.extensions.KHR_texture_basisu;
    if (!Object.keys(tex.extensions).length) delete tex.extensions;
  }
  for (const key of ['extensionsRequired', 'extensionsUsed']) {
    model[key] = (model[key] || []).filter(ext => ext !== 'KHR_texture_basisu');
    if (!model[key].length) delete model[key];
  }
  model.buffers[0].byteLength = cursor;
  const json = Buffer.from(JSON.stringify(model));
  const padded = (json.length + 3) & ~3;
  const head = Buffer.from(input.subarray(0, 20));
  head.writeUInt32LE(28 + padded + cursor, 8);
  head.writeUInt32LE(padded, 12);
  const bin = Buffer.from(input.subarray(20 + length, 28 + length));
  bin.writeUInt32LE(cursor, 0);
  return Buffer.concat([head, json, Buffer.alloc(padded - json.length, 32), bin, ...chunks]);
}

mkdirSync(dest, { recursive: true });
for (const name of readdirSync(src).filter(n => /^zombies_\w+\.glb$/.test(n))) {
  const output = unpack(Buffer.from(await Bun.file(join(src, name)).bytes()));
  await Bun.write(join(dest, name), output);
  console.log(name, output.length);
}
