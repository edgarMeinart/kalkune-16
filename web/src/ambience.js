import * as THREE from 'three';

// The ambience (owner request of 2026-12-22): the sounds of the place that no player makes.
// - Trees: the wind in the 3 densest groups of trees near the ears, and birds in them by day (crows, jackdaws,
//   magpies, tits, sparrows), an owl at night (`TREES`, `BIRDS`).
// - The open air: the wind (stronger high up), crows and dogs far away, the hum of the roads of the territory and
//   single cars on them (`TRAFFIC`); more traffic in the rush hours, little at night.
// - The waves at the nearest shore of the lake, the river and the ponds (`SHORE`), louder with the wind.
// - The murmur of the nearest stream (`STREAM`), louder where it runs quicker; a ditch is silent.
// - The flats: a flat where somebody is at home (its lamps by the schedule of lights.js, or by day a hash) has a TV,
//   a radio, a vacuum cleaner or a washing machine, and talk, laughter, dishes, a baby, a dog, children, steps,
//   coughs, a quarrel. In a house they come from behind the flat door (`FLAT_HEAR`: dull through the door, duller
//   from another floor or through the wall of another flat). From the yard in the evening they come through the
//   closed windows of the lit rooms (`WINDOW`).
// - A flat door that opens hushes the flat: the people inside fall silent (`HUSH` s after the door is closed again);
//   also a player in the flat.
// The sounds are local: each client has its own birds and neighbours.

const TICK = 0.25;           // s: the ambience looks at the place of the ears this often
const HUSH = 90;             // s: a flat stays silent this long after its door was open
const FADE = 1.5;            // s: a loop of a flat comes and goes in this time
const HUSH_FADE = 0.8;       // s: ... and falls silent this fast when its door opens
const FLAT_RANGE = 18;       // m: the flat doors that the ears can hear
const FLAT_LOOPS = 4;        // the loudest flats that the ears hear have their TV or music; the others only events
// the way through a closed flat door: [low-pass Hz, volume] on the floor of the ears, 1 and 2 floors away, through
// the wall of another flat
const FLAT_HEAR = { same: [520, 0.75], one: [380, 0.35], two: [300, 0.15], wall: [280, 0.3] };
const STOREY = 2.8;          // m
const WINDOW = { range: 32, count: 3, cut: 1100, volume: 0.45, from: 16.5, to: 1 };     // lit windows in the evening
const TREES = { range: 70, cell: 16, slots: 3, min: 4, full: 20 };     // m, m, loops, trees of a group: least, full volume
const BIRDS = { rate: 7, far: 2.5, owl: 0.6 };     // calls a minute: in a full group by day, far away, an owl at night
const BIRD_KINDS = [['bird_crow', 0.3], ['bird_jackdaw', 0.2], ['bird_magpie', 0.15], ['bird_tit', 0.2], ['bird_sparrow', 0.15]];
const SHORE = { range: 80, big: 60, small: 0.35 };     // m; a water larger than `big` m has waves, a pond this part of them
const STREAM = { range: 32, full: 0.75 };               // m; m/s of the full volume
// the wind of each weather of autumn.js (0..1)
const WIND = { clear: 0.3, cloudy: 0.45, overcast: 0.5, drizzle: 0.55, rain: 0.8, fog: 0.12, sleet: 0.85 };
// the roads of town_meta.json that sound: the weight of their hum and of their cars
const TRAFFIC = { main: 1, street: 0.3 };
const CAR = { every: 25, speed: 13, near: 40, far: 450 };     // s between cars at full traffic, m/s, m
const DOGS = { rate: 1.2, near: 150, far: 500 };              // barks a minute at night, m
// the traffic of each hour of the day (0..1): night, the morning rush, the day, the evening rush, the evening
const TRAFFIC_HOURS = [0.08, 0.05, 0.05, 0.05, 0.1, 0.3, 0.7, 1, 1, 0.75, 0.6, 0.6, 0.65, 0.6, 0.6, 0.7, 0.9, 1, 0.9, 0.65, 0.45, 0.3, 0.2, 0.12];
// the events of a flat: [name, weight, condition]
const FLAT_EVENTS = [
  ['flat_talk', 4, () => true], ['flat_laugh', 1.5, () => true], ['flat_dishes', 2, (_, m) => m.kitchen],
  ['flat_thump', 1.5, () => true], ['flat_cough', 0.8, () => true], ['flat_flush', 0.6, () => true],
  ['flat_baby', 3, (f) => f.baby], ['flat_dog', 2, (f) => f.dog], ['flat_kids', 3, (f, _, t) => f.kids && t < 21.5 && t > 8],
  ['flat_argue', 2, (f, _, t) => f.quarrel && (t > 18 || t < 1)],
];
const PER_MINUTE = { day: 2.2, late: 0.6 };      // events of a flat in a minute

