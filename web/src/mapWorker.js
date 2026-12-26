// Draws the world map (key M, worldMap.js) off the main thread: relief, contours, water, roads, buildings, names.
// In: { op: 'init', reliefUrl, townUrl, houses (the rings), pond }, { op: 'names', houses, spots } (the texts, also after a change of the language), { op: 'draw', id, w, h, cx, cz, scale, zoom } (scale = px per
// metre). Out: { op: 'image', id, cx, cz, scale, zoom, w, h, bitmap } or { op: 'error', error }.
// The axes are those of the minimap: game +x to the right, +z down.

// height (m) -> colour, linear between the stops
const TINT = [[88, 0x7fae7a], [95, 0xa9c98a], [105, 0xdfe3a6], [120, 0xecd08f], [135, 0xd3a066], [147, 0xb07a4f]];
// the light of the hillshade comes from the real north-west: north is at -162.4° from +x (worldMap.js, north arrow)
const SUN_X = -0.888 * Math.SQRT1_2, SUN_Z = 0.460 * Math.SQRT1_2, SUN_UP = Math.SQRT1_2;
const CHUNK = 64;                                                    // cells of a contour chunk
const CONTOURS = { 1: [50, 250], 2: [25, 100], 4: [10, 50], 8: [10, 50] };      // zoom -> [interval, index line], decimetres
const SPOTS = { 1: 512, 2: 256, 4: 128, 8: 128 };                    // zoom -> square with one spot height, metres
// class -> [colour, smallest width px, casing, dash px, smallest zoom], from the bottom to the top
const ROADS = {
  path: ['#8a5a2b', 0.7, false, [3, 3], 2],
  track: ['#8a5a2b', 1, false, [6, 3], 1],
  service: ['#f7f3e6', 1.2, true, null, 1],
  street: ['#ffffff', 2, true, null, 1],
  main: ['#f0a04b', 3, true, null, 1],
};

let R = null;           // { x0, z0, cell, nx, nz, h: Int16Array (dm) }
let relief = null;      // the coloured relief, 1 px for each node
let town = null, features = null, houses = null, pond = null, names = null;

/** The box of a flat ring or line of town_meta.json (decimetres), in metres. */
function box(p) {
  let x0 = Infinity, z0 = Infinity, x1 = -Infinity, z1 = -Infinity;
  for (let i = 0; i < p.length; i += 2) {
    x0 = Math.min(x0, p[i]); x1 = Math.max(x1, p[i]);
    z0 = Math.min(z0, p[i + 1]); z1 = Math.max(z1, p[i + 1]);
  }
  return [x0 / 10, z0 / 10, x1 / 10, z1 / 10];
}

/** A closed flat ring as a Path2D in metres; `unit` = metres of one number. */
function ringPath(p, unit) {
  const path = new Path2D();
  for (let i = 0; i < p.length; i += 2) path[i ? 'lineTo' : 'moveTo'](p[i] * unit, p[i + 1] * unit);
  path.closePath();
  return path;
}

async function fetched(url) {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`${url}: ${res.status}`);
  return res;
}

async function init(msg) {
  const [bin, meta] = await Promise.all([
    fetched(msg.reliefUrl).then((r) => r.arrayBuffer()),
    fetched(msg.townUrl).then((r) => r.json()),
  ]);
  const [x0, z0, cell, nx, nz] = new Int16Array(bin, 0, 5);
  R = { x0, z0, cell, nx, nz, h: new Int16Array(bin, 10, nx * nz) };
  town = meta;
  ({ houses, pond } = msg);
  features = {
    roads: Object.keys(ROADS).map((cls) => ({ cls, list: meta.roads.filter((r) => r.cls === cls).map((r) => ({ p: r.pts, w: r.w, b: box(r.pts) })) })),
    rails: meta.rails.map((r) => ({ p: r.pts, b: box(r.pts) })),
    water: [...meta.water.flatMap((wt) => wt.rings.map((p) => ringPath(p, 0.1))), ringPath(pond.flat(), 1)],
    houses: meta.houses.filter((h) => !h.gone).map((hs) => ({ p: hs.p, b: box(hs.p) })),
  };
  relief = reliefImage();
}

