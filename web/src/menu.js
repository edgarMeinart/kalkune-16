import { el, fill, glyph, gunIcon, icon, keycap } from './glyphs.js';
import { bind, canBind, keyFor, keyName, label, resetKeys, slot } from './binds.js';
import { asset } from './assets.js';
import { carried, loadKit } from './arsenal.js';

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
const BREAKERS = [
  ['aa', 'edge', 'Края MSAA'], ['fxaa', 'edge', 'Края FXAA'], ['dynres', 'gauge', 'Держать 60'], ['ao', 'ao', 'Тень в углах'], ['shadows', 'shadow', 'Живые тени'],
  ['bump', 'bump', 'Рельеф стен'], ['lod', 'far', 'Проще вдали'], ['grass', 'grass', 'Трава'], ['trees3d', 'tree', 'Объёмные деревья'], ['ssr', 'puddle', 'Отражения в лужах'],
  ['bloom', 'glow', 'Свечение'], ['rays', 'rays', 'Лучи света'], ['dof', 'blur', 'Размытие вне прицела'],
];
const LOW = { aa: false, fxaa: false, dynres: true, ao: false, shadows: false, bump: false, lod: true, grass: false, trees3d: false, ssr: false, bloom: false, rays: false, dof: false, scale: 70 };
const HIGH = { ...Object.fromEntries(Object.keys(LOW).map((k) => [k, true])), fxaa: false, scale: 100 };
const MS_MAX = 20;           // ms of a frame at the right end of the meter

