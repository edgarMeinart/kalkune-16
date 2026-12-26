import { el, fill, glyph, gunIcon, icon, keycap } from './glyphs.js';
import { bind, canBind, keyFor, keyName, label, resetKeys, slot } from './binds.js';
import { asset } from './assets.js';
import { carried, loadKit } from './arsenal.js';
import { named } from './names.js';
import { LANGS, lang, onLang, say, setLang, t } from './i18n.js';

// The menus: the door of a flat with the name of the player, the keys, the settings (the circuit breakers of a stair
// panel), the time and the weather. Each is a stage of 1920 × 1080 px that `fit` scales to the window. main.js owns
// what the buttons of the first list do; here is what they look like, the pages and their focus.

const $ = (id) => document.getElementById(id);
const OPTS_KEY = 'k16.opts';

// ---------------------------------------------------------------- the options of the player (not the graphics)
/** volume, sens, adsSens, hud: percent; crouchToggle, aimToggle: press in place of hold. */
export const opts = { volume: 100, sens: 100, adsSens: 100, invertY: false, crouchToggle: false, aimToggle: false, hud: 100, minimap: true, perf: false };
try {
  const saved = JSON.parse(localStorage.getItem(OPTS_KEY) || '{}');
  for (const k of Object.keys(opts)) if (typeof saved[k] === typeof opts[k]) opts[k] = saved[k];
} catch { /* a broken value: the defaults */ }

// ---------------------------------------------------------------- the graphics options (`gfx` of main.js)
// [option (its text: `gfx.<option>`), pictogram]
const BREAKERS = [
  ['aa', 'edge'], ['fxaa', 'edge'], ['dynres', 'gauge'], ['ao', 'ao'], ['shadows', 'shadow'], ['bump', 'bump'], ['lod', 'far'],
  ['grass', 'grass'], ['trees3d', 'tree'], ['ssr', 'puddle'], ['bloom', 'glow'], ['rays', 'rays'], ['dof', 'blur'],
];
const LOW = { aa: false, fxaa: false, dynres: true, ao: false, shadows: false, bump: false, lod: true, grass: false, trees3d: false, ssr: false, bloom: false, rays: false, dof: false, scale: 70 };
const HIGH = { ...Object.fromEntries(Object.keys(LOW).map((k) => [k, true])), fxaa: false, scale: 100 };
const MS_MAX = 20;           // ms of a frame at the right end of the meter

