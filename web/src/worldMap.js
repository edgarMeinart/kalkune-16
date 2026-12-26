import { asset } from './assets.js';
import { label } from './binds.js';
import { el, glyph, icon, keycap } from './glyphs.js';
import { BOX16 } from './house20.js';
import { number, onLang, say, t } from './i18n.js';
import { named } from './names.js';

// The world map under key M, outside the houses, over the whole window, and the ground of the minimap. mapWorker.js draws
// the ground as tiles; this module keeps the tiles, moves the view, and draws all that has a constant size on the screen:
// names, icons, the way point, the player, the crowds. The panels round the map are DOM (`ui`, style.css `.wm`).
// Layer 1 = the terrain, layer 2 = the crowds of players on the dark terrain (nothing when there is no crowd).
// The axes are those of the minimap: game +x to the right, +z down.

const TILE = 512;                               // px of a tile (mapWorker.js)
const LEVELS = [-2, 4];                         // 2^level px of a tile for a metre
const EXTENT = [-4456, -2480, 3224, 3368];      // game metres: the ground picture with the fog round it
const KEEP = 90, KEEP_CLOSED = 24, ASKED = 4;   // tiles in the memory (1 MB each), with the map closed; tiles the worker has at a time
const FADE = 160;                               // ms: a new tile comes in
const MAX = 6, OPEN = 1.15;                     // CSS px for a metre: the nearest view, the first view
const CLICK = 6, NEAR = 20;                     // CSS px: a shorter drag is a click; the cursor is at an icon
const ARRIVED = 9;                              // m: the way point is reached
const CROWD_MIN = 3, CROWD_R = 60;              // a crowd: this many players within this distance (m) of one of them
const FONT = '\'Fira XC\', \'Roboto Condensed\', \'Arial Narrow\', system-ui, sans-serif';
const CREAM = '#f1ecdd', BRASS = '#e0b45a', DARK = '#101a13', RED = '#e0452b';
const TAU = 2 * Math.PI;

/** The points [x, z] that belong to a crowd: at least CROWD_MIN points (itself included) are within CROWD_R of the point or of a neighbour of it. */
export function crowdPoints(points) {
  const near = (p, q) => Math.hypot(p[0] - q[0], p[1] - q[1]) <= CROWD_R;
  const cores = points.filter((p) => points.reduce((n, q) => n + near(p, q), 0) >= CROWD_MIN);
  return points.filter((p) => cores.some((c) => near(p, c)));
}

// heat 0..1 -> RGBA, 256 steps
const HEAT = [[0.06, [38, 74, 190]], [0.28, [22, 170, 200]], [0.5, [70, 190, 96]], [0.74, [246, 208, 62]], [1, [232, 52, 26]]];
const heatColors = new Uint8ClampedArray(256 * 4);
for (let i = 0; i < 256; i++) {
  const a = (i / 255) ** 0.5;      // 3 players side by side are at the middle of the scale, 7 at its end
  if (a < HEAT[0][0]) continue;
  let s = 1;
  while (s < HEAT.length - 1 && a > HEAT[s][0]) s++;
  const [a0, c0] = HEAT[s - 1], [a1, c1] = HEAT[s], t = (a - a0) / (a1 - a0);
  for (let c = 0; c < 3; c++) heatColors[4 * i + c] = c0[c] + (c1[c] - c0[c]) * t;
  heatColors[4 * i + 3] = 255 * Math.min(0.85, 1.5 * (a - HEAT[0][0]));
}

const corners = ([x0, z0, x1, z1]) => [[x0, z0], [x1, z0], [x1, z1], [x0, z1]];
const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
export const metres = (d) => (d < 995 ? t('map.m', { n: Math.round(d < 100 ? d : Math.round(d / 5) * 5) }) : t('map.km', { n: number(d / 1000, 1) }));

// kind of an icon -> [pictogram, its colour, the colour of its plate, key of its name]
const KINDS = {
  shop: ['shop', '#fff6dc', '#2b6b45', 'map.dealer'],
  btr: ['btr', '#fff6dc', '#9a3322', 'map.btr'],
  car: ['car', CREAM, '#33403a', 'map.car'],
  sos: ['radio', '#fff6dc', '#d02a18', 'map.sos'],
  goal: ['check', '#1a2119', '#e8b84a', 'map.goal'],
  fog: ['skull', '#e6ecec', '#4a5357', 'map.fog'],
};

/**
 * @param {{ meta: object, k20: object, wt: object, kvartal: object, shops?: { id, x: number, z: number, name: string }[] }} o
 * k16_meta.json, the frames of house 20 and of the water tower, the quarter, the shops
 */
