import { createMenu } from './menu.js';
import { asset, preload } from './assets.js';
import { chosen, lang, onLang, say, t, translate } from './i18n.js';
import { CODE_MIN, profile } from './profile.js';
import { el, glyph } from './glyphs.js';

// The start page: the language (the first screen of a new player), the menus, the name and the profile of the player, without three.js, Rapier and the code of the game. main.js has
// all of that. It loads with the first choice (or at once with ?debug) and takes the menu from here.

const $ = (id) => document.getElementById(id);
const overlay = $('overlay'), nameInput = $('name'), codeInput = $('code'), playBtn = $('play'), netStatus = $('netstatus'), status = $('status');

document.documentElement.lang = lang();
translate();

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
// main.js sets this key while the world loads. It is still there when the tab stopped or the graphics card failed:
// this visit then starts with light graphics; the stored options stay.
export const LOADING_KEY = 'k16.loading';
const unfinished = localStorage.getItem(LOADING_KEY) !== null;
if (unfinished) {
  localStorage.removeItem(LOADING_KEY);
  Object.assign(gfx, { ao: false, shadows: false, grass: false, trees3d: false, dof: false, scale: 60 });
}

/** What the running game does when the player changes something in the menus; main.js sets them. */
export const on = { gfx: null, opts: null, page: null, forget: null, signed: null };
export const menu = createMenu({
  gfx, defaults: GFX_DEFAULTS,
  onGfx: () => {
    localStorage.setItem(GFX_KEY, JSON.stringify(gfx));
    on.gfx?.();
  },
  onOpts: () => on.opts?.(),
  onPage: (id) => {
    showProfile();
    on.page?.(id);
  },
  onLook: () => { profile.lookChanged = true; },
});

// ---------------------------------------------------------------- the profile: on the door and in the settings
const STATS = ['kills', 'heads', 'deaths', 'waves', 'sieges', 'quests', 'best'];
function showProfile() {
  const { on: signed, problem, stats, title } = profile, playing = !overlay.classList.contains('start'), live = !!on.signed?.();      // live: this connection has the profile
  nameInput.readOnly = signed;
  if (signed) nameInput.value = profile.name;
  $('codebox').hidden = signed;
  $('signed').hidden = !signed;
  if (signed) say($('signed').firstChild, 'profile.signedIn', { name: profile.name });
  say($('problem'), problem && `profile.${problem}`);
  $('about').hidden = signed || !!problem;
  // the page of the settings
  $('prname').hidden = !signed;
  $('prname').textContent = signed ? [profile.name, title].filter(Boolean).join(' · ') : '';
  say($('prnote'), signed ? (stats ? '' : 'profile.noStats') : problem === 'forgotten' ? 'profile.forgotten' : 'profile.guest');
  $('prstats').replaceChildren(...(stats ? STATS.flatMap((k) => [el('dt', '', t(`profile.${k}`)), el('dd', '', String(stats[k] ?? 0))]) : []));
  for (const b of document.querySelectorAll('.signout')) b.hidden = !signed || playing;
  $('forget').hidden = !signed || !live;
  $('forgetplay').hidden = !signed || live;
  $('forgetask').hidden = true;
}
function showCode(on) {
  codeInput.type = on ? 'text' : 'password';
  $('codeshow').innerHTML = glyph('eye');
  $('codeshow').classList.toggle('off', !on);
  $('codeshow').setAttribute('aria-pressed', String(on));
}
$('codeshow').addEventListener('click', () => {
  showCode(codeInput.type === 'password');
  codeInput.focus();
});
showCode(false);
profile.onChange((look) => {
  if (look !== undefined) {
    menu.look = look;
    localStorage.setItem('k16.look', String(menu.look));
  }
  if (profile.on) {
    codeInput.value = '';
    showCode(false);
    localStorage.setItem('k16.name', profile.name);
  }
  showProfile();
  // the server refused the sign-in: the field that needs a new text
  if (['pass', 'expired', 'taken', 'many'].includes(profile.problem)) {
    menu.returnTo(codeInput);
    codeInput.select();
  }
});
onLang(showProfile);
for (const b of document.querySelectorAll('.signout')) b.addEventListener('click', () => {
  profile.clear();
  if (menu.page === 'menu') codeInput.focus();
  else $('settabs').querySelector('[aria-selected=true]').focus();
});
$('forget').addEventListener('click', () => {
  $('forget').hidden = true;
  $('forgetask').hidden = false;
  $('forgetno').focus();
});
$('forgetno').addEventListener('click', () => { showProfile(); $('forget').focus(); });
$('forgetyes').addEventListener('click', () => {
  on.forget();
  $('settabs').querySelector('[aria-selected=true]').focus();
});

// ---------------------------------------------------------------- the choice
/** The door and the choice take no input: the game loads or runs. */
export function lock(on) { $('join').hidden = $('fields').disabled = on; }
let main = null;        // main.js, from the first choice on
async function enter(choose) {
  if (!main) {
    lock(true);
    say(netStatus, '');
    say(status, 'load.game');
    preload();
    try {
      main = await import('./main.js');
    } catch (e) {
      // no network, no WebGL, or a deploy after this page was opened: the code that it asks for is not there any more
      console.error(e);
      say(status, 'load.failedReload', { why: e.message });
      lock(false);
      return;
    }
  }
  choose(main);
}
function startPlay() {
  const name = nameInput.value.trim(), code = codeInput.value;
  if (!name) {
    say(netStatus, 'menu.noName');
    nameInput.focus();
    return;
  }
  if (!profile.on && code && code.length < CODE_MIN) {
    say($('problem'), 'profile.short');
    $('about').hidden = true;
    codeInput.focus();
    return;
  }
  localStorage.setItem('k16.name', name);
  const { look } = menu, access = profile.access(code);
  localStorage.setItem('k16.look', String(look));
  showProfile();
  document.activeElement.blur();     // else the field takes the game keys
  enter((m) => m.play(name, look, access));
}
$('entry').addEventListener('submit', (e) => {
  e.preventDefault();
  startPlay();
});
$('spectate').addEventListener('click', () => {
  document.activeElement.blur();
  enter((m) => m.spectate());
});
addEventListener('keydown', (e) => {
  if (overlay.classList.contains('hidden')) return;
  menu.keydown(e);
});

// the 12 looks of the characters (blender/build_chars.py, build_elders.py): body and clothes, sent to the server on `join`
fetch(asset('chars_meta.json')).then((r) => r.json()).then((m) => {
  menu.setLooks(m.looks.map((l) => l.name), +(localStorage.getItem('k16.look') ?? 0));
}).catch((e) => console.error('chars_meta.json', e));
nameInput.value = profile.name ?? localStorage.getItem('k16.name') ?? '';
menu.applyOpts();
showProfile();
if (unfinished) say(netStatus, 'load.light');
const ready = () => (nameInput.value ? playBtn : nameInput).focus();
if (chosen()) ready();
else menu.askLang().then(ready);

// The large files and the libraries download while the player is in the menu. The code of the game and the world wait for
// the choice.
if (!navigator.connection?.saveData) {
  // the libraries first: they are small, and the game cannot start without them (main.js reports a fault)
  Promise.allSettled([import('three'), import('@dimforge/rapier3d-compat')]).then(preload);
}
if (new URLSearchParams(location.search).has('debug')) import('./main.js');      // scripted checks use window.k16 without the start panel
