import assert from 'node:assert/strict';
import { existsSync, readFileSync } from 'node:fs';
import test from 'node:test';

globalThis.__ASSET_HASH__ ??= {};
globalThis.__START_SIZE__ ??= {};
const { address, Backoff } = await import('../src/tiles.js');
const read = (f) => JSON.parse(readFileSync(new URL(f, import.meta.url), 'utf8'));

test('a file of the host has the hash of its content in its name', () => {
  const files = { 'detail/d_9_4.glb': '0123456789abcdef 12', 'water.json': 'fedcba9876543210 3' };
  assert.equal(address('https://h/files', files, 'detail/d_9_4.glb'), 'https://h/files/d_9_4.0123456789abcdef.glb');
  assert.equal(address('https://h/files', files, 'water.json'), 'https://h/files/water.fedcba9876543210.json');
  assert.throws(() => address('https://h/files', files, 'detail/d_1_1.glb'), /not in tiles.json/);
});

test('tries become rare while the host is away, and all come at once when it is back', () => {
  const b = new Backoff();
  let now = 0, tries = 0;
  for (; now < 3600e3; now += 250) if (b.ready(now)) { tries++; b.fail(now, 0.5); }
  assert.ok(tries > 25 && tries < 40, `${tries} tries in an hour`);
  assert.equal(b.ready(now), false);
  Backoff.retryNow();
  assert.equal(b.ready(now), true);
  b.fail(now);
  assert.equal(b.ready(now), false);
});

test('the index names every file that the catalogs of the page can ask for', () => {
  const { host, files } = read('../tiles.json'), detail = read('../public/detail.json'), water = read('../public/water.json');
  const names = [...Object.keys(detail.tiles).map((k) => `detail/d_${k.replace(',', '_')}.glb`), ...Object.keys(detail.chunks).map((k) => `detail/${k}.glb`),
    ...water.tiles.map((k) => `water/w_${k.replace(',', '_')}.glb`), 'detail.json', 'water.json'];
  assert.match(host, /^https:\/\/.+[^/]$/);
  assert.deepEqual(names.filter((n) => !files[n]), []);
  assert.deepEqual(Object.keys(files).filter((n) => !names.includes(n)), []);
  for (const n of ['detail.json', 'water.json']) {
    const data = readFileSync(new URL(`../public/${n}`, import.meta.url));
    assert.equal(files[n], `${new Bun.CryptoHasher('sha256').update(data).digest('hex').slice(0, 16)} ${data.length}`, `${n}: run tools/tiles.py index`);
  }
  assert.ok(!existsSync(new URL('../dist/detail', import.meta.url)), 'the build has no streamed files');
});
