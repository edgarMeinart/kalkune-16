import { asset } from './assets.js';

// The pictograms of the HUD and of the menus: solid shapes on a grid of 48 × 48, `currentColor`, with the visual weight
// of the weapon silhouettes. Key names are data of this file only: no text of a player goes through innerHTML.
const S = (d, w = 5) => `<path d="${d}" fill="none" stroke="currentColor" stroke-width="${w}" stroke-linecap="round" stroke-linejoin="round"/>`;
const F = (d) => `<path d="${d}" fill="currentColor" fill-rule="evenodd"/>`;
const C = (x, y, r) => `<circle cx="${x}" cy="${y}" r="${r}" fill="currentColor"/>`;
const G = {
  gr0: S('M27 13h7l5 13',3.6) + F('M18 9h11v7H18z') + F('M16 18h16v5H16zM12 25h7v6h-7zM21 25h7v6h-7zM30 25h6v6h-6zM12 33h7v6h-7zM21 33h7v6h-7zM30 33h6v6h-6zM17 41h15l-3 5h-9z') + S('M17 8a5 5 0 1 0-6 5',3),
  gr1: S('M27 12h7l5 13',3.6) + F('M18 8h11v7H18z') + F('M17 17h14c4 3 6 7 6 11H11c0-4 2-8 6-11zM11 31h26c-1 7-6 14-13 14S12 38 11 31z') + S('M17 7a5 5 0 1 0-6 5',3),
  gr2: F('M15 12h18v32H15zM18 21v11h12V21z') + S('M20 7c-3-3 3-4 0-7M29 7c-3-3 3-4 0-7',3),
  money: F('M3 11h42v26H3zM8 16v3c3 0 0 13 0 13h32V16zM24 17a7 7 0 1 1 0 14 7 7 0 0 1 0-14z'),
  shop: F('M6 6h36l4 12a5.5 5.5 0 0 1-9 3 6 6 0 0 1-8.700 0 6 6 0 0 1-8.600 0 6 6 0 0 1-8.700 0 5.500 5.500 0 0 1-9-3zM7 26h34v17H7zM13 31v7h11v-7z'),
  lock: F('M10 21h28v23H10zM22 29v8h4v-8z') + S('M16 20v-5a8 8 0 0 1 16 0v5',4.5),
  stand: C(24,6,5) + S('M24 16v13',11) + S('M17 16l-3 13M31 16l3 13',4.5) + S('M21.5 30v14M26.5 30v14',5),
  run: C(31,6,5) + S('M27 15l-5 13',9) + S('M28 15l8 7 6-3M25 14l-10 2-4 8',4.5) + S('M23 29l8 6-3 10M21 29l-4 8-11 2',5),
  crouch: C(29,14,5) + S('M26 23l-7 9',10) + S('M27 24l5 7 7-1',4.5) + S('M19 34l12-1-1 11M18 34l1 6-9 4',5),
  prone: C(40,28,5) + S('M31 34l-13 3',9) + S('M33 34l5 6 7 0',4.5) + S('M17 38l-14 3M17 36l-13-1',4.5),
  jump: C(26,5,5) + S('M25 14l-2 10',9) + S('M27 13l9-6M22 13l-9-5',4.5) + S('M24 25l8 5-4 8M21 25l-7 6 2 7',5) + S('M12 45h24',3),
  window: F('M4 4h22v4H8v26h16v4H4z') + C(30,13,5) + S('M27 21l-7 7',9) + S('M30 21l7 5 6-3',4.5) + S('M20 30l8 4-3 9M18 29l-8 5',5),
  rest: F('M4 13h40v6H4zM2 31h44v6H2z') + S('M24 19v12',5),
  door: F('M10 4h28v40H10zM14.5 8.5v31h19v-31z') + F('M17 11l12 4v28l-12-3z') + C(25.5,27,1.8),
  lamp: F('M24 4c-8 0-13 6-13 13 0 6 4 8 6 13h14c2-5 6-7 6-13 0-7-5-13-13-13z') + S('M18.5 35h11M20 41h8',4),
  bag: F('M12 16c0-3 2-5 5-5h14c3 0 5 2 5 5v26H12zM16 26v5h16v-5z') + S('M19 10V7c0-2 1-3 3-3h4c2 0 3 1 3 3v3',3.5),
  map: F('M4 11l12-5v31L4 42zM18 6l12 5v31l-12-5zM32 11l12-5v31l-12 5z'),
  sun: C(20,20,8) + S('M20 4v3M20 33v3M4 20h3M33 20h3M9 9l2 2M31 9l-2 2M9 31l2-2',3) + F('M22 44a7 7 0 0 1 1-14 9 9 0 0 1 17 3 6 6 0 0 1-1 11z'),
  reload: S('M39 19A16 16 0 1 0 40 28',5) + F('M43 8v14H29z'),
  torch: F('M4 19h16l6-4v18l-6-4H4z') + S('M32 17l10-5M33 24h11M32 31l10 5',3.5),
  bullet1: F('M20 44V20c0-8 2-13 4-16 2 3 4 8 4 16v24z'),
  mode: S('M6 10l11 14L6 38M19 10l11 14-11 14M32 10l11 14-11 14',6),
  aim: S('M24 4v11M24 33v11M4 24h11M33 24h11',4) + `<circle cx="24" cy="24" r="14" fill="none" stroke="currentColor" stroke-width="4"/>`+C(24,24,2.5),
  fire: F('M4 21h20v-4h10c6 0 10 4 10 7s-4 7-10 7H24v-4H4z') + S('M10 12h6M8 36h8',3),
  c4: F('M6 16h36v22H6zM10 20v6h12v-6z') + S('M12 16V9h10v7M30 16v-5h7v5',3) + C(35,30,2.5),
  radio: F('M15 20h18v24H15zM19 24v6h10v-6z') + S('M19 20V8',3.5) + S('M27 6c4 1 7 4 8 8M27 12c2 0 3 1 4 3',3),
  timer: `<circle cx="24" cy="27" r="16" fill="none" stroke="currentColor" stroke-width="4.5"/>`+S('M24 27l6-8M19 4h10M24 4v6',4),
  wheel: `<circle cx="24" cy="24" r="17" fill="none" stroke="currentColor" stroke-width="5"/>`+C(24,24,5) + S('M24 24v15M24 24L9 19M24 24l15-5',4),
  beam: F('M22 8c-12 0-16 8-16 16s4 16 16 16z') + S('M28 13h15M28 24h15M28 35h15',4),
  horn: F('M4 19h9l18-12v34L13 29H4z') + S('M37 17c3 4 3 10 0 14',4),
  brake: `<circle cx="24" cy="24" r="12" fill="none" stroke="currentColor" stroke-width="4"/>`+S('M8 10c-6 8-6 20 0 28M40 10c6 8 6 20 0 28',4) + S('M24 17.5v7',4.5) + C(24,30.5,2.5),
  park: `<circle cx="24" cy="24" r="12" fill="none" stroke="currentColor" stroke-width="4"/>`+S('M8 10c-6 8-6 20 0 28M40 10c6 8 6 20 0 28',4) + S('M21.5 31V17.5h4a3.7 3.7 0 0 1 0 7.5h-4',3.2),
  cam: F('M4 14h26v22H4zM32 22l12-7v20l-12-7z'),
  peekL: F('M34 4h8v40h-8z') + C(14,11,5) + S('M19 20l7 9',10) + S('M17 21l-7 7-6-2',4.5) + S('M26 31v13M23 31l-2 13',5),
  peekR: F('M6 4h8v40H6z') + C(34,11,5) + S('M29 20l-7 9',10) + S('M31 21l7 7 6-2',4.5) + S('M22 31v13M25 31l2 13',5),
  lean: F('M8 6h22v4H12v28h18v4H8z') + C(33,15,5) + S('M20 28h9l5-5 9 3',5),
  car: F('M3 28l4-3 5-10h20l8 10 5 2v9h-4a5 5 0 0 1-10 0H17a5 5 0 0 1-10 0H3zM15 18l-3 7h9v-7zM24 18v7h11l-5-7z') + C(12,36,3.5) + C(36,36,3.5),
  btr: F('M2 23l7-7h27l10 7-3 9H6zM16 9h12l3 5H14z') + S('M29 10.5h15',3) + C(9,35,4.4) + C(19,35,4.4) + C(29,35,4.4) + C(39,35,4.4),
  up: F('M24 6l15 17H30v19H18V23H9z'),
  down: F('M24 42L9 25h9V6h12v19h9z'),
  left: F('M6 24L23 9v9h19v12H23v9z'),
  right: F('M42 24L25 39v-9H6V18h19V9z'),
  pause: F('M11 7h9v34h-9zM28 7h9v34h-9z'),
  lungs: S('M24 4v14M24 18l-5 5M24 18l5 5',3.5) + F('M17 14c-7 3-13 14-13 25 0 5 4 5 8 4 6-1 8-3 8-8V20c0-4-1-7-3-6zM31 14c7 3 13 14 13 25 0 5-4 5-8 4-6-1-8-3-8-8V20c0-4 1-7 3-6z'),
  eye: F('M2 24C8 14 15 10 24 10s16 4 22 14c-6 10-13 14-22 14S8 34 2 24zM24 15a9 9 0 1 0 0 18 9 9 0 0 0 0-18z') + C(24,24,5),
  people: C(17,13,7) + F('M4 42c0-12 5-18 13-18s13 6 13 18z') + C(34,16,5.5) + F('M33 42c0-7-1-12-4-16 9-3 15 4 15 16z'),
  net: F('M5 32h7v11H5zM16 24h7v19h-7zM27 15h7v28h-7zM38 5h7v38h-7z'),
  bipod: F('M4 15h40v6H4z') + S('M30 20l-9 22M30 20l9 22',4.5),
  ladder: S('M15 4v40M33 4v40M15 12h18M15 21h18M15 30h18M15 39h18',4),
  mouse: `<rect x="11" y="4" width="26" height="40" rx="13" fill="none" stroke="currentColor" stroke-width="4"/>`+S('M24 11v7',4),
  boom: F('M24 2l5 11 10-6-3 12 11 3-10 6 6 11-12-3-3 11-6-10-9 8 1-13-12-2 10-7-7-10 13 2z'),
  fire2: F('M25 3c2 9 13 13 13 26 0 9-6 16-14 16S10 38 10 29c0-6 3-9 6-13 1 4 2 5 4 6 1-6 1-12 5-19zM24 27c-3 4-5 6-5 10a5 5 0 0 0 10 0c0-4-3-6-5-10z'),
  water: S('M4 14c5-5 9-5 13 0s9 5 14 0 9-5 13 0M4 26c5-5 9-5 13 0s9 5 14 0 9-5 13 0M4 38c5-5 9-5 13 0s9 5 14 0 9-5 13 0',4.5),
  tree: F('M24 3c10 0 16 7 16 15 0 7-5 12-13 13v14h-6V31C13 30 8 25 8 18 8 10 14 3 24 3z'),
  grass: S('M8 44c0-12-1-18-4-24M16 44c0-16 0-24 4-34M25 44c0-10 0-16-3-22M32 44c0-16 2-24 7-32M40 44c0-8 1-12 4-17',4),
  shadow: C(20,18,13) + `<ellipse cx="29" cy="39" rx="17" ry="5" fill="none" stroke="currentColor" stroke-width="3.5"/>`,
  edge: F('M4 44V34h10V24h10V14h10V4h10v40z'),
  rays: S('M4 4l40 12M4 4l34 26M4 4l20 38M4 4l6 40',4),
  puddle: S('M12 6l12 14L36 6',4) + `<ellipse cx="24" cy="34" rx="20" ry="9" fill="currentColor"/>`,
  bump: F('M3 40l8-14 6 6 9-20 8 16 5-6 6 18z'),
  glow: C(24,24,7) + S('M24 4v7M24 37v7M4 24h7M37 24h7M10 10l5 5M33 33l5 5M38 10l-5 5M15 33l-5 5',4),
  ao: F('M4 4h40v40H4zM10 10v28L24 24V10z'),
  far: F('M4 44V16h16v28zM24 44V26h11v18zM39 44V33h6v11z'),
  blur: C(24,24,8) + `<circle cx="24" cy="24" r="14" fill="none" stroke="currentColor" stroke-width="3" stroke-dasharray="3 5"/><circle cx="24" cy="24" r="20" fill="none" stroke="currentColor" stroke-width="2" stroke-dasharray="2 7"/>`,
  gauge: S('M7 38a20 20 0 1 1 34 0',5) + S('M24 28l8-12',4) + C(24,28,4),
  gas: F('M6 40l10-32h16l10 32H30l-2-8h-8l-2 8zM22 14l-1 6h6l-1-6zM21 24l-1 5h8l-1-5z'),
  exit: F('M6 5h22v8h-5v-3H11v28h12v-3h5v8H6z') + F('M31 13l13 11-13 11v-7H18v-8h13z'),
  closed: F('M10 4h28v40H10zM14.5 8.5v31h19v-31z') + F('M18 12h12v24H18z') + C(27,25,1.8),
  gate: F('M4 8h40v36h-5V13H9v31H4z') + S('M14 18h20M14 25h20M14 32h20M14 39h20',3.5),
  hatch: F('M6 34h36v7H6z') + S('M10 31L34 8',6),
  curtain: S('M5 7h38',4) + F('M7 10h13c0 14-3 24-10 33H7zM41 10H28c0 14 3 24 10 33h3z'),
  panel: F('M9 4h30v40H9zM14 9v10h20V9zM14 23v16h20V23z') + S('M19 12v4M24 12v4M29 12v4',3) + F('M23 25h7l-3 5h4l-8 8 2-6h-5z'),
  skull: F('M24 4C13 4 6 11 6 21c0 6 3 10 7 12v9h22v-9c4-2 7-6 7-12C42 11 35 4 24 4zM16.5 18a4.5 4.5 0 1 1 0 9 4.5 4.5 0 0 1 0-9zM31.5 18a4.5 4.5 0 1 1 0 9 4.5 4.5 0 0 1 0-9zM24 27l3 6h-6z'),
  check: S('M8 25l11 12L40 12',7),
  vest: F('M12 5h7c1 6 9 6 10 0h7v10c0 4 2 6 5 7v21H7V22c3-1 5-3 5-7zM12 28v9h9v-9zM27 28v9h9v-9z'),
  house: F('M24 4l20 17h-6v23H28V31h-8v13H10V21H4z'),
  wait: F('M11 4h26v6c0 7-5 10-9 14 4 4 9 7 9 14v6H11v-6c0-7 5-10 9-14-4-4-9-7-9-14z'),
  wall: F('M4 8h18v9H4zM26 8h18v9H26zM4 21h9v9H4zM17 21h14v9H17zM35 21h9v9h-9zM4 34h18v9H4zM26 34h18v9H26z'),
  kpvt: F('M2 17h17v14H2zM19 20h12v8H19zM31 22h12v4H31zM43 19h4v10h-4zM6 31h10v8H6z'),
  pkt: F('M4 19h15v9H4zM19 21h9v5h-9zM28 22.500h17v2.500H28zM8 28h7v11H8z'),
  semi: S('M17 10l14 14-14 14', 6),
  burst: S('M5 12l9 12-9 12M16 12l9 12-9 12M27 12l9 12-9 12', 5) + S('M43 10v28', 5),
  clear: C(24,24,9) + S('M24 4v6M24 38v6M4 24h6M38 24h6M10 10l4 4M34 34l4 4M38 10l-4 4M14 34l-4 4',4),
  dawn: S('M4 38h40',4) + F('M12 33a12 12 0 0 1 24 0z') + S('M24 6v8M7 17l5 4M41 17l-5 4',4),
  dusk: S('M4 38h40M12 45h24',3.5) + F('M12 33a12 12 0 0 1 24 0z') + S('M24 5v10M19 11l5 5 5-5',3.5),
  moon: F('M30 5A20 20 0 1 0 43 32 17 17 0 0 1 30 5z'),
  cloud: F('M12 38a9 9 0 0 1 0-18 13 13 0 0 1 25-1 9.5 9.5 0 0 1-1 19z'),
  drizzle: F('M12 29a8 8 0 0 1 0-16 12 12 0 0 1 23-1 8.5 8.5 0 0 1 0 17z') + S('M17 35v4M27 35v4',3.5),
  rain: F('M12 27a8 8 0 0 1 0-16 12 12 0 0 1 23-1 8.5 8.5 0 0 1 0 17z') + S('M15 32l-4 11M25 32l-4 11M35 32l-4 11',3.5),
  fog: S('M5 12h32M11 21h32M5 30h32M11 39h28',4.5),
  snow: F('M12 26a8 8 0 0 1 0-16 12 12 0 0 1 23-1 8.5 8.5 0 0 1 0 17z') + C(14,34,2.6) + C(24,34,2.6) + C(34,34,2.6) + C(19,42,2.6) + C(29,42,2.6),
  sound: F('M4 17h9L25 6v36L13 31H4z') + S('M31 17c4 4 4 10 0 14M36 11c8 7 8 19 0 26',4),
};

