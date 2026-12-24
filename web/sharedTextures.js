import { createHash } from 'node:crypto';
import { readFileSync, writeFileSync, mkdirSync } from 'node:fs';
import { join } from 'node:path';
import { read, write } from 'three/addons/libs/ktx-parse.module.js';

// The largest side of a texture of each model in the build (px). The GLBs in public/ keep the full textures; the build
// drops the upper mip levels: half of the download. The texels show near a surface (NEAREST), as on the wall carpets.
// Not in the table: trees.glb (atlases of 8 views of a tree). The car keeps its look (AGENTS.md, requirement 74).
export const CAPS = {
  'k16.glb': 256, 'kvartal.glb': 256, 'chars_m.glb': 256, 'chars_f.glb': 256, 'lights.glb': 256, 'town_parts.glb': 256, 'detail_parts.glb': 256,
  'weapons.glb': 512, 'arsenal.glb': 512, 'attachments.glb': 512, 'c4.glb': 512, 'car.glb': 1024,
};
const SMOOTH = 'car.glb';
const LEAVES = /^k16_(pond_willow|treeline)$/;      // the trees keep their look: these textures stay as they are
const NEAREST = 9728;

/** The KTX2 file `data` without the mip levels that are larger than `cap` px; `data` itself if there are none. */
export function capKtx2(data, cap) {
  const c = read(data);
  const size = Math.max(c.pixelWidth, c.pixelHeight);
  let k = 0;
  while (k < c.levels.length - 1 && size >> k > cap) k++;
  if (!k) return data;
  c.levels.splice(0, k);
  c.pixelWidth >>= k;
  c.pixelHeight >>= k;
  c.levelCount = c.levels.length;
  if (c.globalData) c.globalData.imageDescs = c.globalData.imageDescs.slice(k);
  return write(c, { keepWriter: true });
}

// gltfpack 1.3 writes the KTX2 views first and all Meshopt streams last. Keep the
// source GLBs self-contained. Only the files served by Vite share texture bytes.
/** The indices of the textures of the trees (LEAVES) in a glTF. */
export function treeTextures(json) {
  return json.materials.filter(m => LEAVES.test(m.name)).flatMap(m => [m.pbrMetallicRoughness?.baseColorTexture, m.pbrMetallicRoughness?.metallicRoughnessTexture, m.normalTexture])
    .filter(Boolean).map(t => t.index);
}

function readModel(dir, name) {
  const path = join(dir, name), file = readFileSync(path);
  const end = 20 + file.readUInt32LE(12);
  const json = JSON.parse(file.toString('utf8', 20, end));
  const bin = file.subarray(end + 8);
  const trees = treeTextures(json).map(i => json.textures[i]), whole = new Set(trees.map(t => t.extensions.KHR_texture_basisu.source));
  const images = json.images.map((image, i) => {
    const view = json.bufferViews[i];
    if (image.mimeType !== 'image/ktx2' || image.bufferView !== i || view.buffer !== 0) {
      throw new Error('Unexpected image layout in ' + path);
    }
    const source = bin.subarray(view.byteOffset, view.byteOffset + view.byteLength);
    const data = whole.has(i) ? source : capKtx2(source, CAPS[name]);
    return { data, hash: createHash('sha256').update(data).digest('hex') };
  });
  if (name !== SMOOTH) {
    const smooth = trees.map(t => ({ ...json.samplers[t.sampler] }));
    for (const s of json.samplers) s.magFilter = NEAREST;
    trees.forEach((t, i) => { t.sampler = json.samplers.push(smooth[i]) - 1; });
  }
  return { json, bin, images };
}

function pack({ json, bin, images }, shared, files) {
  const geometry = json.bufferViews.slice(images.length);
  const start = geometry[0].extensions.EXT_meshopt_compression.byteOffset;
  const chunks = [], views = [], local = new Map();
  let length = 0;
  images.forEach(({ data, hash }, i) => {
    const image = json.images[i];
    if (shared.has(hash)) {
      delete image.bufferView;
      image.uri = 'shared/' + hash + '.ktx2';
      // Copy once so the dev server can release the original GLB buffer.
      if (!files.has(image.uri)) files.set(image.uri, Buffer.from(data));
    } else {
      if (!local.has(hash)) {
        local.set(hash, views.length);
        views.push({ buffer: 0, byteOffset: length, byteLength: data.length });
        const padding = (-data.length) & 3;
        chunks.push(data, Buffer.alloc(padding));
        length += data.length + padding;
      }
      image.bufferView = local.get(hash);
    }
  });
  for (const view of geometry) {
    const ext = view.extensions?.EXT_meshopt_compression;
    if (view.buffer !== 1 || ext?.buffer !== 0 || ext.byteOffset < start) throw new Error('Unexpected Meshopt layout');
    ext.byteOffset += length - start;
  }
  for (const a of json.accessors) {
    if (a.sparse || !(a.bufferView >= images.length)) throw new Error('Unexpected accessor layout');
    a.bufferView += views.length - images.length;
  }
  json.bufferViews = views.concat(geometry);
  json.buffers[0].byteLength = length + bin.length - start;
  const text = Buffer.from(JSON.stringify(json));
  const size = (text.length + 3) & ~3;
  const head = Buffer.alloc(28 + size, 32);
  head.write('glTF');
  head.writeUInt32LE(2, 4);
  head.writeUInt32LE(head.length + json.buffers[0].byteLength, 8);
  head.writeUInt32LE(size, 12);
  head.write('JSON', 16);
  text.copy(head, 20);
  head.writeUInt32LE(json.buffers[0].byteLength, 20 + size);
  head.write('BIN\0', 24 + size);
  return Buffer.concat([head, ...chunks, bin.subarray(start)]);
}

/** `hashes` and `sizes` get the new values of the models: the hash of the content, the size in bytes. */
export function sharedTextures(dir, hashes, sizes = {}) {
  const files = new Map();
  const names = Object.keys(CAPS);
  const models = names.map(name => readModel(dir, name));
  const seen = new Set(), shared = new Set();
  for (const model of models) {
    for (const hash of new Set(model.images.map(image => image.hash))) {
      if (seen.has(hash)) shared.add(hash);
      seen.add(hash);
    }
  }
  models.forEach((model, i) => {
    const data = pack(model, shared, files);
    files.set(names[i], data);
    sizes[names[i]] = data.length;
    hashes[names[i]] = createHash('sha1').update(data).digest('hex').slice(0, 10);
  });
  return {
    name: 'k16-shared-textures',
    configureServer(server) {
      server.middlewares.use((req, res, next) => {
        if (req.method !== 'GET' && req.method !== 'HEAD') return next();
        const name = req.url.split('?')[0].slice(1);
        const data = files.get(name);
        if (!data) return next();
        const etag = '"' + (hashes[name] ?? name) + '"';
        res.setHeader('ETag', etag);
        res.setHeader('Cache-Control', 'no-cache');
        if (req.headers['if-none-match'] === etag) {
          res.statusCode = 304;
          res.end();
          return;
        }
        res.setHeader('Content-Type', name.endsWith('.ktx2') ? 'image/ktx2' : 'model/gltf-binary');
        res.setHeader('Content-Length', data.length);
        res.end(data);
      });
    },
    writeBundle({ dir }) {
      mkdirSync(join(dir, 'shared'), { recursive: true });
      for (const [name, data] of files) writeFileSync(join(dir, name), data);
    },
  };
}
