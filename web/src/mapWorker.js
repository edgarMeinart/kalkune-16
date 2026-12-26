// Draws the ground of the world map (worldMap.js) off the main thread, as square tiles of a pyramid: soft relief, fields,
// woods, water, roads, railways, houses with their shadows, the fence and the fog outside it. All that has a constant
// size on the screen (names, icons, the player) is drawn by worldMap.js.
// In: { op: 'init', reliefUrl, townUrl, coverUrl, houses, pond, park, trees }, { op: 'tile', key, L, i, k, n, ratio }.
// Out: { op: 'ready', places, spots, streets, waters, fence }, { op: 'tile', key, bitmap } or { op: 'error', error }.
// Tile (L, i, k) has n px and 2^L px for a metre; its corner is the game point (i, k) * n / 2^L. `ratio` = device
// px of a CSS px. The axes are those of the minimap: game +x to the right, +z down. The light comes from the top left.

const PAD = 512;                                 // m: the relief goes on so far outside its data, under the fog
const FOG_CELL = 16, FOG_M = 460;                // m of a pixel of the fog; from the fence to the full fog
const FOG = [13, 19, 15];
const CANOPY = 128;                              // m: the square of the repeated tree crowns
// height (m) -> colour, linear between the stops: cool river flats, warm hills
const TINT = [[88, [49, 63, 54]], [96, [57, 71, 55]], [108, [74, 81, 58]], [122, [91, 91, 64]], [147, [114, 106, 77]]];
const FIELDS = ['rgba(186,158,92,.23)', 'rgba(128,138,74,.2)', 'rgba(86,66,46,.36)', 'rgba(206,186,120,.18)', 'rgba(104,118,66,.22)', 'rgba(150,120,72,.24)'];
const PLAIN = { home: 'rgba(222,204,164,.075)', work: 'rgba(196,196,186,.1)', meadow: 'rgba(150,168,96,.1)', orchard: 'rgba(120,150,80,.14)' };
// class -> [colour, casing, dash (CSS px), CSS px a metre from which it shows, smallest widths (CSS px) at < 0.35, < 0.9, above]
const ROADS = {
  path: ['rgba(196,184,140,.62)', null, [2.5, 2.5], 0.95, [0, 0, 0.9]],
  track: ['rgba(188,166,112,.75)', null, [6, 3], 0.32, [0, 0.7, 1.1]],
  service: ['#87846f', '#191f18', null, 0.32, [0, 0.8, 1.4]],
  street: ['#b5ad92', '#171d16', null, 0, [0.75, 1.3, 2.2]],
  main: ['#dcb975', '#14180f', null, 0, [1.9, 2.8, 3.8]],
};
// type of town_meta.json -> the two sides of the roof (the lit one first)
const ROOFS = { a: ['#b9b39c', '#a9a38c'], h: ['#a49c84', '#837b67'], s: ['#827c69', '#6b6655'], g: ['#7d7b6e', '#706e62'], i: ['#8c8f86', '#7e8179'], p: ['#c2b48e', '#a89b78'] };
const ACCENT = ['#f0e4c0', '#d9cba2'];

let relief = null;          // { colour, shade: canvases, x, z, w, h (m) }
let fog = null;             // { canvas, x, z, w, h (m) }
let F = null;               // the features, in metres
let fence = null;

