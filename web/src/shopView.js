import { slot } from './binds.js';
import { GEAR, GUNS, defaultMods, effective, isBullet, isPistol, owns } from './arsenal.js';
import { el, fill, gunIcon, icon } from './glyphs.js';

// The counter of an arms dealer (key E at him, shops.js): his guns, grenades and vests with their prices, the purse of
// the player, what a gun does against the one in the hand. A DOM panel over the live picture, as the inventory; the
// server sells (`buy`, game/shop.rs) and answers with the new purse.

const GROUPS = [['pistol', 'Пистолеты'], ['rifle', 'Автоматы'], ['heavy', 'Пулемёты']];
const GEAR_ICONS = { f1: 'gr0', rgd5: 'gr1', rdg2: 'gr2', vest: 'vest' };
const GEAR_NOTES = { f1: 'осколки до 14 м, бросай из укрытия', rgd5: 'осколки до 9 м, для атаки', rdg2: 'дымовая завеса на 40 с', vest: 'броня 100' };
const NADES = ['f1', 'rgd5', 'rdg2'];
const BARS = [
  ['Урон', (e) => e.dmg / 90], ['Темп', (e) => 0.067 / e.cd], ['Точность', (e) => 1 - e.ads / 0.0036], ['Дальность', (e) => e.range / 400], ['Магазин', (e) => Math.sqrt(e.mag / 200)],
];
const WHY = { money: 'Не хватает денег', full: 'Больше не унести', far: 'Подойди к прилавку' };
export const sum = (n) => `${String(n).replace(/\B(?=(\d{3})+$)/g, ' ')} Ls`;

