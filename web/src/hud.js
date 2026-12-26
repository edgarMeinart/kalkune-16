import { el, fill, glyph, gunIcon, icon, keycap, ring } from './glyphs.js';
import { label } from './binds.js';
import { number, onLang, t } from './i18n.js';

// The HUD: pictograms in place of text (AGENTS.md, section 2t). Each part keeps the signature of what it shows and
// touches the page only when it changes. Names of players go in as text nodes only.

const $ = (id) => document.getElementById(id);
const LOW_HP = 30;            // the figure and its number are red
const TICKS_MAX = 45;         // a larger magazine: tens and the rest
const SLOTS_S = 1.2;          // s: the 5 weapons after a change
const PURSE_S = 4;            // s: the money after a change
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

// The BTR from above, the front up: the hull, the 8 wheels, the seats, the turret (it turns).
const BTR_Y = [44, 82, 128, 166], BTR_SEATS = [[46, 50], [84, 50], [65, 84], [53, 122], [77, 122], [53, 144], [77, 144], [53, 166]];
const BTR_SVG = `<svg viewBox="-14 -44 158 290" aria-hidden="true">
  ${BTR_Y.flatMap((y) => [6, 110]).map((x, i) => `<rect class="tyre" x="${x}" y="${BTR_Y[i >> 1]}" width="14" height="31" rx="4"/>`).join('')}
  <path class="shell" d="M47 12h36l17 24v178l-10 16H40l-10-16V36z"/><path class="line" d="M32 38h66"/>
  ${BTR_SEATS.map(([x, y]) => `<circle class="seat" cx="${x}" cy="${y}" r="7"/>`).join('')}
  <path class="look" d="M65 84L43 -36A124 124 0 0 1 87 -36z"/>
  <g class="turret"><circle cx="65" cy="84" r="22"/><path d="M62.500 62V-8h5v70zM72 63V26h3v38z"/></g></svg>`;
// The sight of the gunner (1PZ-2): the chevron of the aim point, the lead marks beside it, the ladder below it.
const SIGHT_SVG = `<svg viewBox="-500 -500 1000 1000" aria-hidden="true">
  <g class="ret"><path d="M-14 22L0 0l14 22"/><path d="M0 60v44M0 128v26M0 180v16M0 224v10M-9 60h18M-15 104h30M-9 154h18M-15 196h30"/>
  ${[1, 2, 3, 4].map((i) => [-1, 1].map((s) => `<path d="M${s * i * 62} ${i % 2 ? -11 : -20}v${i % 2 ? 22 : 40}"/>`).join('')).join('')}
  <path d="M-430 0h130M300 0h130M0 -430v110"/></g></svg>`;