// ---------------------------------------------------------------- the keys: what each slot does
// the texts are `keys.<name>`
const MOVE = { KeyW: ['up', 'up'], KeyS: ['down', 'down'], KeyA: ['left', 'left'], KeyD: ['right', 'right'] };
const COMMON = { KeyM: ['map', 'map'], KeyP: ['sun', 'env'] };
const CROUCH = ['crouch', 'crouch', 'crouchToggle'];
// [pictogram or gun, text, the option `press in place of hold`]
const TABS = [
  { id: 'foot', icon: 'stand', key: 'keys.foot', slots: () => {
    const guns = carried(loadKit());
    return {
      ...MOVE, ...COMMON, ShiftLeft: ['run', 'run'], Space: ['jump', 'jump'], KeyC: CROUCH, ControlLeft: CROUCH, KeyZ: ['prone', 'prone'],
      KeyE: ['door', 'use'], KeyV: ['bipod', 'sill'], KeyQ: ['peekL', 'peekL'], KeyX: ['peekR', 'peekR'], KeyR: ['reload', 'reload'], KeyB: ['mode', 'mode'], KeyN: ['torch', 'torch'], KeyI: ['bag', 'kit'],
      Digit1: [guns[0], 'main1'], Digit2: [guns[1], 'main2'], Digit3: [guns[2], 'pistol'], Digit4: [guns[3], 'rpg'], Digit5: [guns[4], 'c4'], KeyG: ['gr0', 'nade'], KeyH: ['gr2', 'nadeNext'], KeyJ: ['stand', 'part'],
    };
  } },
  { id: 'car', icon: 'car', key: 'keys.car', slots: () => ({
    ...COMMON, KeyW: ['gas', 'gas'], KeyS: ['brake', 'reverse'], KeyA: ['wheel', 'steerL'], KeyD: ['wheel', 'steerR'], Space: ['brake', 'brake'],
    ShiftLeft: ['park', 'park'], KeyE: ['exit', 'exit'], KeyV: ['cam', 'cam'], KeyQ: ['lean', 'lean'], KeyL: ['beam', 'beam'], KeyH: ['horn', 'horn'],
    KeyR: ['reload', 'reload'],
  }) },
  { id: 'btr', icon: 'btr', key: 'keys.btr', slots: () => ({
    ...COMMON, KeyW: ['gas', 'btrGas'], KeyS: ['brake', 'reverse'], KeyA: ['wheel', 'steerL'], KeyD: ['wheel', 'steerR'], Space: ['brake', 'brake'],
    ShiftLeft: ['park', 'park'], KeyE: ['exit', 'exit'], KeyV: ['cam', 'btrCam'], KeyQ: ['eye', 'btrAim'], KeyL: ['beam', 'beam'], KeyH: ['horn', 'horn'],
    KeyX: ['kpvt', 'btrGun'], KeyR: ['reload', 'btrBelt'],
    Digit1: ['wheel', 'btrDriver'], Digit2: ['eye', 'btrCommander'], Digit3: ['aim', 'btrGunner'], Digit4: ['people', 'btrTroops'], Digit5: ['people', 'btrTroops'],
  }) },
  { id: 'c4', icon: 'c4', key: 'keys.c4', slots: () => ({ Digit5: ['c4', 'charge'], KeyT: ['timer', 'timer'], KeyF: ['radio', 'radio'], KeyE: ['check', 'defuse'] }) },
  { id: 'water', icon: 'water', key: 'keys.water', slots: () => ({ ...MOVE, Space: ['up', 'surface'], KeyC: ['down', 'dive'], ControlLeft: ['down', 'dive'], ShiftLeft: ['run', 'swim'] }) },
];
const MOUSE = [['fire', 'fire'], ['aim', 'aim', 'aimToggle'], ['bag', 'wheel']];
const ROWS = [
  [['Escape'], ['Digit1'], ['Digit2'], ['Digit3'], ['Digit4'], ['Digit5'], ['Digit6'], ['Digit7'], ['Digit8'], ['Digit9'], ['Digit0'], ['Minus'], ['Equal']],
  [['Tab', 1.5], ['KeyQ'], ['KeyW'], ['KeyE'], ['KeyR'], ['KeyT'], ['KeyY'], ['KeyU'], ['KeyI'], ['KeyO'], ['KeyP'], ['BracketLeft'], ['BracketRight']],
  [['CapsLock', 1.75], ['KeyA'], ['KeyS'], ['KeyD'], ['KeyF'], ['KeyG'], ['KeyH'], ['KeyJ'], ['KeyK'], ['KeyL'], ['Semicolon'], ['Quote']],
  [['ShiftLeft', 2.25], ['KeyZ'], ['KeyX'], ['KeyC'], ['KeyV'], ['KeyB'], ['KeyN'], ['KeyM'], ['Comma'], ['Period'], ['Slash']],
  [['ControlLeft', 1.5], [''], ['AltLeft', 1.25], ['Space', 5.4], ['AltRight', 1.25], ['ControlRight', 1.5]],
];
const KEY = 86, GAP = 8;

const picture = (what) => (typeof what === 'number' ? gunIcon(what) : icon(what));
const MOUSE_SVG = (b) => `<svg viewBox="0 0 42 54" aria-hidden="true"><rect x="3" y="2" width="36" height="50" rx="18"/>${
  b === 0 ? '<path d="M4 22V18A16 16 0 0 1 19 3V22z"/>' : b === 2 ? '<path d="M38 22V18A16 16 0 0 0 23 3V22z"/>' : '<rect class="on" x="17" y="9" width="8" height="16" rx="4"/>'}</svg>`;
