import { createMenu } from './menu.js';
import { asset } from './assets.js';

// The start page: the menus and the name of the player, without three.js, Rapier and the code of the game. main.js has
// all of that. It loads with the first choice (or at once with ?debug) and takes the menu from here.

const $ = (id) => document.getElementById(id);
const overlay = $('overlay'), nameInput = $('name'), playBtn = $('play'), joinBox = $('join'), netStatus = $('netstatus'), status = $('status');

// ---------------------------------------------------------------- the graphics options in localStorage
const GFX_KEY = 'k16.gfx';
// off by default (owner): the bloom (in Firefox on Windows it shows a black square now and then), the light shafts
// and the anti-aliasing
const GFX_DEFAULTS = { ao: true, shadows: true, bump: true, bloom: false, rays: false, dof: true, lod: true, grass: true, trees3d: true, aa: false,
  fxaa: false, ssr: false, scale: 100, dynres: true };
export const gfx = { ...GFX_DEFAULTS };
try {
  Object.assign(gfx, JSON.parse(localStorage.getItem(GFX_KEY) || '{}'));
} catch {
  // a broken value: the defaults
}

/** What the running game does when the player changes something in the menus; main.js sets them. */
export const on = { gfx: null, opts: null, page: null };
export const menu = createMenu({
  gfx, defaults: GFX_DEFAULTS,
  onGfx: () => {
    localStorage.setItem(GFX_KEY, JSON.stringify(gfx));
    on.gfx?.();
  },
  onOpts: () => on.opts?.(),
  onPage: (id) => on.page?.(id),
});

// ---------------------------------------------------------------- the choice
let main = null;        // main.js, from the first choice on
async function enter(choose) {
  if (!main) {
    joinBox.hidden = nameInput.disabled = true;
    netStatus.textContent = '';
    status.textContent = 'Загрузка игры…';
    try {
      main = await import('./main.js');
    } catch (e) {
      // no network, no WebGL, or a deploy after this page was opened: the code that it asks for is not there any more
      console.error(e);
      status.textContent = `Ошибка загрузки: ${e.message}. Обновите страницу (F5).`;
      joinBox.hidden = nameInput.disabled = false;
      return;
    }
  }
  choose(main);
}
function startPlay() {
  const name = nameInput.value.trim();
  if (!name) {
    netStatus.textContent = 'Введите имя';
    nameInput.focus();
    return;
  }
  localStorage.setItem('k16.name', name);
  const { look } = menu;
  localStorage.setItem('k16.look', String(look));
  nameInput.blur();     // else the name field takes the game keys
  enter((m) => m.play(name, look));
}
playBtn.addEventListener('click', startPlay);
$('spectate').addEventListener('click', () => {
  nameInput.blur();
  enter((m) => m.spectate());
});
addEventListener('keydown', (e) => {
  if (overlay.classList.contains('hidden')) return;
  if (e.target === nameInput && e.code === 'Enter') startPlay();
  else menu.keydown(e);
});

// the 8 looks of the characters (blender/build_chars.py): body and clothes, sent to the server on `join`
fetch(asset('chars_meta.json')).then((r) => r.json()).then((m) => {
  menu.setLooks(m.looks.map((l) => l.name), +(localStorage.getItem('k16.look') ?? 0));
}).catch((e) => console.error('chars_meta.json', e));
nameInput.value = localStorage.getItem('k16.name') ?? '';
menu.applyOpts();
if (!nameInput.value) nameInput.focus();
else playBtn.focus();

if (new URLSearchParams(location.search).has('debug')) import('./main.js');      // scripted checks use window.k16 without the start panel