function reliefImage() {
  const { nx, nz, cell, h } = R;
  const canvas = new OffscreenCanvas(nx, nz), g = canvas.getContext('2d');
  const img = g.createImageData(nx, nz), px = img.data;
  for (let k = 0, i = 0; k < nz; k++) {
    const k0 = Math.max(0, k - 1), k1 = Math.min(nz - 1, k + 1);
    for (let j = 0; j < nx; j++, i++) {
      const j0 = Math.max(0, j - 1), j1 = Math.min(nx - 1, j + 1);
      // the slope, 4 times steeper than it is
      const sx = -4 * (h[k * nx + j1] - h[k * nx + j0]) / (10 * cell * (j1 - j0));
      const sz = -4 * (h[k1 * nx + j] - h[k0 * nx + j]) / (10 * cell * (k1 - k0));
      const dot = (sx * SUN_X + sz * SUN_Z + SUN_UP) / Math.hypot(sx, sz, 1);
      const shade = Math.min(1.25, Math.max(0.55, dot / SUN_UP));
      const m = h[i] / 10;
      let s = 1;
      while (s < TINT.length - 1 && m > TINT[s][0]) s++;
      const [ha, a] = TINT[s - 1], [hb, b] = TINT[s];
      const t = Math.min(1, Math.max(0, (m - ha) / (hb - ha)));
      for (let c = 0; c < 3; c++) {
        const shift = 16 - 8 * c, ca = (a >> shift) & 255, cb = (b >> shift) & 255;
        px[4 * i + c] = (ca + (cb - ca) * t) * shade;      // clamped to 0..255 by the array
      }
      px[4 * i + 3] = 255;
    }
  }
  g.putImageData(img, 0, 0);
  return canvas;
}

// ---------------------------------------------------------------- contours
const chunks = new Map();      // `${interval},${ci},${ck}` -> { line, index, labels }

/** The contours of one chunk in game metres: `line`, `index` (Path2D), `labels` [text, x, z, angle], one for each index level. */
function contourChunk(step, major, ci, ck) {
  const key = `${step},${ci},${ck}`;
  const known = chunks.get(key);
  if (known) return known;
  const { x0, z0, cell, nx, nz, h } = R;
  const line = new Path2D(), index = new Path2D();
  const near = new Map();      // index level -> its segment nearest to the middle of the chunk
  const mx = x0 + (ci + 0.5) * CHUNK * cell, mz = z0 + (ck + 0.5) * CHUNK * cell;
  const j1 = Math.min(nx - 1, (ci + 1) * CHUNK), k1 = Math.min(nz - 1, (ck + 1) * CHUNK);
  for (let k = ck * CHUNK; k < k1; k++) {
    for (let j = ci * CHUNK; j < j1; j++) {
      const a = h[k * nx + j], b = h[k * nx + j + 1], c = h[(k + 1) * nx + j + 1], d = h[(k + 1) * nx + j];
      const lo = Math.min(a, b, c, d), hi = Math.max(a, b, c, d);
      for (let L = (Math.floor(lo / step) + 1) * step; L <= hi; L += step) {
        const x = x0 + j * cell, z = z0 + k * cell;
        // the crossings of the 4 edges, as [x, z]
        const top = () => [x + cell * (L - a) / (b - a), z], right = () => [x + cell, z + cell * (L - b) / (c - b)];
        const bottom = () => [x + cell * (L - d) / (c - d), z + cell], left = () => [x, z + cell * (L - a) / (d - a)];
        const code = (a >= L ? 1 : 0) | (b >= L ? 2 : 0) | (c >= L ? 4 : 0) | (d >= L ? 8 : 0);
        const high = (a + b + c + d) / 4 >= L;      // a saddle: the mean tells which corners belong together
        const add = (p, q) => {
          const path = L % major ? line : index;
          path.moveTo(p[0], p[1]);
          path.lineTo(q[0], q[1]);
          if (L % major) return;
          const sx = (p[0] + q[0]) / 2, sz = (p[1] + q[1]) / 2, dist = Math.hypot(sx - mx, sz - mz);
          if (dist >= (near.get(L)?.dist ?? Infinity)) return;
          let angle = Math.atan2(q[1] - p[1], q[0] - p[0]);
          if (Math.abs(angle) > Math.PI / 2) angle -= Math.sign(angle) * Math.PI;      // not upside down
          near.set(L, { dist, label: [String(L / 10), sx, sz, angle] });
        };
        switch (code) {
          case 1: case 14: add(left(), top()); break;
          case 2: case 13: add(top(), right()); break;
          case 4: case 11: add(right(), bottom()); break;
          case 8: case 7: add(bottom(), left()); break;
          case 3: case 12: add(left(), right()); break;
          case 6: case 9: add(top(), bottom()); break;
          case 5: case 10:
            if ((code === 5) === high) { add(top(), right()); add(bottom(), left()); }
            else { add(left(), top()); add(right(), bottom()); }
            break;
        }
      }
    }
  }
  const chunk = { line, index, labels: [...near.values()].map((n) => n.label) };
  chunks.set(key, chunk);
  return chunk;
}

function inFence(x, z) {
  const ring = town.fence;
  let hit = false;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const [ax, az] = ring[i], [bx, bz] = ring[j];
    if ((az > z) !== (bz > z) && x < ax + (z - az) / (bz - az) * (bx - ax)) hit = !hit;
  }
  return hit;
}