const smooth = (a, b, x) => THREE.MathUtils.smoothstep(x, a, b);

// A number 0..1 of the parts (FNV-1a with a final mix): the same flat has the same habits on each client.
function hash(...parts) {
  let h = 2166136261;
  const s = parts.join('|');
  for (let i = 0; i < s.length; i++) {
    h ^= s.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  h ^= h >>> 15;
  h = Math.imul(h, 0x2c1b3c6d);
  h ^= h >>> 12;
  return (h >>> 0) / 4294967296;
}

function pick(list, r) {
  let sum = 0;
  for (const e of list) sum += e[1];
  let x = r * sum;
  for (const e of list) if ((x -= e[1]) < 0) return e[0];
  return list[list.length - 1][0];
}

/**
 * @param {object} o
 * @param {object} o.audio      audio.js (`voice`, `indoors`)
 * @param {THREE.Camera} o.camera   the ears
 * @param {object} o.lights     lights.js: `lamps`, `units`, `lampAt` (the flats and their schedule)
 * @param {Array} o.doors       doors of main.js (`kind`, `angle`, `mid`, `normal`)
 * @param {object} o.curtains   curtains.js (`windows`)
 * @param {object} o.trees      trees.js (`near`)
 * @param {object} o.townMeta   town_meta.json (`roads`)
 * @param {(x: number, z: number, r: number) => object | null} o.stream   town.js: the nearest running water
 * @param {object} o.pond       `pond` of k16_meta.json
 * @param {THREE.Object3D} o.root   the loaded model: the leaves of the willows at the pond count as trees
 */
export function createAmbience({ audio, camera, lights, doors, curtains, trees, townMeta, stream, pond, root }) {
  const _p = new THREE.Vector3(), _q = new THREE.Vector3();

  // ---------------------------------------------------------------- the flats
  const flats = new Map();     // `<house>:<flat ID>` -> flat
  const keyOf = (l) => `${l.house.id}:${l.apt}`;
  for (const l of lights.lamps) {
    if (!l.apt || flats.has(keyOf(l))) continue;
    const key = keyOf(l);
    flats.set(key, {
      key, units: [], door: null, at: null, hush: 0, loop: null, loopName: '',
      lives: hash(key, 'lives') >= 0.1, baby: hash(key, 'baby') < 0.08, dog: hash(key, 'dog') < 0.12,
      kids: hash(key, 'kids') < 0.2, quarrel: hash(key, 'quarrel') < 0.1,
    });
  }
  for (const u of lights.units) if (u.type === 'flat') flats.get(keyOf(lights.lamps[u.lamps[0]]))?.units.push(u);
  const flatAt = (p) => {
    for (const i of lights.lampAt(p.x, p.y, p.z)) {
      const l = lights.lamps[i];
      if (l.apt) return flats.get(keyOf(l));
    }
    return null;
  };
  // the stair hall of a point: `<house>:<section>` of a stair lamp that shines on it, else ''
  const hallAt = (p) => {
    for (const i of lights.lampAt(p.x, p.y, p.z)) {
      const l = lights.lamps[i];
      if (l.stair) return `${l.house.id}:${l.sec}`;
    }
    return '';
  };
  // the flat behind each flat door: the side of the leaf whose point is in a room of a flat (lights.js grid)
  for (const d of doors) {
    if (d.kind !== 'apt_door' || !d.mid) continue;
    for (const s of [1, -1]) {
      const f = flatAt(_p.copy(d.mid).addScaledVector(d.normal, 0.6 * s));
      if (!f || f.door || flatAt(_q.copy(d.mid).addScaledVector(d.normal, -0.6 * s)) === f) continue;
      f.door = d;
      f.hall = hallAt(_q.copy(d.mid).addScaledVector(d.normal, -0.6 * s));      // the landing in front of the door
      f.at = d.mid.clone().addScaledVector(d.normal, 1.2 * s);      // the hall behind the door, at the height of a head
      f.at.y += 0.5;
      f.floor = d.mid.y - 1.05;
      break;
    }
  }
  const flatList = [...flats.values()];
  const doorFlats = flatList.filter((f) => f.door);

  // the windows of the rooms and the kitchens, with the lamp of the room behind them
  const windows = [];
  for (const w of curtains.windows()) {
    _p.copy(w.at).addScaledVector(w.n, 1.2);
    const ids = lights.lampAt(_p.x, _p.y, _p.z);
    const lamp = ids.map((i) => lights.lamps[i]).find((l) => l.apt);
    if (!lamp) continue;
    windows.push({ at: w.at.clone().addScaledVector(w.n, 0.3), lamp, flat: flats.get(keyOf(lamp)), kitchen: w.kitchen, loop: null, loopName: '' });
  }

  /** What the flat `f` does now (`t` = the hour of the day, `day` = the number of the day): null = nobody / asleep. */
  function mood(f, t, day) {
    const lit = f.units.some((u) => u.on);
    if (!lit && !f.lives) return null;
    if (!lit && (t < 8.5 || t >= 22.5 || hash(f.key, day, 'home') >= 0.55)) return null;
    const late = t >= 23 || t < 6.5;
    const h = hash(f.key, day, Math.floor(t));       // the loop changes each hour
    let loop = '';
    if (t >= 9 && t < 19 && h < 0.07) loop = 'flat_vacuum_loop';
    else if (t >= 8 && t < 21 && h < 0.15) loop = 'flat_wash_loop';
    else if (h < (t >= 17 || t < 1 ? 0.5 : 0.3)) loop = 'flat_tv_loop';
    else if (h < 0.62 && !late) loop = 'flat_music_loop';
    return { loop, late, kitchen: !lit || f.units.some((u) => u.on && u.room === 'kitchen') };
  }

  // ---------------------------------------------------------------- the trees and the roads
  // the willows of the pond and behind house 16: points of their leaf cards, a small weight each
  const willows = [];
  for (const name of ['pond_leaves', 'pond_leaves_house']) {
    const leaves = root.getObjectByName(name);
    if (!leaves) continue;
    leaves.updateWorldMatrix(true, false);
    const pos = leaves.geometry.attributes.position;
    for (let i = 0; i < pos.count; i += 97) willows.push(new THREE.Vector3().fromBufferAttribute(pos, i).applyMatrix4(leaves.matrixWorld));
  }
  // the road segments that sound: [x0, z0, x1, z1, weight]
  const roads = [];
  for (const r of townMeta.roads) {
    const w = TRAFFIC[r.cls];
    if (!w) continue;
    for (let i = 0; i + 3 < r.pts.length; i += 2) roads.push([r.pts[i] / 10, r.pts[i + 1] / 10, r.pts[i + 2] / 10, r.pts[i + 3] / 10, w, r.cls]);
  }

  // the shores: { ring: [x, z, ...] (m), level, waves, x0, z0, x1, z1 }
  const shores = [...townMeta.water.flatMap((w) => w.rings.map((r) => [w.level, r.map((v) => v / 10)])), [pond.water, pond.poly.flat()]].map(([level, ring]) => {
    const xs = ring.filter((_, i) => i % 2 === 0), zs = ring.filter((_, i) => i % 2 === 1);
    const min = (a) => a.reduce((m, v) => Math.min(m, v), Infinity), max = (a) => a.reduce((m, v) => Math.max(m, v), -Infinity);
    const b = { ring, level, x0: min(xs), z0: min(zs), x1: max(xs), z1: max(zs) };
    return { ...b, waves: Math.hypot(b.x1 - b.x0, b.z1 - b.z0) > SHORE.big ? 1 : SHORE.small };
  });
  const shore = { voice: null, at: new THREE.Vector3(), d: Infinity };
  const brook = { voice: null, at: new THREE.Vector3() };

  // ---------------------------------------------------------------- the state
  let clock = 0, wait = 0, treeWait = 0, roadWait = 0, nextCar = 5, lastFlatEvent = 0, wind = 0.4;
  let windLoop = null;
  const treeSlots = Array.from({ length: TREES.slots }, () => ({ voice: null, at: new THREE.Vector3(), w: 0, trees: [], on: false }));
  const roadSlots = { main: { voice: null, at: new THREE.Vector3(), d: Infinity }, street: { voice: null, at: new THREE.Vector3(), d: Infinity } };
  let carRoads = [];
  let heard = { flats: 0, windows: 0, groups: 0 };
  const events = {};       // name -> number of ambient one-shots

  const once = (name, at, o) => {
    if (audio.voice(name, at, o)) events[name] = (events[name] ?? 0) + 1;
  };
  const stop = (o, f = FADE) => {
    o.loop?.stop(f);
    o.loop = null;
    o.loopName = '';
  };
  // the loop `name` of a flat or a window `o` at `at`, at the volume and cut-off; '' stops it
  function keepLoop(o, name, at, volume, cut, fade = FADE) {
    if (o.loopName !== name) stop(o, fade);
    if (!name) return;
    if (!o.loop) {
      o.loop = audio.voice(name, at, { loop: true, volume, cut, fade, rate: 0.96 + 0.08 * hash(o.key ?? '', name) });
      o.loopName = o.loop ? name : '';
    } else o.loop.set(volume, cut, 1);
  }

  // ---------------------------------------------------------------- each tick
  function updateFlats(t, day) {
    const cam = camera.position;
    const inFlat = flatAt(cam), hall = inFlat ? '' : hallAt(cam);
    const inside = audio.indoors(cam);
    const evening = t >= WINDOW.from || t < WINDOW.to;
    const feet = cam.y - 1.6;
    heard = { flats: 0, windows: 0, groups: heard.groups };
    for (const f of flatList) {
      if (f.door && f.door.angle !== 0) f.hush = clock + HUSH;
      if (f === inFlat) f.hush = clock + HUSH;
    }
    // behind the flat doors: the doors of the stair hall of the ears, or the flats next to the flat of the ears
    const near = [];
    for (const f of doorFlats) {
      const d = f.at.distanceTo(cam);
      let way = null;
      if (inside && d < FLAT_RANGE && f !== inFlat) {
        const floors = Math.round(Math.abs(f.floor - feet) / STOREY);
        if (inFlat) way = floors === 0 && d < 9 ? FLAT_HEAR.wall : null;
        else if (hall && f.hall === hall) way = [FLAT_HEAR.same, FLAT_HEAR.one, FLAT_HEAR.two][floors] ?? null;
      }
      const m = way && f.hush < clock ? mood(f, t, day) : null;
      if (m) near.push([f, m, way, f.at, way[1] / (1 + d / 3)]);
      else stop(f, f.hush >= clock ? HUSH_FADE : FADE);
    }
    near.sort((a, b) => b[4] - a[4]);
    near.forEach(([f, m, way], k) => keepLoop(f, k < FLAT_LOOPS ? m.loop : '', f.at, way[1], way[0]));
    // through the windows of the lit rooms, from the yard in the evening
    const lit = [];
    if (!inside && evening) {
      for (const w of windows) {
        if (!w.lamp.lit || !w.flat || w.flat.hush >= clock) continue;
        const d = w.at.distanceTo(cam);
        if (d < WINDOW.range) lit.push([d, w]);
      }
      lit.sort((a, b) => a[0] - b[0]);
    }
    const chosen = new Set(lit.slice(0, WINDOW.count).map((e) => e[1]));
    for (const w of windows) {
      const m = chosen.has(w) ? mood(w.flat, t, day) : null;
      if (!m) {
        stop(w);
        continue;
      }
      keepLoop(w, m.loop === 'flat_tv_loop' || m.loop === 'flat_music_loop' ? m.loop : '', w.at, WINDOW.volume, WINDOW.cut);
      near.push([w.flat, { ...m, kitchen: m.kitchen || w.kitchen }, [WINDOW.cut, WINDOW.volume], w.at]);
      heard.windows++;
    }
    heard.flats = near.length - heard.windows;
    // the events: talk, dishes, a dog... of the flats that the ears hear, one at a time
    if (!near.length || clock - lastFlatEvent < 0.7) return;
    for (const [f, m, way, at] of near) {
      const rate = m.late ? PER_MINUTE.late : PER_MINUTE.day;
      if (Math.random() > rate / 60 * TICK) continue;
      const list = FLAT_EVENTS.filter(([, , ok]) => ok(f, m, t));
      once(pick(list, Math.random()), at, { volume: way[1], cut: way[0], rate: 0.95 + 0.1 * Math.random() });
      lastFlatEvent = clock;
      return;
    }
  }

  // the densest groups of trees round the ears (cells of TREES.cell m), each second
  function updateTrees() {
    const cam = camera.position;
    const cells = new Map();
    const add = (x, y, z, w) => {
      const k = `${Math.floor(x / TREES.cell)},${Math.floor(z / TREES.cell)}`;
      let c = cells.get(k);
      if (!c) cells.set(k, c = { x: 0, y: 0, z: 0, w: 0, trees: [] });
      c.x += x * w; c.y += y * w; c.z += z * w; c.w += w;
      if (c.trees.length < 8) c.trees.push([x, y, z]);
    };
    trees.near(cam.x, cam.z, TREES.range, (t) => add(t.x, t.y, t.z, 1));
    for (const p of willows) if ((p.x - cam.x) ** 2 + (p.z - cam.z) ** 2 < TREES.range ** 2) add(p.x, p.y - 8, p.z, 0.25);
    const groups = [];
    for (const c of cells.values()) {
      if (c.w < TREES.min) continue;
      c.x /= c.w; c.y /= c.w; c.z /= c.w;
      const d = Math.hypot(c.x - cam.x, c.z - cam.z);
      groups.push([c.w / (1 + d / 25), c]);
    }
    groups.sort((a, b) => b[0] - a[0]);
    const top = groups.slice(0, TREES.slots).map((g) => g[1]);
    // each group keeps the slot that was nearest to it: the loops glide, they do not jump
    const free = [...treeSlots];
    for (const s of treeSlots) s.on = false;
    for (const c of top) {
      let best = null, bd = Infinity;
      for (const s of free) {
        const d = s.voice ? s.at.distanceToSquared(_p.set(c.x, c.y, c.z)) : 1e12;
        if (d < bd) { bd = d; best = s; }
      }
      free.splice(free.indexOf(best), 1);
      best.on = true;
      best.w = c.w;
      best.trees = c.trees;
      best.at.set(c.x, c.y + 5, c.z);
    }
    const level = (s) => wind * Math.min(1, s.w / TREES.full);
    for (const s of treeSlots) {
      if (!s.on) {
        s.voice?.stop(3);
        s.voice = null;
        continue;
      }
      if (!s.voice) s.voice = audio.voice('wind_trees_loop', s.at, { loop: true, volume: level(s), fade: 3, outdoor: true, rate: 0.9 + 0.2 * Math.random() });
      else {
        s.voice.move(s.at, 2);
        s.voice.set(level(s), 20000, 2);
      }
    }
    heard.groups = top.length;
  }

  // the nearest point of each kind of road and the roads for single cars, each second
  function updateRoads(level) {
    const cam = camera.position;
    for (const s of Object.values(roadSlots)) s.d = Infinity;
    carRoads = [];
    for (const r of roads) {
      const [x0, z0, x1, z1, , cls] = r;
      const dx = x1 - x0, dz = z1 - z0, l2 = dx * dx + dz * dz || 1;
      const u = THREE.MathUtils.clamp(((cam.x - x0) * dx + (cam.z - z0) * dz) / l2, 0, 1);
      const px = x0 + u * dx, pz = z0 + u * dz, d = Math.hypot(px - cam.x, pz - cam.z);
      const s = roadSlots[cls];
      if (d < s.d) { s.d = d; s.at.set(px, 1, pz); }
      if (d > CAR.near && d < CAR.far && l2 > 400) carRoads.push(r);
    }
    for (const [cls, s] of Object.entries(roadSlots)) {
      // near a road its far hum gives way to the single cars
      const v = level * TRAFFIC[cls] * smooth(20, 90, s.d);
      if (v < 0.01) {
        s.voice?.stop(3);
        s.voice = null;
      } else if (!s.voice) s.voice = audio.voice('traffic_far_loop', s.at, { loop: true, volume: v, fade: 4, outdoor: true });
      else {
        s.voice.move(s.at, 3);
        s.voice.set(v, 20000, 3);
      }
    }
  }

  // the nearest point of a shore, each second; over the water the waves are right below the ears
  function updateShore() {
    const { x, z } = camera.position;
    let waves = 0;
    shore.d = SHORE.range;
    for (const { ring, level, waves: w, x0, z0, x1, z1 } of shores) {
      if (x < x0 - shore.d || x > x1 + shore.d || z < z0 - shore.d || z > z1 + shore.d) continue;
      let inside = false;
      for (let i = 0, j = ring.length - 2; i < ring.length; j = i, i += 2) {
        const ax = ring[j], az = ring[j + 1], dx = ring[i] - ax, dz = ring[i + 1] - az;
        if ((az > z) !== (az + dz > z) && x < ax + (z - az) / dz * dx) inside = !inside;
        const u = THREE.MathUtils.clamp(((x - ax) * dx + (z - az) * dz) / (dx * dx + dz * dz || 1), 0, 1);
        const d = Math.hypot(ax + u * dx - x, az + u * dz - z);
        if (d >= shore.d) continue;
        shore.d = d;
        shore.at.set(ax + u * dx, level, az + u * dz);
        waves = w;
      }
      if (!inside) continue;
      shore.d = 0;
      shore.at.set(x, level, z);
      waves = w;
      break;
    }
    const v = waves * (0.4 + 0.6 * wind);
    if (!waves) {
      shore.voice?.stop(3);
      shore.voice = null;
    } else if (!shore.voice) shore.voice = audio.voice('shore_loop', shore.at, { loop: true, volume: v, fade: 3, outdoor: true });
    else {
      shore.voice.move(shore.at, 1);
      shore.voice.set(v, 20000, 2);
    }
  }

  // the nearest running water, each second
  function updateStream() {
    const s = stream(camera.position.x, camera.position.z, STREAM.range), v = s && s.kind !== 'ditch' ? Math.min(1, s.v / STREAM.full) : 0;
    if (v < 0.15) {
      brook.voice?.stop(3);
      brook.voice = null;
      return;
    }
    brook.at.set(s.x, s.y, s.z);
    if (!brook.voice) brook.voice = audio.voice('stream_loop', brook.at, { loop: true, volume: v, fade: 3, outdoor: true });
    else {
      brook.voice.move(brook.at, 1);
      brook.voice.set(v, 20000, 2);
    }
  }

  function car(level) {
    if (!carRoads.length) return;
    const [x0, z0, x1, z1, w] = carRoads[Math.floor(Math.random() * carRoads.length)];
    const len = Math.hypot(x1 - x0, z1 - z0), u = Math.random();
    _p.set(x0 + (x1 - x0) * u, 0.8, z0 + (z1 - z0) * u);
    const dir = _q.set((x1 - x0) / len, 0, (z1 - z0) / len).multiplyScalar(Math.random() < 0.5 ? -1 : 1);
    const run = CAR.speed * 5 / 2;      // a take of about 5 s: half before the point, half after it
    const a = _p.clone().addScaledVector(dir, -run), b = _p.clone().addScaledVector(dir, run);
    once('car_pass', a, { to: b, outdoor: true, volume: Math.min(1, 0.5 + level) * Math.min(1, w * 2), rate: 0.9 + 0.2 * Math.random() });
  }

  // a call at a random point round the ears, `r0`..`r1` m away, `up` m above the ears
  function far(name, r0, r1, up) {
    const a = Math.random() * Math.PI * 2, r = r0 + (r1 - r0) * Math.random();
    const cam = camera.position;
    once(name, _p.set(cam.x + Math.cos(a) * r, cam.y + up, cam.z + Math.sin(a) * r), { outdoor: true, rate: 0.93 + 0.14 * Math.random() });
  }

  function birds(env, t) {
    const dayF = smooth(0.2, 0.7, env.day) * (1 - 0.85 * Math.min(1, env.rain));
    const night = env.day < 0.1 && (t > 18 || t < 6);
    const p = (perMinute) => Math.random() < perMinute / 60 * TICK;
    for (const s of treeSlots) {
      if (!s.on || !s.trees.length) continue;
      const full = Math.min(1, s.w / TREES.full);
      const [x, y, z] = s.trees[Math.floor(Math.random() * s.trees.length)];
      _q.set(x + (Math.random() - 0.5) * 4, y + 4 + 5 * Math.random(), z + (Math.random() - 0.5) * 4);
      if (dayF > 0 && p(BIRDS.rate * full * dayF)) once(pick(BIRD_KINDS, Math.random()), _q, { outdoor: true, rate: 0.93 + 0.14 * Math.random() });
      if (night && p(BIRDS.owl * full / TREES.slots)) once('owl', _q, { outdoor: true });
    }
    if (dayF > 0 && p(BIRDS.far * dayF)) far(Math.random() < 0.6 ? 'bird_crow' : 'bird_jackdaw', 60, 250, 15);
    if ((t > 19 || t < 6.5) && p(DOGS.rate)) far('dog_far', DOGS.near, DOGS.far, 0);
  }

  return {
    /** Call it in each frame with the state of autumn.js (`abs` hours, `day`, `rain`, `weather`). */
    update(dt, env) {
      clock += dt;
      wait -= dt;
      if (wait > 0) return;
      wait = TICK;
      const t = ((env.abs % 24) + 24) % 24, day = Math.floor((env.abs - 4) / 24);
      wind += ((WIND[env.weather] ?? 0.4) - wind) * 0.02;
      const high = THREE.MathUtils.clamp((camera.position.y - 2) / 25, 0, 1);
      const windVolume = wind * (0.35 + 0.65 * high);
      if (!windLoop) windLoop = audio.voice('wind_loop', null, { loop: true, volume: windVolume, fade: 3, outdoor: true });
      else windLoop.set(windVolume, 20000, 2);
      const level = TRAFFIC_HOURS[Math.floor(t)];
      if ((treeWait -= TICK) <= 0) {
        treeWait = 1;
        updateTrees();
      }
      if ((roadWait -= TICK) <= 0) {
        roadWait = 1;
        updateRoads(level);
        updateShore();
        updateStream();
      }
      if ((nextCar -= TICK) <= 0) {
        nextCar = -Math.log(1 - Math.random()) * CAR.every / Math.max(0.05, level);
        car(level);
      }
      birds(env, t);
      updateFlats(t, day);
    },
    /** For tests: the flats, the doors and windows found, what the ears hear now, the one-shots played. */
    state: () => ({
      flats: flatList.length, doors: doorFlats.length, halls: doorFlats.filter((f) => f.hall).length, windows: windows.length, willows: willows.length, roads: roads.length,
      heard: { ...heard, loops: flatList.filter((f) => f.loop).map((f) => [f.key, f.loopName]), windowLoops: windows.filter((w) => w.loop).length },
      hushed: flatList.filter((f) => f.hush >= clock).map((f) => f.key),
      road: Object.fromEntries(Object.entries(roadSlots).map(([k, s]) => [k, Math.round(s.d)])), shore: Math.round(shore.d), waves: !!shore.voice, stream: !!brook.voice, wind: +wind.toFixed(2), events: { ...events },
    }),
    /** For tests: the flat `key` (`<house>:<flat ID>`): its door, the point of its sounds, its mood at hour `t`. */
    flat(key, t = 20, day = 0) {
      const f = flats.get(key);
      return f && { door: f.door ? doors.indexOf(f.door) : -1, hall: f.hall ?? '', at: f.at?.toArray(), mood: mood(f, t, day), hush: f.hush - clock, loop: f.loopName };
    },
  };
}
