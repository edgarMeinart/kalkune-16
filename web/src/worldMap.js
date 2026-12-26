import { asset } from './assets.js';
import { BOX16 } from './house20.js';
import { onLang, t } from './i18n.js';
import { named } from './names.js';

// The world map under key M, outside the houses: the whole fenced territory round the player. mapWorker.js draws the
// ground picture (relief, contours, roads, houses); this module moves and scales it and draws on it.
// Layer 1 = the relief, layer 2 = the crowds of players on the pale relief (nothing when there is no crowd).
// The axes are those of the minimap: game +x to the right, +z down.

const EXTENT = [-3944, -1968, 2712, 2856];      // game metres: the fence with its surroundings (town_relief.bin)
const ZOOMS = [1, 2, 4, 8];
const MARGIN = 1.5;                             // a detail picture is this many times larger than the canvas
const CROWD_MIN = 3, CROWD_R = 60;              // a crowd: this many players within this distance (m) of one of them
const NORTH = -162.4 * Math.PI / 180;           // the game +x has the bearing 162.4°: north on the map, from +x

/** The points [x, z] that belong to a crowd: at least CROWD_MIN points (itself included) are within CROWD_R of the point or of a neighbour of it. */
export function crowdPoints(points) {
  const near = (p, q) => Math.hypot(p[0] - q[0], p[1] - q[1]) <= CROWD_R;
  const cores = points.filter((p) => points.reduce((n, q) => n + near(p, q), 0) >= CROWD_MIN);
  return points.filter((p) => cores.some((c) => near(p, c)));
}

// heat 0..1 -> RGBA, 256 steps
const HEAT = [[0.08, [40, 70, 220]], [0.3, [0, 200, 230]], [0.5, [40, 190, 70]], [0.75, [250, 220, 40]], [1, [220, 30, 20]]];
const heatColors = new Uint8ClampedArray(256 * 4);
for (let i = 0; i < 256; i++) {
  const a = i / 255;
  if (a < HEAT[0][0]) continue;
  let s = 1;
  while (s < HEAT.length - 1 && a > HEAT[s][0]) s++;
  const [a0, c0] = HEAT[s - 1], [a1, c1] = HEAT[s], f = (a - a0) / (a1 - a0);
  for (let c = 0; c < 3; c++) heatColors[4 * i + c] = c0[c] + (c1[c] - c0[c]) * f;
  heatColors[4 * i + 3] = 255 * Math.min(0.8, 1.2 * a);
}

const corners = ([x0, z0, x1, z1]) => [[x0, z0], [x1, z0], [x1, z1], [x0, z1]];