export function createShopView({ game, audio, canOpen, onOpen, onClose }) {
  const root = document.getElementById('shop');
  let shop = null, picked = null;      // the open shop; the id of the item in the middle
  const head = el('header'), goods = el('div', 'shop-goods'), card = el('div', 'shop-card'), foot = el('footer');
  root.append(head, goods, card, foot);

  const itemOf = (id) => {
    const w = GUNS.findIndex((g) => g.id === id);
    return w >= 0 ? { id, w, name: GUNS[w].name, price: GUNS[w].price } : { ...GEAR.find((g) => g.id === id), w: -1 };
  };
  /** What stops the player from buying `it`: null, 'full' or 'money'. */
  function stop(it) {
    const { money, own, gren } = game.purse, n = NADES.indexOf(it.id);
    if (it.w >= 0 ? owns(own, it.w) : n >= 0 ? gren[n] >= it.max : game.armor >= 100) return 'full';
    return money < it.price ? 'money' : null;
  }
  const button = (cls, onClick, ...parts) => {
    const b = el('button', cls);
    b.type = 'button';
    b.append(...parts);
    b.addEventListener('click', onClick);
    return b;
  };
  function tile(id) {
    const it = itemOf(id), why = stop(it), n = NADES.indexOf(id);
    const state = it.w >= 0 && why === 'full' ? icon('check') : n >= 0 ? el('span', 'count', `${game.purse.gren[n]}/${it.max}`) : id === 'vest' && why === 'full' ? icon('check') : '';
    return button(`shop-item${id === picked ? ' on' : ''}${why ? ` ${why}` : ''}`, () => { picked = id; render(); audio.play('ui_click'); },
      it.w >= 0 ? gunIcon(it.w) : icon(GEAR_ICONS[id]), el('span', 'name', it.name), el('b', 'price', sum(it.price)), state);
  }
  function renderCard() {
    const it = itemOf(picked), why = stop(it);
    card.replaceChildren(el('div', 'pic'), el('h3', '', it.name));
    card.firstChild.append(it.w >= 0 ? gunIcon(it.w) : icon(GEAR_ICONS[it.id]));
    if (it.w >= 0) {
      const e = effective(it.w, defaultMods(it.w)), slot = isPistol(it.w) ? game.kit.k[2] : isPistol(game.inHand) || !isBullet(game.inHand) ? game.kit.k[0] : game.inHand;
      const old = effective(slot, defaultMods(slot));
      const box = el('div', 'bars');
      for (const [name, f] of BARS) {
        const clamp = (x) => Math.max(0.03, Math.min(1, x)), a = clamp(f(old)), b = clamp(f(e));
        const track = el('i'), fillBar = el('i', 'fill'), diff = el('i', b >= a ? 'good' : 'bad');
        fillBar.style.width = `${100 * Math.min(a, b)}%`;
        diff.style.left = `${100 * Math.min(a, b)}%`;
        diff.style.width = `${100 * Math.abs(b - a)}%`;
        track.append(fillBar, diff);
        box.append(el('span', '', name), track);
      }
      card.append(box, el('p', 'note', `сравнение: ${GUNS[slot].name}`));
    } else card.append(el('p', 'note', GEAR_NOTES[it.id]));
    const has = it.w >= 0 && why === 'full';
    const b = button('buy', () => (has ? take(it.w) : buy(it.id)), has ? 'Взять в руки' : `Купить · ${sum(it.price)}`);
    b.disabled = has ? game.kit.k.includes(it.w) : !!why;
    card.append(b, el('p', 'why', has ? '' : why ? WHY[why] : ''));
  }
  function render() {
    if (!shop) return;
    fill(head, [icon('shop'), el('h2', '', shop.name), el('span', 'purse', sum(game.purse.money))]);
    const at = goods.scrollTop;
    goods.replaceChildren();
    for (const [cls, title] of GROUPS) {
      const row = GUNS.filter((g) => g.price && g.cls === cls);
      if (!row.length) continue;
      goods.append(el('h3', '', title));
      const grid = el('div', 'grid');
      grid.append(...row.map((g) => tile(g.id)));
      goods.append(grid);
    }
    goods.append(el('h3', '', 'Гранаты и броня'));
    const grid = el('div', 'grid extras');
    grid.append(...GEAR.map((g) => tile(g.id)));
    goods.append(grid);
    goods.scrollTop = at;
    renderCard();
    foot.replaceChildren(button('', () => close(true), 'Уйти'));
  }

  const buy = (id) => { if (!stop(itemOf(id))) game.buy(shop.i, id); };
  /** The bought gun goes into the kit: the pistol slot, or the main slot that is in the hand. */
  function take(w) {
    const kit = structuredClone(game.kit), i = isPistol(w) ? 2 : kit.k[1] === game.inHand ? 1 : 0;
    kit.k[i] = w;
    game.setKit(kit);
    game.flushKit();
    game.selectWeapon(w);
    audio.play('weapon_pickup');
    render();
  }
  function open(S) {
    if (shop || !canOpen()) return false;
    shop = S;                  // before the mouse lock goes: its event asks for this
    picked ??= GUNS.find((g) => g.price && !owns(game.purse.own, GUNS.indexOf(g)))?.id ?? 'f1';
    root.classList.add('open');
    game.hands = false;
    onOpen();
    render();
    audio.play('ui_click');
    return true;
  }
  function close(resume = true) {
    if (!shop) return;
    shop = null;
    root.classList.remove('open');
    game.hands = true;
    onClose(resume);
  }
  addEventListener('keydown', (e) => {
    if (!shop) return;
    if (e.code === 'Escape') close(false);
    else if (slot(e.code) === 'KeyE' && !e.repeat) { e.stopImmediatePropagation(); close(true); }
  }, true);

  return {
    get isOpen() { return !!shop; },
    open, close,
    /** The answer of the server: the new purse. The bought gun `w` (−1 = none) goes into the hand at once. */
    bought(w) {
      if (shop && w >= 0) take(w);
      else render();
    },
    refused(why) { game.toast([icon('money', 'ban')], WHY[why] ?? ''); render(); },
    update() { if (shop && game.mode === 'play' && !game.alive) close(true); },
    state: () => ({ open: shop?.id ?? null, picked }),
    pick: (id) => { picked = id; render(); },
    buy: () => buy(picked),
  };
}
