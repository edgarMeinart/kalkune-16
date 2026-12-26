import * as THREE from 'three';
import { onLang, t } from './i18n.js';

/**
 * The instruments of the cars (vehicles.js): the pictures of the dash, the needles, the lamps and the clock.
 * blender/vehicles/moskvich_dash.py makes the parts after the factory photo of the Moskvich-2140 SL and gives their
 * places in the picture (extras of `dash_face`: `rects` in px, `face` in m). The real car has fuel and temperature round
 * an empty middle in its left dial; the tachometer there is a wish of the owner.
 *
 * The picture is drawn once, for all cars. The lamps and the clock are one more small picture, for the car of the player.
 */
const SIZE = [2048, 1024];
const LIVE_PX = 512;                              // the width of the picture of the lamps and the clock
const SWEEP = 114 * Math.PI / 180;                // rad from the middle of a dial to an end of its scale
const SPEED_MAX = 160, RPM_MAX = 7000, RPM_RED = 5800;
const NEEDLE_TAU = 0.09;                          // s: a needle follows its value
const NEAR = 5;                                   // m: no needles farther than this from the camera
const BLACK = '#121312', PANEL = '#1b1c1b', EDGE = '#8d8f8b', PALE = '#e9e4c8', DIM = '#4b4d49', RED = '#d2392b', GREEN = '#2fbf71';
const FONT = 'Arial, "Liberation Sans", sans-serif';

const turn = (part) => (2 * Math.min(1, Math.max(0, part)) - 1) * SWEEP;      // 0..1 of the scale → rad from the top, clockwise

function canvas(w, h) {
  const c = document.createElement('canvas');
  c.width = w;
  c.height = h;
  return c.getContext('2d');
}
function texture(ctx) {
  const t = new THREE.CanvasTexture(ctx.canvas);
  t.colorSpace = THREE.SRGBColorSpace;
  t.anisotropy = 16;
  t.flipY = false;                                // the UV of glTF start at the top
  return t;
}
function plate(g, x, y, w, h, fill, line = null, r = 10, width = 4) {
  g.beginPath();
  g.roundRect(x, y, w, h, r);
  g.fillStyle = fill;
  g.fill();
  if (line) { g.strokeStyle = line; g.lineWidth = width; g.stroke(); }
}
function text(g, s, x, y, px, fill, weight = 'bold') {
  g.font = `${weight} ${px}px ${FONT}`;
  g.textAlign = 'center';
  g.textBaseline = 'middle';
  g.fillStyle = fill;
  g.fillText(s, x, y);
}
function tick(g, a, r0, r1, width, colour) {
  g.beginPath();
  g.moveTo(Math.sin(a) * r0, -Math.cos(a) * r0);
  g.lineTo(Math.sin(a) * r1, -Math.cos(a) * r1);
  g.strokeStyle = colour;
  g.lineWidth = width;
  g.stroke();
}
function arc(g, r, a, b, width, colour) {
  g.beginPath();
  g.arc(0, 0, r, a - Math.PI / 2, b - Math.PI / 2);
  g.strokeStyle = colour;
  g.lineWidth = width;
  g.stroke();
}
function dial(g, x, y, R, draw) {
  g.save();
  g.translate(x, y);
  g.beginPath();
  g.arc(0, 0, R, 0, 2 * Math.PI);
  g.fillStyle = '#20211f';
  g.fill();
  arc(g, R - 3, 0, 2 * Math.PI, 6, '#070707');
  draw(R);
  g.restore();
}

