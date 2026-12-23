import { createHash } from 'node:crypto';
import { readFileSync, writeFileSync, mkdirSync } from 'node:fs';
import { join } from 'node:path';

// gltfpack 1.3 writes the KTX2 views first and all Meshopt streams last. Keep the
// source GLBs self-contained. Only the files served by Vite share texture bytes.
function readModel(path) {
  const file = readFileSync(path);
  const end = 20 + file.readUInt32LE(12);
  const json = JSON.parse(file.toString('utf8', 20, end));
  const bin = file.subarray(end + 8);
  const images = json.images.map((image, i) => {
    const view = json.bufferViews[i];
    if (image.mimeType !== 'image/ktx2' || image.bufferView !== i || view.buffer !== 0) {
      throw new Error('Unexpected image layout in ' + path);
    }
    const data = bin.subarray(view.byteOffset, view.byteOffset + view.byteLength);
    return { data, hash: createHash('sha256').update(data).digest('hex') };
  });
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

export function sharedTextures(dir, hashes) {
  const files = new Map();
  const names = ['chars_m.glb', 'chars_f.glb', 'k16.glb', 'town_parts.glb', 'detail_parts.glb'];
  const models = names.map(name => readModel(join(dir, name)));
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