const mouse = (b, hold = false) => { const n = el('span', `mouse${hold ? ' hold' : ''}`); n.innerHTML = MOUSE_SVG(b); return n; };
const key = (s, hold = false) => keycap(label(s), hold ? 'hold' : '');
const then = () => el('i', 'then'), plus = () => el('i', 'plus', '+');
// the steps of the combinations and their text `combo.<name>`; a line under a key = hold it
const COMBOS = {
  foot: () => [
    [[mouse(2, true), plus(), key('ShiftLeft', true)], 'breath'], [[mouse(1, true), then(), icon('right'), then(), mouse(1)], 'wheel'], [[key('KeyZ'), then(), icon('bipod')], 'bipod'], [[icon('eye'), plus(), key('KeyV'), then(), mouse(0)], 'sill'], [[icon('eye'), plus(), key('Space')], 'vault'],
    [[key('ShiftLeft', true), plus(), key('KeyW', true)], 'run'], [[icon('ladder'), plus(), key('KeyW', true)], 'ladder'], [[key('KeyQ', true), plus(), mouse(2, true), plus(), mouse(0)], 'corner'], [[key('KeyG', true), plus(), mouse(2, true)], 'lob'], [[icon('shop'), plus(), key('KeyE')], 'buy'], [[key('KeyM'), then(), key('Digit1'), key('Digit2')], 'layers'],
  ],
  car: () => [
    [[key('KeyE'), then(), key('Digit1'), icon('right'), key('Digit5')], 'seat'], [[key('KeyQ'), then(), mouse(0)], 'window'], [[icon('brake'), then(), key('KeyS', true)], 'reverse'],
    [[key('KeyQ'), then(), key('Digit4'), then(), mouse(0)], 'rpg'],
  ],
  btr: () => [
    [[key('KeyE'), then(), key('Digit1'), icon('right'), key('Digit8')], 'seat'], [[key('Digit3'), then(), mouse(0)], 'turret'], [[mouse(2, true)], 'zoom'], [[mouse(1)], 'guns'],
  ],
  c4: () => [
    [[key('Digit5'), then(), mouse(0), then(), key('KeyF')], 'radio'], [[key('Digit5'), then(), key('KeyT'), then(), mouse(0)], 'timer'], [[icon('eye'), plus(), key('KeyE')], 'defuse'],
  ],
  water: () => [[[key('KeyW', true), plus(), icon('down')], 'dive'], [[key('Space', true)], 'surface']],
};
/** A new element with the text `k`; it follows the language. */
function word(tag, cls, k) {
  const n = el(tag, cls);
  say(n, k);
  return n;
}
/** A button for each language, each in its own language. `onPick` runs after the change. */
function langButtons(box, cls, onPick) {
  const nodes = LANGS.map(([id, name]) => {
    const b = el('button', cls, name);
    b.type = 'button';
    b.lang = id;
    b.addEventListener('click', () => { setLang(id); onPick?.(); });
    box.append(b);
    return b;
  });
  const mark = () => nodes.forEach((b) => { b.classList.toggle('on', b.lang === lang()); b.setAttribute('aria-pressed', String(b.lang === lang())); });
  mark();
  onLang(mark);
  return nodes;
}

/**
 * @param {object} o
 * @param {object} o.gfx          the graphics options (changed in place)
 * @param {object} o.defaults     their defaults
 * @param {() => void} o.onGfx    an option changed: store and apply
 * @param {() => void} o.onOpts   `opts` changed: apply
 * @param {(id: string) => void} o.onPage   page `id` opens
 * @param {() => void} o.onLook   the player took another look
 */