// The two dials: the scales and the numbers (also the part that glows with the lights on).
function scales(g, cx, cy, dx, R) {
  dial(g, cx + dx, cy, R, () => {
    for (let v = 0; v <= SPEED_MAX; v += 10) tick(g, turn(v / SPEED_MAX), R * (v % 20 ? 0.88 : 0.83), R * 0.95, v % 20 ? 5 : 9, PALE);
    for (let v = 0; v <= SPEED_MAX; v += 20) {
      const a = turn(v / SPEED_MAX), r = R * (v >= 100 ? 0.60 : 0.65);
      text(g, String(v), Math.sin(a) * r, -Math.cos(a) * r, 50, PALE);
    }
    text(g, t('dash.kmh'), 0, R * 0.64, 30, PALE);
    text(g, t('dash.maker'), 0, R * 0.84, 17, DIM);
    plate(g, -72, R * 0.30, 144, 36, '#0b0b0b', DIM, 4, 2);
    for (const [i, d] of [...'068836'].entries()) {
      plate(g, -69 + 23.3 * i, R * 0.30 + 3, 21, 30, i === 5 ? PALE : '#151515', null, 2);
      text(g, d, -58.5 + 23.3 * i, R * 0.30 + 19, 25, i === 5 ? '#151515' : PALE);
    }
  });
  dial(g, cx - dx, cy, R, () => {
    arc(g, R * 0.89, turn(RPM_RED / RPM_MAX), turn(1), R * 0.12, RED);
    for (let v = 0; v <= RPM_MAX; v += 500) tick(g, turn(v / RPM_MAX), R * (v % 1000 ? 0.88 : 0.83), R * 0.95, v % 1000 ? 5 : 9, PALE);
    for (let v = 0; v <= RPM_MAX; v += 1000) {
      const a = turn(v / RPM_MAX);
      text(g, String(v / 1000), Math.sin(a) * R * 0.66, -Math.cos(a) * R * 0.66, 62, v > RPM_RED ? RED : PALE);
    }
    text(g, t('dash.rpm'), 0, R * 0.30, 30, PALE);
    text(g, '×1000', 0, R * 0.46, 28, PALE);
    // fuel and temperature: the two sectors of the real dial, small
    for (const [s, name, ends, part] of [[-1, t('dash.fuel'), ['0', '1'], 0.72], [1, 't°', ['50', '110'], 0.48]]) {
      const x = s * R * 0.24, y = R * 0.80, w = R * 0.36;
      text(g, name, x, y - 20, 15, PALE);
      plate(g, x - w / 2, y - 8, w, 12, PALE, null, 3);
      g.fillStyle = RED;
      g.fillRect(s < 0 ? x - w / 2 : x + w / 2 - w * 0.18, y - 8, w * 0.18, 12);
      g.fillStyle = '#111';
      g.fillRect(x - w / 2 + w * part - 2, y - 11, 5, 18);
      text(g, ends[0], x - w / 2 + 5, y + 16, 13, PALE);
      text(g, ends[1], x + w / 2 - 6, y + 16, 13, PALE);
    }
  });
}

function vent(g, x, y, w, h) {
  plate(g, x, y, w, h, '#0a0a0a', EDGE, 8, 5);
  for (let i = 1; i < 6; i++) { g.fillStyle = '#2d2e2c'; g.fillRect(x + 12, y + i * h / 6 - 4, w - 24, 8); }
  for (let i = 1; i < 4; i++) { g.fillStyle = '#1a1b1a'; g.fillRect(x + i * w / 4 - 3, y + 10, 6, h - 20); }
  plate(g, x + w / 2 - 14, y + h / 2 - 9, 28, 18, '#3a3b39', null, 4);
}
function knob(g, x, y, r) {
  g.beginPath();
  g.arc(x, y, r, 0, 2 * Math.PI);
  g.fillStyle = '#0c0c0c';
  g.fill();
  g.strokeStyle = EDGE;
  g.lineWidth = 4;
  g.stroke();
  g.fillStyle = PALE;
  g.fillRect(x - 2, y - r + 4, 4, r * 0.5);
}
// The plates of the dash: switches, vents, heater, the radio А-275, the tray.
function plates(g, rects) {
  let [x, y, w, h] = rects.switches;
  plate(g, x, y, w, h, PANEL, EDGE, 6, 5);
  for (const [i, s] of ['▥', '✳', '☼'].entries()) {
    plate(g, x + 14 + i * 100, y + 16, 92, h - 32, '#0e0f0e', '#2b2c2a', 8);
    text(g, s, x + 60 + i * 100, y + h * 0.62, 46, PALE);
  }
  [x, y, w, h] = rects.vents;
  g.fillStyle = PANEL;
  g.fillRect(x, y, w, h);
  vent(g, x + 8, y + 8, w * 0.40, h - 16);
  vent(g, x + w * 0.6 - 8, y + 8, w * 0.40, h - 16);
  plate(g, x + w * 0.43, y + 22, w * 0.14, h - 44, '#0e0f0e', '#3a3b39', 8);
  text(g, '⚲', x + w / 2, y + h * 0.6, 50, '#b9d3ea');
  [x, y, w, h] = rects.heater;
  plate(g, x, y, w, h, PANEL, EDGE, 6, 4);
  knob(g, x + 78, y + h / 2, 40);
  text(g, '△', x + 78, y + h / 2, 34, RED);
  for (const [k, at] of [[0.32, 0.45], [0.68, 0.38]]) {
    plate(g, x + 170, y + h * k - 9, 250, 18, '#050505', null, 6);
    plate(g, x + 170 + 250 * at, y + h * k - 17, 62, 34, '#3b3c3a', '#0a0a0a', 5, 3);
  }
  plate(g, x + 440, y + h * 0.32 - 12, 44, 24, '#2c69b4', null, 4);
  plate(g, x + 440, y + h * 0.68 - 12, 44, 24, '#d9d9d2', null, 4);
  knob(g, x + 550, y + h / 2, 34);
  [x, y, w, h] = rects.radio;
  plate(g, x, y, w, h, '#161716', '#c9cac4', 6, 6);
  knob(g, x + 72, y + h / 2, 46);
  knob(g, x + w - 72, y + h / 2, 46);
  plate(g, x + 145, y + 24, w - 290, 74, '#23302b', '#777a74', 4, 3);
  for (let i = 0; i < 13; i++) { g.fillStyle = PALE; g.fillRect(x + 165 + i * 22, y + 56, 2, i % 3 ? 10 : 18); }
  text(g, '52  60  75  100  150', x + w / 2, y + 42, 18, PALE, 'normal');
  text(g, '66  68  70  72  73', x + w / 2, y + 86, 16, PALE, 'normal');
  g.fillStyle = RED;
  g.fillRect(x + w * 0.44, y + 28, 4, 66);
  for (let i = 0; i < 5; i++) plate(g, x + 150 + i * 61, y + 118, 54, 40, '#d6d5cc', '#0a0a0a', 4, 3);
  [x, y, w, h] = rects.tray;
  plate(g, x, y, w, h, '#101110', '#30312f', 8, 5);
  plate(g, x + 18, y + 14, 74, h - 28, '#1f201e', '#3a3b39', 6);
  plate(g, x + 112, y + 14, w - 130, h - 28, '#050505', '#2a2b29', 14);
}

