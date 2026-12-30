#!/usr/bin/env bun
// Run through agent_queue.py run chrome (exclusive for bench). Arguments: Godot checkout, output directory, shots|before|range|cuts|portraits|lineup|bench, optional look(s).
import { mkdirSync } from 'node:fs';
import { join, resolve } from 'node:path';

const [root, out, mode = 'shots', ...only] = process.argv.slice(2);
const { open, serve } = await import(resolve(root, 'tools/page.mjs'));
const profile = process.env.AQ_PROFILE;
if (!profile) throw Error('Use agent_queue.py run chrome');
mkdirSync(out, { recursive: true });
const web = serve(resolve(root, 'build/web'));
const page = await open(`http://127.0.0.1:${web.port}/?debug&server=ws://127.0.0.1:9`, {
  profile, size: mode === 'bench' ? [1280, 720] : [1600, 1000], expected: /WARNING: net: |no server at/, network: true,
});
const gd = code => page.eval(`k16(${JSON.stringify(code)})`);
const zs = 'module("zombies")', h = zs + '.horde', b = h + '.bodies[0]';
const floor = async (x, z) => Number(await gd(`world.ray(Vector3(${x},40,${z}),Vector3(${x},-60,${z}),1).position.y`));
const kinds = ['walker', 'runner', 'fat', 'crawler', 'maimed', 'lurker', 'screamer', 'brute', 'siren', 'glutton'];
const { looks } = await Bun.file(join(root, 'build/web/models/zombies_meta.json')).json();
const choose = ({ id, kinds: [kind] }) => [kinds.indexOf(kind), looks.filter(l => l.kinds.includes(kind)).findIndex(l => l.id === id)];
const hour = t => gd(`module("environment").set_env({"hour":${t}.0,"rate":0.0,"weather":"clear"}, true, false)`);
const shot = async name => { await Bun.sleep(240); await page.shot(join(out, name + '.png')); };
const x = -23.75, z = 18.25;
// Hide the first-person gun for a clear view of the hands. On the road the
// crawler can meet a prone player at eye height without the grass between them.
async function portraits() {
  const x = 26, z = -9, d = 1.5, yaw = -2.35;
  const ex = x + d * Math.sin(yaw), ez = z + d * Math.cos(yaw);
  const y = await floor(x, z), ey = await floor(ex, ez);
  await hour(12);
  await gd('player.camera.set_cull_mask_value(2,false)');
  await gd('module("hud")._layer.set_visible(false)');
  await gd('module("map")._hud.set_visible(false)');
  await gd(`player.revive(Vector3(${ex},${ey},${ez}),${yaw})`);
  await page.until(async () => await gd('player.on_floor') === 'true', 5000);
  await Bun.sleep(850);
  for (const l of looks.toSorted((a, b) => Number(choose(a)[0] === 3) - Number(choose(b)[0] === 3))) {
    if (only.length && !only.includes(l.id)) continue;
    const [k, v] = choose(l);
    await gd(`${zs}.clear()`);
    await gd(`${h}.create(${k},${v})`);
    if (await gd(`${b}.look.id`) !== l.id) throw Error(`Wrong look for ${l.id}`);
    const low = k === 3;
    if (low) {
      await gd('player.toggle_prone()');
      await page.until(async () => await gd('player.prone') === 'true', 3000);
      await Bun.sleep(500);
    }
    const pitch = low ? Math.atan2(y + .255 - ey - .42, d - .64) : Math.atan2(y + l.h * .71 - ey - 1.63, d);
    await gd(`player.set("pitch",${pitch})`);
    await gd(`${b}.pose("${low ? 'CrawlIdle' : 'Idle1'}",0.0)`);
    for (const [view, turn] of [['front', 0], ['left', .65], ['right', -.65]]) {
      await gd(`${h}.move(${b},0.12,Vector3(${x},${y},${z}),${Math.PI + yaw + turn})`);
      await shot(`${l.id}-${view}`);
      console.log(l.id, view, await gd('player.camera.global_position'), await gd(`${b}.level`));
    }
  }
}