/** The highest node of each square of `size` metres in the view, if it is a top: the maximum of its 5 x 5 nodes. */
function* spotHeights(size, vx0, vz0, vx1, vz1) {
  const { x0, z0, cell, nx, nz, h } = R, n = size / cell;
  const i1 = Math.min(Math.ceil(nx / n) - 1, Math.floor((vx1 - x0) / size)), k1 = Math.min(Math.ceil(nz / n) - 1, Math.floor((vz1 - z0) / size));
  for (let sk = Math.max(0, Math.floor((vz0 - z0) / size)); sk <= k1; sk++) {
    for (let si = Math.max(0, Math.floor((vx0 - x0) / size)); si <= i1; si++) {
      let best = -Infinity, bj = 0, bk = 0;
      for (let k = sk * n; k < Math.min(nz, (sk + 1) * n); k++) {
        for (let j = si * n; j < Math.min(nx, (si + 1) * n); j++) {
          if (h[k * nx + j] > best) { best = h[k * nx + j]; bj = j; bk = k; }
        }
      }
      let top = true;
      for (let k = Math.max(0, bk - 2); k <= Math.min(nz - 1, bk + 2); k++) {
        for (let j = Math.max(0, bj - 2); j <= Math.min(nx - 1, bj + 2); j++) if (h[k * nx + j] > best) top = false;
      }
      const x = x0 + bj * cell, z = z0 + bk * cell;
      if (top && inFence(x, z)) yield [x, z, best / 10];
    }
  }
}