// The digits of the clock: 7 segments (a..g) as the green display Электроника Б12-22 of the car.
const SEGMENTS = { 0: 'abcdef', 1: 'bc', 2: 'abged', 3: 'abgcd', 4: 'fgbc', 5: 'afgcd', 6: 'afgedc', 7: 'abc', 8: 'abcdefg', 9: 'abcdfg' };
function digit(g, d, x, y, w, h, on, off) {
  const t = w * 0.17, m = h / 2, bar = { a: [t, 0, w - 2 * t, t], g: [t, m - t / 2, w - 2 * t, t], d: [t, h - t, w - 2 * t, t],
    f: [0, t, t, m - 1.5 * t], b: [w - t, t, t, m - 1.5 * t], e: [0, m + t / 2, t, m - 1.5 * t], c: [w - t, m + t / 2, t, m - 1.5 * t] };
  for (const s in bar) {
    g.fillStyle = SEGMENTS[d].includes(s) ? on : off;
    g.fillRect(x + bar[s][0], y + bar[s][1], bar[s][2], bar[s][3]);
  }
}

/**
 * The instruments for the model `tpl` of the car: its materials get their pictures, before autumn.js and lights.js patch
 * them. Returns { forCar(group), update(D, C, dt, camera), live(C, state), warm }.
 */
