// Vite replaces `import.meta.glob` of src/i18n.js; Bun does not know it. bunfig.toml loads this file before the tests.
import { readdirSync, readFileSync } from 'node:fs';
import { plugin } from 'bun';

const LANG = new URL('../src/lang/', import.meta.url);
plugin({
  name: 'glob',
  setup(build) {
    build.onLoad({ filter: /\/src\/i18n\.js$/ }, ({ path }) => {
      const files = readdirSync(LANG).filter((f) => f.endsWith('.js'));
      const contents = files.map((f, i) => `import _${i} from './lang/${f}';\n`).join('')
        + readFileSync(path, 'utf8').replace(/import\.meta\.glob\([^)]*\)/, `{${files.map((f, i) => `'${f}': _${i}`).join(', ')}}`);
      return { contents, loader: 'js' };
    });
  },
});