const random = (seed) => () => { seed = (seed + 0x6d2b79f5) | 0; let t = Math.imul(seed ^ (seed >>> 15), 1 | seed); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
const smooth = (t) => { t = Math.min(1, Math.max(0, t)); return t * t * (3 - 2 * t); };

/** A flat line or ring with its box, in metres; `unit` = metres of one number. */
function shape(p, unit = 0.1) {
  const q = new Float32Array(p.length);
  let x0 = Infinity, z0 = Infinity, x1 = -Infinity, z1 = -Infinity;
  for (let i = 0; i < p.length; i += 2) {
    const x = q[i] = p[i] * unit, z = q[i + 1] = p[i + 1] * unit;
    x0 = Math.min(x0, x); x1 = Math.max(x1, x); z0 = Math.min(z0, z); z1 = Math.max(z1, z);
  }
  return { p: q, b: [x0, z0, x1, z1] };
}
const area = (p) => { let a = 0; for (let i = 0, j = p.length - 2; i < p.length; j = i, i += 2) a += p[j] * p[i + 1] - p[i] * p[j + 1]; return a / 2; };
/** The direction of the longest edge of a ring. */
function grain(p) {
  let best = 0, angle = 0;
  for (let i = 0, j = p.length - 2; i < p.length; j = i, i += 2) {
    const d = Math.hypot(p[i] - p[j], p[i + 1] - p[j + 1]);
    if (d > best) { best = d; angle = Math.atan2(p[i + 1] - p[j + 1], p[i] - p[j]); }
  }
  return angle;
}
function inside(p, x, z) {
  let hit = false;
  for (let i = 0, j = p.length - 2; i < p.length; j = i, i += 2) {
    if ((p[i + 1] > z) !== (p[j + 1] > z) && x < p[i] + (z - p[i + 1]) / (p[j + 1] - p[i + 1]) * (p[j] - p[i])) hit = !hit;
  }
  return hit;
}
/** The distance of (x, z) to the line of a ring. */
function edge(p, x, z) {
  let best = Infinity;
  for (let i = 0, j = p.length - 2; i < p.length; j = i, i += 2) {
    const dx = p[i] - p[j], dz = p[i + 1] - p[j + 1], t = Math.min(1, Math.max(0, ((x - p[j]) * dx + (z - p[j + 1]) * dz) / (dx * dx + dz * dz || 1)));
    best = Math.min(best, Math.hypot(x - p[j] - t * dx, z - p[j + 1] - t * dz));
  }
  return best;
}

/** Smooth value noise, -1..1, `cell` = its size. */
const lattice = Float32Array.from({ length: 65536 }, random(7));
function noise(x, z, cell) {
  x /= cell; z /= cell;
  const i = Math.floor(x), k = Math.floor(z), u = smooth(x - i), v = smooth(z - k);
  const at = (a, b) => lattice[((b & 255) << 8) | (a & 255)];
  const top = at(i, k) + (at(i + 1, k) - at(i, k)) * u, low = at(i, k + 1) + (at(i + 1, k + 1) - at(i, k + 1)) * u;
  return 2 * (top + (low - top) * v) - 1;
}

// ---------------------------------------------------------------- the pictures of the whole territory
/** The ground colour by height, and the light of the slopes as black and white with alpha (it lies over the fields and the woods). */
function reliefImages({ x0, z0, cell, nx, nz, h }) {
  // the scan has 8 m and rough forest floors: one blur, then a cubic curve between the nodes to 4 m
  const soft = new Float32Array(nx * nz);
  for (let k = 0; k < nz; k++) {
    for (let j = 0; j < nx; j++) {
      let sum = 0, n = 0;
      for (let b = -1; b <= 1; b++) for (let a = -1; a <= 1; a++) {
        const w = (2 - Math.abs(a)) * (2 - Math.abs(b));
        sum += w * h[Math.min(nz - 1, Math.max(0, k + b)) * nx + Math.min(nx - 1, Math.max(0, j + a))]; n += w;
      }
      soft[k * nx + j] = sum / n / 10;
    }
  }
  const step = cell / 2, pad = PAD / step, W = 2 * nx + 2 * pad, H = 2 * nz + 2 * pad;
  const spline = (a, b, c, d) => (-a + 9 * b + 9 * c - d) / 16;
  const node = (j, k) => soft[Math.min(nz - 1, Math.max(0, k)) * nx + Math.min(nx - 1, Math.max(0, j))];
  const fine = new Float32Array(W * H);
  const row = (j2, k) => { const j = j2 >> 1; return j2 & 1 ? spline(node(j - 1, k), node(j, k), node(j + 1, k), node(j + 2, k)) : node(j, k); };
  for (let k2 = 0; k2 < H; k2 += 2) for (let j2 = 0; j2 < W; j2++) fine[k2 * W + j2] = row(j2 - pad, (k2 - pad) >> 1);
  for (let k2 = 1; k2 < H; k2 += 2) {
    const a = Math.max(0, k2 - 3) * W, b = (k2 - 1) * W, c = Math.min(H - 2, k2 + 1) * W, d = Math.min(H - 2, k2 + 3) * W;
    for (let j2 = 0; j2 < W; j2++) fine[k2 * W + j2] = spline(fine[a + j2], fine[b + j2], fine[c + j2], fine[d + j2]);
  }
  const make = () => { const canvas = new OffscreenCanvas(W, H), g = canvas.getContext('2d'); return { canvas, g, img: g.createImageData(W, H) }; };
  const colour = make(), shade = make(), cp = colour.img.data, sp = shade.img.data;
  for (let k = 0, i = 0; k < H; k++) {
    const up = Math.max(0, k - 1) * W, down = Math.min(H - 1, k + 1) * W;
    for (let j = 0; j < W; j++, i++) {
      const m = fine[i], x = x0 - PAD + j * step, z = z0 - PAD + k * step;
      let s = 1;
      while (s < TINT.length - 1 && m > TINT[s][0]) s++;
      const [ha, a] = TINT[s - 1], [hb, b] = TINT[s], t = Math.min(1, Math.max(0, (m - ha) / (hb - ha)));
      const blot = 1 + 0.07 * noise(x, z, 210) + 0.05 * noise(x + 999, z, 57);
      for (let c = 0; c < 3; c++) cp[4 * i + c] = (a[c] + (b[c] - a[c]) * t) * blot;
      cp[4 * i + 3] = 255;
      // slopes 5 times steeper than they are, the light from the top left
      const sx = 5 * (fine[k * W + Math.min(W - 1, j + 1)] - fine[k * W + Math.max(0, j - 1)]) / (2 * step), sz = 5 * (fine[down + j] - fine[up + j]) / (2 * step);
      const light = (0.5 * sx + 0.5 * sz + Math.SQRT1_2) / Math.hypot(sx, sz, 1) / Math.SQRT1_2 - 1;
      const v = light > 0 ? 255 : 0;
      sp[4 * i] = v; sp[4 * i + 1] = v ? 246 : 0; sp[4 * i + 2] = v ? 214 : 0;
      sp[4 * i + 3] = 255 * (light > 0 ? Math.min(0.17, 0.34 * light) : Math.min(0.5, -0.68 * light));
    }
  }
  for (const m of [colour, shade]) m.g.putImageData(m.img, 0, 0);
  // the picture of a node is a pixel round it
  return { colour: colour.canvas, shade: shade.canvas, x: x0 - PAD - step / 2, z: z0 - PAD - step / 2, w: W * step, h: H * step };
}

/** The fog outside the fence: thin at the fence, full at FOG_M, with soft clouds. */
function fogImage(ring) {
  const x = relief.x - 32, z = relief.z - 32, W = Math.ceil((relief.w + 64) / FOG_CELL), H = Math.ceil((relief.h + 64) / FOG_CELL);
  const canvas = new OffscreenCanvas(W, H), g = canvas.getContext('2d'), img = g.createImageData(W, H), px = img.data;
  for (let k = 0, i = 0; k < H; k++) {
    for (let j = 0; j < W; j++, i += 4) {
      const gx = x + (j + 0.5) * FOG_CELL, gz = z + (k + 0.5) * FOG_CELL;
      const cloud = 0.6 * noise(gx, gz, 330) + 0.4 * noise(gx, gz + 555, 120);
      const d = inside(ring, gx, gz) ? 0 : edge(ring, gx, gz);
      px[i] = FOG[0] + 5 * cloud; px[i + 1] = FOG[1] + 6 * cloud; px[i + 2] = FOG[2] + 5 * cloud;
      px[i + 3] = 255 * smooth((d * (1 + 0.45 * cloud)) / FOG_M);
    }
  }
  g.putImageData(img, 0, 0);
  return { canvas, x, z, w: W * FOG_CELL, h: H * FOG_CELL };
}

// ---------------------------------------------------------------- patterns
const LEAVES = ['#3b4f30', '#33472d', '#44562f', '#4d5a31', '#2f432c', '#625c2f', '#6d572b', '#46512e'];
/** One crown from above: the shadow to the lower right, the lit side to the upper left. */
function crown(g, x, z, r, colour, fine) {
  g.fillStyle = 'rgba(6,12,8,.34)';
  g.beginPath(); g.arc(x + 0.34 * r, z + 0.38 * r, r, 0, 7); g.fill();
  g.fillStyle = colour;
  g.beginPath(); g.arc(x, z, r, 0, 7); g.fill();
  if (!fine) return;
  // boughs round the crown, the light on those at the upper left
  const turn = x * 1.7 + z * 2.3;
  g.beginPath();
  for (let i = 0; i < 6; i++) { const a = turn + i * 1.047, bx = x + 0.72 * r * Math.cos(a), bz = z + 0.72 * r * Math.sin(a); g.moveTo(bx + 0.42 * r, bz); g.arc(bx, bz, 0.42 * r, 0, 7); }
  g.fill();
  g.fillStyle = 'rgba(222,208,130,.09)';
  g.beginPath();
  for (const [a, d, q] of [[turn, 0.1, 0.6], [3.9, 0.45, 0.42], [3.1, 0.62, 0.26], [4.7, 0.6, 0.28]]) { const bx = x + d * r * Math.cos(a), bz = z + d * r * Math.sin(a); g.moveTo(bx + q * r, bz); g.arc(bx, bz, q * r, 0, 7); }
  g.fill();
}
/** The crowns on the edge of a wood: its outline is no straight cut. */
function edgeCrowns(g, p, seen, fine) {
  for (let i = 0, j = p.length - 2, n = 0; i < p.length; j = i, i += 2) {
    const dx = p[i] - p[j], dz = p[i + 1] - p[j + 1], steps = Math.max(1, Math.round(Math.hypot(dx, dz) / 4.6));
    for (let t = 0; t < steps; t++, n++) {
      const v = lattice[(n * 7 + i * 13) & 65535], x = p[j] + dx * t / steps + 2.4 * (v - 0.5), z = p[j + 1] + dz * t / steps + 2.4 * (lattice[(n * 5 + i) & 65535] - 0.5);
      if (seen(x, z)) crown(g, x, z, 2.1 + 1.8 * v, LEAVES[Math.floor(v * 97) % LEAVES.length], fine);
    }
  }
}
const patterns = new Map();
/** The crowns of a wood (`dense`) or of scrub, repeated each CANOPY m; the pattern is in metres. */
function canopy(g, dense, scale) {
  const px = Math.min(1024, CANOPY * scale), key = `${dense}|${px}`;
  let c = patterns.get(key);
  if (!c) {
    c = new OffscreenCanvas(px, px);
    const q = c.getContext('2d'), rnd = random(dense ? 11 : 23), gap = dense ? 5.4 : 8.2, n = Math.floor(CANOPY / gap);
    q.scale(px / CANOPY, px / CANOPY);
    const list = Array.from({ length: n * n }, (_, i) => [((i % n) + 0.15 + 0.7 * rnd()) * gap, (Math.floor(i / n) + 0.15 + 0.7 * rnd()) * gap, dense ? 2.7 + 2 * rnd() : 1.3 + 1.6 * rnd(), LEAVES[Math.floor(rnd() * LEAVES.length)], rnd()]);
    for (const [x, z, r, colour, order] of list.sort((a, b) => a[4] - b[4])) {
      if (!dense && order < 0.25) continue;
      for (const ox of [-CANOPY, 0, CANOPY]) for (const oz of [-CANOPY, 0, CANOPY]) {
        if (x + ox > -9 && x + ox < CANOPY + 9 && z + oz > -9 && z + oz < CANOPY + 9) crown(q, x + ox, z + oz, r, colour, px >= 256);
      }
    }
    patterns.set(key, c);
  }
  const p = g.createPattern(c, 'repeat');
  p.setTransform(new DOMMatrix().scale(CANOPY / px));
  return p;
}
/** The furrows of a field: a dark stripe each `gap` m in the direction `angle`. */
function furrows(g, gap, angle) {
  let c = patterns.get('furrow');
  if (!c) {
    c = new OffscreenCanvas(4, 32);
    const q = c.getContext('2d'), grad = q.createLinearGradient(0, 0, 0, 32);
    for (const [t, a] of [[0, 0], [0.3, 0], [0.55, 0.2], [0.8, 0], [1, 0]]) grad.addColorStop(t, `rgba(14,14,6,${a})`);
    q.fillStyle = grad;
    q.fillRect(0, 0, 4, 32);
    patterns.set('furrow', c);
  }
  const p = g.createPattern(c, 'repeat');
  p.setTransform(new DOMMatrix().rotate(angle * 180 / Math.PI).scale(gap / 32));
  return p;
}
/** A fine paper grain in tile pixels: it repeats each 256 px, half a tile. */
function paper(g) {
  let c = patterns.get('paper');
  if (!c) {
    c = new OffscreenCanvas(256, 256);
    const q = c.getContext('2d'), img = q.createImageData(256, 256), rnd = random(3);
    for (let i = 0; i < img.data.length; i += 4) { const v = rnd(); img.data.fill(v > 0.5 ? 255 : 0, i, i + 3); img.data[i + 3] = 13 * Math.abs(2 * v - 1); }
    q.putImageData(img, 0, 0);
    patterns.set('paper', c);
  }
  return g.createPattern(c, 'repeat');
}

// ---------------------------------------------------------------- the houses
/** The part of a ring on the side `s` of the line through its middle along `angle` (a gable roof has two sides). */
function half(p, angle, s) {
  const nx = -Math.sin(angle) * s, nz = Math.cos(angle) * s, out = [];
  let cx = 0, cz = 0;
  for (let i = 0; i < p.length; i += 2) { cx += p[i]; cz += p[i + 1]; }
  cx /= p.length / 2; cz /= p.length / 2;
  for (let i = 0, j = p.length - 2; i < p.length; j = i, i += 2) {
    const a = (p[j] - cx) * nx + (p[j + 1] - cz) * nz, b = (p[i] - cx) * nx + (p[i + 1] - cz) * nz;
    if ((a < 0) !== (b < 0)) { const t = a / (a - b); out.push(p[j] + t * (p[i] - p[j]), p[j + 1] + t * (p[i + 1] - p[j + 1])); }
    if (b >= 0) out.push(p[i], p[i + 1]);
  }
  return out;
}
function house(p, b, type, height) {
  const q = area(p) < 0 ? p : Float32Array.from({ length: p.length }, (_, i) => p[p.length - 2 - (i & ~1) + (i & 1)]);
  return { p: q, b, type, height, sides: null };
}
/** The dark side of the roof. */
function darkSide(h) {
  if (!h.sides) {
    const a = grain(h.p), s = -Math.sin(a) + Math.cos(a) > 0 ? 1 : -1;      // the side that looks to the lower right
    h.sides = half(h.p, a, s);
  }
  return h.sides;
}
const trace = (g, p, dx = 0, dz = 0) => {
  for (let i = 0; i < p.length; i += 2) g[i ? 'lineTo' : 'moveTo'](p[i] + dx, p[i + 1] + dz);
};
const ring = (g, p, dx, dz) => { trace(g, p, dx, dz); g.closePath(); };
/** The area that a ring sweeps on the way (dx, dz): all parts turn the same way, so one fill has no gaps. */
function sweep(g, p, dx, dz) {
  ring(g, p);
  ring(g, p, dx, dz);
  for (let i = 0, j = p.length - 2; i < p.length; j = i, i += 2) {
    const ax = p[j], az = p[j + 1], bx = p[i], bz = p[i + 1], turn = (bx - ax) * dz - (bz - az) * dx;
    g.moveTo(ax, az);
    if (turn < 0) { g.lineTo(bx, bz); g.lineTo(bx + dx, bz + dz); g.lineTo(ax + dx, az + dz); }
    else { g.lineTo(ax + dx, az + dz); g.lineTo(bx + dx, bz + dz); g.lineTo(bx, bz); }
    g.closePath();
  }
}

// ---------------------------------------------------------------- init
async function fetched(url) {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`${url}: ${res.status}`);
  return res;
}