// ---------------------------------------------------------------- the keys: what each slot does
const MOVE = { KeyW: ['up', 'Вперёд'], KeyS: ['down', 'Назад'], KeyA: ['left', 'Влево'], KeyD: ['right', 'Вправо'] };
const COMMON = { KeyM: ['map', 'Карта'], KeyP: ['sun', 'Время и погода'] };
const CROUCH = ['crouch', 'Присесть', 'crouchToggle'];
// [pictogram or gun, name, the option `press in place of hold`]
const TABS = [
  { id: 'foot', icon: 'stand', name: 'Пешком', slots: () => {
    const guns = carried(loadKit());
    return {
      ...MOVE, ...COMMON, ShiftLeft: ['run', 'Бежать, в прицеле — не дышать'], Space: ['jump', 'Прыжок, у окна — выпрыгнуть'], KeyC: CROUCH, ControlLeft: CROUCH, KeyZ: ['prone', 'Лечь, встать'],
      KeyE: ['door', 'Открыть, включить, сесть в машину'], KeyV: ['bipod', 'У окна: оружие на подоконник'], KeyQ: ['peekL', 'Держать: выглянуть влево'], KeyX: ['peekR', 'Держать: выглянуть вправо'], KeyR: ['reload', 'Перезарядить'], KeyB: ['mode', 'Режим огня'], KeyN: ['torch', 'Фонарь или лазер'], KeyI: ['bag', 'Снаряжение'], KeyG: ['gr0', 'Держать: выдернуть чеку, отпустить: бросить гранату'], KeyH: ['gr2', 'Следующая граната'],
      Digit1: [guns[0], 'Основное оружие 1'], Digit2: [guns[1], 'Основное оружие 2'], Digit3: [guns[2], 'Пистолет'], Digit4: [guns[3], 'РПГ-7'], Digit5: [guns[4], 'C4'],
    };
  } },
  { id: 'car', icon: 'car', name: 'Машина', slots: () => ({
    ...COMMON, KeyW: ['gas', 'Газ'], KeyS: ['brake', 'Тормоз, потом задний ход'], KeyA: ['wheel', 'Руль влево'], KeyD: ['wheel', 'Руль вправо'], Space: ['brake', 'Тормоз'],
    ShiftLeft: ['park', 'Ручник'], KeyE: ['exit', 'Выйти'], KeyV: ['cam', 'Вид: глаза, сзади, дрон'], KeyQ: ['lean', 'Высунуться из окна'], KeyL: ['beam', 'Фары'], KeyH: ['horn', 'Гудок'],
    KeyR: ['reload', 'Перезарядить'],
  }) },
  { id: 'btr', icon: 'btr', name: 'БТР', slots: () => ({
    ...COMMON, KeyW: ['gas', 'Газ, на воде — водомёт'], KeyS: ['brake', 'Тормоз, потом задний ход'], KeyA: ['wheel', 'Руль влево'], KeyD: ['wheel', 'Руль вправо'], Space: ['brake', 'Тормоз'],
    ShiftLeft: ['park', 'Ручник'], KeyE: ['exit', 'Выйти'], KeyV: ['cam', 'Вид: изнутри, сзади, дрон'], KeyQ: ['eye', 'Наводчик: от прицела в башню'], KeyL: ['beam', 'Фары'], KeyH: ['horn', 'Гудок'],
    KeyX: ['kpvt', 'КПВТ или ПКТ'], KeyR: ['reload', 'Новая лента'],
    Digit1: ['wheel', 'Место водителя'], Digit2: ['eye', 'Место командира'], Digit3: ['aim', 'Место наводчика'], Digit4: ['people', 'В десант'], Digit5: ['people', 'В десант'],
  }) },
  { id: 'c4', icon: 'c4', name: 'C4', slots: () => ({ Digit5: ['c4', 'Взять заряд'], KeyT: ['timer', 'Таймер или радио'], KeyF: ['radio', 'Взорвать по радио'], KeyE: ['check', 'Обезвредить'] }) },
  { id: 'water', icon: 'water', name: 'Вода', slots: () => ({ ...MOVE, Space: ['up', 'Всплыть'], KeyC: ['down', 'Нырнуть'], ControlLeft: ['down', 'Нырнуть'], ShiftLeft: ['run', 'Плыть быстрее'] }) },
];
const MOUSE = [['fire', 'Огонь, заложить C4'], ['aim', 'Прицелиться', 'aimToggle'], ['bag', 'Круг оружия; колесо — следующее оружие']];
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
// the steps of the combinations; a line under a key = hold it
const COMBOS = {
  foot: () => [
    [[mouse(2, true), plus(), key('ShiftLeft', true)], 'задержать дыхание'], [[mouse(1, true), then(), icon('right'), then(), mouse(1)], 'круг оружия'], [[key('KeyZ'), then(), icon('bipod')], 'пулемёт на сошки'], [[icon('eye'), plus(), key('KeyV'), then(), mouse(0)], 'с подоконника'], [[icon('eye'), plus(), key('Space')], 'выпрыгнуть из окна'],
    [[key('ShiftLeft', true), plus(), key('KeyW', true)], 'бежать'], [[icon('ladder'), plus(), key('KeyW', true)], 'лезть по лестнице'], [[key('KeyQ', true), plus(), mouse(2, true), plus(), mouse(0)], 'стрелять из-за угла'], [[key('KeyG', true), plus(), mouse(2, true)], 'бросок снизу'], [[icon('shop'), plus(), key('KeyE')], 'купить оружие'], [[key('KeyM'), then(), key('Digit1'), key('Digit2')], 'слои карты'],
  ],
  car: () => [
    [[key('KeyE'), then(), key('Digit1'), icon('right'), key('Digit5')], 'выбрать место'], [[key('KeyQ'), then(), mouse(0)], 'стрелять из окна'], [[icon('brake'), then(), key('KeyS', true)], 'задний ход'],
    [[key('KeyQ'), then(), key('Digit4'), then(), mouse(0)], 'РПГ из окна'],
  ],
  btr: () => [
    [[key('KeyE'), then(), key('Digit1'), icon('right'), key('Digit8')], 'сесть'], [[key('Digit3'), then(), mouse(0)], 'стрелять из башни'], [[mouse(2, true)], 'прицел ближе'], [[mouse(1)], 'КПВТ — ПКТ'],
  ],
  c4: () => [
    [[key('Digit5'), then(), mouse(0), then(), key('KeyF')], 'взорвать по радио'], [[key('Digit5'), then(), key('KeyT'), then(), mouse(0)], 'на таймер'], [[icon('eye'), plus(), key('KeyE')], 'обезвредить'],
  ],
  water: () => [[[key('KeyW', true), plus(), icon('down')], 'нырнуть взглядом вниз'], [[key('Space', true)], 'к поверхности']],
};

/**
 * @param {object} o
 * @param {object} o.gfx          the graphics options (changed in place)
 * @param {object} o.defaults     their defaults
 * @param {() => void} o.onGfx    an option changed: store and apply
 * @param {() => void} o.onOpts   `opts` changed: apply
 * @param {(id: string) => void} o.onPage   page `id` opens
 */
