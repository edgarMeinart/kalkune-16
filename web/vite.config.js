import { createHash } from 'node:crypto';
import { createReadStream, existsSync, readdirSync, readFileSync, rmSync, statSync } from 'node:fs';
import { join, relative, sep } from 'node:path';
import { fileURLToPath } from 'node:url';
import { defineConfig } from 'vite';
import { sharedTextures } from './sharedTextures.js';
import { START_FILES } from './startFiles.js';

// The files of public/ (model, meta, sounds, textures) keep their names: the page asks for them with the hash of their
// content (`asset` in src/assets.js). GitHub Pages lets a browser keep a file for 10 minutes; without the hash a new
// script can meet the old k16_meta.json or k16.glb of the last deploy.
const PUBLIC = fileURLToPath(new URL('public', import.meta.url));
// The streamed files (tools/tiles.py): the host serves them, web/tiles.json names them. They are not in the build.
const STREAMED = /^(detail|water)\/\w+\.glb$/, INDEX = fileURLToPath(new URL('tiles.json', import.meta.url));

function hashes(dir, out = {}) {
  for (const e of readdirSync(dir, { withFileTypes: true })) {
    const path = join(dir, e.name);
    const name = relative(PUBLIC, path).split(sep).join('/');
    if (e.isDirectory()) hashes(path, out);
    else if (!e.name.startsWith('.') && !STREAMED.test(name)) out[name] = createHash('sha1').update(readFileSync(path)).digest('hex').slice(0, 10);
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

const streamed = () => {
  let out;
  return {
    name: 'k16-streamed-files',
    configResolved(c) { out = c.command === 'build' ? fileURLToPath(new URL(c.build.outDir, `file://${c.root}/`)) : null; },
    /** The dev server gives the files of public/; one that is not here (a new worktree) comes from the host. */
    configureServer(server) {
      server.middlewares.use((req, res, next) => {
        const name = decodeURIComponent((req.url ?? '').split('?')[0]).slice(1);
        if (!STREAMED.test(name) || existsSync(join(PUBLIC, name))) return next();
        const { host, files } = JSON.parse(readFileSync(INDEX, 'utf8')), mark = files[name]?.split(' ')[0];
        res.statusCode = mark ? 302 : 404;
        if (mark) res.setHeader('Location', `${host}/files/${name.replace(/^\w+\//, '').replace('.glb', `.${mark}.glb`)}`);
        res.end();
      });
    },
    /** The index of the live site: tools/tiles.py clean reads it. */
    generateBundle() { this.emitFile({ type: 'asset', fileName: 'tiles.json', source: readFileSync(INDEX) }); },
    closeBundle() { if (out) for (const d of ['detail', 'water']) rmSync(join(out, d), { recursive: true, force: true }); },
  };
};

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
  plugins: [townTiles(), streamed(), textures],
});