/** Where the name of a street stands: the middle of each long piece, with its direction. */
function streetNames(list) {
  const out = [];
  for (const [name, cls, pts] of list) {
    const { p } = shape(pts), at = [0];
    for (let i = 2; i < p.length; i += 2) at.push(at.at(-1) + Math.hypot(p[i] - p[i - 2], p[i + 1] - p[i - 1]));
    const len = at.at(-1), n = Math.max(1, Math.round(len / 420));
    const point = (d) => {
      let i = 1;
      while (i < at.length - 1 && at[i] < d) i++;
      const t = Math.min(1, Math.max(0, (d - at[i - 1]) / (at[i] - at[i - 1] || 1)));
      return [p[2 * i - 2] + t * (p[2 * i] - p[2 * i - 2]), p[2 * i - 1] + t * (p[2 * i + 1] - p[2 * i - 1])];
    };
    for (let i = 0; i < n; i++) {
      const mid = (i + 0.5) * len / n, reach = Math.min(45, len / n / 2), [ax, az] = point(mid - reach), [bx, bz] = point(mid + reach), [x, z] = point(mid);
      let angle = Math.atan2(bz - az, bx - ax);
      if (Math.abs(angle) > Math.PI / 2) angle -= Math.sign(angle) * Math.PI;      // not upside down
      if (Math.hypot((ax + bx) / 2 - x, (az + bz) / 2 - z) < 6) out.push({ name, main: cls === 'main', x, z, angle, len: len / n });
    }
  }
  return out.sort((a, b) => b.main - a.main || b.len - a.len);
}