// ---------------------------------------------------------------- one picture
function draw({ w, h, cx, cz, scale, zoom }) {
  const canvas = new OffscreenCanvas(w, h), g = canvas.getContext('2d');
  const vx0 = cx - w / 2 / scale, vz0 = cz - h / 2 / scale, vx1 = cx + w / 2 / scale, vz1 = cz + h / 2 / scale;
  const pad = 10 / scale;
  const vis = ({ b }) => !(b[2] < vx0 - pad || b[0] > vx1 + pad || b[3] < vz0 - pad || b[1] > vz1 + pad);
  const trace = (p, close) => {      // a flat array in decimetres
    for (let i = 0; i < p.length; i += 2) g[i ? 'lineTo' : 'moveTo'](p[i] / 10, p[i + 1] / 10);
    if (close) g.closePath();
  };
  const traceRing = (ring) => {      // points [x, z] in metres
    ring.forEach(([x, z], i) => g[i ? 'lineTo' : 'moveTo'](x, z));
    g.closePath();
  };
  g.fillStyle = '#e9e4d4';
  g.fillRect(0, 0, w, h);
  g.setTransform(scale, 0, 0, scale, -vx0 * scale, -vz0 * scale);      // from here on: game metres
  const px = 1 / scale;
  g.imageSmoothingQuality = 'high';
  g.drawImage(relief, R.x0 - R.cell / 2, R.z0 - R.cell / 2, R.nx * R.cell, R.nz * R.cell);

  const [step, major] = CONTOURS[zoom], size = CHUNK * R.cell;
  const seen = [];
  const ci1 = Math.min(Math.ceil((R.nx - 1) / CHUNK) - 1, Math.floor((vx1 - R.x0) / size)), ck1 = Math.min(Math.ceil((R.nz - 1) / CHUNK) - 1, Math.floor((vz1 - R.z0) / size));
  for (let ck = Math.max(0, Math.floor((vz0 - R.z0) / size)); ck <= ck1; ck++) {
    for (let ci = Math.max(0, Math.floor((vx0 - R.x0) / size)); ci <= ci1; ci++) seen.push(contourChunk(step, major, ci, ck));
  }
  g.strokeStyle = 'rgba(120,72,30,.45)';
  g.lineWidth = 0.6 * px;
  for (const c of seen) g.stroke(c.line);
  g.strokeStyle = 'rgba(120,72,30,.85)';
  g.lineWidth = 1.2 * px;
  for (const c of seen) g.stroke(c.index);

  // over the contours: the scan has no ground under the water, its heights there are a fill
  g.fillStyle = '#6fa8cf';
  for (const path of features.water) g.fill(path);

  g.lineJoin = 'round';
  g.strokeStyle = '#2b2b2b';
  g.lineWidth = 1.2 * px;
  g.setLineDash([5 * px, 3 * px]);
  g.beginPath();
  for (const f of features.rails) if (vis(f)) trace(f.p, false);
  g.stroke();
  const roads = features.roads.filter(({ cls }) => zoom >= ROADS[cls][4]).map(({ cls, list }) => ({ style: ROADS[cls], list: list.filter(vis) }));
  const strokeRoads = (list, min, extra) => {
    for (const r of list) {
      g.beginPath();
      trace(r.p, false);
      g.lineWidth = Math.max(min * px, r.w) + extra * px;
      g.stroke();
    }
  };
  g.setLineDash([]);
  g.lineCap = 'round';
  g.strokeStyle = '#6b5a45';
  for (const { style, list } of roads) if (style[2]) strokeRoads(list, style[1], 1);
  for (const { style, list } of roads) {
    g.lineCap = style[3] ? 'butt' : 'round';
    g.setLineDash((style[3] ?? []).map((d) => d * px));
    g.strokeStyle = style[0];
    strokeRoads(list, style[1], 0);
  }
  g.setLineDash([]);

  g.beginPath();
  for (const f of features.houses) if (vis(f)) trace(f.p, true);
  g.fillStyle = '#4a4440';
  g.fill();
  g.beginPath();
  for (const rings of houses) rings.forEach(traceRing);
  g.fillStyle = '#b3261e';
  g.fill();

  g.beginPath();
  g.rect(vx0 - 1, vz0 - 1, vx1 - vx0 + 2, vz1 - vz0 + 2);
  traceRing(town.fence);
  g.fillStyle = 'rgba(233,228,212,.55)';
  g.fill('evenodd');
  g.beginPath();
  traceRing(town.fence);
  g.strokeStyle = '#c0392b';
  g.lineWidth = 2 * px;
  g.stroke();

  // the names, in pixels: a name that would cover an earlier one is left out
  g.setTransform(1, 0, 0, 1, 0, 0);
  g.textAlign = 'center';
  g.textBaseline = 'middle';
  g.lineJoin = 'round';
  const used = [];
  const label = (text, x, z, font, color, { angle = 0, dx = 0, halo = 3 } = {}) => {
    g.font = font;
    const tw = g.measureText(text).width + 6, th = parseInt(font.match(/(\d+)px/)[1], 10) + 4;
    const bw = Math.abs(tw * Math.cos(angle)) + Math.abs(th * Math.sin(angle)), bh = Math.abs(tw * Math.sin(angle)) + Math.abs(th * Math.cos(angle));
    const sx = (x - vx0) * scale + dx * tw, sy = (z - vz0) * scale;
    const r = [sx - bw / 2, sy - bh / 2, sx + bw / 2, sy + bh / 2];
    if (r[0] < 0 || r[1] < 0 || r[2] > w || r[3] > h) return;
    if (used.some((u) => r[0] < u[2] && r[2] > u[0] && r[1] < u[3] && r[3] > u[1])) return;
    used.push(r);
    g.save();
    g.translate(sx, sy);
    g.rotate(angle);
    g.strokeStyle = 'rgba(255,252,240,.85)';
    g.lineWidth = halo;
    g.strokeText(text, 0, 0);
    g.fillStyle = color;
    g.fillText(text, 0, 0);
    g.restore();
  };
  for (const p of town.places) if (inFence(p.x, p.z)) label(p.name, p.x, p.z, 'bold 13px system-ui', '#1d1a16');
  for (const [i, p] of (town.spots ?? []).entries()) label(names.spots[i], p.x, p.z, 'bold 13px system-ui', '#8a4a12');
  if (zoom >= 2) {
    for (const [i, rings] of houses.entries()) {
      const all = rings.flat(), mid = (i) => (Math.min(...all.map((p) => p[i])) + Math.max(...all.map((p) => p[i]))) / 2;
      label(names.houses[i], mid(0), mid(1), 'bold 12px system-ui', '#7d120c');
    }
  }
  const wet = (x, z) => features.water.some((path) => g.isPointInPath(path, x, z));      // the transform is 1:1 here
  for (const [x, z, m] of spotHeights(SPOTS[zoom], vx0, vz0, vx1, vz1)) if (!wet(x, z)) label(`▲ ${Math.round(m)}`, x, z, '11px system-ui', '#3a2a1a', { dx: 0.36 });
  for (const c of seen) for (const [text, x, z, angle] of c.labels) if (!wet(x, z)) label(text, x, z, '10px system-ui', '#78481e', { angle, halo: 2.5 });
  return canvas.transferToImageBitmap();
}

let ready = null;
onmessage = async ({ data }) => {
  try {
    if (data.op === 'init') {
      ready = init(data);
      await ready;
      return;
    }
    if (data.op === 'names') { names = data; return; }
    await ready;
    const { id, w, h, cx, cz, scale, zoom } = data;
    const bitmap = draw(data);
    postMessage({ op: 'image', id, cx, cz, scale, zoom, w, h, bitmap }, [bitmap]);
  } catch (e) {
    postMessage({ op: 'error', error: String(e?.message ?? e) });
  }
};