/** The pictogram of each weather of autumn.js (`WEATHERS`). */
export const WEATHER_ICONS = { clear: 'clear', cloudy: 'sun', overcast: 'cloud', drizzle: 'drizzle', rain: 'rain', fog: 'fog', sleet: 'snow' };

/** The SVG text of pictogram `name`. */
export const glyph = (name) => `<svg viewBox="0 0 48 48" aria-hidden="true">${G[name]}</svg>`;

export const el = (tag, cls = '', text = '') => {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text !== '') n.textContent = text;
  return n;
};
/** A pictogram as an element. `cls`: `ban` = struck out, `bad` = red, `big`, `dim`. */
export function icon(name, cls = '') {
  const n = el('span', `ico ${cls}`);
  n.innerHTML = glyph(name);
  return n;
}
/** A key with its letter. */
export const keycap = (text, cls = '') => el('kbd', cls, text);

// public/ui/guns.webp: the silhouettes of the guns from their models (icons.js), one row of 300 × 124 for each gun in
// the order of arsenal.json. A new gun needs its row (AGENTS.md, section 2t).
const GUN_ROWS = 14, C4 = 4;       // the charge is a brick: its silhouette says nothing, the pictogram does
const GUN_URL = `url("${asset('ui/guns.webp')}")`;
/** The silhouette of gun `w` (its index in arsenal.json). */
export function gunIcon(w, cls = '') {
  const n = el('i', `gunico ${cls}`);
  if (w === C4) {
    n.classList.add('pic');
    n.innerHTML = glyph('c4');
    return n;
  }
  n.style.maskImage = n.style.webkitMaskImage = GUN_URL;
  n.style.maskPosition = n.style.webkitMaskPosition = `0 ${(w / (GUN_ROWS - 1)) * 100}%`;
  return n;
}

const RING = 2 * Math.PI * 44;
/** A pictogram in a ring that empties: `set(part)` with 0..1. */
export function ring(name, cls = '') {
  const n = el('span', `ring ${cls}`);
  n.innerHTML = `<svg viewBox="0 0 100 100" aria-hidden="true"><circle cx="50" cy="50" r="44"/><circle cx="50" cy="50" r="44" class="left" stroke-dasharray="${RING} ${RING}" transform="rotate(-90 50 50)"/></svg>`;
  if (name) n.append(icon(name));
  const left = n.querySelector('.left');
  n.set = (part) => { left.style.strokeDasharray = `${RING * Math.max(0, Math.min(1, part))} ${RING}`; };
  return n;
}

/** `parts` (elements and texts) become the content of `box`; `text` = the same for a screen reader. */
export function fill(box, parts, text = '') {
  box.replaceChildren(...parts.map((p) => (typeof p === 'string' ? el('span', '', p) : p)));
  if (text) box.append(el('span', 'sr', text));
}
