import { onLang, t } from './i18n.js';

// The HUD of the siege: the countdown to a horde with the way it comes from, the wave, what is left of it, the shared
// lives, the bosses, and the big titles. A raid of the director has the same countdown.
const el = (tag, cls = '', text = '') => {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text) n.textContent = text;
  return n;
};
const TITLE_S = 4.5, LAST_S = 10;
const time = (s) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;

/** `beat()` = one heartbeat of the last LAST_S seconds. */
export function createSiegeHud({ beat }) {
  const root = document.getElementById('siege'), title = document.getElementById('siegetitle');
  const count = el('div', 'count'), what = el('span'), digits = el('b'), ways = el('div', 'ways');
  const wave = el('b', 'wave'), bar = el('span', 'left'), fill = el('i'), info = el('span', 'info'), bosses = el('div', 'bosses');
  count.append(what, digits, ways);
  bar.append(fill);
  root.append(count, wave, bar, info, bosses);
  let st = { st: 'idle' }, left = 0, timer = 0, sig = '', last = -1, raids = [], points = [], here = true;
  const rows = new Map();      // boss id -> { row, life, name }

  const waits = () => st.st === 'prep' || st.st === 'rest';
  const runs = () => waits() || st.st === 'wave';
  function line() {
    const down = waits() ? left : raids.length ? raids[0].left : null, s = down === null ? null : Math.max(0, Math.ceil(down));
    const now = `${st.st}|${st.wave}|${st.left}|${st.lives}|${s}|${raids.length}`;
    if (now === sig) return;
    sig = now;
    root.hidden = (!runs() || !here) && !raids.length;
    count.hidden = s === null;
    if (s !== null) {
      what.textContent = waits() ? (st.st === 'prep' ? t('siege.horde') : t('siege.next', { n: st.wave + 1 })) : t('siege.raid');
      digits.textContent = time(s);
      count.classList.toggle('last', s <= LAST_S);
      if (s <= LAST_S && s > 0 && s !== last) beat();
      last = s;
    }
    wave.hidden = bar.hidden = st.st !== 'wave';
    info.hidden = !runs();
    if (st.st === 'wave') {
      wave.textContent = t('siege.waveOf', { n: st.wave, all: st.waves });
      fill.style.width = `${st.total ? 100 * st.left / st.total : 0}%`;
    }
    info.textContent = [...(st.st === 'wave' ? [t('siege.left', { n: st.left })] : []), t('siege.lives', { n: st.lives ?? 0 })].join('  ·  ');
  }
  const names = () => { for (const r of rows.values()) r.name.textContent = r.kind.name; };
  onLang(() => { sig = ''; line(); names(); });

  return {
    show(ev, kinds, get) {
      st = ev;
      left = ev.next ?? 0;
      sig = '';
      points = waits() ? ev.from ?? [] : [];
      const ids = ev.st === 'wave' ? ev.boss ?? [] : [];
      for (const [id, r] of rows) if (!ids.includes(id)) { r.row.remove(); rows.delete(id); }
      for (const id of ids) {
        const z = get(id);
        if (!z || rows.has(id)) continue;
        const row = el('div'), track = el('span', 'life'), life = el('i'), name = el('b', '', kinds[z.k].name);
        track.append(life);
        row.append(name, track);
        bosses.append(row);
        rows.set(id, { row, life, name, kind: kinds[z.k] });
      }
      line();
    },
    /** A raid: { id, p, left (s) }; `left` 0 = it is here. Two at once come from two sides. */
    raid(r) {
      raids = raids.filter((x) => x.id !== r.id);
      if (r.left > 0) raids.push({ ...r });
      sig = '';
      line();
    },
    /** `near` = the horde is at this player, not at others; `feet`, `yaw` = the own player: the arrows show where the horde comes from. */
    tick(dt, get, feet, yaw, near = true) {
      if (near !== here) { here = near; sig = ''; line(); }
      if (waits()) left -= dt;
      for (const r of raids) r.left -= dt;
      if (raids.some((r) => r.left < -2)) raids = raids.filter((r) => r.left >= -2);
      if (root.hidden && !raids.length) return;
      line();
      const list = waits() ? points : raids.map((r) => r.p);
      while (ways.childElementCount < list.length) ways.append(el('i'));
      while (ways.childElementCount > list.length) ways.lastChild.remove();
      list.forEach((p, i) => {
        // 0 = straight ahead, clockwise
        const a = yaw - Math.atan2(-(p[0] - feet.x), -(p[2] - feet.z));
        ways.children[i].style.transform = `rotate(${a.toFixed(3)}rad)`;
      });
      for (const [id, r] of rows) {
        const z = get(id);
        r.life.style.width = `${z ? Math.max(0, 100 * z.hp / z.max) : 0}%`;
      }
    },
    /** A big title for some seconds; `mood` = 'bad', 'win' or ''. */
    title(text, mood = '', sub = '') {
      title.replaceChildren(el('b', '', text), ...(sub ? [el('span', '', sub)] : []));
      title.className = `on ${mood}`;
      clearTimeout(timer);
      timer = setTimeout(() => { title.className = ''; }, TITLE_S * 1000);
    },
  };
}