export function createMenu({ gfx, defaults, onGfx, onOpts, onPage, onLook }) {
  const overlay = $('overlay'), stages = [...overlay.querySelectorAll('.stage')];
  let page = 'menu', opener = null;

  // ---- the size of the stages
  function fit() {
    const w = innerWidth, h = innerHeight, cover = Math.max(w / 1920, h / 1080), contain = Math.min(w / 1920, h / 1080);
    const root = document.documentElement.style;
    root.setProperty('--cover', cover);
    root.setProperty('--contain', contain);
    // the door and the list stay in the window: they are right of the middle of the picture, and at its bottom
    root.setProperty('--door-x', `${Math.min(0, Math.max(w - 1920 * cover, w / 2 - 1050 * cover))}px`);
    root.setProperty('--door-y', `${h - 1080 * cover}px`);
    root.setProperty('--page-x', `${(w - 1920 * contain) / 2}px`);
    root.setProperty('--hud', (opts.hud / 100) * Math.min(1.6, Math.max(0.7, contain)));
  }
  addEventListener('resize', fit);

  // ---- pages and focus
  const focusable = () => [...$(page).querySelectorAll('button, input')].filter((n) => !n.disabled && n.offsetParent !== null);
  function show(id, from = null) {
    if (id !== 'menu') opener = from;
    if (from?.dataset.tab) setSetTab(from.dataset.tab);
    page = id;
    capture = null;
    for (const s of stages) s.hidden = s.id !== id;
    overlay.classList.toggle('paged', id !== 'menu');
    if (id === 'controls') renderKeys();
    onPage(id);
    if (id === 'menu') { (opener ?? focusable().find((n) => n.classList.contains('first')))?.focus(); opener = null; }
    else $(id).querySelector('[role=tab][aria-selected=true], input')?.focus();
  }
  overlay.addEventListener('click', (e) => {
    const b = e.target.closest('[data-page], .back');
    if (b) show(b.dataset.page ?? 'menu', b.dataset.page ? b : null);
  });
  // one mark in the list: the mouse moves the focus
  for (const id of ['list', 'langs']) $(id).addEventListener('mouseover', (e) => { const b = e.target.closest('button:not(:disabled)'); if (b && document.activeElement.tagName !== 'INPUT') b.focus(); });
  for (const b of overlay.querySelectorAll('.back')) b.innerHTML = glyph('left');

  // The arrows go to the nearest control in their direction; left and right move a slider or the text cursor.
  function move(dx, dy) {
    const from = document.activeElement, all = focusable();
    if (!all.includes(from)) { all[0]?.focus(); return; }
    const a = from.getBoundingClientRect(), ax = a.left + a.width / 2, ay = a.top + a.height / 2;
    let best = null, score = Infinity;
    for (const n of all) {
      if (n === from) continue;
      const b = n.getBoundingClientRect(), x = b.left + b.width / 2 - ax, y = b.top + b.height / 2 - ay;
      const along = x * dx + y * dy, across = Math.abs(x * dy) + Math.abs(y * dx);
      if (along < 4) continue;
      const s = along + 2.5 * across;
      if (s < score) { score = s; best = n; }
    }
    best?.focus();
  }
  const ARROWS = { ArrowUp: [0, -1], ArrowDown: [0, 1], ArrowLeft: [-1, 0], ArrowRight: [1, 0] };
  /** A key while a menu shows. */
  function keydown(e) {
    if (capture) {
      e.preventDefault();
      if (e.repeat) return;
      if (e.code !== 'Escape' && canBind(e.code)) { bind(capture, e.code); selected = capture; }
      capture = null;
      renderKeys();
      $('keyrow').querySelector('button')?.focus();
      return;
    }
    const n = e.target, range = n.type === 'range', text = n.type === 'text' || n.type === 'password';
    if (e.code === 'Escape' && page !== 'menu') { e.preventDefault(); show('menu'); return; }
    if (e.code === 'Enter' && n.type === 'checkbox') { e.preventDefault(); n.click(); return; }
    const to = ARROWS[e.code];
    if (!to || (to[0] && (range || text))) return;
    e.preventDefault();
    move(...to);
  }

  // ---- tabs
  function tabs(box, list, pick) {
    const nodes = list.map((o) => {
      const b = el('button', '');
      b.type = 'button';
      b.setAttribute('role', 'tab');
      if (o.icon) b.append(icon(o.icon));
      b.append(word('span', '', o.key));
      b.addEventListener('click', () => set(o.id));
      return [o.id, b];
    });
    const set = (id) => { for (const [i, b] of nodes) b.setAttribute('aria-selected', String(i === id)); pick(id); };
    box.append(...nodes.map(([, b]) => b));
    return set;
  }

  // ---- the keys
  let tab = 'foot', selected = 'KeyE', capture = null, mouseAt = -1;
  function renderKeys() {
    const T = TABS.find((o) => o.id === tab), acts = T.slots(), board = $('keyboard');
    if (mouseAt < 0 && !acts[selected]) selected = Object.keys(acts)[0];
    const focus = document.activeElement?.dataset?.code;
    board.replaceChildren();
    ROWS.forEach((row, y) => {
      let x = 0;
      for (const [code, w = 1] of row) {
        const width = w * (KEY + GAP) - GAP, s = code && slot(code), act = code === 'Escape' ? ['pause', 'pause'] : s && acts[s];
        const b = el(act && code !== 'Escape' ? 'button' : 'div', `key${act ? ' used' : ''}${mouseAt < 0 && act && s === selected ? ' on' : ''}`);
        if (b.tagName === 'BUTTON') {
          b.type = 'button';
          b.dataset.code = code;
          b.setAttribute('aria-label', `${keyName(code)}: ${t(`keys.${act[1]}`)}`);
          b.addEventListener('click', () => {
            if (mouseAt < 0 && selected === s) capture = s;      // a second click: the new key
            selected = s;
            mouseAt = -1;
            renderKeys();
          });
        }
        b.style.cssText = `left:${x}px;top:${y * (KEY + GAP)}px;width:${width}px`;
        if (code) b.append(el('b', '', keyName(code)));
        if (act) b.append(picture(act[0]));
        board.append(b);
        x += width + GAP;
      }
    });
    if (focus) board.querySelector(`[data-code="${focus}"]`)?.focus();
    renderRow(acts);
    [...$('mousepad').querySelectorAll('button')].forEach((b, i) => b.classList.toggle('on', i === mouseAt));
    $('combos').replaceChildren(...COMBOS[tab]().map(([parts, text]) => { const n = el('p'); n.append(...parts, el('span', '', t(`combo.${text}`))); return n; }));
  }
  function renderRow(acts) {
    const row = $('keyrow'), act = mouseAt >= 0 ? MOUSE[mouseAt] : acts[selected];
    const parts = [picture(act[0]), el('strong', '', t(`keys.${act[1]}`))];
    if (mouseAt >= 0) parts.push(mouse([0, 2, 1][mouseAt]));
    else if (capture) parts.push(keycap('…', 'wait'), el('em', '', t('keys.press')));
    else {
      const change = el('button', 'text', t('keys.change'));
      change.type = 'button';
      change.addEventListener('click', () => { capture = selected; renderKeys(); });
      parts.push(keycap(label(selected)), change);
    }
    const end = el('span', 'end');
    if (act[2]) {
      const l = el('label', 'swap'), box = el('input');
      box.type = 'checkbox';
      box.checked = opts[act[2]];
      box.setAttribute('aria-label', t('keys.toggleLabel'));
      box.addEventListener('change', () => { opts[act[2]] = box.checked; storeOpts(); });
      l.append(el('span', '', t('keys.hold')), box, el('i'), el('span', '', t('keys.toggle')));
      end.append(l);
    }
    const reset = el('button', 'text', t('keys.reset'));
    reset.type = 'button';
    reset.addEventListener('click', () => { resetKeys(); capture = null; renderKeys(); });
    end.append(reset);
    row.replaceChildren(...parts, end);
  }
  const setKeyTab = tabs($('keytabs'), TABS, (id) => { tab = id; capture = null; mouseAt = -1; if (page === 'controls') renderKeys(); });
  $('mousepad').innerHTML = '<svg viewBox="0 0 342 462" aria-hidden="true"><path class="shell" d="M66 150C66 60 110 14 171 14s105 46 105 136v150c0 90-44 146-105 146S66 390 66 300z"/><path d="M66 178h210M171 14v40M171 146v32"/><rect x="153" y="54" width="36" height="92" rx="18"/></svg>';
  MOUSE.forEach((m, i) => {
    const b = el('button', `m${i}`);
    b.type = 'button';
    b.setAttribute('data-t-aria-label', `keys.${m[1]}`);
    b.append(i === 2 ? gunIcon(carried(loadKit())[0]) : icon(m[0]));
    b.addEventListener('click', () => { mouseAt = i; capture = null; renderKeys(); });
    $('mousepad').append(b);
  });
  setKeyTab('foot');
  onLang(() => { if (page === 'controls') renderKeys(); });

  // ---- the settings
  const breakers = $('breakers');
  for (const [name, pic] of BREAKERS) {
    const l = el('label', 'breaker'), box = el('input');
    box.type = 'checkbox';
    box.name = name;
    const plate = el('span', 'plate');
    plate.append(icon(pic), el('i'));
    l.append(box, plate, word('span', 'name', `gfx.${name}`));
    breakers.append(l);
  }
  const presetNodes = [['set.low', LOW], ['set.medium', defaults], ['set.high', HIGH]].map(([k, set]) => {
    const b = word('button', 'text', k);
    b.type = 'button';
    b.addEventListener('click', () => { Object.assign(gfx, set); syncGfx(); onGfx(); });
    $('gfxpresets').append(b);
    return [b, set];
  });
  const percent = (range) => { range.closest('.slide').querySelector('output').textContent = `${range.value} %`; };
  const gfxInputs = [...document.querySelectorAll('#gfx input')];
  function syncGfx() {
    for (const n of gfxInputs) {
      if (n.type === 'checkbox') n.checked = !!gfx[n.name];
      else { n.value = gfx[n.name]; percent(n); }
    }
    for (const [b, set] of presetNodes) b.classList.toggle('on', Object.keys(LOW).every((k) => gfx[k] === set[k]));
  }
  for (const n of gfxInputs) n.addEventListener('input', () => { gfx[n.name] = n.type === 'checkbox' ? n.checked : +n.value; syncGfx(); onGfx(); });
  syncGfx();

  function applyOpts() {
    fit();
    $('minimap').hidden = !opts.minimap;
    $('perf').hidden = !opts.perf;
    onOpts();
  }
  function storeOpts() {
    try { localStorage.setItem(OPTS_KEY, JSON.stringify(opts)); } catch { /* no storage: for this page only */ }
    applyOpts();
  }
  for (const n of document.querySelectorAll('.opts input')) {
    if (n.type === 'checkbox') n.checked = opts[n.name];
    else { n.value = opts[n.name]; percent(n); }
    n.addEventListener('input', () => {
      if (n.type === 'checkbox') opts[n.name] = n.checked;
      else { opts[n.name] = +n.value; percent(n); }
      storeOpts();
    });
  }
  const setSetTab = tabs($('settabs'), ['gfx', 'sound', 'mouse', 'screen', 'lang', 'profile'].map((id) => ({ id, key: { lang: 'menu.language', profile: 'profile.title' }[id] ?? `set.${id}` })), (id) => {
    for (const box of document.querySelectorAll('#settings .tab')) box.hidden = box.dataset.tab !== id;
  });
  setSetTab('gfx');
  langButtons($('setlangs'), 'text');

  // ---- the look behind the peephole
  let looks = [], look = 0;
  function setLook(i) {
    if (!looks.length) return;
    look = (i + looks.length) % looks.length;
    $('face').src = asset(`ui/look_${look}.webp`);
    $('face').alt = named(looks[look]);
  }
  $('lookprev').innerHTML = $('looknext').innerHTML = '<svg viewBox="0 0 34 62" aria-hidden="true"><path d="M28 6L8 31l20 25"/></svg>';
  $('lookprev').addEventListener('click', () => { setLook(look - 1); onLook(); });
  $('looknext').addEventListener('click', () => { setLook(look + 1); onLook(); });
  onLang(() => setLook(look));

  // absolute: a url() in a custom property counts from the style sheet that uses it
  const picUrl = (name) => `url("${new URL(asset(name), document.baseURI).href}")`;
  overlay.style.setProperty('--door', picUrl('ui/door.webp'));
  overlay.style.setProperty('--wall', picUrl('ui/wall.webp'));
  // CSS asks for the wall only when a page opens, behind the models of the game in the queue: ask now
  new Image().src = asset('ui/wall.webp');

  return {
    show, keydown, fit, applyOpts,
    get page() { return page; },
    get look() { return look; },
    /** The first screen: the languages only, without the door and the list, until the player takes one. */
    askLang() {
      return new Promise((done) => {
        overlay.classList.add('ask');
        $('langs').hidden = false;
        const nodes = langButtons($('langs'), '', () => {
          overlay.classList.remove('ask');
          $('langs').hidden = true;
          done();
        });
        (nodes.find((b) => b.lang === lang()) ?? nodes[0]).focus();
      });
    },
    /** The next first page opens with the focus on `node`. */
    returnTo(node) {
      opener = node;
      if (page === 'menu') node.focus();
    },
    set look(i) { setLook(i); },
    /** The names of the looks (chars_meta.json) and the chosen one. */
    setLooks(names, i) { looks = names; setLook(names[i] ? i : 0); },
    /** `paused` = a game runs behind the menu: the list without the door. */
    set paused(on) {
      overlay.classList.toggle('start', !on);
      overlay.classList.toggle('pause', on);
    },
    /** The meter of the settings: frames in a second and ms of a frame; null = the game does not run yet. */
    meter(fps, ms) {
      if (page !== 'settings') return;
      const text = fps === null ? '---' : String(Math.min(999, fps)).padStart(3, '0');
      [...$('meterfps').children].forEach((n, i) => { n.textContent = text[i]; });
      if (ms === null) say($('meterms'), 'set.noFrame');
      else say($('meterms'), 'set.frame', { n: Math.round(ms) });
      $('meterdisc').style.left = `${100 * Math.min(1, (ms ?? 0) / MS_MAX)}%`;
    },
    /** Buttons with a pictogram: `list` = [{ icon, key (of its text), on() }]; returns them. */
    picks(box, list) {
      const nodes = list.map((p) => {
        const b = el('button');
        b.type = 'button';
        fill(b, [icon(p.icon), word('span', '', p.key)]);
        b.addEventListener('click', p.on);
        return b;
      });
      box.append(...nodes);
      return nodes;
    },
    /** The key that a slot has now (for the checks). */
    keyFor,
  };
}