export function createMenu({ gfx, defaults, onGfx, onOpts, onPage }) {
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
  $('list').addEventListener('mouseover', (e) => { const b = e.target.closest('button:not(:disabled)'); if (b && document.activeElement !== $('name')) b.focus(); });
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
    const n = e.target, range = n.type === 'range', text = n.type === 'text';
    if (e.code === 'Escape' && page !== 'menu') { e.preventDefault(); show('menu'); return; }
    if (e.code === 'Enter' && n.type === 'checkbox') { e.preventDefault(); n.click(); return; }
    const to = ARROWS[e.code];
    if (!to || (to[0] && (range || text))) return;
    e.preventDefault();
    move(...to);
  }

  // ---- tabs
  function tabs(box, list, pick) {
    const nodes = list.map((t) => {
      const b = el('button', '');
      b.type = 'button';
      b.setAttribute('role', 'tab');
      if (t.icon) b.append(icon(t.icon));
      b.append(t.name);
      b.addEventListener('click', () => set(t.id));
      return [t.id, b];
    });
    const set = (id) => { for (const [i, b] of nodes) b.setAttribute('aria-selected', String(i === id)); pick(id); };
    box.append(...nodes.map(([, b]) => b));
    return set;
  }

  // ---- the keys
  let tab = 'foot', selected = 'KeyE', capture = null, mouseAt = -1;
  function renderKeys() {
    const T = TABS.find((t) => t.id === tab), acts = T.slots(), board = $('keyboard');
    if (mouseAt < 0 && !acts[selected]) selected = Object.keys(acts)[0];
    const focus = document.activeElement?.dataset?.code;
    board.replaceChildren();
    ROWS.forEach((row, y) => {
      let x = 0;
      for (const [code, w = 1] of row) {
        const width = w * (KEY + GAP) - GAP, s = code && slot(code), act = code === 'Escape' ? ['pause', 'Пауза'] : s && acts[s];
        const b = el(act && code !== 'Escape' ? 'button' : 'div', `key${act ? ' used' : ''}${mouseAt < 0 && act && s === selected ? ' on' : ''}`);
        if (b.tagName === 'BUTTON') {
          b.type = 'button';
          b.dataset.code = code;
          b.setAttribute('aria-label', `${keyName(code)}: ${act[1]}`);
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
    $('combos').replaceChildren(...COMBOS[tab]().map(([parts, text]) => { const n = el('p'); n.append(...parts, el('span', '', text)); return n; }));
  }
  function renderRow(acts) {
    const row = $('keyrow'), act = mouseAt >= 0 ? MOUSE[mouseAt] : acts[selected];
    const parts = [picture(act[0]), el('strong', '', act[1])];
    if (mouseAt >= 0) parts.push(mouse([0, 2, 1][mouseAt]));
    else if (capture) parts.push(keycap('…', 'wait'), el('em', '', 'нажми новую клавишу, Esc — отмена'));
    else {
      const change = el('button', 'text', 'сменить');
      change.type = 'button';
      change.addEventListener('click', () => { capture = selected; renderKeys(); });
      parts.push(keycap(label(selected)), change);
    }
    const end = el('span', 'end');
    if (act[2]) {
      const l = el('label', 'swap'), box = el('input');
      box.type = 'checkbox';
      box.checked = opts[act[2]];
      box.setAttribute('aria-label', 'Нажать вместо держать');
      box.addEventListener('change', () => { opts[act[2]] = box.checked; storeOpts(); });
      l.append(el('span', '', 'держать'), box, el('i'), el('span', '', 'нажать'));
      end.append(l);
    }
    const reset = el('button', 'text', 'сбросить всё');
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
    b.setAttribute('aria-label', m[1]);
    b.append(i === 2 ? gunIcon(carried(loadKit())[0]) : icon(m[0]));
    b.addEventListener('click', () => { mouseAt = i; capture = null; renderKeys(); });
    $('mousepad').append(b);
  });
  setKeyTab('foot');

  // ---- the settings
  const breakers = $('breakers');
  for (const [name, pic, text] of BREAKERS) {
    const l = el('label', 'breaker'), box = el('input');
    box.type = 'checkbox';
    box.name = name;
    const plate = el('span', 'plate');
    plate.append(icon(pic), el('i'));
    l.append(box, plate, el('span', 'name', text));
    breakers.append(l);
  }
  const presetNodes = [['Слабый ПК', LOW], ['Средний', defaults], ['Всё', HIGH]].map(([text, set]) => {
    const b = el('button', 'text', text);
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
  tabs($('settabs'), [{ id: 'gfx', name: 'Графика' }, { id: 'sound', name: 'Звук' }, { id: 'mouse', name: 'Мышь' }, { id: 'screen', name: 'Экран' }], (id) => {
    for (const t of document.querySelectorAll('#settings .tab')) t.hidden = t.dataset.tab !== id;
  })('gfx');

  // ---- the look behind the peephole
  let looks = [], look = 0;
  function setLook(i) {
    if (!looks.length) return;
    look = (i + looks.length) % looks.length;
    $('face').src = asset(`ui/look_${look}.webp`);
    $('face').alt = looks[look];
  }
  $('lookprev').innerHTML = $('looknext').innerHTML = '<svg viewBox="0 0 34 62" aria-hidden="true"><path d="M28 6L8 31l20 25"/></svg>';
  $('lookprev').addEventListener('click', () => setLook(look - 1));
  $('looknext').addEventListener('click', () => setLook(look + 1));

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
      $('meterms').textContent = ms === null ? 'кадр —' : `кадр ${Math.round(ms)} мс`;
      $('meterdisc').style.left = `${100 * Math.min(1, (ms ?? 0) / MS_MAX)}%`;
    },
    /** Buttons with a pictogram: `list` = [{ icon, text, on() }]; returns them. */
    picks(box, list) {
      const nodes = list.map((p) => {
        const b = el('button');
        b.type = 'button';
        fill(b, [icon(p.icon), p.text]);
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