/** @param {{ meta: object, k20: object, wt: object, spots: object[] }} o k16_meta.json, the frames of house 20 and of the water tower, the places of town_meta.json with Russian names */
export function createWorldMap({ meta, k20, wt, kvartal, spots }) {
  const url = (file) => new URL(asset(file), document.baseURI).href;
  const houses = [
    { label: () => '16', rings: [corners(BOX16)] },
    { label: () => '18', rings: meta.k18.boxes.map(corners) },
    { label: () => '20', rings: [corners(BOX16).map(([x, z]) => k20.world(x, z))] },
    { label: () => '14', rings: meta.k14.boxes.map(corners) },
    { label: () => '22', rings: meta.k22.boxes.map(corners) },
    { label: () => t('place.garages'), rings: meta.gar.rows },
    { label: () => t('map.tower'), rings: [Array.from({ length: 12 }, (_, i) => [wt.x + 7 * Math.cos(i * Math.PI / 6), wt.z + 7 * Math.sin(i * Math.PI / 6)])] },
    ...kvartal.parts.filter((p) => p.rects.length).map((p, i) => ({ label: () => kvartal.label(p.id), rings: kvartal.rings[i] })),
  ];
  let layer = 1, zoom = 1, lastZoom = 0, failed = false;
  let base = null;        // the picture of zoom 1: the whole extent, kept
  let detail = null;      // the last picture of a larger zoom
  let nextId = 0, pending = -1;

  const worker = new Worker(new URL('./mapWorker.js', import.meta.url), { type: 'module' });
  const fail = (error) => {
    if (!failed) console.error('world map', error);
    failed = true;
  };
  worker.onerror = (e) => fail(e.message);
  worker.onmessage = ({ data }) => {
    if (data.op === 'error') { fail(data.error); return; }
    if (data.zoom === 1) { base?.bitmap.close(); base = data; return; }
    if (data.id !== pending) { data.bitmap.close(); return; }
    pending = -1;
    detail?.bitmap.close();
    detail = data;
  };
  worker.postMessage({ op: 'init', reliefUrl: url('town_relief.bin'), townUrl: url('town_meta.json'), houses: houses.map((h) => h.rings), pond: meta.pond.poly });
  // the names in the pictures, in the language of the player
  const sendNames = () => worker.postMessage({ op: 'names', houses: houses.map((h) => h.label()), spots: spots.map((s) => named(s.name)) });
  sendNames();

  const scaleOf = (w, h, z) => z * Math.min(w / (EXTENT[2] - EXTENT[0]), h / (EXTENT[3] - EXTENT[1]));
  // the middle of the view on one axis: the player, but the view (`half` m to each side) stays in the extent
  const middle = (v, a, b, half) => (b - a <= 2 * half ? (a + b) / 2 : Math.min(b - half, Math.max(a + half, v)));
  const WHOLE = { op: 'draw', cx: (EXTENT[0] + EXTENT[2]) / 2, cz: (EXTENT[1] + EXTENT[3]) / 2, zoom: 1 };
  /** Asks for the picture of zoom 1 (at the creation: the first M shows it at once). */
  const askBase = (w, h) => worker.postMessage({ ...WHOLE, id: nextId++, w, h, scale: scaleOf(w, h, 1) });

  onLang(() => {
    sendNames();
    detail?.bitmap.close();
    detail = null;
    pending = -1;
    askBase(MAP_W, MAP_H);
  });

  function drawImage(ctx, im, w, h, cx, cz, scale) {
    const f = scale / im.scale;
    ctx.drawImage(im.bitmap, w / 2 + (im.cx - cx) * scale - im.w * f / 2, h / 2 + (im.cz - cz) * scale - im.h * f / 2, im.w * f, im.h * f);
  }

  const heat = document.createElement('canvas'), hg = heat.getContext('2d', { willReadFrequently: true });
  function drawHeat(ctx, w, h, cx, cz, scale, points) {
    const hw = Math.ceil(w / 4), hh = Math.ceil(h / 4);
    if (heat.width !== hw || heat.height !== hh) { heat.width = hw; heat.height = hh; }
    hg.globalCompositeOperation = 'source-over';
    hg.clearRect(0, 0, hw, hh);
    hg.globalCompositeOperation = 'lighter';
    const r = Math.max(90 * scale, 22) / 4;
    for (const [px, pz] of points) {
      const x = (w / 2 + (px - cx) * scale) / 4, y = (h / 2 + (pz - cz) * scale) / 4;
      if (x < -r || y < -r || x > hw + r || y > hh + r) continue;
      const grad = hg.createRadialGradient(x, y, 0, x, y, r);
      grad.addColorStop(0, 'rgba(255,255,255,.22)');
      grad.addColorStop(1, 'rgba(255,255,255,0)');
      hg.fillStyle = grad;
      hg.fillRect(x - r, y - r, 2 * r, 2 * r);
    }
    const img = hg.getImageData(0, 0, hw, hh), px = img.data;
    for (let i = 0; i < px.length; i += 4) {
      const c = 4 * px[i + 3];
      px[i] = heatColors[c]; px[i + 1] = heatColors[c + 1]; px[i + 2] = heatColors[c + 2]; px[i + 3] = heatColors[c + 3];
    }
    hg.putImageData(img, 0, 0);
    ctx.drawImage(heat, 0, 0, hw * 4, hh * 4);

    // the legend
    const lw = 180, lx = w - lw - 24, ly = h - 38;
    ctx.fillStyle = 'rgba(255,255,255,.85)';
    ctx.fillRect(lx - 10, ly - 10, lw + 20, 40);
    for (let i = 0; i < lw; i++) {
      const c = 4 * Math.round(255 * (HEAT[0][0] + (1 - HEAT[0][0]) * i / (lw - 1)));
      ctx.fillStyle = `rgb(${heatColors[c]},${heatColors[c + 1]},${heatColors[c + 2]})`;
      ctx.fillRect(lx + i, ly, 1, 10);
    }
    ctx.fillStyle = '#16303f';
    ctx.font = '12px system-ui';
    ctx.textAlign = 'left';
    ctx.fillText(t('map.less'), lx, ly + 24);
    ctx.textAlign = 'right';
    ctx.fillText(t('map.more'), lx + lw, ly + 24);
  }

  function drawFrame(ctx, w, h, scale, me) {
    // the layers, the zoom and the height of the player
    ctx.textAlign = 'left';
    const tabs = [[1, `[1] ${t('map.relief')}`], [2, `[2] ${t('map.crowds')}`]].map(([i, text]) => {
      const font = ctx.font = `${layer === i ? 'bold ' : ''}14px system-ui`;
      return { i, text, font, tw: ctx.measureText(text).width };
    });
    const lines = [t('map.zoom', { n: zoom }), ...(layer === 1 ? [t('map.height', { n: Math.round(me.feet + meta.ground.f1) })] : [])];
    ctx.font = '13px system-ui';
    ctx.fillStyle = 'rgba(255,255,255,.85)';
    ctx.fillRect(10, 10, Math.max(tabs[0].tw + tabs[1].tw + 34, ...lines.map((s) => ctx.measureText(s).width + 16)), 34 + 20 * lines.length);
    let x = 18;
    for (const { i, text, font, tw } of tabs) {
      ctx.font = font;
      if (layer === i) {
        ctx.fillStyle = '#e0b45a';
        ctx.fillRect(x - 4, 14, tw + 8, 22);
      }
      ctx.fillStyle = '#16303f';
      ctx.fillText(text, x, 30);
      x += tw + 18;
    }
    ctx.font = '13px system-ui';
    lines.forEach((s, i) => ctx.fillText(s, 18, 54 + 20 * i));

    ctx.save();
    ctx.translate(w - 45, 45);
    ctx.fillStyle = 'rgba(255,255,255,.85)';
    ctx.beginPath();
    ctx.arc(0, 0, 36, 0, 2 * Math.PI);
    ctx.fill();
    ctx.rotate(NORTH);
    ctx.beginPath();
    ctx.moveTo(18, 0); ctx.lineTo(-10, 6); ctx.lineTo(-10, -6); ctx.closePath();
    ctx.fillStyle = '#c0392b';
    ctx.fill();
    ctx.translate(28, 0);
    ctx.rotate(-NORTH);
    ctx.font = 'bold 13px system-ui';
    ctx.textAlign = 'center';
    ctx.fillText(t('map.north'), 0, 5);
    ctx.restore();

    const len = [1000, 500, 200, 100, 50].find((m) => m * scale <= 200) ?? 50, bar = len * scale;
    ctx.fillStyle = 'rgba(255,255,255,.85)';
    ctx.fillRect(10, h - 42, bar + 20, 32);
    ctx.strokeStyle = ctx.fillStyle = '#16303f';
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.moveTo(20, h - 24); ctx.lineTo(20, h - 18); ctx.lineTo(20 + bar, h - 18); ctx.lineTo(20 + bar, h - 24);
    ctx.stroke();
    ctx.font = '12px system-ui';
    ctx.textAlign = 'center';
    ctx.fillText(len === 1000 ? t('map.km', { n: 1 }) : t('map.m', { n: len }), 20 + bar / 2, h - 25);
  }

  const map = {
    get layer() { return layer; },
    set layer(v) { layer = v === 2 ? 2 : 1; },
    get zoom() { return zoom; },
    /** The next (`dir` 1) or the previous (-1) zoom; a trackpad sends a burst of wheel events: one step in 150 ms. */
    zoomBy(dir) {
      const now = performance.now();
      if (!dir || now - lastZoom < 150) return;
      lastZoom = now;
      zoom = ZOOMS[Math.min(ZOOMS.length - 1, Math.max(0, ZOOMS.indexOf(zoom) + dir))];
    },
    /** `me` = { x, z, feet, yaw } of the own player; `players` = the points [x, z] of the living players (game.crowd). */
    draw(ctx, w, h, me, players) {
      const scale = scaleOf(w, h, zoom);
      const cx = middle(me.x, EXTENT[0], EXTENT[2], w / 2 / scale), cz = middle(me.z, EXTENT[1], EXTENT[3], h / 2 / scale);
      if (zoom > 1 && pending < 0 && !failed) {
        const far = !detail || detail.zoom !== zoom || Math.abs(detail.cx - cx) * scale > 0.15 * w || Math.abs(detail.cz - cz) * scale > 0.15 * h;
        if (far) {
          pending = nextId++;
          worker.postMessage({ op: 'draw', id: pending, w: Math.round(w * MARGIN), h: Math.round(h * MARGIN), cx, cz, scale, zoom });
        }
      }
      ctx.save();
      ctx.textBaseline = 'alphabetic';
      ctx.fillStyle = '#fff';
      ctx.fillRect(0, 0, w, h);
      if (!base) {
        ctx.fillStyle = '#16303f';
        ctx.font = 'bold 18px system-ui';
        ctx.textAlign = 'center';
        ctx.fillText(t(failed ? 'map.failed' : 'map.loading'), w / 2, h / 2);
        ctx.restore();
        return;
      }
      drawImage(ctx, base, w, h, cx, cz, scale);
      if (zoom > 1 && detail) drawImage(ctx, detail, w, h, cx, cz, scale);
      if (layer === 2) {
        ctx.fillStyle = 'rgba(255,255,255,.55)';
        ctx.fillRect(0, 0, w, h);
        const crowd = crowdPoints(players);
        if (crowd.length) drawHeat(ctx, w, h, cx, cz, scale, crowd);
      }
      ctx.save();
      ctx.translate(w / 2 + (me.x - cx) * scale, h / 2 + (me.z - cz) * scale);
      ctx.rotate(-me.yaw);
      ctx.beginPath();
      ctx.moveTo(0, -9); ctx.lineTo(6, 7); ctx.lineTo(-6, 7); ctx.closePath();
      ctx.fillStyle = '#e0452b';
      ctx.fill();
      ctx.strokeStyle = '#fff';
      ctx.lineWidth = 1;
      ctx.stroke();
      ctx.restore();
      drawFrame(ctx, w, h, scale, me);
      ctx.restore();
    },
    state: () => ({ layer, zoom, failed, ready: !!base, pending: pending >= 0, detail: detail && { zoom: detail.zoom, cx: detail.cx, cz: detail.cz } }),
  };
  askBase(MAP_W, MAP_H);
  return map;
}

/** The size of the canvas of the world map, px. */
export const MAP_W = 1200, MAP_H = 870;