export function setupDash(tpl) {
  const face = tpl.getObjectByName('dash_face'), liveNode = tpl.getObjectByName('dash_live');
  if (!face?.isMesh || !liveNode?.isMesh) return null;
  const { rects } = face.userData, [faceW, faceH, dialX, dialR, liveW, liveH] = face.userData.face;
  const [fx, fy, fw, fh] = rects.cluster, k = fw / faceW, cx = fx + fw / 2, cy = fy + fh / 2;
  const fill = (g, name, colour) => { const [x, y, w, h] = rects[name]; g.fillStyle = colour; g.fillRect(x, y, w, h); };

  const g = canvas(...SIZE), e = canvas(...SIZE);
  function paint() {
    g.fillStyle = BLACK;
    g.fillRect(0, 0, ...SIZE);
    fill(g, 'cluster', PANEL);
    scales(g, cx, cy, dialX * k, dialR * k);
    plates(g, rects);
    fill(g, 'needle', '#ffb43c');
    fill(g, 'plain', BLACK);
    // with the lights on: the scales and the needles glow
    e.fillStyle = '#000';
    e.fillRect(0, 0, ...SIZE);
    scales(e, cx, cy, dialX * k, dialR * k);
    e.globalCompositeOperation = 'multiply';        // the dark grounds go to black
    e.fillStyle = '#9fd8a8';
    e.fillRect(fx, fy, fw, fh);
    e.globalCompositeOperation = 'source-over';
    fill(e, 'needle', '#ffb43c');
  }
  paint();

  const day = face.material;
  day.color.set(0xffffff);
  day.map = texture(g);
  day.roughness = 0.6;
  day.metalness = 0;
  const night = day.clone();
  night.name = 'k16_car_dash_lit';
  night.emissiveMap = texture(e);
  night.emissive.set(0xffffff);
  night.emissiveIntensity = 0.55;
  const l = canvas(LIVE_PX, Math.round(LIVE_PX * liveH / liveW)), lt = texture(l);
  const live = new THREE.MeshBasicMaterial({ name: 'k16_car_dash_live', map: lt });
  liveNode.material = live;
  liveNode.visible = false;
  // the material of the night in the model: the patches of the weather and of the lamps reach it
  const holder = new THREE.Mesh(new THREE.BoxGeometry(0.01, 0.01, 0.01), night);
  holder.visible = false;
  tpl.add(holder);

  let shown = '';
  // The lamps and the clock; the picture changes only when one of them changes.
  function drawLive(state) {
    const key = JSON.stringify(state);
    if (key === shown) return;
    shown = key;
    const W = l.canvas.width, H = l.canvas.height, dark = state.night ? 0.55 : 1;
    l.fillStyle = state.night ? '#050505' : '#1a1b1a';
    l.fillRect(0, 0, W, H);
    const lamp = (i, on, colour, s, px = 44) => {
      const x = 14 + (i % 3) * 164, y = 22 + Math.floor(i / 3) * 100;
      plate(l, x, y, 156, 84, on ? colour : '#0c0d0c', '#303230', 8, 4);
      text(l, s, x + 78, y + 45, px, on ? '#ffffff' : '#3b3d3a');
    };
    lamp(0, state.lights, GREEN, t('dash.lights'), 38);
    lamp(1, state.reverse, '#c9c9bf', 'R', 50);
    lamp(2, state.brake, RED, '( ! )', 50);
    lamp(3, state.lights, '#2c7be0', '≡D', 50);
    lamp(4, state.off, RED, t('dash.oil'), 32);
    lamp(5, state.off, RED, '− +', 52);
    for (let i = 0; i < 6; i++) { l.beginPath(); l.arc(66 + i * 76, H * 0.545, 17, 0, 2 * Math.PI); l.fillStyle = '#060606'; l.fill(); l.strokeStyle = '#3a3b39'; l.lineWidth = 4; l.stroke(); }
    const y = H * 0.64, h = H * 0.31;
    plate(l, 14, y, W - 28, h, '#020604', '#30322f', 10, 6);
    const on = `rgba(70, 255, 150, ${dark})`, off = 'rgba(40, 90, 60, 0.18)', dw = 74, dh = h * 0.62, dy = y + h * 0.19;
    for (const [i, x] of [62, 156, 282, 376].entries()) digit(l, state.clock.replace(':', '')[i], x, dy, dw, dh, on, off);
    l.fillStyle = on;
    for (const f of [0.28, 0.64]) l.fillRect(249, dy + dh * f, 13, 13);
    lt.needsUpdate = true;
  }
  onLang(() => {
    paint();
    day.map.needsUpdate = night.emissiveMap.needsUpdate = true;
    shown = '';
  });
  const _axis = new THREE.Vector3();
  return {
    /** The parts of one car (a clone of the model). */
    forCar(group) {
      const node = (n) => group.getObjectByName(n);
      const needle = (n) => { const o = node(n); return { o, axis: _axis.fromArray(o.userData.axis).normalize().clone(), q0: o.quaternion.clone(), a: -SWEEP }; };
      const D = { face: node('dash_face'), live: node('dash_live'), tach: needle('needle_tach'), speed: needle('needle_speed'), lit: false };
      for (const o of [D.face, D.live, D.tach.o, D.speed.o]) { o.castShadow = false; o.material = o === D.live ? live : day; }
      return D;
    },
    /** `own` = the lamps and the clock of the car of the player ({ lights, brake, reverse, off, night, clock }), or null. */
    update(D, C, kmh, distance, own, dt) {
      const near = distance < NEAR && C.st !== 2;
      D.face.visible = C.st !== 2;
      D.tach.o.visible = D.speed.o.visible = near;
      D.live.visible = near && !!own;
      if (!near) return;
      const lit = C.lights;
      if (lit !== D.lit) { D.lit = lit; for (const o of [D.face, D.tach.o, D.speed.o]) o.material = lit ? night : day; }
      const f = 1 - Math.exp(-dt / NEEDLE_TAU);
      for (const [n, part] of [[D.tach, C.rpm / RPM_MAX], [D.speed, kmh / SPEED_MAX]]) {
        n.a += (turn(part) - n.a) * f;
        n.o.quaternion.setFromAxisAngle(n.axis, -n.a).multiply(n.q0);      // clockwise for the driver
      }
      if (own) drawLive(own);
    },
  };
}
