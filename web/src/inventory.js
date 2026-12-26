import * as THREE from 'three';
import {
  GUNS, MODS, SLOTS, SIGHT, MUZZLE, UNDER, SIDE, MAG, AMMO, SKIN, C4,
  carried, defaultMods, effective, effectTexts, gunName, owns, isBullet, isHeld, isPistol, options, presets, price,
} from './arsenal.js';
import { findNode } from './attachments.js';
import { label } from './binds.js';
import { onLang, t } from './i18n.js';
import { named } from './names.js';

// The inventory (key I): the 5 carried weapons and the arsenal on the left, the gun with its modules in the middle, the
// modules of each slot and the numbers of the gun on the right, 3 stored kits below. It is a DOM panel over the live
// picture: the gun in the middle is a fitted clone (actors.js `fitted`) on the first-person layer, a child of the
// camera. The game goes on. A change applies at once (`setKit` of game.js).

const GROUPS = [['pistol', 'kit.pistols'], ['rifle', 'kit.rifles'], ['heavy', 'kit.heavy']];
const CARRY = [['kit.main', { n: 1 }], ['kit.main', { n: 2 }], ['kit.pistol'], ['kit.always'], ['kit.always']];
const SKIN_COLORS = { stock: 'linear-gradient(135deg, #5b5148, #2b2b2c)', black: '#16181a', sand: '#b99f74', olive: '#5b6440', winter: '#dfe5e8', gold: '#d9a526' };
// the numbers of a gun: [key of the text, value 0..1 of a bar, shown value, true = more is better]
const BARS = [
  ['stat.dmg', (e) => e.dmg / 90, (e) => String(e.dmg), true],
  ['stat.ads', (e) => 1 - e.ads / 0.0036, (e) => t('unit.mrad', { n: (e.ads * 1000).toFixed(1) }), true],
  ['stat.hip', (e) => 1 - e.hip / 0.1, (e) => t('unit.mrad', { n: (e.hip * 1000).toFixed(0) }), true],
  ['stat.kick', (e) => e.kick[0] / 0.062, (e) => (e.kick[0] * 1000).toFixed(0), false],
  ['stat.adsTime', (e) => e.adsTime / 0.65, (e) => t('unit.s', { n: e.adsTime.toFixed(2) }), false],
  ['stat.mag', (e) => Math.sqrt(e.mag / 200), (e) => String(e.mag), true],
  ['stat.reload', (e) => e.reload / 7.4, (e) => t('unit.s', { n: e.reload.toFixed(1) }), false],
  ['stat.noise', (e, m) => noise(e, m), (e, m) => `${Math.round(noise(e, m) * 100)} %`, false],
];
const noise = (e, m) => Math.min(1, (e.quiet ? 0.12 : 0.45 + e.flash) + (m[SIDE] === 1 ? 0.08 : m[SIDE] === 2 ? 0.2 : 0) + (e.tracer ? 0.12 : 0) + (e.v0 > 343 ? 0.08 : 0));

const el = (tag, cls = '', text = '') => {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text) n.textContent = text;
  return n;
};