/** The widest place of a named water inside the fence. */
function waterName(name, rings) {
  let best = null;
  for (const { p, b } of rings) {
    const step = Math.max(12, Math.min(b[2] - b[0], b[3] - b[1]) / 14);
    for (let z = b[1]; z < b[3]; z += step) for (let x = b[0]; x < b[2]; x += step) {
      if (!inside(p, x, z) || !inside(fence, x, z)) continue;
      const room = Math.min(edge(p, x, z), edge(fence, x, z));
      if (!best || room > best.room) best = { name, x, z, room };
    }
  }
  return best;
}

async function init(msg) {
  const [bin, meta, cover] = await Promise.all([
    fetched(msg.reliefUrl).then((r) => r.arrayBuffer()), fetched(msg.townUrl).then((r) => r.json()), fetched(msg.coverUrl).then((r) => r.json()),
  ]);
  const [x0, z0, cell, nx, nz] = new Int16Array(bin, 0, 5);
  fence = Float32Array.from(meta.fence.flat());
  relief = reliefImages({ x0, z0, cell, nx, nz, h: new Int16Array(bin, 10, nx * nz) });
  fog = fogImage(fence);
  const water = meta.water.map((w) => ({ name: w.name, rings: w.rings.map((r) => shape(r)) }));
  const lines = (list) => list.map((p) => shape(p));
  F = {
    areas: Object.fromEntries(Object.entries(cover.areas).map(([cls, list]) => [cls, lines(list)])),
    streams: lines(cover.streams),
    rows: lines(cover.rows),
    water: [...water.flatMap((w) => w.rings), shape(msg.pond.flat(), 1)],
    roads: Object.keys(ROADS).map((cls) => ({ cls, list: meta.roads.filter((r) => r.cls === cls).map((r) => ({ ...shape(r.pts), w: r.w })) })),
    rails: meta.rails.map((r) => shape(r.pts)),
    houses: meta.houses.filter((h) => !h.gone).map((h) => { const s = shape(h.p); return house(s.p, s.b, h.t, h.y[1] - h.y[0]); }),
    own: msg.houses.map(({ p, height }) => { const s = shape(p, 1); return house(s.p, s.b, 'own', height); }),
    trees: msg.trees,
  };
  F.areas.forest.push(shape(msg.park.flat(), 1));
  for (const f of F.areas.field) { f.angle = grain(f.p); f.colour = FIELDS[Math.abs(Math.round(f.b[0] * 7 + f.b[1] * 13)) % FIELDS.length]; }
  postMessage({
    op: 'ready', fence: meta.fence, streets: streetNames(cover.streets),
    places: meta.places.filter((p) => inside(fence, p.x, p.z)), spots: meta.spots ?? [],
    waters: water.filter((w) => w.name).map((w) => waterName(w.name, w.rings)).filter(Boolean),
  });
}

