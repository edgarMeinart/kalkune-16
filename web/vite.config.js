import { createHash } from 'node:crypto';
import { createReadStream, existsSync, readdirSync, readFileSync, statSync } from 'node:fs';
import { join, relative, sep } from 'node:path';
import { fileURLToPath } from 'node:url';
import { defineConfig } from 'vite';
import { sharedTextures } from './sharedTextures.js';
import { START_FILES } from './startFiles.js';

// The files of public/ (model, meta, sounds, textures) keep their names: the page asks for them with the hash of their
// content (`asset` in src/assets.js). GitHub Pages lets a browser keep a file for 10 minutes; without the hash a new
// script can meet the old k16_meta.json or k16.glb of the last deploy.
const PUBLIC = fileURLToPath(new URL('public', import.meta.url));

function hashes(dir, out = {}) {
  for (const e of readdirSync(dir, { withFileTypes: true })) {
    const path = join(dir, e.name);
    if (e.isDirectory()) hashes(path, out);
    else if (!e.name.startsWith('.')) out[relative(PUBLIC, path).split(sep).join('/')] = createHash('sha1').update(readFileSync(path)).digest('hex').slice(0, 10);
  }
  return out;
}

// The tiles of the territory (tools/pack_town.sh writes them to data/town/dist/<version>/; the host vult serves them in
// production, town.js `base`): the dev server serves them at /town/<version>/t_<i>_<j>.glb.
const TOWN_DIST = fileURLToPath(new URL('../data/town/dist', import.meta.url));
const townTiles = () => ({
  name: 'k16-town-tiles',
  configureServer(server) {
    server.middlewares.use('/town', (req, res, next) => {
      const rel = decodeURIComponent((req.url ?? '').split('?')[0]).replace(/^\/+/, '');
      if (!/^[\w.-]+(\/[\w.-]+)*$/.test(rel)) return next();
      const path = join(TOWN_DIST, rel);
      if (!existsSync(path) || !statSync(path).isFile()) { res.statusCode = 404; res.end('no such tile'); return; }
      res.setHeader('Content-Type', path.endsWith('.glb') ? 'model/gltf-binary' : path.endsWith('.json') ? 'application/json' : 'application/octet-stream');
      res.setHeader('Cache-Control', 'no-cache');
      createReadStream(path).pipe(res);
    });
  },
});

const assetHashes = hashes(PUBLIC);
const startSizes = Object.fromEntries(START_FILES.map((name) => [name, statSync(join(PUBLIC, name)).size]));
const textures = sharedTextures(PUBLIC, assetHashes, startSizes);

export default defineConfig({
  define: { __ASSET_HASH__: JSON.stringify(assetHashes), __START_SIZE__: JSON.stringify(startSizes) },
  worker: { format: 'es' },      // lodWorker.js and townWorker.js are modules (they import meshoptimizer)
  // The libraries in files of their own: a change of the game code does not change their names, so that a new deploy
  // does not make the players download them again.
  build: {
    chunkSizeWarningLimit: 4500,      // Rapier has its WebAssembly in the JS
    rolldownOptions: { output: { codeSplitting: { groups: [
      { name: 'rapier', test: /[\\/]node_modules[\\/]@dimforge[\\/]/ },
      { name: 'three', test: /[\\/]node_modules[\\/]three[\\/]/ },
    ] } } },
  },
  plugins: [townTiles(), textures],
});