export function createWorldMap({ meta, k20, wt, kvartal, shops = [] }) {
  const url = (file) => new URL(asset(file), document.baseURI).href;
  const tower = Array.from({ length: 12 }, (_, i) => [wt.x + 7 * Math.cos(i * Math.PI / 6), wt.z + 7 * Math.sin(i * Math.PI / 6)]);
  const houses = [
    { label: () => '16', height: 15, rings: [corners(BOX16)] },
    { label: () => '18', height: 9, rings: meta.k18.boxes.map(corners) },
    { label: () => '20', height: 15, rings: [corners(BOX16).map(([x, z]) => k20.world(x, z))] },
    { label: () => '14', height: 9, rings: meta.k14.boxes.map(corners) },
    { label: () => '22', height: 9, rings: meta.k22.boxes.map(corners) },
    { label: () => t('place.garages'), small: true, height: 3, rings: meta.gar.rows },
    { label: () => t('map.tower'), small: true, height: 28, rings: [tower] },
    ...kvartal.parts.filter((p) => p.rects.length).map((p, i) => ({ label: () => kvartal.label(p.id), height: 9, rings: kvartal.rings[i] })),
  ];
  for (const h of houses) {
    const all = h.rings.flat();
    [h.x, h.z] = [0, 1].map((i) => (Math.min(...all.map((p) => p[i])) + Math.max(...all.map((p) => p[i]))) / 2);
  }
  // a crown for each tree of the site: [x, z, radius, ...]
  const wide = { spruce: 2.4, pine: 2.8, lilac: 1.6, briar: 0.9, wormwood: 0, pinelet: 0.8, buckthorn: 1.8, sallow: 2.2, rowan: 2.2, cherry: 2.2 };
  const trees = Float32Array.from(meta.trees.list.flatMap(([kind, x, , z, , s]) => { const r = (wide[meta.trees.kinds[kind]] ?? 3.6) * s; return r < 0.7 ? [] : [x, z, r]; }));

  let layer = 1, failed = false, places = null, way = null;
  const redraw = () => { stamp = ''; };
  let stamp = '';            // what the last picture showed: the same again needs no work

  // ---------------------------------------------------------------- the tiles
  const tiles = new Map();   // 'L,i,k' -> { bitmap, at }, the longest unused first
  const asked = new Set();
  let ratioOf = 0;           // the device pixels of the tiles
  const worker = new Worker(new URL('./mapWorker.js', import.meta.url), { type: 'module' });
  const fail = (error) => {
    if (!failed) console.error('world map', error);
    failed = true;
    redraw();
  };
  worker.onerror = (e) => fail(e.message);
  worker.onmessage = ({ data }) => {
    if (data.op === 'error') { fail(data.error); return; }
    if (data.op === 'ready') { places = data; redraw(); return; }
    if (!asked.delete(data.key)) { data.bitmap.close(); return; }      // made for another pixel ratio
    tiles.set(data.key, { bitmap: data.bitmap, at: performance.now() });
    redraw();
  };
  worker.postMessage({
    op: 'init', reliefUrl: url('town_relief.bin'), townUrl: url('town_meta.json'), coverUrl: url('town_cover.json'),
    houses: houses.flatMap((h) => h.rings.map((r) => ({ p: r.flat(), height: h.height }))), pond: meta.pond.poly, park: meta.park.poly, trees,
  });
  function ask(L, i, k) {
    const key = `${L},${i},${k}`;
    if (failed || asked.size >= ASKED || asked.has(key) || tiles.has(key)) return;
    asked.add(key);
    worker.postMessage({ op: 'tile', key, L, i, k, n: TILE, ratio: ratioOf });
  }
  function trim(keep) {
    for (const [key, t] of tiles) {
      if (tiles.size <= keep) return;
      if (key.startsWith(`${LEVELS[0]},`)) continue;      // the whole territory stays: something to show at each place
      t.bitmap.close();
      tiles.delete(key);
    }
  }
  /** The ground in a square or a window of W x H device px, `s` device px for a metre, (cx, cz) in the middle. True while a tile is missing or comes in. */
  function ground(g, W, H, cx, cz, s, ratio, now) {
    if (ratioOf !== ratio) {
      ratioOf = ratio;
      asked.clear();
      for (const t of tiles.values()) t.bitmap.close();
      tiles.clear();
    }
    const L = clamp(Math.ceil(Math.log2(s) - 0.2), ...LEVELS), size = TILE / 2 ** L;
    const range = (level, a, b, lo, hi) => { const m = TILE / 2 ** level; return [Math.floor(Math.max(a, lo) / m), Math.floor((Math.min(b, hi) - 0.01) / m)]; };
    const x0 = cx - W / 2 / s, x1 = cx + W / 2 / s, z0 = cz - H / 2 / s, z1 = cz + H / 2 / s;
    const [i0, i1] = range(L, x0, x1, EXTENT[0], EXTENT[2]), [k0, k1] = range(L, z0, z1, EXTENT[1], EXTENT[3]);
    const sx = (x) => Math.round((x - cx) * s + W / 2), sy = (z) => Math.round((z - cz) * s + H / 2);
    const missing = [];
    let busy = false;
    g.imageSmoothingEnabled = true;
    g.imageSmoothingQuality = 'medium';
    for (let k = k0; k <= k1; k++) {
      for (let i = i0; i <= i1; i++) {
        const key = `${L},${i},${k}`, t = tiles.get(key), left = sx(i * size), top = sy(k * size), w = sx((i + 1) * size) - left, h = sy((k + 1) * size) - top;
        const part = t ? Math.min(1, (now - t.at) / FADE) : 0;
        if (part < 1) {
          busy = true;
          for (let up = 1; L - up >= LEVELS[0]; up++) {
            const a = tiles.get(`${L - up},${i >> up},${k >> up}`), n = TILE / 2 ** up;
            if (!a) continue;
            g.drawImage(a.bitmap, (i - ((i >> up) << up)) * n, (k - ((k >> up) << up)) * n, n, n, left, top, w, h);
            break;
          }
        }
        if (!t) { missing.push([Math.hypot((i + 0.5) * size - cx, (k + 0.5) * size - cz), i, k]); continue; }
        tiles.delete(key);
        tiles.set(key, t);
        g.globalAlpha = part;
        g.drawImage(t.bitmap, left, top, w, h);
        g.globalAlpha = 1;
      }
    }
    // the tiles of the whole territory come first: they stand in for all others
    const [a0, a1] = range(LEVELS[0], EXTENT[0], EXTENT[2], -Infinity, Infinity), [b0, b1] = range(LEVELS[0], EXTENT[1], EXTENT[3], -Infinity, Infinity);
    for (let k = b0; k <= b1; k++) for (let i = a0; i <= a1; i++) ask(LEVELS[0], i, k);
    missing.sort((a, b) => a[0] - b[0]);
    for (const [, i, k] of missing) ask(L, i, k);
    return busy && !failed;
  }

  // ---------------------------------------------------------------- icons
  const pics = new Map();
  /** A pictogram of glyphs.js as an image. */
  function picture(name, colour) {
    const key = name + colour;
    if (!pics.has(key)) {
      const im = new Image();
      im.onload = redraw;
      im.src = `data:image/svg+xml,${encodeURIComponent(glyph(name).replace('<svg', `<svg xmlns="http://www.w3.org/2000/svg" width="96" height="96" color="${colour}"`))}`;
      pics.set(key, im);
    }
    return pics.get(key);
  }
  /** The icon of a shop or of a vehicle: a round plate with a rim. */
  function blip(g, kind, x, y, r, hot = false) {
    const [pic, colour, plate] = KINDS[kind], im = picture(pic, colour);
    if (hot) r *= 1.2;
    g.beginPath(); g.arc(x, y + 0.12 * r, r + 1.5, 0, TAU); g.fillStyle = 'rgba(0,0,0,.45)'; g.fill();
    g.beginPath(); g.arc(x, y, r, 0, TAU); g.fillStyle = plate; g.fill();
    g.strokeStyle = hot ? '#fff' : CREAM; g.lineWidth = Math.max(1.2, 0.12 * r); g.stroke();
    if (im.complete && im.naturalWidth) g.drawImage(im, x - 0.68 * r, y - 0.68 * r, 1.36 * r, 1.36 * r);
  }
  function arrow(g, x, y, yaw, size) {
    g.save();
    g.translate(x, y);
    g.rotate(-yaw);
    g.beginPath();
    g.moveTo(0, -1.05 * size); g.lineTo(0.72 * size, 0.86 * size); g.lineTo(0, 0.44 * size); g.lineTo(-0.72 * size, 0.86 * size); g.closePath();
    g.lineJoin = 'round';
    g.strokeStyle = 'rgba(0,0,0,.4)'; g.lineWidth = 0.52 * size; g.stroke();
    g.strokeStyle = '#fff'; g.lineWidth = 0.3 * size; g.stroke();
    g.fillStyle = RED; g.fill();
    g.restore();
  }
  function cone(g, x, y, yaw, r) {
    const grad = g.createRadialGradient(x, y, 0, x, y, r), at = -yaw - Math.PI / 2;
    grad.addColorStop(0, 'rgba(255,240,200,.72)'); grad.addColorStop(0.45, 'rgba(255,240,200,.3)'); grad.addColorStop(1, 'rgba(255,240,200,0)');
    g.beginPath(); g.moveTo(x, y); g.arc(x, y, r, at - 0.63, at + 0.63); g.closePath();
    g.fillStyle = grad; g.fill();
  }
  /** The way point: a brass drop with its point at (x, y). */
  function pin(g, x, y, r) {
    g.beginPath();
    g.moveTo(x, y);
    g.bezierCurveTo(x - 0.3 * r, y - 0.8 * r, x - r, y - 1.05 * r, x - r, y - 1.9 * r);
    g.arc(x, y - 1.9 * r, r, Math.PI, 0);
    g.bezierCurveTo(x + r, y - 1.05 * r, x + 0.3 * r, y - 0.8 * r, x, y);
    g.lineJoin = 'round';
    g.strokeStyle = 'rgba(8,12,9,.8)'; g.lineWidth = 0.38 * r; g.stroke();
    g.fillStyle = BRASS; g.fill();
    g.beginPath(); g.arc(x, y - 1.9 * r, 0.42 * r, 0, TAU); g.fillStyle = DARK; g.fill();
  }
  /** A name with a dark edge, readable on each ground. */
  function text(g, t, x, y, { size = 15, bold = false, colour = CREAM, space = 0, angle = 0, halo = 3, alpha = 1, edge = 'rgba(10,16,12,.72)' } = {}) {
    g.font = `${bold ? 800 : 600} ${size}px ${FONT}`;
    g.letterSpacing = `${space}px`;
    g.wordSpacing = `${0.12 * size}px`;
    g.textAlign = 'center';
    g.textBaseline = 'middle';
    g.save();
    g.globalAlpha = alpha;
    g.translate(x + space / 2, y);      // the last letter has its space too
    if (angle) g.rotate(angle);
    g.lineJoin = 'round';
    if (halo) { g.strokeStyle = edge; g.lineWidth = halo; g.strokeText(t, 0, 0); }
    g.fillStyle = colour;
    g.fillText(t, 0, 0);
    g.restore();
    g.letterSpacing = g.wordSpacing = '0px';
  }
  function widthOf(g, t, size, bold, space = 0) {
    g.font = `${bold ? 800 : 600} ${size}px ${FONT}`;
    return g.measureText(t).width + space * t.length + 0.12 * size * (t.split(' ').length - 1);
  }
  /** A small dark plate with a name and a second text; its middle is above (x, y). */
  function plate(g, x, y, name, note, w) {
    const a = widthOf(g, name, 20, true), b = note ? widthOf(g, note, 18, false) + 12 : 0, bw = a + b + 24, bx = clamp(x - bw / 2, 8, w - bw - 8);
    g.fillStyle = 'rgba(12,22,15,.92)';
    g.fillRect(bx, y - 16, bw, 32);
    g.fillStyle = BRASS;
    g.fillRect(bx, y - 16, 3, 32);
    text(g, name, bx + 13 + a / 2, y + 1, { size: 20, bold: true, halo: 0 });
    if (note) text(g, note, bx + 25 + a + (b - 12) / 2, y + 1, { size: 18, halo: 0, colour: BRASS });
  }

  // ---------------------------------------------------------------- the view
  // `s` = CSS px for a metre; the view goes to `want`; a zoom holds the point (ax, az) at the screen point (ox, oy) from the middle
  const view = { x: 0, z: 0, s: 1 }, want = { s: 1, fly: null, hold: null };
  const cursor = { x: 0, y: 0, down: null, dragged: false, shown: false };
  let follow = true, W = 1, H = 1, last = -1e9, me = { x: 0, z: 0, yaw: 0 }, hover = null, vx = 0, vy = 0;
  const fence = [-3878, -1906, 2640, 2784];
  const least = () => Math.min((W - 60) / (fence[2] - fence[0]), (H - 150) / (fence[3] - fence[1]));
  const toX = (x) => W / 2 + (x - view.x) * view.s, toY = (z) => H / 2 + (z - view.z) * view.s;
  function keepIn() {
    view.x = clamp(view.x, fence[0], fence[2]);
    view.z = clamp(view.z, fence[1], fence[3]);
    // the whole territory in the window: it stands in the middle
    const t = clamp((least() * 1.5 - view.s) / (least() * 0.5), 0, 1);
    view.x += ((fence[0] + fence[2]) / 2 - view.x) * t;
    view.z += ((fence[1] + fence[3]) / 2 - view.z) * t;
  }
  function reopen(now) {
    follow = true;
    Object.assign(cursor, { x: W / 2, y: H / 2, down: null, dragged: false, shown: false });
    view.s = OPEN * 0.6;
    Object.assign(want, { s: OPEN, fly: null, hold: null });
    [view.x, view.z] = [me.x, me.z];
    vx = vy = 0;
    ui.refresh();
    last = now - 16;
  }
  function moveView(now) {
    const dt = Math.min(0.05, (now - last) / 1000), k = 1 - Math.exp(-dt * 11);
    last = now;
    const s0 = view.s;
    view.s = Math.abs(want.s / view.s - 1) < 0.0008 ? want.s : view.s * (want.s / view.s) ** k;
    if (want.fly) {
      const dx = me.x - view.x, dz = me.z - view.z;
      if (Math.hypot(dx, dz) * view.s < 0.6) { want.fly = null; follow = true; }
      else { view.x += dx * k; view.z += dz * k; }
    } else if (follow) { view.x = me.x; view.z = me.z; }
    else if (want.hold && s0 !== view.s) {
      view.x = want.hold.x - want.hold.ox / view.s;
      view.z = want.hold.z - want.hold.oy / view.s;
    } else if (!cursor.down && Math.hypot(vx, vy) > 8) {      // the map runs out after a throw
      view.x -= vx * dt / view.s; view.z -= vy * dt / view.s;
      const f = Math.exp(-dt * 7);
      vx *= f; vy *= f;
    }
    keepIn();
  }
  function zoom(f) {
    want.s = clamp(want.s * f, least(), MAX);
    want.fly = null;
    const ox = cursor.x - W / 2, oy = cursor.y - H / 2;
    // near the own arrow the map stays on the player
    if (follow && Math.hypot(ox, oy) < 40) return;
    follow = false;
    want.hold = { ox, oy, x: view.x + ox / view.s, z: view.z + oy / view.s };
  }

  // ---------------------------------------------------------------- the crowds
  const heat = document.createElement('canvas'), hg = heat.getContext('2d', { willReadFrequently: true });
  function drawHeat(ctx, points) {
    const hw = Math.ceil(W / 4), hh = Math.ceil(H / 4);
    if (heat.width !== hw || heat.height !== hh) { heat.width = hw; heat.height = hh; }
    hg.globalCompositeOperation = 'source-over';
    hg.clearRect(0, 0, hw, hh);
    hg.globalCompositeOperation = 'lighter';
    const r = Math.max(90 * view.s, 30) / 4;
    for (const [px, pz] of points) {
      const x = toX(px) / 4, y = toY(pz) / 4;
      if (x < -r || y < -r || x > hw + r || y > hh + r) continue;
      const grad = hg.createRadialGradient(x, y, 0, x, y, r);
      for (const [t, a] of [[0, 0.14], [0.25, 0.12], [0.5, 0.066], [0.75, 0.018], [1, 0]]) grad.addColorStop(t, `rgba(255,255,255,${a})`);
      hg.fillStyle = grad;
      hg.fillRect(x - r, y - r, 2 * r, 2 * r);
    }
    const img = hg.getImageData(0, 0, hw, hh), px = img.data;
    for (let i = 0; i < px.length; i += 4) {
      const c = 4 * px[i + 3];
      px[i] = heatColors[c]; px[i + 1] = heatColors[c + 1]; px[i + 2] = heatColors[c + 2]; px[i + 3] = heatColors[c + 3];
    }
    hg.putImageData(img, 0, 0);
    ctx.imageSmoothingQuality = 'high';
    ctx.drawImage(heat, 0, 0, hw * 4, hh * 4);
  }

  // ---------------------------------------------------------------- the names
  function drawNames(g, calm, icons) {
    if (!places) return;
    const s = view.s, used = [];
    const free = (x, y, w, h, angle = 0) => {
      const c = Math.abs(Math.cos(angle)), n = Math.abs(Math.sin(angle)), bw = w * c + h * n, bh = w * n + h * c;
      const r = [x - bw / 2, y - bh / 2, x + bw / 2, y + bh / 2];
      if (r[2] < 0 || r[3] < 0 || r[0] > W || r[1] > H || used.some((u) => r[0] < u[2] && r[2] > u[0] && r[1] < u[3] && r[3] > u[1])) return false;
      used.push(r);
      return true;
    };
    used.push([toX(me.x) - 16, toY(me.z) - 16, toX(me.x) + 16, toY(me.z) + 16]);
    const dim = calm ? 0.6 : 1;
    // the settlements: large and wide from far, a quiet name from near
    const far = clamp((3.2 - s) / 1.6, 0.25, 1);
    for (const p of places.places) {
      const size = (p.n > 400 ? 27 : p.n > 100 ? 23 : 17) * clamp(0.86 + 0.28 * Math.log2(s / least() + 1) / 2, 0.9, 1.35), space = size * 0.24, t = p.name.toUpperCase();
      if (s < 0.3 && p.n < 10) continue;
      const x = toX(p.x), y = toY(p.z);
      if (free(x, y, widthOf(g, t, size, true, space) + 14, size + 8)) text(g, t, x, y, { size, bold: true, space, halo: 4.5, alpha: 0.95 * far * dim, edge: 'rgba(12,18,13,.6)' });
    }
    for (const w of places.waters) {
      const size = 17, space = 2.2;
      if (w.room * s > 20 && free(toX(w.x), toY(w.z), widthOf(g, w.name, size, false, space), size + 4)) text(g, w.name, toX(w.x), toY(w.z), { size, space, colour: '#a9d6d2', halo: 2.5, edge: 'rgba(12,34,40,.7)', alpha: dim });
    }
    for (const p of places.spots) if (s > 0.3 && free(toX(p.x), toY(p.z), widthOf(g, named(p.name), 17, true, 1), 22)) text(g, named(p.name), toX(p.x), toY(p.z), { size: 17, bold: true, space: 1, colour: '#e9c98a', alpha: dim });
    // the detailed houses: a number on a plate
    if (s > 0.62) {
      for (const h of houses) {
        const x = toX(h.x), name = h.label();
        let y = toY(h.z);
        if (!name || (h.small && s < 1.5)) continue;
        const size = h.small ? 16 : 18, w = widthOf(g, name, size, true) + 14;
        const over = icons.find((b) => Math.abs(toX(b.x) - x) < w / 2 + 16 && Math.abs(toY(b.z) - y) < 27);
        if (over) y = toY(over.z) + (toY(over.z) > y ? -30 : 30);      // beside the icon of a car
        if (!free(x, y, w + 4, size + 10)) continue;
        g.globalAlpha = dim;
        g.fillStyle = 'rgba(16,26,19,.88)';
        g.beginPath(); g.roundRect(x - w / 2, y - size / 2 - 3, w, size + 6, 4); g.fill();
        g.strokeStyle = BRASS; g.lineWidth = 1.2; g.stroke();
        g.globalAlpha = 1;
        text(g, name, x, y + 1, { size, bold: true, halo: 0, colour: '#ffe9b8', alpha: dim });
      }
    }
    if (s > 0.85) {
      const seen = [];
      for (const p of places.streets) {
        const x = toX(p.x), y = toY(p.z);
        if (x < -60 || y < -60 || x > W + 60 || y > H + 60 || (s < 1.5 && !p.main && p.len < 160)) continue;
        const size = p.main ? 17 : 15, space = 0.8, w = widthOf(g, p.name, size, false, space);
        if (w > p.len * s * 0.95 || seen.some((q) => q[0] === p.name && Math.hypot(q[1] - x, q[2] - y) < 420) || !free(x, y, w + 8, size + 2, p.angle)) continue;
        seen.push([p.name, x, y]);
        text(g, p.name, x, y, { size, space, angle: p.angle, halo: 3.6, colour: p.main ? '#ffe7b4' : '#ded8c2', alpha: 0.95 * dim, edge: 'rgba(18,24,18,.82)' });
      }
    }
  }

  // ---------------------------------------------------------------- the panels
  const root = el('div', 'wm'), tabs = el('div', 'wm-tabs'), legend = el('div', 'wm-legend'), scaleBar = el('div', 'wm-scale'), keys = el('div', 'wm-keys');
  const heatBar = el('div', 'wm-heat'), barLine = el('i'), barText = el('b');
  // north: the game +x has the bearing 162.4°
  scaleBar.innerHTML = '<svg viewBox="-24 -24 48 48" aria-hidden="true"><circle r="21"/><g transform="rotate(-72.4)"><path class="n" d="M0-17L6 1H-6z"/><path class="s" d="M0 17L6 1H-6z"/></g><text x="-32" y="-8"></text></svg>';
  scaleBar.append(el('span', 'bar'));
  scaleBar.lastChild.append(barText, barLine);
  say(scaleBar.querySelector('text'), 'map.north');
  heatBar.append(el('span'), el('i'), el('span'));
  say(heatBar.firstChild, 'map.less');
  say(heatBar.lastChild, 'map.more');
  heatBar.children[1].style.background = `linear-gradient(90deg, ${HEAT.map(([t, c]) => `rgb(${c}) ${Math.round(100 * (t - HEAT[0][0]) / (1 - HEAT[0][0]))}%`)})`;
  root.append(tabs, legend, heatBar, scaleBar, keys);
  const ui = {
    root,
    bar: 0,
    refresh() {
      const tab = (n, name) => { const b = el('span', layer === n ? 'on' : ''); b.append(keycap(label(`Digit${n}`)), name); return b; };
      tabs.replaceChildren(tab(1, t('map.terrain')), tab(2, t('map.crowds')));
      const row = (node, name) => { const r = el('p'); r.append(node, name); return r; };
      const shape = (html) => { const n = el('span', 'sign'); n.innerHTML = `<svg viewBox="-16 -16 32 32" aria-hidden="true">${html}</svg>`; return n; };
      const round = (kind) => { const [pic, colour, plateColour] = KINDS[kind], n = icon(pic, 'round'); n.style.color = colour; n.style.background = plateColour; return n; };
      legend.replaceChildren(
        row(shape(`<path d="M0-13L9 11 0 6-9 11z" fill="${RED}" stroke="#fff" stroke-width="2.6" stroke-linejoin="round"/>`), t('map.you')),
        row(shape(`<path d="M0 15C-3 7-10 4-10-5a10 10 0 0 1 20 0C10 4 3 7 0 15z" fill="${BRASS}"/><circle cy="-5" r="4" fill="${DARK}"/>`), t('map.way')),
        ...(layer === 1 ? [
          ...Object.keys(KINDS).filter((k) => k !== 'shop' || shops.length).map((k) => row(round(k), t(KINDS[k][3]))),
          row(shape(`<rect x="-13" y="-9" width="26" height="18" rx="4" fill="${DARK}" stroke="${BRASS}" stroke-width="2"/><rect x="-6" y="-3" width="12" height="6" fill="#ffe9b8"/>`), t('map.flats')),
        ] : []),
        row(shape('<path d="M-14 0H14" stroke="#d8492e" stroke-width="4"/>'), t('map.fence')),
      );
      const wheelPic = icon('mouse');
      wheelPic.append(el('i', 'mid'));
      const left = icon('mouse');
      left.append(el('i', 'lmb'));
      const right = icon('mouse');
      right.append(el('i', 'rmb'));
      const hint = (node, name) => { const r = el('span'); r.append(node, name); return r; };
      keys.replaceChildren(hint(wheelPic, t('map.zoom')), hint(left, t('map.drag')), hint(right, t('map.clear')), hint(keycap(label('KeyF')), t('map.center')), hint(keycap(label('KeyM')), t('map.close')));
    },
    /** The scale bar: a round length near 150 px. */
    scale() {
      const len = [2000, 1000, 500, 200, 100, 50, 20].find((m) => m * view.s <= 190) ?? 20, w = Math.round(len * view.s);
      if (w === ui.bar) return;
      ui.bar = w;
      barLine.style.width = `${w}px`;
      barText.textContent = len >= 1000 ? t('map.km', { n: len / 1000 }) : t('map.m', { n: len });
    },
  };

  onLang(() => { ui.bar = 0; ui.refresh(); redraw(); });

  const marker = el('div', 'way');
  marker.innerHTML = `<svg viewBox="-16 -32 32 34" aria-hidden="true"><path d="M0 0C-3-9-11-11-11-20a11 11 0 0 1 22 0C11-11 3-9 0 0z"/><circle cy="-20" r="4.5"/></svg>`;
  marker.hidden = true;
  marker.append(el('b'));

  const list = [];         // the icons of the last picture: { kind, x, z, name }
  function blips(marks) {
    list.length = 0;
    for (const m of marks) if (m.kind !== 'shop') list.push({ kind: m.kind, x: m.x, z: m.z, name: m.name ?? t(KINDS[m.kind][3]) });
    for (const p of [...shops, ...marks.filter((m) => m.kind === 'shop')]) list.push({ kind: 'shop', x: p.x, z: p.z, name: p.name ? named(p.name) : t(KINDS.shop[3]) });
    return list;
  }

  const map = {
    /** The panels round the map, for the sheet of key M. */
    ui: root,
    get layer() { return layer; },
    set layer(v) { layer = v === 2 ? 2 : 1; ui.refresh(); redraw(); },
    get zoom() { return +view.s.toFixed(3); },
    /** The way point { x, z } or null; the minimap and the HUD show it too. */
    get waypoint() { return way; },
    set waypoint(p) { way = p && { x: p.x, z: p.z, name: p.name ?? '' }; redraw(); },
    /** One step of zoom at the cursor, `dir` = 1 or -1. */
    zoomBy(dir) { zoom(1.6 ** Math.sign(dir)); },
    /** The mouse wheel: a trackpad sends many small steps. */
    wheel(delta) { zoom(Math.exp(-clamp(delta, -140, 140) * 0.0038)); },
    /** The mouse moved (CSS px): the cursor, with the left button the map; at the edge of the window the map too. */
    move(dx, dy) {
      const x = clamp(cursor.x + dx, 0, W), y = clamp(cursor.y + dy, 0, H);
      let px = 0, py = 0;
      if (cursor.down) {
        cursor.down.way += Math.hypot(dx, dy);
        if (cursor.down.way > CLICK) cursor.dragged = true;
        if (cursor.dragged) { px = dx; py = dy; }
      } else { px = x - cursor.x - dx; py = y - cursor.y - dy; }
      if (px || py) {
        follow = false;
        Object.assign(want, { fly: null, hold: null });
        view.x -= px / view.s; view.z -= py / view.s;
        keepIn();
        const now = performance.now(), dt = Math.max(4, now - (cursor.down?.at ?? 0)) / 1000;
        if (cursor.dragged) { vx += (px / dt - vx) * 0.3; vy += (py / dt - vy) * 0.3; cursor.down.at = now; }
      }
      cursor.x = x; cursor.y = y;
      cursor.shown = true;
    },
    press() { cursor.down = { way: 0, at: performance.now() }; cursor.dragged = false; vx = vy = 0; },
    /** The left button goes up: without a drag it sets the way point, or takes it away. */
    release() {
      if (!cursor.down) return;
      if (performance.now() - cursor.down.at > 90) vx = vy = 0;      // it stood before the release
      const click = !cursor.dragged;
      cursor.down = null;
      cursor.dragged = false;
      if (!click) return;
      if (way && Math.hypot(toX(way.x) - cursor.x, toY(way.z) - 18 - cursor.y) < NEAR) { map.waypoint = null; return; }
      map.waypoint = hover ?? { x: view.x + (cursor.x - W / 2) / view.s, z: view.z + (cursor.y - H / 2) / view.s };
    },
    /** Back to the player. */
    center() { Object.assign(want, { fly: true, hold: null }); want.s = Math.max(want.s, OPEN); },
    /** The sign of the way point over the live picture, for the HUD. */
    marker,
    /** Each frame: the marker stands in the direction of the way point, at the rim when it is out of the view; `camera` at the way point takes it away. */
    guide(camera, w, h, shown) {
      const eye = camera.position, far = way && Math.hypot(way.x - eye.x, way.z - eye.z);
      if (way && far < ARRIVED) map.waypoint = null;
      if (marker.hidden !== !(way && shown)) marker.hidden = !(way && shown);
      if (marker.hidden) return;
      const m = camera.matrixWorldInverse.elements, P = camera.projectionMatrix.elements, dx = way.x - eye.x, dz = way.z - eye.z;
      const x = m[0] * dx + m[8] * dz, y = m[1] * dx + m[9] * dz, z = Math.min(-0.01 * far, m[2] * dx + m[10] * dz);      // behind: far to the side
      const nx = clamp(P[0] * x / -z, -0.95, 0.95), ny = clamp(P[5] * y / -z, -0.55, 0.72);
      const at = `translate(${Math.round((nx + 1) * w / 2)}px, ${Math.round((1 - ny) * h / 2)}px)`;
      if (marker.style.transform !== at) marker.style.transform = at;
      marker.classList.toggle('side', Math.abs(nx) >= 0.95);
      const note = metres(far);
      if (marker.lastChild.textContent !== note) marker.lastChild.textContent = note;
    },
    /**
     * One frame of the world map on `ctx`, `w` x `h` CSS px. `player` = { x, z, yaw } of the own player, `players` = the
     * points [x, z] of the living players (game.crowd), `marks` = [{ kind: 'btr'|'car'|'shop', x, z, yaw }].
     */
    draw(ctx, w, h, player, players, marks = []) {
      const now = performance.now(), ratio = ctx.canvas.width / w;
      me = player;
      W = w; H = h;
      if (now - last > 400) reopen(now);
      want.s = Math.max(want.s, least());
      moveView(now);
      const crowd = layer === 2 ? crowdPoints(players) : [];
      const sign = [ctx.canvas.width, ctx.canvas.height, view.x.toFixed(3), view.z.toFixed(3), view.s.toFixed(5), me.x.toFixed(1), me.z.toFixed(1), me.yaw.toFixed(2), cursor.x, cursor.y, cursor.dragged, cursor.shown, layer,
        ...marks.map((m) => `${m.kind}${m.x.toFixed(1)}${m.z.toFixed(1)}`), ...crowd.map((p) => `${p[0].toFixed(0)}${p[1].toFixed(0)}`)].join();
      if (sign === stamp) return;
      stamp = sign;
      ctx.setTransform(1, 0, 0, 1, 0, 0);
      ctx.globalAlpha = 1;
      ctx.fillStyle = '#0d130f';
      ctx.fillRect(0, 0, ctx.canvas.width, ctx.canvas.height);
      const busy = ground(ctx, ctx.canvas.width, ctx.canvas.height, view.x, view.z, view.s * ratio, ratio, now);
      trim(KEEP);
      ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
      const calm = layer === 2;
      if (calm) {
        ctx.globalCompositeOperation = 'saturation';
        ctx.fillStyle = 'rgba(90,90,90,.72)'; ctx.fillRect(0, 0, w, h);
        ctx.globalCompositeOperation = 'source-over';
        ctx.fillStyle = 'rgba(8,16,15,.5)'; ctx.fillRect(0, 0, w, h);
        if (crowd.length) drawHeat(ctx, crowd);
      }
      heatBar.hidden = !crowd.length;
      ui.scale();
      const mx = toX(me.x), my = toY(me.z);
      cone(ctx, mx, my, me.yaw, 62);
      const icons = calm ? [] : blips(marks);
      drawNames(ctx, calm, icons);
      if (!places && !tiles.size) text(ctx, t(failed ? 'map.failed' : 'map.loading'), w / 2, h / 2, { size: 30, bold: true });

      // the icons, the largest thing last
      hover = null;
      const r = clamp(9 + 3.4 * Math.log2(view.s / 0.25 + 1), 10, 17);
      let best = NEAR;
      for (const b of icons) {
        const d = Math.hypot(toX(b.x) - cursor.x, toY(b.z) - cursor.y);
        if (d < best && cursor.shown && !cursor.dragged) { best = d; hover = b; }
      }
      for (const b of icons) if (b !== hover) blip(ctx, b.kind, toX(b.x), toY(b.z), b.kind === 'car' ? 0.82 * r : r);
      if (way) {
        const x = toX(way.x), y = toY(way.z);
        ctx.setLineDash([2, 9]); ctx.lineCap = 'round';
        ctx.beginPath(); ctx.moveTo(mx, my); ctx.lineTo(x, y);
        ctx.strokeStyle = 'rgba(10,14,10,.55)'; ctx.lineWidth = 6; ctx.stroke();
        ctx.strokeStyle = BRASS; ctx.lineWidth = 3; ctx.stroke();
        ctx.setLineDash([]);
        pin(ctx, x, y, 11);
        text(ctx, metres(Math.hypot(way.x - me.x, way.z - me.z)), x, y + 28, { size: 20, bold: true, colour: '#ffe2a0', halo: 4 });
      }
      arrow(ctx, mx, my, me.yaw, 13);
      if (hover) {
        const x = toX(hover.x), y = toY(hover.z);
        blip(ctx, hover.kind, x, y, r, true);
        plate(ctx, x, y - r - 28, hover.name, metres(Math.hypot(hover.x - me.x, hover.z - me.z)), w);
      }
      // the cursor
      const { x, y } = cursor;
      ctx.lineCap = 'round';
      if (cursor.shown) for (const [colour, width] of [['rgba(0,0,0,.6)', 4.5], [cursor.dragged ? BRASS : '#fff', 2]]) {
        ctx.strokeStyle = colour; ctx.lineWidth = width;
        ctx.beginPath();
        for (const [a, b] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) { ctx.moveTo(x + 6 * a, y + 6 * b); ctx.lineTo(x + 14 * a, y + 14 * b); }
        if (cursor.dragged) { ctx.moveTo(x + 4, y); ctx.arc(x, y, 4, 0, TAU); }
        ctx.stroke();
      }
      if (busy) redraw();
    },
    /**
     * The minimap in the open air on `ctx` (a square of `size` px, a round window): `half` = metres from the middle to the
     * edge, `ratio` = its px for a CSS px. `under(ctx, scale)` draws on the ground, in game metres * scale.
     */
    mini(ctx, size, player, half, marks, ratio, under) {
      const now = performance.now(), s = size / 2 / half, R = size / 2;
      ctx.setTransform(1, 0, 0, 1, 0, 0);
      ctx.fillStyle = '#0d130f';
      ctx.fillRect(0, 0, size, size);
      ground(ctx, size, size, player.x, player.z, s, ratioOf || ratio, now);
      if (now - last > 5000) trim(KEEP_CLOSED);
      ctx.save();
      ctx.translate(R - player.x * s, R - player.z * s);
      under(ctx, s);
      ctx.restore();
      const u = size / 216;      // px of a CSS px
      // the shade of the rim
      const rim = ctx.createRadialGradient(R, R, 0.7 * R, R, R, R);
      rim.addColorStop(0, 'rgba(8,14,10,0)'); rim.addColorStop(1, 'rgba(8,14,10,.72)');
      ctx.fillStyle = rim;
      ctx.fillRect(0, 0, size, size);
      cone(ctx, R, R, player.yaw, 0.62 * R);
      // north on the rim
      const n = -162.4 * Math.PI / 180;
      text(ctx, t('map.north'), R + (R - 9 * u) * Math.cos(n), R + (R - 9 * u) * Math.sin(n), { size: 15 * u, bold: true, halo: 3 * u });
      const edge = R - 14 * u;
      const at = (p) => { const dx = (p.x - player.x) * s, dz = (p.z - player.z) * s, d = Math.hypot(dx, dz), f = d > edge ? edge / d : 1; return [R + dx * f, R + dz * f, d > edge, Math.atan2(dz, dx)]; };
      const all = blips(marks);
      // the nearest shop and the nearest BTR stay on the rim, the others only inside
      for (const kind of ['car', 'btr', 'shop', 'fog', 'goal', 'sos']) {
        const near = all.filter((b) => b.kind === kind).map((b) => ({ b, d: Math.hypot(b.x - player.x, b.z - player.z) })).sort((p, q) => q.d - p.d);
        near.forEach(({ b, d }, i) => {
          const [x, y, out] = at(b);
          if (out && kind !== 'sos' && kind !== 'goal' && (kind === 'car' || kind === 'fog' || i < near.length - 1 || d > 600)) return;
          blip(ctx, kind, x, y, (out ? 7.5 : kind === 'car' ? 8 : 10) * u);
        });
      }
      if (way) {
        const [x, y, out, a] = at(way);
        if (out) {
          ctx.save(); ctx.translate(x, y); ctx.rotate(a);
          ctx.beginPath(); ctx.moveTo(12 * u, 0); ctx.lineTo(-5 * u, 9 * u); ctx.lineTo(-1 * u, 0); ctx.lineTo(-5 * u, -9 * u); ctx.closePath();
          ctx.lineJoin = 'round'; ctx.strokeStyle = 'rgba(8,12,9,.85)'; ctx.lineWidth = 4 * u; ctx.stroke(); ctx.fillStyle = BRASS; ctx.fill();
          ctx.restore();
        } else pin(ctx, x, y, 7 * u);
      }
      arrow(ctx, R, R, player.yaw, 9.5 * u);
    },
    state: () => ({
      layer, zoom: map.zoom, failed, ready: !!places, pending: asked.size > 0, tiles: tiles.size, x: +view.x.toFixed(1), z: +view.z.toFixed(1), follow,
      cursor: [cursor.x, cursor.y], waypoint: way, hover: hover && { kind: hover.kind, name: hover.name }, icons: list.length,
    }),
  };
  return map;
}
