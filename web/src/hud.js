import { el, fill, glyph, gunIcon, icon, keycap, ring } from './glyphs.js';
import { label } from './binds.js';
import { onLang, t } from './i18n.js';

// The HUD: pictograms in place of text (AGENTS.md, section 2t). Each part keeps the signature of what it shows and
// touches the page only when it changes. Names of players go in as text nodes only.

const $ = (id) => document.getElementById(id);
const LOW_HP = 30;            // the figure and its number are red
const TICKS_MAX = 45;         // a larger magazine: tens and the rest
const SLOTS_S = 1.2;          // s: the 5 weapons after a change
const NOTE_S = 2;             // s: a note under the crosshair
const FEED_S = 6, FEED_MAX = 5;
const HURT_S = 1.4;           // s: the arc toward the shooter
const CAR_KEYS_S = 6;         // s: the keys of the seat after getting in

// The torso of each pose: the vest is a thick line on it, filled from its lower end.
const TORSO = { stand: [24, 31, 24, 15.5], crouch: [18.5, 32.5, 26.5, 21], prone: [17, 37.3, 32, 33.7] };
const SPAN = { stand: [1, 47], crouch: [8, 47], prone: [22, 44] };      // top and bottom of the figure: the level of the health
function bodySvg(pose, hp, armor) {
  const [top, bottom] = SPAN[pose], y = bottom - (bottom - top) * hp / 100;
  const [x1, y1, x2, y2] = TORSO[pose], k = armor / 100;
  const line = (x, yy, cls) => `<path class="${cls}" d="M${x1} ${y1}L${x} ${yy}"/>`;
  return `<svg viewBox="0 0 48 48" aria-hidden="true"><mask id="bodymask"><g color="#fff">${glyph(pose)}</g></mask>
    <g mask="url(#bodymask)"><rect class="lost" width="48" height="48"/><rect class="life" y="${y}" width="48" height="48"/></g>
    ${armor > 0 ? line(x2, y2, 'vest-edge') + line(x2, y2, 'vest-lost') + line(x1 + (x2 - x1) * k, y1 + (y2 - y1) * k, 'vest') : ''}</svg>`;
}

// One mark for each round, a gap after each 10.
function roundsSvg(n, max, w, h) {
  const gap = 3, ten = 5;
  let s = '';
  for (let i = 0; i < max; i++) {
    const x = i * (w + gap) + Math.floor(i / 10) * ten;
    s += `<path class="${i < n ? 'full' : 'spent'}" d="M${x} ${h}V${h * 0.38}q0-${h * 0.22} ${w / 2}-${h * 0.38}q${w / 2} ${h * 0.16} ${w / 2} ${h * 0.38}V${h}z"/>`;
  }
  const width = max * (w + gap) + Math.floor((max - 1) / 10) * ten;
  return `<svg class="rounds" width="${width}" height="${h}" viewBox="-1 -1 ${width + 2} ${h + 2}" aria-hidden="true">${s}</svg>`;
}
/** One shot, three shots and a stop, on and on. */
export const MODE_ICONS = { semi: 'semi', burst: 'burst', auto: 'mode' };

const CAR_SVG = `<svg viewBox="-14 0 158 250" aria-hidden="true">
  <rect class="tyre" x="3" y="48" width="15" height="34" rx="4"/><rect class="tyre" x="112" y="48" width="15" height="34" rx="4"/>
  <rect class="tyre" x="3" y="172" width="15" height="34" rx="4"/><rect class="tyre" x="112" y="172" width="15" height="34" rx="4"/>
  <path class="shell" d="M36 10Q65 0 94 10q12 6 12 30v170q0 28-14 32-27 6-54 0-14-4-14-32V40q0-24 12-30z"/><path class="line" d="M32 82q33-14 66 0"/>
  <rect class="lost" x="44" y="26" width="42" height="36" rx="4"/><rect class="engine" x="44" y="26" width="42" height="36" rx="4"/>
  <rect class="seat" x="34" y="98" width="27" height="27" rx="5"/><rect class="seat" x="69" y="98" width="27" height="27" rx="5"/>
  <rect class="seat" x="27" y="150" width="22" height="27" rx="5"/><rect class="seat" x="54" y="150" width="22" height="27" rx="5"/><rect class="seat" x="81" y="150" width="22" height="27" rx="5"/></svg>`;