export function createHud() {
  const ui = {
    hud: $('hud'), body: $('body'), gun: $('gun'), slots: $('slots'), car: $('car'), feed: $('feed'), note: $('toast'), hint: $('hint'), dead: $('dead'),
    nades: $('nades'), purse: $('purse'), acts: $('acts'), dirs: $('dirs'), breath: $('breath'), air: $('air'), boom: $('boom'),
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
  let noteTimer = 0, slotsTimer = 0, purseTimer = 0;

  // ---- the car
  const lamps = icon('beam'), park = icon('park'), foot = icon('brake'), stall = icon('gauge', 'bad ban'), flood = el('span', 'flood');
  const kmh = el('b', 'kmh'), gear = el('b', 'gear'), plan = el('span', 'plan'), carKeys = el('div', 'carkeys'), dash = el('div', 'dash');
  plan.innerHTML = CAR_SVG;
  dash.append(flood, stall, lamps, foot, park, kmh, gear, plan);
  ui.car.append(carKeys, dash);
  const tyres = [...plan.querySelectorAll('.tyre')], seats = [...plan.querySelectorAll('.seat')], engine = plan.querySelector('.engine');
  let seatKey = '', keysUntil = 0;

  // ---- the BTR
  const btr = el('div'), sight = el('div'), mark = el('div');
  btr.id = 'btr';
  sight.id = 'sight';
  mark.id = 'gunmark';
  sight.innerHTML = SIGHT_SVG;
  btr.hidden = sight.hidden = mark.hidden = true;
  ui.hud.prepend(sight);
  ui.hud.append(mark, btr);
  const bPlan = el('span', 'plan'), bKeys = el('div', 'carkeys'), bGuns = el('div', 'belts'), bDash = el('div', 'dash'), bNum = el('div', 'num');
  const bLamps = icon('beam'), bPark = icon('park'), bFoot = icon('brake'), bWater = icon('water'), bKmh = el('b', 'kmh'), bGear = el('b', 'gear'), bLife = el('b', 'life');
  bPlan.innerHTML = BTR_SVG;
  bNum.append(bGuns);
  const bRow = el('div', 'row');
  bRow.append(bWater, bLamps, bFoot, bPark, bKmh, bGear);
  bNum.append(bRow);
  bDash.append(bNum, bPlan);
  btr.append(bKeys, bDash);
  bPlan.append(bLife);
  const bTyres = [...bPlan.querySelectorAll('.tyre')], bSeats = [...bPlan.querySelectorAll('.seat')], bTurret = bPlan.querySelector('.turret'), bLook = bPlan.querySelector('.look'), bShell = bPlan.querySelector('.shell');
  const belts = ['kpvt', 'pkt'].map((name) => {
    const n = el('div', 'belt'), r = ring(name), t = el('b');
    n.append(t, r);
    bGuns.append(n);
    return { n, r, t };
  });
  let crewKey = '';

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
    /** The grenades: `counts` of the 3 kinds, `k` = the one that key G throws; null = none in the hand (dead, in a car). */
    nades(counts, k) {
      if (!fresh('nades', counts && `${counts}|${k}|${label('KeyG')}`)) return;
      ui.nades.hidden = !counts;
      if (counts) fill(ui.nades, [keycap(label('KeyG')), ...counts.flatMap((n, i) => (i === k || n ? [icon(`gr${i}`, i === k ? (n ? 'on' : 'dim') : 'dim'), ...(i === k ? [el('b', '', String(n))] : [])] : []))], t('hud.nades', { list: counts.join(', ') }));
    },
    /** The money for some seconds, with its change `gain`. */
    purse(money, gain = 0) {
      fill(ui.purse, [icon('money'), el('b', '', number(money)), ...(gain ? [el('span', gain > 0 ? 'good' : 'bad', `${gain > 0 ? '+' : '−'}${number(Math.abs(gain))}`)] : [])], t('hud.money', { n: number(money) }));
      ui.purse.classList.add('on');
      clearTimeout(purseTimer);
      purseTimer = setTimeout(() => ui.purse.classList.remove('on'), PURSE_S * 1000);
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
    /**
     * The own BTR: `h` = vehicles.hud and { id, s (the seat), ids (who sits where), lights, turret, look (rad against the
     * hull), fires (he works the guns), gun (0, 1), belts ([{ n, max, part }]), swims }; null = not in one.
     */
    crew(h) {
      if (!h) {
        if (fresh('btr', null)) { btr.hidden = ui.boom.hidden = true; ui.hud.classList.remove('crew'); crewKey = ''; }
        return;
      }
      ui.hud.classList.add('drives', 'crew');
      const now = performance.now(), key = `${h.id}|${h.s}|${h.fires}`;
      if (crewKey !== key) {
        crewKey = key;
        keysUntil = now + CAR_KEYS_S * 1000;
        const keys = [['KeyE', 'exit'], ['KeyV', 'cam']];
        if (h.fires) keys.push(['KeyX', 'kpvt'], ['KeyR', 'reload']);
        if (h.s === 2) keys.push(['KeyQ', 'eye']);
        if (h.s === 0) keys.push(['KeyL', 'beam']);
        fill(bKeys, [keycap('1–5'), icon('people'), ...keys.flatMap(([k, g]) => [keycap(label(k)), icon(g)])]);
      }
      if (fresh('btrkeys', now < keysUntil)) bKeys.classList.toggle('on', now < keysUntil);
      const deg = (a) => (-a * 180 / Math.PI).toFixed(1);
      if (fresh('btrturret', deg(h.turret))) bTurret.style.transform = `rotate(${deg(h.turret)}deg)`;
      if (fresh('btrlook', deg(h.look))) bLook.style.transform = `rotate(${deg(h.look)}deg)`;
      const boomS = h.boom === null ? -1 : Math.ceil(h.boom), v = Math.round(h.kmh);
      if (!fresh('btr', [v, h.gear, h.engine, h.flat, h.handbrake, h.braking, h.lights, h.swims, boomS, h.s, h.ids.map(Boolean), h.fires, h.gun, h.belts.map((b) => `${b.n}/${b.part === null ? '' : Math.round(b.part * 40)}`)].join('|'))) return;
      btr.hidden = false;
      bKmh.textContent = v;
      bGear.textContent = h.gear;
      bLife.textContent = h.engine;
      bPlan.classList.toggle('bad', h.engine < 35);
      bShell.style.fill = `color-mix(in srgb, rgba(16, 19, 24, .6) ${h.engine}%, rgba(200, 40, 30, .75))`;
      bLamps.classList.toggle('off', !h.lights);
      bPark.classList.toggle('off', !h.handbrake);
      bFoot.classList.toggle('off', !h.braking);
      bWater.hidden = !h.swims;
      bGuns.hidden = !h.fires;
      bTyres.forEach((t, i) => t.classList.toggle('bad', !!((h.flat >> i) & 1)));
      bSeats.forEach((t, i) => { t.classList.toggle('taken', !!h.ids[i]); t.classList.toggle('own', i === h.s); });
      belts.forEach(({ n, r, t }, i) => {
        const b = h.belts[i];
        n.classList.toggle('on', h.gun === i && h.fires);
        n.classList.toggle('loading', b.part !== null);
        n.classList.toggle('bad', b.part === null && b.n <= b.max * 0.2);
        t.textContent = b.part === null ? b.n : '';
        r.set(b.part === null ? b.n / b.max : b.part);
      });
      ui.boom.hidden = boomS < 0;
      if (boomS >= 0) {
        boom.set(h.boom / 10);
        fill(ui.boom, [boom, keycap(label('KeyE')), icon('exit')], t('car.boom', { n: boomS }));
      }
    },
    /** The guns of the BTR: { x, y (−1..1: where the shots go now), on, blocked, zoom (0 = no sight, 1 = near, 2 = far) }; null = none. */
    sight(g) {
      const zoom = g?.zoom ?? 0;
      if (fresh('sight', zoom)) { sight.hidden = !zoom; ui.hud.classList.toggle('sighted', !!zoom); sight.classList.toggle('far', zoom > 1); }
      if (fresh('markon', !!g?.on)) mark.hidden = !g?.on;
      if (!g?.on) return;
      if (fresh('markbad', g.blocked)) mark.classList.toggle('bad', g.blocked);
      mark.style.transform = `translate(${(g.x * innerWidth / 2).toFixed(1)}px, ${(-g.y * innerHeight / 2).toFixed(1)}px)`;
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
