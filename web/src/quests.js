import * as THREE from 'three';
import { fill, icon, keycap } from './glyphs.js';
import { onLang, t } from './i18n.js';
import { label } from './binds.js';

// The people of the yard and the quests. The server runs them (src/director/): it writes the texts (with a language
// model, in the language of the player), checks each step and gives the rewards. This page shows the people, the talk,
// the present step with its place, and the things that lie there; it tells the server when the player uses key E.
//
// Nothing here goes through innerHTML: the texts of the server are data.

const TALK = 3.2, USE = 2.2, HEAR = 45;
const VOTE_KEYS = ['Digit7', 'Digit8', 'Digit9'], JOIN = 'KeyJ';
const LETTERS = 55;              // letters of a line in a second
const NEWS_S = 16, SAY_S = 6.5, END_S = 6;
const STORY_S = 14;                   // the story of a journey stays on its card
const el = (tag, cls = '', text = '') => {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text) n.textContent = text;
  return n;
};
const clock = (s) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, '0')}`;

/**
 * @param {object} o   the context of game.js, and
 * @param {() => object} o.me             { id, alive, feet, yaw, seat }
 * @param {(id: number) => object} o.playerAt   the feet of a player, or null
 * @param {(id: number) => string} o.nameOf
 * @param {(code: string) => boolean} o.keyDown   the key (slot of binds.js) is down
 * @param {() => string} o.siege         the state of the siege: the people hide in a wave
 */
export function createQuests(o) {
  const { scene, camera, actors, audio, fx, net, me, lights, hud, c4Models } = o;
  const $ = (id) => document.getElementById(id);
  const ui = { list: $('quest'), talk: $('talk'), say: $('say'), marks: $('marks'), news: $('news'), vote: $('vote') };
  const people = new Map();        // id -> { id, name, role, p (Vector3), yaw, actor, st, look }
  const quests = new Map();        // id -> { q, card, mark, thing, end }
  const crates = new Map();        // id -> { id, p, mesh }
  let talk = null;                 // { npc, text, shown, choices, wait, input }
  let hold = 0, holdFor = null, sent = 0, sayT = 0, newsT = 0, now = 0, open = false;
  const _p = new THREE.Vector3(), _v = new THREE.Vector3();

  // ---------------------------------------------------------------- the things
  const mat = (color, roughness = 0.85, metalness = 0) => {
    const m = new THREE.MeshStandardMaterial({ color, roughness, metalness });
    lights.patch(m);
    return m;
  };
  const M = { paper: mat(0x8d6b45), string: mat(0xc9b890), wood: mat(0x55603a, 0.8), edge: mat(0x3a4327, 0.7), steel: mat(0x8a8d8f, 0.45, 0.8), bag: mat(0x5b2d1f, 0.6), white: mat(0xd8d4c8) };
  const box = (g, m, x, y, z, w, h, d) => {
    const b = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), m);
    b.position.set(x, y, z);
    b.castShadow = b.receiveShadow = true;
    g.add(b);
    return b;
  };
  function makeThing(kind) {
    const g = new THREE.Group();
    if (kind === 'crate') {
      box(g, M.wood, 0, 0.27, 0, 0.92, 0.46, 0.56);
      for (const x of [-0.4, 0, 0.4]) box(g, M.edge, x, 0.27, 0, 0.07, 0.5, 0.6);
      for (const y of [0.05, 0.49]) box(g, M.edge, 0, y, 0, 0.96, 0.05, 0.6);
      for (const x of [-0.24, 0.24]) box(g, M.steel, x, 0.42, 0.3, 0.06, 0.1, 0.02);
      box(g, M.white, 0, 0.29, 0.292, 0.17, 0.05, 0.004);
      box(g, M.white, 0, 0.29, 0.293, 0.05, 0.17, 0.004);
    } else if (kind === 'tag') {          // the suitcase
      box(g, M.bag, 0, 0.21, 0, 0.6, 0.4, 0.2);
      for (const x of [-0.18, 0.18]) box(g, M.steel, x, 0.36, 0.102, 0.05, 0.06, 0.01);
      box(g, M.bag, 0, 0.44, 0, 0.16, 0.03, 0.03);
    } else if (kind === 'defuse' && c4Models) {
      const c = c4Models.charge.clone();
      c.scale.setScalar(2.2);
      g.add(c);
      const led = new THREE.Mesh(new THREE.SphereGeometry(0.02, 10, 8), new THREE.MeshBasicMaterial({ color: 0xff2010 }));
      led.position.set(0, 0.2, 0);
      g.add(led);
      g.userData.led = led;
    } else {                              // a parcel, a hidden thing
      const s = kind === 'find' ? 0.7 : 1;
      box(g, M.paper, 0, 0.12 * s, 0, 0.38 * s, 0.24 * s, 0.28 * s);
      box(g, M.string, 0, 0.12 * s, 0, 0.385 * s, 0.245 * s, 0.02);
      box(g, M.string, 0, 0.12 * s, 0, 0.02, 0.245 * s, 0.285 * s);
    }
    scene.add(g);
    return g;
  }
  function free(g) {
    if (!g) return;
    scene.remove(g);
    g.traverse((x) => { if (x.isMesh && x.geometry.type !== 'BufferGeometry') x.geometry.dispose(); });
  }
  function put(g, p, turn = 0) {
    g.position.fromArray(p);
    // (away from its ground grid the server knows the height of a player near it only)
    for (const up of [1, 5, 14]) {
      const f = fx.floorUnder(_p.fromArray(p).setY(p[1] + up), up + 14);
      if (f > -1e8) { g.position.y = f; break; }
    }
    g.rotation.y = turn;
    g.updateMatrixWorld(true);
  }

  // ---------------------------------------------------------------- the people
  function setPeople(list) {
    for (const e of list ?? []) {
      const old = people.get(e.id);
      if (old) { Object.assign(old, { name: e.name, role: e.role }); continue; }
      const p = new THREE.Vector3().fromArray(e.p);
      people.set(e.id, { id: e.id, name: e.name, role: e.role, p, yaw: e.yaw, home: e.yaw, look: e.look, actor: null, st: { pos: p, yaw: e.yaw, pitch: 0, crouched: false, vel: new THREE.Vector3(), onFloor: true }, set: false });
    }
    if (talk) drawTalk();
  }
  const hidden = () => o.siege() === 'wave';        // the people of the yard go in while a horde is at them
  function movePeople(dt) {
    const M = me(), away = hidden();
    for (const n of people.values()) {
      const d = n.p.distanceTo(camera.position), near = d < 80 && !away;
      if (!near) { if (n.actor) { n.actor.dispose(); n.actor = null; } continue; }
      if (!n.actor) {
        n.actor = actors.create(n.look);
        const f = fx.floorUnder(_p.copy(n.p).setY(n.p.y + 1), 3);
        if (f > -1e8) n.p.y = f;
      }
      // he turns to a player who is near
      const at = M.feet && d < 6 ? Math.atan2(-(M.feet.x - n.p.x), -(M.feet.z - n.p.z)) : n.home;
      const w = at - n.yaw;
      n.yaw += (w - 2 * Math.PI * Math.round(w / (2 * Math.PI))) * (1 - Math.exp(-3 * dt));
      n.st.yaw = n.yaw;
      n.actor.update(dt, n.st);
    }
  }
  function nearPerson() {
    if (hidden()) return null;
    const M = me();
    let best = null, bd = TALK;
    for (const n of people.values()) {
      const d = Math.hypot(n.p.x - M.feet.x, n.p.z - M.feet.z);
      if (d < bd && Math.abs(n.p.y - M.feet.y) < 1.5) { best = n; bd = d; }
    }
    return best;
  }

  // ---------------------------------------------------------------- the talk
  const say = el('input'), who = el('div', 'who'), line = el('p'), picks = el('div', 'answers'), foot = el('small');
  say.maxLength = 200;
  say.autocomplete = 'off';
  ui.talk.append(who, line, picks, say, foot);
  function startTalk(n) {
    talk = { npc: n.id, text: '', shown: 0, choices: [], wait: true, input: false };
    net.send({ t: 'talk', npc: n.id });
    drawTalk();
  }
  function endTalk(tell = true) {
    if (!talk) return;
    if (tell) net.send({ t: 'bye', npc: talk.npc });
    talk = null;
    say.blur();
    say.value = '';
    ui.talk.hidden = true;
  }
  function drawTalk() {
    const n = people.get(talk.npc);
    ui.talk.hidden = false;
    who.replaceChildren(el('b', '', n?.name ?? ''), el('span', '', n?.role ?? ''));
    picks.replaceChildren(...talk.choices.map((c, i) => {
      const row = el('div');
      row.append(keycap(String(i + 1)), el('span', '', c));
      return row;
    }));
    say.hidden = !talk.input;
    say.placeholder = t('talk.input');
    foot.textContent = `${t('talk.keys', { a: talk.choices.length ? `1–${talk.choices.length}` : '1', e: label('KeyE') })} · ${t('talk.ai')}`;
    line.textContent = talk.wait ? '' : talk.text.slice(0, talk.shown);
    line.classList.toggle('wait', talk.wait);
  }
  function answer(body) {
    if (talk.wait) return;
    talk.wait = true;
    talk.choices = [];
    talk.input = false;
    say.blur();
    net.send({ t: 'talk', npc: talk.npc, ...body });
    drawTalk();
  }
  // Before the keys of the game (main.js): the talk takes the digits, Enter and what the player types.
  addEventListener('keydown', (e) => {
    if (!open) return;
    const stop = () => { e.preventDefault(); e.stopImmediatePropagation(); };
    if (talk) {
      if (talk.input) {
        if (e.code === 'Enter') { const text = say.value.trim(); say.value = ''; if (text) answer({ text }); else { talk.input = false; say.blur(); drawTalk(); } stop(); }
        else if (e.code === 'Escape') { talk.input = false; say.blur(); drawTalk(); stop(); }
        else e.stopImmediatePropagation();
        return;
      }
      const i = ['Digit1', 'Digit2', 'Digit3'].indexOf(e.code);
      if (i >= 0) { if (i < talk.choices.length) answer({ choice: i }); stop(); return; }
      if (e.code === 'Enter' && !talk.wait) { talk.input = true; drawTalk(); say.focus(); stop(); return; }
    }
    if (e.repeat) return;
    const v = VOTE_KEYS.indexOf(e.code), poll = voting();
    if (v >= 0 && poll && v < poll.q.step.options.length) { net.send({ t: 'vote', q: poll.q.id, o: v }); poll.voted = v; drawVote(); stop(); }
    if (e.code === JOIN) { const x = [...quests.values()].find((y) => y.q.all && !y.q.mine && !y.end); if (x) net.send({ t: 'qjoin', id: x.q.id }); }
  }, true);
  addEventListener('keyup', (e) => { if (open && talk?.input) e.stopImmediatePropagation(); }, true);

  // ---------------------------------------------------------------- the quests
  // the server writes `{use}` for the key that uses things: each player has his own
  const keyed = (text) => text.replaceAll('{use}', label('KeyE'));
  const voting = () => [...quests.values()].find((x) => x.q.mine && !x.end && x.q.step.type === 'choose' && x.q.step.options?.length) ?? null;
  function drawVote() {
    const x = voting();
    ui.vote.hidden = !x;
    if (!x) return;
    ui.vote.replaceChildren(el('b', '', x.q.step.text), ...x.q.step.options.map((text, i) => {
      const row = el('div', x.voted === i ? 'on' : '');
      row.append(keycap(String(7 + i)), el('span', '', text));
      return row;
    }), el('small', '', `${t('quest.votes', { n: `${x.q.step.have ?? 0} / ${x.q.step.need ?? 1}` })}`));
  }
  function setQuest(q) {
    let x = quests.get(q.id);
    const fresh = !x;
    if (!x) {
      x = { q, card: el('div', 'card'), mark: el('div', 'mark'), thing: null, thingKind: '', voted: -1, left: null, end: 0 };
      quests.set(q.id, x);
      ui.list.append(x.card);
      ui.marks.append(x.mark);
      audio.play('light_click');
    }
    if (!fresh && x.q.at !== q.at) { audio.play('ui_kill'); x.voted = -1; hold = 0; }
    // the truth of a journey is found: its story goes on
    if (!fresh && x.q.text !== q.text) { x.news = now + STORY_S; audio.play('ui_kill'); }
    x.q = q;
    x.left = q.step.left ?? null;
    const s = q.step, kind = s.type === 'bring' || s.type === 'tag' ? (s.carrier === 0 ? s.type : '') : s.type === 'find' || s.type === 'defuse' ? s.type : '';
    if (kind !== x.thingKind) { free(x.thing); x.thing = kind ? makeThing(kind) : null; x.thingKind = kind; }
    if (x.thing) put(x.thing, s.thing ?? s.p, q.id);
    drawCard(x);
    drawVote();
  }
  function drawCard(x) {
    const { q } = x, s = q.step, more = [];
    if (s.quiet) more.push(t('quest.quiet'));
    if (s.need > 1) more.push(`${s.have ?? 0} / ${s.need}`);
    if (s.carrier) more.push(s.carrier === me().id ? t('quest.you') : t('quest.other', { name: o.nameOf(s.carrier) }));
    if (q.all && !q.mine) more.push(t('quest.join', { key: label(JOIN) }));
    x.time = el('i', '', x.left === null ? '' : clock(Math.max(0, x.left)));
    const head = el('div', 'head');
    head.append(el('b', '', q.title), x.time);
    x.card.className = `card${q.all ? ' event' : ''}${q.mine ? ' mine' : ''}`;
    x.card.replaceChildren(head, ...(x.news > now ? [el('p', 'story', keyed(q.text))] : []), el('p', '', keyed(q.mine || !q.all ? s.text : q.text)), ...(more.length ? [el('small', '', more.join(' · '))] : []));
  }
  function endQuest(ev) {
    const x = quests.get(ev.id);
    if (!x) return;
    free(x.thing);
    x.thing = null;
    x.mark.remove();
    x.end = now + END_S;
    x.card.className = `card ${ev.ok ? 'ok' : 'bad'}`;
    x.card.replaceChildren(el('b', '', `${t(ev.ok ? 'quest.done' : 'quest.failed')}: ${x.q.title}`), el('p', '', ev.text), ...(ev.reward ? [el('small', '', t('quest.reward', { r: ev.reward }))] : []));
    audio.play(ev.ok ? 'armor_pickup' : 'dry_fire');
    drawVote();
  }

  // What key E does here: { kind, text, hold, run }
  function usable() {
    const M = me();
    if (!M.alive || M.seat) return null;
    const near = (p, r) => Math.hypot(p[0] - M.feet.x, p[2] - M.feet.z) < r && Math.abs(p[1] - M.feet.y) < 1.8;
    for (const x of quests.values()) {
      const { q } = x, s = q.step;
      if (x.end) continue;
      if (s.type === 'find' && s.thing && near(s.thing, USE)) return { key: `q${q.id}`, text: t('quest.find'), hold: s.hold ?? 1, run: () => net.send({ t: 'use', q: q.id }) };
      if (s.type === 'knock' && s.p && near(s.p, 2.2)) return { key: `q${q.id}k`, text: t(q.kind === 'signal' ? 'quest.use' : 'quest.knock'), hold: s.hold ?? 3, knock: q.kind === 'signal' ? null : s.p, run: () => net.send({ t: 'use', q: q.id }) };
      if (s.type === 'defuse' && s.p && near(s.p, USE)) return { key: `q${q.id}`, text: t('quest.defuse'), hold: s.hold ?? 3, run: () => net.send({ t: 'use', q: q.id }) };
      if ((s.type === 'bring' || s.type === 'tag') && s.carrier === 0 && s.p && near(s.p, USE)) return { key: `q${q.id}t`, text: t('quest.take'), hold: 0, run: () => net.send({ t: 'use', q: q.id }) };
      if (s.type === 'bring' && s.carrier === M.id && s.p && near(s.p, s.npc ? TALK : 3)) return { key: `q${q.id}g`, text: t('quest.give'), hold: 0, run: () => net.send({ t: 'use', q: q.id }) };
      if (s.type === 'tag' && s.carrier && s.carrier !== M.id) {
        const p = o.playerAt(s.carrier);
        if (p && p.distanceTo(M.feet) < 2.4) return { key: `q${q.id}s`, text: t('quest.take'), hold: 0, run: () => net.send({ t: 'use', q: q.id }) };
      }
    }
    for (const c of crates.values()) if (near(c.p, USE)) return { key: `c${c.id}`, text: t('crate.open'), hold: 0, run: () => net.send({ t: 'crateuse', id: c.id }) };
    const f = talk ? null : o.folk.usable(M);
    if (f) return f;
    const n = talk ? null : nearPerson();
    if (n) return { key: `n${n.id}`, text: t('talk.start', { name: n.name }), hold: 0, icon: 'person', run: () => startTalk(n) };
    return null;
  }

  // ---------------------------------------------------------------- the marks on the screen
  function where(x) {
    const s = x.q.step;
    if (s.car !== undefined) { const p = o.carAt(s.car); if (p && (!s.p || p.distanceTo(me().feet) > 6)) return _p.copy(p).setY(p.y + 1.8); }
    if (s.carrier && s.type === 'tag' && s.carrier !== me().id) { const p = o.playerAt(s.carrier); return p ? _p.copy(p).setY(p.y + 2) : null; }
    if (s.type === 'talk' && s.npc && people.has(s.npc)) return _p.copy(people.get(s.npc).p).setY(people.get(s.npc).p.y + 2.1);
    return s.p ? _p.fromArray(s.p).setY(s.p[1] + 1.4) : null;
  }
  // `x` = { mark, dist } to the point `p`, or no mark
  function pin(x, p) {
    x.mark.hidden = !p;
    if (!p) return;
    const w = innerWidth, h = innerHeight, d = p.distanceTo(camera.position);
    _v.copy(p).project(camera);
    const behind = _v.z > 1;
    let sx = _v.x, sy = _v.y;
    if (behind) { sx = -sx; sy = -Math.abs(sy) - 1; }
    const k = Math.max(Math.abs(sx) / 0.93, Math.abs(sy) / 0.86, 1);
    x.mark.style.transform = `translate(${((sx / k + 1) * w / 2).toFixed(0)}px, ${((1 - sy / k) * h / 2).toFixed(0)}px)`;
    x.mark.classList.toggle('edge', k > 1);
    const text = t('dist', { n: Math.round(d) });
    if (x.dist !== text) { x.dist = text; x.mark.dataset.d = text; }
  }
  // Zinaida points at the hidden zombies: a mark for each, until `revealT`
  const lurkers = [];
  let revealT = 0;
  function moveMarks() {
    const M = me();
    for (const x of quests.values()) pin(x, x.end || !M.alive || (!x.q.mine && !x.q.all) ? null : where(x));
    // the wounded survivors have the same mark
    const list = M.alive ? [...(now < revealT ? o.lurkers() : []), ...o.folk.wounded()] : [];
    while (lurkers.length < list.length) {
      const x = { mark: el('div', 'mark lurk') };
      ui.marks.append(x.mark);
      lurkers.push(x);
    }
    for (const [i, x] of lurkers.entries()) pin(x, i < list.length ? _p.copy(list[i]).setY(list[i].y + 0.9) : null);
  }

  function speak(ev) {
    const n = people.get(ev.npc);
    if (!ev.radio && n && n.p.distanceTo(camera.position) > HEAR) return;
    ui.say.replaceChildren(...(ev.radio ? [icon('radio')] : []), el('b', '', `${o.folk.name(ev.f) ?? n?.name ?? t('radio')}:`), el('span', '', keyed(ev.text)));
    ui.say.classList.add('on');
    sayT = now + SAY_S + ev.text.length / 30;
    audio.play(ev.radio ? (audio.has('call_radio') ? 'call_radio' : 'light_click') : 'cloth', ev.radio ? null : n?.p);
  }
  function news(ev) {
    if (!ev.items?.length) return;
    const list = el('ul');
    list.append(...ev.items.map((x) => el('li', '', x)));
    ui.news.replaceChildren(el('b', '', ev.title), list);
    ui.news.classList.add('on');
    newsT = now + NEWS_S;
  }
  onLang(() => { for (const x of quests.values()) if (!x.end) drawCard(x); drawVote(); if (talk) drawTalk(); });

  return {
    /** The talk is open: the other keys that need the digits wait. */
    get talking() { return !!talk; },
    people, quests,
    welcome(ev) {
      this.clear();
      open = true;
      setPeople(ev.npcs);
      for (const q of ev.quests ?? []) setQuest(q);
      for (const c of ev.crates ?? []) this.onEvent({ t: 'crate', ...c });
    },
    /** An event of the server; true = it was for the quests. */
    onEvent(ev) {
      switch (ev.t) {
        case 'npcs': setPeople(ev.npcs); return true;
        case 'quest': setQuest(ev.q); return true;
        case 'qend': endQuest(ev); return true;
        case 'say': speak(ev); return true;
        case 'news': news(ev); return true;
        case 'talk':
          if (!talk || talk.npc !== ev.npc) return true;
          Object.assign(talk, { wait: ev.wait, choices: ev.choices ?? [] });
          if (!ev.wait) { talk.text = ev.text; talk.shown = 0; }
          drawTalk();
          if (ev.end) { const x = talk; setTimeout(() => { if (talk === x) endTalk(false); }, 1500 + ev.text.length * 45); }
          return true;
        case 'crate': {
          const mesh = makeThing('crate');
          put(mesh, ev.p, ev.id);
          crates.set(ev.id, { id: ev.id, p: ev.p, mesh });
          return true;
        }
        case 'crateoff': {
          const c = crates.get(ev.id);
          if (c) { free(c.mesh); crates.delete(ev.id); audio.play('door_creak', _p.fromArray(ev.p ?? c.p)); }
          if (ev.by === me().id) hud.note([icon('vest'), icon('check')], t('crate.taken'));
          return true;
        }
        case 'reveal': revealT = now + ev.left; hud.note([icon('eye'), clock(ev.left)], t('reveal')); return true;
        case 'fury': hud.note([icon('fire'), clock(ev.left)], t('fury')); return true;
      }
      return false;
    },
    /** Key E goes down. True = the quests took it. */
    press() {
      if (talk) { endTalk(); return true; }
      const u = usable();
      if (!u) return false;
      if (u.hold) { hold = 0; holdFor = u.key; } else u.run();
      return true;
    },
    /** The hint of key E, or null. */
    hint() {
      const u = talk ? null : usable();
      if (!u) return null;
      const k = holdFor === u.key && hold > 0 ? ` ${Math.round(100 * hold / u.hold)}%` : '';
      return { parts: () => [el('span', '', u.text + k)], text: u.text + k };
    },
    /** Quest `id` is at the step that takes its people along. */
    leads: (id) => ['lead', 'board'].includes(quests.get(id)?.q.step.type),
    /** The wounded of quest `id` need the bag, not only a bandage. */
    needsBag: (id) => quests.get(id)?.q.kind === 'medicine',
    /** The calls for help for the maps. */
    calls: () => [...quests.values()].filter((x) => !x.end && x.q.step.p && (x.q.mine || x.q.all)).map((x) => ({ kind: x.q.step.folk?.length ? 'sos' : 'goal', x: x.q.step.p[0], z: x.q.step.p[2], name: x.q.title })),
    samples: () => Object.values(M).map((m) => new THREE.Mesh(new THREE.BoxGeometry(1, 1, 1), m)),
    clear() {
      open = false;
      revealT = 0;
      for (const x of lurkers.splice(0)) x.mark.remove();
      endTalk(false);
      for (const n of people.values()) n.actor?.dispose();
      people.clear();
      for (const x of quests.values()) { free(x.thing); x.card.remove(); x.mark.remove(); }
      quests.clear();
      for (const c of crates.values()) free(c.mesh);
      crates.clear();
      ui.say.classList.remove('on');
      ui.news.classList.remove('on');
      drawVote();
    },
    update(dt, time) {
      now = time;
      if (!open) return;
      movePeople(dt);
      const M = me();
      // key E held at a hidden thing or a bomb
      const u = holdFor && M.alive ? usable() : null;
      if (u && u.key === holdFor && o.keyDown('KeyE')) {
        // three blows on the door while the key is down
        if (u.knock && Math.floor(hold / 0.55) !== Math.floor((hold + dt) / 0.55) && hold < 1.6) audio.play('hit_wood', _p.fromArray(u.knock), 1.4);
        hold += dt;
        if (hold >= u.hold && now - sent > 0.5) { sent = now; hold = 0; holdFor = null; u.run(); }
      } else { hold = 0; holdFor = null; }
      if (talk) {
        const n = people.get(talk.npc);
        if (!M.alive || !n || hidden() || Math.hypot(n.p.x - M.feet.x, n.p.z - M.feet.z) > TALK + 1.2) endTalk();
        else if (!talk.wait && talk.shown < talk.text.length) {
          talk.shown = Math.min(talk.text.length, talk.shown + LETTERS * dt);
          line.textContent = talk.text.slice(0, Math.ceil(talk.shown));
        }
      }
      for (const [id, x] of quests) {
        if (x.end) { if (now > x.end) { x.card.remove(); quests.delete(id); } continue; }
        if (x.news && now > x.news) { x.news = 0; drawCard(x); }
        if (x.left !== null) {
          const was = Math.ceil(x.left);
          x.left = Math.max(0, x.left - dt);
          if (Math.ceil(x.left) !== was) {
            x.time.textContent = clock(x.left);
            x.time.classList.toggle('last', x.left < 15);
            if (x.q.step.type === 'defuse') {
              audio.play('c4_beep', _p.fromArray(x.q.step.p));
              const led = x.thing?.userData.led;
              if (led) led.visible = !led.visible;
            }
          }
        }
      }
      moveMarks();
      if (sayT && now > sayT) { sayT = 0; ui.say.classList.remove('on'); }
      if (newsT && now > newsT) { newsT = 0; ui.news.classList.remove('on'); }
    },
  };
}
