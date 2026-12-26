// The profile of the player: his name and a code word (AGENTS.md, section 2t). The server keeps the look, the weapons,
// the numbers and the memory of the characters. This page keeps only the name and the token of the server in
// localStorage; the code word goes to the server once and is not stored.

const KEY = 'k16.profile', STATS = 'k16.stats';
export const CODE_MIN = 4;

function read(key) {
  try { return JSON.parse(localStorage.getItem(key)); } catch { return null; }
}
function write(key, v) {
  try {
    if (v) localStorage.setItem(key, JSON.stringify(v));
    else localStorage.removeItem(key);
  } catch { /* no storage: the sign-in lasts for this page */ }
}

const saved = read(KEY);
let me = typeof saved?.name === 'string' && typeof saved?.token === 'string' ? { name: saved.name, token: saved.token } : null;
let last = me ? read(STATS) : null;      // { stats, title } of the last `profile`
let problem = null;                      // why the server refused: 'pass', 'expired', 'taken', 'many'; 'forgotten' = deleted
let lookChanged = false;
const listeners = new Set();
const changed = (look) => { for (const fn of listeners) fn(look); };

export const profile = {
  /** Signed in: the server gave a token for `name`. */
  get on() { return me !== null; },
  get name() { return me?.name ?? null; },
  /** The numbers and the title of the last `profile`, or null. */
  get stats() { return last?.stats ?? null; },
  get title() { return last?.title ?? null; },
  get problem() { return problem; },
  /** The player chose a look on the start page: it wins against the one of the profile. */
  set lookChanged(on) { lookChanged = on; },
  /** What `join` sends beside the name: the token, or the typed code word, or nothing (a guest). */
  access(code) {
    problem = null;
    return me ? { token: me.token } : code ? { pass: code } : {};
  },
  /** `auth {ok: true}`: after a sign-in by token the server sends no new one. */
  accept(name, token) {
    problem = null;
    me = { name, token: token ?? me.token };
    write(KEY, me);
    changed();
  },
  /** `profile {...}`. True = the look of the profile is to be taken; false = the player chose another one. */
  load(ev) {
    last = { stats: ev.stats, title: ev.title };
    write(STATS, last);
    if (me && ev.name) write(KEY, (me = { ...me, name: ev.name }));
    const take = !lookChanged;
    lookChanged = false;
    changed(take ? ev.look : undefined);
    return take;
  },
  /** `auth {ok: false, why}`: a token that the server does not know any more is gone, the name stays in the field. */
  refuse(why) {
    problem = why === 'pass' && me ? 'expired' : why;
    if (problem === 'expired') this.clear();
    else changed();
  },
  /** Sign out; also after the deletion on the server (`forgotten`). */
  clear(forgotten = false) {
    me = last = null;
    if (forgotten) problem = 'forgotten';
    write(KEY, null);
    write(STATS, null);
    changed();
  },
  /** `fn(look)` after each change; `look` = the look of the profile when the server sent it. */
  onChange: (fn) => listeners.add(fn),
};