// ---------------------------------------------------------------- one tile
function tile({ L, i, k, n: TILE, ratio }) {
  const canvas = new OffscreenCanvas(TILE, TILE), g = canvas.getContext('2d');
  const scale = 2 ** L, size = TILE / scale, vx = i * size, vz = k * size;
  const c = scale / ratio, px = ratio / scale;            // CSS px of a metre; metres of a CSS px
  const vis = ({ b }, pad = 6 * px) => !(b[2] < vx - pad || b[0] > vx + size + pad || b[3] < vz - pad || b[1] > vz + size + pad);
  const pick = (list, pad) => list.filter((f) => vis(f, pad));
  const image = ({ x, z, w, h }, im) => g.drawImage(im, x, z, w, h);

  g.fillStyle = `rgb(${FOG})`;
  g.fillRect(0, 0, TILE, TILE);
  g.setTransform(scale, 0, 0, scale, -vx * scale, -vz * scale);      // from here on: game metres
  g.imageSmoothingQuality = 'high';
  g.lineJoin = g.lineCap = 'round';
  image(relief, relief.colour);

  // the ground cover, from the plain areas to the woods
  const fillAll = (list, style, dx = 0, dz = 0) => { g.beginPath(); for (const f of list) ring(g, f.p, dx, dz); g.fillStyle = style; g.fill(); };
  for (const cls of ['home', 'work', 'meadow', 'orchard']) fillAll(pick(F.areas[cls]), PLAIN[cls]);
  for (const f of pick(F.areas.field)) {
    g.beginPath(); ring(g, f.p);
    g.fillStyle = f.colour; g.fill();
    if (c >= 0.22) { g.fillStyle = furrows(g, c < 0.9 ? 14 : c < 2.5 ? 7 : 3.5, f.angle); g.fill(); }
    g.strokeStyle = 'rgba(16,20,10,.28)'; g.lineWidth = Math.max(0.7 * px, 1.2); g.stroke();
  }
  const scrub = pick(F.areas.scrub), wood = pick(F.areas.forest, 12);
  if (scrub.length) { fillAll(scrub, 'rgba(30,48,32,.42)'); fillAll(scrub, canopy(g, false, scale)); }
  if (wood.length) {
    if (c >= 0.45) fillAll(wood, 'rgba(6,12,8,.3)', 4, 4.5);
    fillAll(wood, '#2a3d28');
    g.globalAlpha = 0.86; fillAll(wood, canopy(g, true, scale)); g.globalAlpha = 1;
    g.beginPath(); for (const f of wood) ring(g, f.p);
    if (c < 1.1) { g.strokeStyle = 'rgba(12,22,15,.5)'; g.lineWidth = Math.max(0.6 * px, 0.8); g.stroke(); }
    else for (const { p } of wood) edgeCrowns(g, p, (x, z) => x > vx - 7 && x < vx + size + 7 && z > vz - 7 && z < vz + size + 7, c >= 1.8);
  }
  image(relief, relief.shade);

  // the water: a bank, a deep fill, the light along the shore
  g.beginPath(); for (const f of pick(F.streams)) trace(g, f.p);
  g.strokeStyle = 'rgba(8,16,16,.4)'; g.lineWidth = Math.max(1.6 * px, 4); g.stroke();
  g.strokeStyle = '#35666b'; g.lineWidth = Math.max(0.8 * px, 2.2); g.stroke();
  const water = pick(F.water, 20);
  if (water.length) {
    g.beginPath(); for (const f of water) ring(g, f.p);
    g.strokeStyle = 'rgba(8,14,12,.42)'; g.lineWidth = Math.max(3.5 * px, 3); g.stroke();
    g.fillStyle = '#173943'; g.fill();
    g.save(); g.clip();
    for (const [w, a] of [[34, 0.07], [22, 0.09], [12, 0.13], [5, 0.2]]) { g.strokeStyle = `rgba(112,190,190,${a})`; g.lineWidth = Math.max(w * px, w * 0.7); g.stroke(); }
    g.restore();
    g.strokeStyle = 'rgba(150,212,204,.62)'; g.lineWidth = Math.max(0.8 * px, 0.35); g.stroke();
  }

  // the roads: all casings first, then the surfaces from the smallest class to the largest
  const band = c < 0.35 ? 0 : c < 0.9 ? 1 : 2;
  const roads = F.roads.filter(({ cls }) => c >= ROADS[cls][3]).map(({ cls, list }) => ({ cls, look: ROADS[cls], list: pick(list, 12) }));
  const strokes = (list, min, extra) => {
    const widths = new Map();
    for (const r of list) { const w = Math.max(min * px, r.w) + extra * px; widths.has(w) ? widths.get(w).push(r) : widths.set(w, [r]); }
    for (const [w, rs] of widths) { g.beginPath(); for (const r of rs) trace(g, r.p); g.lineWidth = w; g.stroke(); }
  };
  for (const { look, list } of roads) {
    if (!look[1]) continue;
    g.strokeStyle = look[1];
    g.globalAlpha = 0.35; strokes(list, look[4][band], band ? 4.6 : 2.4);      // a soft edge
    g.globalAlpha = 0.9; strokes(list, look[4][band], band ? 1.8 : 1);
    g.globalAlpha = 1;
  }
  for (const { cls, look, list } of roads) {
    g.setLineDash(look[2] ? look[2].map((d) => Math.max(d * px, d * 0.4)) : []);
    g.lineCap = look[2] ? 'butt' : 'round';
    g.strokeStyle = look[0];
    if (look[2]) { g.beginPath(); for (const r of list) trace(g, r.p); g.lineWidth = Math.max(look[4][band] * px, cls === 'track' ? 1.4 : 0.8); g.stroke(); }
    else strokes(list, look[4][band], 0);
  }
  if (c >= 2.2) {        // the middle line of the main roads
    g.setLineDash([4, 6]); g.lineCap = 'butt';
    g.strokeStyle = 'rgba(66,48,20,.5)'; g.lineWidth = Math.max(0.35, 0.8 * px);
    g.beginPath(); for (const r of roads.at(-1).list) trace(g, r.p); g.stroke();
  }
  g.setLineDash([]);

  // the railways: a dark bed, light sleepers, from near two rails
  g.beginPath(); for (const f of pick(F.rails, 8)) trace(g, f.p);
  g.lineCap = 'butt';
  g.strokeStyle = '#0e130f'; g.lineWidth = Math.max((band ? 3 : 1.8) * px, 3.2); g.stroke();
  if (band) {
    g.setLineDash(c < 2.5 ? [5 * px, 5 * px] : [0.35, 1.1]);
    g.strokeStyle = c < 2.5 ? '#a8a28b' : '#6d6552'; g.lineWidth = c < 2.5 ? 1.3 * px : 2.6; g.stroke();
    g.setLineDash([]);
    if (c >= 2.5) { g.strokeStyle = '#b9b7a8'; g.lineWidth = 1.7; g.stroke(); g.strokeStyle = '#2a2b24'; g.lineWidth = 1.35; g.stroke(); }
  }

  // single trees: the rows along the roads, the yards of the site
  g.lineCap = 'round';
  const rows = pick(F.rows, 10);
  if (c < 0.7) { g.beginPath(); for (const f of rows) trace(g, f.p); g.strokeStyle = 'rgba(34,54,38,.9)'; g.lineWidth = Math.max(1.4 * px, 6); g.stroke(); }
  else {
    for (const { p } of rows) for (let a = 2; a < p.length; a += 2) {
      const dx = p[a] - p[a - 2], dz = p[a + 1] - p[a - 1], n = Math.max(1, Math.round(Math.hypot(dx, dz) / 7));
      for (let t = 0; t < n; t++) crown(g, p[a - 2] + dx * t / n, p[a - 1] + dz * t / n, 3 + ((t * 7 + a) % 5) * 0.25, LEAVES[(t * 5 + a) % LEAVES.length], c >= 1.8);
    }
    for (let t = 0; t < F.trees.length; t += 3) {
      const x = F.trees[t], z = F.trees[t + 1], r = F.trees[t + 2];
      if (x > vx - 9 && x < vx + size + 9 && z > vz - 9 && z < vz + size + 9) crown(g, x, z, r, LEAVES[(t / 3 * 5) % LEAVES.length], c >= 1.8);
    }
  }

  // the houses: the cast shadow, the wall under the raised roof, the two sides of the roof
  const near = c >= 0.55, houses = pick(F.houses, 30), own = pick(F.own, 40), all = [...houses, ...own];
  const lift = (h) => (near ? Math.min(2.2, 0.13 * h.height) : 0);
  if (near && all.length) {
    g.beginPath(); for (const h of all) sweep(g, h.p, 0.5 * h.height, 0.55 * h.height);
    g.fillStyle = 'rgba(5,9,7,.42)'; g.fill();
    g.beginPath(); for (const h of all) sweep(g, h.p, 0, -lift(h));
    g.fillStyle = '#3b392f'; g.fill();
  }
  for (const [type, roof] of Object.entries(ROOFS)) {
    const list = houses.filter((h) => h.type === type);
    if (!list.length) continue;
    g.beginPath(); for (const h of list) ring(g, h.p, 0, -lift(h));
    g.fillStyle = near ? roof[0] : type === 's' ? '#6f6b5a' : '#98917a'; g.fill();
    if (!near) continue;
    if (c >= 1.6) { g.strokeStyle = 'rgba(24,24,16,.55)'; g.lineWidth = 0.7 * px; g.stroke(); }
    g.beginPath(); for (const h of list) ring(g, darkSide(h), 0, -lift(h));
    g.fillStyle = roof[1]; g.fill();
  }
  if (own.length) {
    if (!near) { g.beginPath(); for (const h of own) ring(g, h.p); g.strokeStyle = 'rgba(224,180,90,.4)'; g.lineWidth = 3 * px; g.stroke(); }
    g.beginPath(); for (const h of own) ring(g, h.p, 0, -lift(h));
    g.fillStyle = ACCENT[0]; g.fill();
    if (near) { g.strokeStyle = '#e0b45a'; g.lineWidth = Math.max(1.1 * px, 0.3); g.stroke(); }
    if (c >= 1.6) { g.beginPath(); for (const h of own) ring(g, darkSide(h), 0, -lift(h)); g.fillStyle = ACCENT[1]; g.globalAlpha = 0.6; g.fill(); g.globalAlpha = 1; }
  }

  // outside the fence: darker at once, then the fog
  g.beginPath();
  g.rect(vx - 9, vz - 9, size + 18, size + 18);
  ring(g, fence);
  g.fillStyle = 'rgba(11,16,13,.42)';
  g.fill('evenodd');
  image(fog, fog.canvas);
  g.beginPath();
  g.rect(vx - 9, vz - 9, size + 18, size + 18);
  g.rect(fog.x + FOG_CELL, fog.z + FOG_CELL, fog.w - 2 * FOG_CELL, fog.h - 2 * FOG_CELL);
  g.fillStyle = `rgb(${FOG})`;
  g.fill('evenodd');
  g.beginPath(); ring(g, fence);
  g.save(); g.clip();
  for (const [w, a] of [[34, 0.06], [18, 0.1], [8, 0.18]]) { g.strokeStyle = `rgba(232,72,44,${a})`; g.lineWidth = w * px; g.stroke(); }
  g.restore();
  g.strokeStyle = 'rgba(10,12,9,.7)'; g.lineWidth = Math.max(3.4 * px, 1); g.stroke();
  g.strokeStyle = '#d8492e'; g.lineWidth = Math.max(2 * px, 0.4); g.stroke();

  g.setTransform(1, 0, 0, 1, 0, 0);
  g.fillStyle = paper(g);
  g.fillRect(0, 0, TILE, TILE);
  return canvas.transferToImageBitmap();
}

let ready = null;
onmessage = async ({ data }) => {
  try {
    if (data.op === 'init') { ready = init(data); await ready; return; }
    await ready;
    const bitmap = tile(data);
    postMessage({ op: 'tile', key: data.key, bitmap }, [bitmap]);
  } catch (e) {
    postMessage({ op: 'error', error: String(e?.message ?? e) });
  }
};