async function shots() {
  if (mode === 'portraits') return portraits();
  const y = await floor(x, z);
  for (const l of looks) {
    if (only.length && !only.includes(l.id)) continue;
    const [k, v] = choose(l);
    await gd(`${zs}.clear()`);
    await gd(`${h}.create(${k},${v})`);
    const match = await gd(`${b}.look.id`);
    if (match !== l.id) throw Error(`expected ${l.id}, got ${match}`);
    const pose = k === 3 ? 'CrawlIdle' : 'Idle1';
    await gd(`${b}.pose("${pose}",0.0)`);
    const view = async (distance, level, yaw = .18) => {
      // At arm's length the face of a two-metre boss is above a level gun.
      const target = k === 3 ? .38 : l.h >= 2 && distance === 1.5 ? .745 * l.h : .55 * l.h;
      const ex = x + Math.sin(yaw) * distance, ez = z + Math.cos(yaw) * distance;
      const ey = await floor(ex, ez);
      await gd(`player.place(Vector3(${ex},${ey},${ez}),${yaw})`);
      await gd(`player.set("pitch",${Math.atan2(y + target - ey - 1.6, distance)})`);
      await Bun.sleep(400);
      await gd(`${h}.move(${b},0.12,Vector3(${x},${y},${z}),${Math.PI + yaw})`);
      if (level !== undefined) await gd(`${b}.set("level",${level})`);
      console.log(l.id, distance, 'm, level', await gd(`${b}.level`), await gd('player.camera.global_position'));
    };
    const lights = mode === 'cuts' ? [] : mode === 'before' ? [['day', 12]] : [['day', 12], ['night', 23], ['lamp', 23]];
    for (const [light, time] of lights) {
      await hour(time);
      await gd(`module("weapons").set("_torch",${light === 'lamp'})`);
      await Bun.sleep(650);
      for (const d of mode === 'range' ? [60] : [1.5, 3, 9, 15, 24, 60]) {
        await view(d, d === 9 ? 1 : d === 24 ? 2 : undefined, d === 60 ? -2.35 : .18);
        await shot(`${l.id}-${light}-${d}`);
        if (light === 'day' && [9, 24].includes(d)) {
          await view(d, d === 9 ? 0 : 1);
          await shot(`${l.id}-near-${d}`);
        }
      }
      console.log(light, 'torch', await gd('module("weapons").torch_on()'));
    }
    if (mode === 'range') continue;
    await hour(12);
    await gd('module("weapons").set("_torch",false)');
    await view(1.5, 0, -2.35);
    await shot(l.id + '-sun');
    if (mode === 'before') continue;
    await view(2.5 * l.h / 1.8, 0, -2.35);
    // Keep the entire stump visible above and to the left of the gun.
    await gd('player.set("yaw",-2.76)');
    const step = ['Walk1', 'Run1', 'BellyWalk', 'Crawl', 'Walk1', 'Run1', 'SirenRun', 'BruteWalk', 'SirenRun', 'BellyWalk'][k];
    if (await gd(`${b}.has("${step}")`) === 'true') await gd(`${b}.pose("${step}",0.24)`);
    await gd(`${h}.move(${b},0.12,Vector3(${x},${y},${z}),${Math.PI - 2.35})`);
    for (const bits of [1, 2, 4, 8, 16]) {
      await gd(`${b}.set("lost",0)`);
      await gd(`${h}.set_lost(${b},${bits},true,Vector3(1,0,0))`);
      if (Number(await gd(`${b}.lost`)) !== bits) throw Error('Cut not applied');
      await shot(`${l.id}-cut-${bits}`);
    }
  }
}

// All roots lie on the same 15 m arc. Leave the sights between two actors.
async function lineup() {
  const groups = [
    ['avg_worker', 'avg_vest', 'avg_jacket', 'avg_suit', 'avg_maimed', 'avg_crawler'],
    ['thin_ribs', 'thin_jaw', 'thin_lurker', 'fem_sport', 'fem_blouse', 'fem_scream'],
    ['fat_shirt', 'fat_bare', 'brute', 'siren', 'glutton'],
  ];
  await hour(12);
  for (const yaw of [.18, -2.35]) {
    const ex = x + 15 * Math.sin(yaw), ez = z + 15 * Math.cos(yaw);
    const ey = await floor(ex, ez);
    await gd(`player.place(Vector3(${ex},${ey},${ez}),${yaw})`);
    await gd(`player.set("pitch",${Math.atan2(await floor(x, z) - 1 - ey - 1.6, 15)})`);
    await Bun.sleep(850);
    for (const [row, group] of groups.entries()) {
      await gd(`${zs}.clear()`);
      for (const [i, id] of group.entries()) {
        const [k, v] = choose(looks.find(l => l.id === id));
        const angle = yaw - Math.asin((i - 2.5) * 1.7 / 15);
        const a = ex - 15 * Math.sin(angle), d = ez - 15 * Math.cos(angle);
        const y = await floor(a, d);
        const body = `${h}.bodies[${i}]`;
        await gd(`${h}.create(${k},${v})`);
        await gd(`${body}.pose("${k === 3 ? 'CrawlIdle' : 'Idle1'}",0.0)`);
        await gd(`${h}.move(${body},0.12,Vector3(${a},${y},${d}),${angle + Math.PI})`);
        if (await gd(`${body}.look.id`) !== id) throw Error(`Wrong look for ${id}`);
        console.log('lineup', id, 'root', a, y, d, 'level', await gd(`${body}.level`));
      }
      await shot(`lineup-${yaw > 0 ? 'north' : 'south'}-${row}`);
    }
  }
}