export function createInventory({ game, actors, lights, audio, camera, fpLayer, canOpen, onOpen, onClose }) {
  const root = document.getElementById('inventory');
  let open = false;
  let shown = 1;                 // the gun in the middle
  let slotOpen = SIGHT;          // the slot whose modules are listed
  let model = null, light = null;
  let yaw = 0.35, pitch = 0.12, dist = 1, idle = 0, drag = null;
  let points = [];               // { slot, at (root space), btn, line }
  const holder = new THREE.Group();        // turns; the gun hangs in it with its middle at the origin
  const _p = new THREE.Vector3(), _box = new THREE.Box3(), _m = new THREE.Matrix4();

  // ---- the page
  const left = el('div', 'inv-left'), stage = el('div', 'inv-stage'), right = el('div', 'inv-right'), bottom = el('div', 'inv-bottom');
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  svg.classList.add('inv-lines');
  root.append(svg, stage, left, right, bottom);

  const kit = () => game.kit;
  const modsOf = (w) => kit().m[w];
  function change(edit, sound = 'weapon_switch') {
    const next = structuredClone(kit());
    edit(next);
    game.setKit(next);
    audio.play(sound);
    render();
  }

  /** Module value `v` in slot `s` of gun `w`. */
  function setModule(w, s, v) {
    if (!options(w, s).includes(v) || modsOf(w)[s] === v) return false;
    change((k) => { k.m[w][s] = v; }, s === SKIN ? 'light_click' : 'weapon_switch');
    return true;
  }

  /** Gun `w` into the carry slot `i` (0, 1 = main weapons, 2 = the pistol); the gun of the other main slot swaps. */
  function carry(i, w) {
    const pistol = isPistol(w);
    if (!owns(game.purse.own, w) || !isBullet(w) || (i === 2) !== pistol || i > 2 || kit().k[i] === w) return false;
    change((k) => {
      if (i < 2 && k.k[1 - i] === w) k.k[1 - i] = k.k[i];
      k.k[i] = w;
    });
    return true;
  }

  function show(w) {
    if (!isHeld(w)) return;
    shown = w;
    if (options(w, slotOpen).length < 2) slotOpen = [SIGHT, MUZZLE, UNDER, SIDE, MAG, AMMO, SKIN].find((s) => options(w, s).length > 1) ?? SKIN;
    render();
  }

  function icon(w) {
    const img = el('canvas', 'icon'), src = game.iconOf(w, modsOf(w));
    img.width = src.width;
    img.height = src.height;
    img.getContext('2d').drawImage(src, 0, 0);
    return img;
  }
  const button = (cls, onClick, ...parts) => {
    const b = el('button', cls);
    b.type = 'button';
    b.append(...parts);
    b.addEventListener('click', onClick);
    return b;
  };

  function renderLeft() {
    left.textContent = '';
    left.append(el('h2', '', t('kit.carried')));
    const row = el('div', 'inv-carry');
    carried(kit()).forEach((w, i) => {
      const b = button(`inv-slot${w === shown ? ' on' : ''}`, () => show(w), el('span', 'key', String(i + 1)), icon(w), el('span', 'name', gunName(w)), el('span', 'note', t(...CARRY[i])));
      b.disabled = w === C4;
      row.append(b);
    });
    left.append(row, el('h2', '', t('kit.arsenal')));
    const arsenal = el('div', 'inv-arsenal');
    for (const [cls, title] of GROUPS) {
      arsenal.append(el('h3', '', t(title)));
      const grid = el('div', 'inv-grid');
      GUNS.forEach((g, w) => {
        if (g.cls !== cls) return;
        const has = kit().k.includes(w), mine = owns(game.purse.own, w);
        grid.append(button(`inv-gun${w === shown ? ' on' : ''}${has ? ' has' : ''}${mine ? '' : ' shut'}`, () => show(w), icon(w), el('span', 'name', mine ? gunName(w) : price(g.price))));
      });
      arsenal.append(grid);
    }
    left.append(arsenal);
    const take = el('div', 'inv-take');
    if (!owns(game.purse.own, shown)) take.append(el('span', 'note', t('kit.sold', { price: price(GUNS[shown].price) })));
    else if (isBullet(shown)) {
      for (const i of isPistol(shown) ? [2] : [0, 1]) {
        const b = button('', () => carry(i, shown), i === 2 ? t('kit.takePistol') : t('kit.take', { n: i + 1 }));
        b.disabled = kit().k[i] === shown;
        take.append(b);
      }
    } else take.append(el('span', 'note', t('kit.alwaysCarried')));
    left.append(take);
  }

  const bars = [];
  function renderRight() {
    right.textContent = '';
    const G = GUNS[shown], m = modsOf(shown);
    right.append(el('h2', '', gunName(shown)));
    const list = el('div', 'inv-slots');
    SLOTS.forEach((id, s) => {
      const opts = options(shown, s), built = G.built?.[id];
      if (opts.length < 2 && !built) return;
      const cur = MODS[id][m[s]];
      const head = button(`inv-mod${s === slotOpen ? ' on' : ''}`, () => { slotOpen = s; renderRight(); }, el('span', 'what', t(`slot.${id}`)),
        el('span', 'name', built && m[s] === 0 ? t('kit.isBuiltIn', { name: named(MODS[id].find((x) => x.id === built).name) }) : named(cur.name)));
      head.dataset.slot = s;
      list.append(head);
      if (s !== slotOpen) return;
      const vals = el('div', id === 'skin' ? 'inv-skins' : 'inv-vals');
      for (const v of opts) {
        const M = MODS[id][v];
        const b = button(m[s] === v ? 'on' : '', () => setModule(shown, s, v), el('span', 'name', built && v === 0 ? t('kit.builtIn') : named(M.name)));
        if (id === 'skin') { const sw = el('i'); sw.style.background = SKIN_COLORS[M.id]; b.prepend(sw); }
        const fx = el('span', 'fx');
        for (const { text, good } of effectTexts(shown, s, v)) fx.append(el('span', good ? 'good' : 'bad', text));
        if (fx.childElementCount) b.append(fx);
        b.addEventListener('pointerenter', () => drawBars(s, v));
        b.addEventListener('pointerleave', () => drawBars());
        vals.append(b);
      }
      list.append(vals);
    });
    right.append(list);
    bars.length = 0;
    if (isBullet(shown)) {
      const box = el('div', 'inv-bars');
      for (const [key] of BARS) {
        const row = el('div', 'inv-bar'), track = el('div', 'track'), fill = el('div', 'fill'), diff = el('div', 'diff'), val = el('span', 'val');
        track.append(fill, diff);
        row.append(el('span', '', t(key)), track, val);
        box.append(row);
        bars.push({ fill, diff, val });
      }
      right.append(box);
      drawBars();
    }
  }

  /** The bars of the gun; with `s`, `v` also the difference that module `v` in slot `s` makes. */
  function drawBars(s = -1, v = 0) {
    if (!bars.length) return;
    const m = modsOf(shown), next = [...m];
    if (s >= 0) next[s] = v;
    const a = effective(shown, m), b = effective(shown, next), clamp = (x) => Math.max(0.02, Math.min(1, x));
    BARS.forEach(([, f, text, more], i) => {
      const x = clamp(f(a, m)), y = clamp(f(b, next)), { fill, diff, val } = bars[i];
      fill.style.width = `${100 * Math.min(x, y)}%`;
      diff.style.left = `${100 * Math.min(x, y)}%`;
      diff.style.width = `${100 * Math.abs(y - x)}%`;
      const cls = Math.abs(y - x) < 1e-6 ? '' : y > x === more ? 'good' : 'bad';
      diff.className = `diff ${cls}`;
      val.className = `val ${cls}`;
      val.textContent = text(b, next);
    });
  }

  function renderBottom() {
    bottom.textContent = '';
    presets.load().forEach((p, i) => {
      const box = el('div', 'inv-set');
      const load = button('', () => change((k) => Object.assign(k, structuredClone(p))), t('kit.preset', { n: i + 1 }));
      load.disabled = !p;
      box.append(load, button('small', () => { presets.save(i, kit()); audio.play('ui_click'); renderBottom(); }, t('kit.save')));
      bottom.append(box);
    });
    bottom.append(
      button('', () => randomize(shown), t('kit.random')),
      button('', () => change((k) => { k.m[shown] = defaultMods(shown); }), t('kit.reset')),
      button('main', () => close(true), t('kit.done', { key: label('KeyI') })),
    );
  }

  function randomize(w) {
    change((k) => SLOTS.forEach((_, s) => {
      const o = options(w, s);
      k.m[w][s] = o[Math.floor(Math.random() * o.length)];
    }));
  }

  // ---- the gun in the middle
  function buildModel() {
    model?.removeFromParent();
    const { obj, S } = actors.fitted(shown, modsOf(shown));
    model = obj;
    model.updateMatrixWorld(true);
    // the box of what shows (a hidden handle or scope does not count)
    _box.makeEmpty();
    model.traverseVisible((o) => {
      if (!o.isMesh) return;
      if (!o.geometry.boundingBox) o.geometry.computeBoundingBox();
      _box.union(new THREE.Box3().copy(o.geometry.boundingBox).applyMatrix4(o.matrixWorld));
    });
    const size = _box.getSize(new THREE.Vector3()), mid = _box.getCenter(new THREE.Vector3());
    // the box of the bare gun rules the distance: the picture does not jump with each module
    dist = Math.max(0.45, 0.95 * Math.max(size.z, size.y * 1.6));
    model.position.copy(mid).negate();
    model.traverse((o) => o.layers.set(fpLayer));
    holder.add(model);
    // the points: where each slot is on the gun
    for (const p of points) { p.btn.remove(); p.line.remove(); }
    points = [];
    const add = (s, at) => {
      if (!at || options(shown, s).length < 2) return;
      const btn = button('inv-point', () => { slotOpen = s; renderRight(); }), line = document.createElementNS('http://www.w3.org/2000/svg', 'line');
      btn.title = t(`slot.${SLOTS[s]}`);
      stage.append(btn);
      svg.append(line);
      points.push({ s, at: at.clone(), btn, line });
    };
    const pos = (role) => findNode(model, role)?.position;
    add(SIGHT, pos('mount_sight'));
    add(MUZZLE, S.muzzle.position);
    add(UNDER, pos('mount_under'));
    add(SIDE, pos('mount_side'));
    const mag = findNode(model, 'mag');
    if (mag) {
      const b = new THREE.Box3().setFromObject(mag);
      add(MAG, b.getCenter(new THREE.Vector3()).applyMatrix4(_m.copy(model.matrixWorld).invert()));
    }
  }

  function movePoints() {
    const w = innerWidth, h = innerHeight;
    model.updateWorldMatrix(true, false);
    for (const p of points) {
      _p.copy(p.at).applyMatrix4(model.matrixWorld).project(camera);
      const x = (_p.x * 0.5 + 0.5) * w, y = (0.5 - _p.y * 0.5) * h;
      p.btn.style.transform = `translate(${x}px, ${y}px)`;
      p.btn.classList.toggle('on', p.s === slotOpen);
      const row = right.querySelector(`[data-slot="${p.s}"]`);
      const on = p.s === slotOpen && row;
      p.line.style.display = on ? '' : 'none';
      if (!on) continue;
      const r = row.getBoundingClientRect();
      p.line.setAttribute('x1', x);
      p.line.setAttribute('y1', y);
      p.line.setAttribute('x2', r.left);
      p.line.setAttribute('y2', r.top + r.height / 2);
    }
  }

  function render() {
    if (!open) return;
    const at = left.scrollTop;
    renderLeft();
    left.scrollTop = at;
    renderRight();
    renderBottom();
    buildModel();
  }

  stage.addEventListener('pointerdown', (e) => {
    if (e.target !== stage) return;
    drag = { x: e.clientX, y: e.clientY };
    stage.setPointerCapture(e.pointerId);
  });
  stage.addEventListener('pointermove', (e) => {
    if (!drag) return;
    yaw += (e.clientX - drag.x) * 0.008;
    pitch = THREE.MathUtils.clamp(pitch + (e.clientY - drag.y) * 0.008, -1.4, 1.4);
    drag = { x: e.clientX, y: e.clientY };
    idle = 0;
  });
  stage.addEventListener('pointerup', () => { drag = null; });
  let zoom = 1;
  root.addEventListener('wheel', (e) => {
    if (!stage.contains(e.target)) return;
    zoom = THREE.MathUtils.clamp(zoom * Math.exp(e.deltaY * 0.001), 0.45, 1.6);
    idle = 0;
  }, { passive: true });
  addEventListener('keydown', (e) => { if (open && e.code === 'Escape') close(false); });
  onLang(render);

  function start() {
    if (open || !canOpen()) return false;
    open = true;                 // before the mouse lock goes: its event asks for this
    shown = isHeld(game.inHand) ? game.inHand : kit().k[0];
    yaw = 0.35;
    pitch = 0.12;
    zoom = 1;
    idle = 0;
    root.classList.add('open');
    camera.add(holder);
    light = lights.flash('inspect', camera.position);
    game.hands = false;
    onOpen();
    show(shown);
    audio.play('ui_click');
    return true;
  }

  /** `resume` = back to the game (the mouse lock); false = the pause panel, or the lock is there already. */
  function close(resume = true) {
    if (!open) return;
    open = false;
    drag = null;
    root.classList.remove('open');
    model?.removeFromParent();
    model = null;
    holder.removeFromParent();
    light?.end();
    light = null;
    game.flushKit();
    game.hands = true;
    onClose(resume);
  }

  return {
    get isOpen() { return open; },
    /** The player can change his weapons now (alive, not in a car). */
    get canOpen() { return !!canOpen(); },
    toggle() { open ? close(true) : start(); },
    open: start,
    close,
    update(dt) {
      if (!open) return;
      if (game.mode === 'play' && !game.alive) { close(true); return; }
      idle += dt;
      if (idle > 2 && !drag) yaw += dt * 0.25;
      // the muzzle to the left, the gun from its left side: the side of the module on it
      holder.rotation.set(pitch, yaw + Math.PI / 2, 0, 'XYZ');
      holder.position.set(0, 0.04 * dist, -dist * zoom);
      camera.updateMatrixWorld();
      light.pos.set(0.35 * dist, 0.5 * dist, 0.1).applyMatrix4(camera.matrixWorld);
      movePoints();
    },
    // scripted checks (k16.inv)
    state: () => ({ open, shown: GUNS[shown].id, slot: SLOTS[slotOpen], kit: structuredClone(kit()), mods: SLOTS.map((id, s) => MODS[id][modsOf(shown)[s]].id), points: points.map((p) => ({ slot: SLOTS[p.s], at: p.btn.style.transform })) }),
    /** Module `id` (its name in arsenal.json) in slot `slot` (its name) of gun `w`. */
    set: (w, slot, id) => setModule(w, SLOTS.indexOf(slot), MODS[slot].findIndex((x) => x.id === id)),
    carry,
    select: show,
    random: randomize,
  };
}