export function createHud() {
  const ui = {
    hud: $('hud'), body: $('body'), gun: $('gun'), slots: $('slots'), car: $('car'), feed: $('feed'), note: $('toast'), hint: $('hint'), dead: $('dead'),
    acts: $('acts'), dirs: $('dirs'), breath: $('breath'), air: $('air'), boom: $('boom'),
  };
  const flash = $('flash');
  const sig = {};
  /** True when `value` is new for the part `key`. */
  const fresh = (key, value) => sig[key] !== value && ((sig[key] = value), true);

  // the texts for the screen readers in the new language: each part draws again
  onLang(() => { for (const key of Object.keys(sig)) delete sig[key]; });

  ui.body.innerHTML = '<span class="man"></span><b></b>';
  const man = ui.body.firstChild, life = ui.body.lastChild;
  const breath = ring('aim'), air = ring('lungs'), boom = ring('fire2', 'bad');
  ui.breath.append(breath);
  ui.air.append(air);
  let noteTimer = 0, slotsTimer = 0;

  // ---- the car
  const lamps = icon('beam'), park = icon('park'), foot = icon('brake'), stall = icon('gauge', 'bad ban'), flood = el('span', 'flood');
  const kmh = el('b', 'kmh'), gear = el('b', 'gear'), plan = el('span', 'plan'), carKeys = el('div', 'carkeys'), dash = el('div', 'dash');
  plan.innerHTML = CAR_SVG;
  dash.append(flood, stall, lamps, foot, park, kmh, gear, plan);
  ui.car.append(carKeys, dash);
  const tyres = [...plan.querySelectorAll('.tyre')], seats = [...plan.querySelectorAll('.seat')], engine = plan.querySelector('.engine');
  let seatKey = '', keysUntil = 0;

  let want = { key: null, parts: null, text: '' };
  const arcs = [];       // { node, yaw (rad, the way to the shooter), until }

  return {
    /** The own body; null = no body (dead, spectator, menu). */
    body(pose, hp, armor) {
      if (!fresh('body', pose && `${pose}|${hp}|${armor}`)) return;
      ui.body.hidden = !pose;
      if (!pose) return;
      ui.body.classList.toggle('bad', hp <= LOW_HP);
      ui.body.classList.toggle('prone', pose === 'prone');
      man.innerHTML = bodySvg(pose, hp, armor);
      life.textContent = hp;
      ui.body.setAttribute('aria-label', t('hud.health', { hp, armor }));
    },
    /**
     * The gun in the hand: { w, n, max, mode, c4, fuse (s, 0 = radio), radio (own radio charges), legs, rest, device,
     * reload (0..1 or null) }; null = none.
     */
    gun(g) {
      if (g?.reload != null) g.n = Math.floor(g.max * g.reload);
      if (!fresh('gun', g && Object.values(g).map((v) => (typeof v === 'number' ? Math.round(v * 20) / 20 : v)).join('|'))) return;
      ui.gun.hidden = !g;
      if (!g) return;
      const row = el('div', 'mag');
      if (g.radio) row.append(icon('radio'), el('b', '', String(g.radio)));
      if (g.c4) row.append(...(g.fuse ? [icon('timer'), el('b', '', String(g.fuse))] : [icon('radio', g.radio ? 'dim' : '')]));
      if (g.device) row.append(icon('torch'));
      if (g.legs) row.append(icon('bipod'));
      if (g.rest) row.append(icon('rest'));
      if (g.reload != null) row.append(icon('reload'));
      else if (g.mode) row.append(icon(MODE_ICONS[g.mode]));
      if (g.c4 || g.max === 1) {
        for (let i = 0; i < g.max; i++) row.append(icon(g.c4 ? 'c4' : 'bullet1', i < g.n ? '' : 'dim'));
      } else {
        const big = g.max > TICKS_MAX, tens = big ? Math.max(0, Math.ceil(g.n / 10) - 1) : 0;
        if (tens) row.append(el('b', '', `${tens}0+`));
        const rounds = el('span', g.n <= g.max * 0.2 ? 'bad' : '');
        rounds.innerHTML = big ? roundsSvg(g.n - tens * 10, 10, 11, 32) : roundsSvg(g.n, g.max, g.max > 30 ? 5 : 7, 28);
        row.append(rounds);
      }
      ui.gun.replaceChildren(gunIcon(g.w), row);
      ui.gun.classList.toggle('loading', g.reload != null);
      ui.gun.setAttribute('aria-label', t('hud.ammo', { n: g.n, max: g.max }));
    },
    /** The carried weapons for a moment, `w` = the one in the hand. */
    slots(list, w) {
      ui.slots.replaceChildren(...list.map((x) => gunIcon(x, x === w ? 'on' : '')));
      ui.slots.classList.add('on');
      clearTimeout(slotsTimer);
      slotsTimer = setTimeout(() => ui.slots.classList.remove('on'), SLOTS_S * 1000);
    },
    /** A note for NOTE_S s: `parts` = pictograms and short texts; `text` for a screen reader. */
    note(parts, text) {
      fill(ui.note, parts, text);
      clearTimeout(noteTimer);
      noteTimer = setTimeout(() => ui.note.replaceChildren(), NOTE_S * 1000);
    },
    /** What key E does here; null = nothing. `key` = the slot of the key, '' = none. */
    hint(key, parts = null, text = '') { want = { key, parts, text }; },
    /** The last hint of this frame goes to the page. */
    showHint() {
      const { key, parts, text } = want;
      if (!fresh('hint', key === null ? null : `${key && label(key)}|${text}`)) return;
      ui.hint.hidden = key === null;
      if (key !== null) fill(ui.hint, key ? [keycap(label(key)), ...parts()] : parts(), text);
    },
    /** What the keys do at a window: [[slot of the key, pictogram, its class, text]]. */
    acts(list) {
      if (!fresh('acts', list.map(([k, pic, cls]) => `${label(k)}|${pic}|${cls}`).join())) return;
      ui.acts.hidden = !list.length;
      fill(ui.acts, list.flatMap(([k, pic, cls]) => [keycap(label(k)), icon(pic, cls)]), list.map(([k, , , text]) => `${label(k)}: ${text}`).join(', '));
    },
    get hintText() { return want.key === null ? '' : want.text; },
    /** A line of the feed. */
    feed(parts, text) {
      const row = el('div');
      fill(row, parts, text);
      ui.feed.append(row);
      while (ui.feed.childElementCount > FEED_MAX) ui.feed.firstElementChild.remove();
      setTimeout(() => row.remove(), FEED_S * 1000);
    },
    /** A hit from the world direction `yaw` (0 = −z, as the view). */
    hurtFrom(yaw) {
      const node = el('i');
      ui.dirs.append(node);
      arcs.push({ node, yaw, until: performance.now() + HURT_S * 1000 });
    },
    /** Each frame: the arcs turn against the view. */
    turn(viewYaw) {
      const now = performance.now();
      for (let i = arcs.length - 1; i >= 0; i--) {
        const a = arcs[i], left = (a.until - now) / 1000 / HURT_S;
        if (left <= 0) { a.node.remove(); arcs.splice(i, 1); continue; }
        a.node.style.opacity = Math.min(1, left * 2);
        a.node.style.transform = `rotate(${viewYaw - a.yaw}rad)`;
      }
    },
    /** The air of the held breath, 0..1, or null. `tired` = the pause after it. */
    breath(part, tired = false) {
      if (!fresh('breath', part === null ? null : `${Math.round(part * 60)}|${tired}`)) return;
      ui.breath.hidden = part === null;
      if (part === null) return;
      breath.set(part);
      breath.classList.toggle('bad', tired);
    },
    /** The air under water, 0..1, or null. */
    air(part) {
      if (!fresh('air', part === null ? null : Math.round(part * 100))) return;
      ui.air.hidden = part === null;
      if (part === null) return;
      air.set(part);
      air.classList.toggle('bad', part < 0.25);
    },
    /** The own car: `h` = vehicles.hud, `s` = the seat, `ids` = who sits where; null = on foot. */
    car(h, s, ids, lights, id, locked) {
      ui.hud.classList.toggle('drives', !!h);
      if (!h) {
        if (fresh('car', null)) { ui.car.hidden = ui.boom.hidden = true; seatKey = ''; }
        return;
      }
      const now = performance.now();
      if (seatKey !== `${id}|${s}`) {
        seatKey = `${id}|${s}`;
        keysUntil = now + CAR_KEYS_S * 1000;
        const keys = [['KeyE', 'exit'], ['KeyV', 'cam']];
        if (s === 1 || s === 2 || s === 4) keys.push(['KeyQ', 'lean']);
        if (s === 0) keys.push(['Space', 'brake'], ['ShiftLeft', 'park'], ['KeyL', 'beam'], ['KeyH', 'horn']);
        fill(carKeys, keys.flatMap(([k, g]) => [keycap(label(k)), icon(g)]));
      }
      if (fresh('carkeys', now < keysUntil)) carKeys.classList.toggle('on', now < keysUntil);
      const v = Math.round(h.kmh), boomS = h.boom === null ? -1 : Math.ceil(h.boom), wet = Math.floor(h.flood * 100);
      if (!fresh('car', [v, h.gear, h.engine, h.flat, h.handbrake, h.braking, h.stalled, wet, boomS, lights, locked, ids.map(Boolean)].join('|'))) return;
      ui.car.hidden = false;
      kmh.textContent = v;
      gear.textContent = h.gear;
      lamps.classList.toggle('off', !lights);
      park.classList.toggle('off', !h.handbrake);
      foot.classList.toggle('off', !h.braking);
      stall.hidden = !h.stalled;
      flood.hidden = !wet;
      if (wet) fill(flood, [icon('water'), `${wet}%`]);
      tyres.forEach((t, i) => t.classList.toggle('bad', !!((h.flat >> i) & 1)));
      seats.forEach((t, i) => t.classList.toggle('taken', !!ids[i]));
      engine.style.transform = `scaleY(${h.engine / 100})`;
      engine.classList.toggle('bad', h.engine < 35);
      ui.boom.hidden = boomS < 0;
      if (boomS >= 0) {
        boom.set(h.boom / 10);
        fill(ui.boom, [boom, keycap(label('KeyE')), locked ? icon('closed', 'bad ban') : icon('exit')], t('car.boom', { n: boomS }));
      }
    },
    /** The picture after the own death: without colour (`gray` 0..1), the light of a cut (`white` 0..1). */
    grade(gray, white) {
      if (fresh('gray', gray.toFixed(2))) document.querySelector('canvas.gl').style.filter = gray > 0.004 ? `grayscale(${gray.toFixed(2)}) contrast(${(1 + 0.15 * gray).toFixed(3)})` : '';
      if (fresh('white', white.toFixed(2))) flash.style.opacity = white.toFixed(2);
    },
    /** The time after the own death: who, with what, how long; null = alive. `total` = the whole wait in s. */
    dead(parts, left, total, text) {
      if (!fresh('dead', parts && `${text}|${left}`)) return;
      ui.dead.hidden = !parts;
      ui.hud.classList.toggle('away', !!parts);
      if (!parts) return;
      const r = ring('');
      r.set(left / total);
      r.append(el('b', '', String(left)));
      fill(ui.dead, total ? [...parts(), r] : parts(), text);
    },
  };
}