async function bench() {
  const y = await floor(x, z);
  await hour(12);
  await gd(`player.place(Vector3(${x},${y},${z}),${Math.PI})`);
  await gd('player.set("pitch",-0.05)');
  await gd(`${zs}.clear()`);
  for (let i = 0; i < 128; i++) {
    const [k, v] = choose(looks[i % looks.length]);
    const d = 4 + Math.floor(i / 8) * 2.2;
    const a = x + (i % 8 - 3.5) * Math.min(1.7, d * .19);
    const p = [a, await floor(a, z + d), z + d];
    const event = { id: i + 1, k, v, p, yaw: 0.0, hp: 100, max: 100, own: 17, how: 0 };
    await gd(`${zs}.add(str_to_var(${JSON.stringify(JSON.stringify(event))}))`);
    const who = `${zs}.all[${i + 1}]`;
    await gd(`${who}.set("walk",${who}.kind.walk[${i} % ${who}.kind.walk.size()])`);
  }
  await page.until(async () => Number(await gd(`${h}.bodies.size()`)) === 128);
  await Bun.sleep(18000);
  const distribution = [0, 0, 0];
  for (let i = 0; i < 128; i++) {
    const body = `${h}.bodies[${i}]`;
    if (await gd(`${body}.visible`) === 'true') distribution[Number(await gd(`${body}.level`))]++;
  }
  console.log('visible LOD 0/1/2', distribution, 'bodies', await gd(`${h}.bodies.size()`));
  if (distribution.reduce((a, b) => a + b) !== 128) throw Error('Some actors are off camera');
  await shot('crowd');
  // The HUD can stay at 1280 × 720 while the game lowers the 3D resolution.
  // Read the actual world viewport outside each timed interval.
  const fullSize = async () => {
    const size = await gd('module("environment").view.size');
    if (size !== '(1280, 720)') throw Error('Crowd rendered at ' + size);
  };
  await fullSize();
  for (let run = 0; run < 7; run++) {
    const f = await page.frames(500);
    console.log('bench', run, 'median', f[250], 'p95', f[475], 'primitives', await gd('RenderingServer.get_rendering_info(1)'), 'draws', await gd('RenderingServer.get_rendering_info(2)'));
    await Bun.write(join(out, `frames-${run}.json`), JSON.stringify(f));
    await fullSize();
  }
}
try {
  await page.until(() => page.log.some(([, t]) => /site: ready/.test(t)), 240000);
  await gd(`${h}.load_models()`);
  // Since the staggered startup a single rig is enough for play. A look
  // review or a mixed crowd needs all seven, including the last warm-up.
  await page.until(async () => Number(await gd(`${h}._rigs.size()`)) === 7, 240000);
  await page.frames(4);
  await page.until(async () => (await gd(`${h}.ready_to_draw`)) === 'true', 120000);
  console.log('ready', await gd('module("net").mode'), await gd('RenderingServer.get_video_adapter_name()'));
  console.log(await page.eval(`(() => {const g=document.querySelector("canvas").getContext("webgl2");
    return g.getParameter(g.getExtension("WEBGL_debug_renderer_info").UNMASKED_RENDERER_WEBGL);})()`));
  if (mode === 'bench') await bench();
  else if (mode === 'lineup') await lineup();
  else await shots();
  if (page.faults.length) throw Error(page.faults.join('\n'));
  if (page.sockets().some(url => !url.startsWith('ws://127.0.0.1:'))) throw Error('Unexpected nonlocal socket');
  console.log('PASS', mode, 'no unexpected sockets or game faults');
} finally {
  await Bun.write(join(out, 'console.json'), JSON.stringify(page.log));
  await page.quit();
  web.stop(true);
}
