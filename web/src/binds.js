// The keys of the player. The game knows only slots: a slot has the name of the first default key of its action (`KeyW` =
// forward; `MOVED` = the slots with another default key today: E and Q lean, F uses). This table turns the key that was
// pressed into its slot, so a new key needs no change of the game code. One slot can do
// different things on foot, in a car and in the water (menu.js, TABS), as before.

const STORE = 'k16.keys2', OLD = 'k16.keys';      // OLD: the keys that a player changed when each slot was on its own key
export const SLOT_CODES = [
  'KeyW', 'KeyA', 'KeyS', 'KeyD', 'Space', 'ShiftLeft', 'KeyC', 'ControlLeft', 'KeyZ', 'KeyE', 'KeyR', 'KeyB', 'KeyN', 'KeyF', 'KeyT',
  'KeyI', 'KeyM', 'KeyP', 'KeyV', 'KeyQ', 'KeyX', 'KeyL', 'KeyH', 'KeyG', 'KeyJ', 'Digit1', 'Digit2', 'Digit3', 'Digit4', 'Digit5',
];
const SLOTS = new Set(SLOT_CODES);
// use, look round a corner to the right (the other gun in a BTR), the radio charges
const MOVED = { KeyE: 'KeyF', KeyX: 'KeyE', KeyF: 'KeyX' };
const defaults = () => new Map(SLOT_CODES.map((s) => [s, MOVED[s] ?? s]));
const FIXED = new Set(['Escape', 'F5', 'F11', 'F12', 'MetaLeft', 'MetaRight']);      // the browser and the pause take these

const NAMES = {
  Space: 'Space', ShiftLeft: 'Shift', ShiftRight: 'R Shift', ControlLeft: 'Ctrl', ControlRight: 'R Ctrl', AltLeft: 'Alt', AltRight: 'R Alt', Escape: 'Esc',
  Backspace: '⌫', CapsLock: 'Caps', ArrowUp: '↑', ArrowDown: '↓', ArrowLeft: '←', ArrowRight: '→', Backquote: '`', Minus: '-', Equal: '=',
  BracketLeft: '[', BracketRight: ']', Semicolon: ';', Quote: "'", Comma: ',', Period: '.', Slash: '/', Backslash: '\\', IntlBackslash: '\\',
};
/** The short name of a key. */
export const keyName = (code) => NAMES[code] ?? code.replace(/^Key|^Digit/, '').replace(/^Numpad/, 'Num ');

function read() {
  let map = defaults();
  try {
    const now = localStorage.getItem(STORE), saved = JSON.parse(now ?? localStorage.getItem(OLD) ?? '{}');
    // old keys: the new defaults only where the player changed none of the 3 slots and uses none of their keys
    if (now === null && Object.entries(saved).some((e) => e.some((k) => k in MOVED))) map = new Map(SLOT_CODES.map((s) => [s, s]));
    for (const [slot, code] of Object.entries(saved)) if (SLOTS.has(slot) && typeof code === 'string' && !FIXED.has(code)) map.set(slot, code);
  } catch { /* a broken value: the defaults */ }
  // two slots on one key cannot come from `set`: a value like this is broken
  return new Set(map.values()).size === map.size ? map : defaults();
}
let keyOf = read();
let slotOf = new Map();
const index = () => { slotOf = new Map([...keyOf].map(([slot, code]) => [code, slot])); };
index();
function save() {
  index();
  try {
    localStorage.setItem(STORE, JSON.stringify(Object.fromEntries(keyOf)));
  } catch { /* no storage: the keys last for this page */ }
}

/** The slot of a pressed key; null = its action has another key now. A key without an action stays as it is. */
export const slot = (code) => slotOf.get(code) ?? (SLOTS.has(code) ? null : code);
/** The key of a slot, and its name for the prompts. */
export const keyFor = (s) => keyOf.get(s) ?? s;
export const label = (s) => keyName(keyFor(s));
export const canBind = (code) => !!code && !FIXED.has(code);
/** Slot `s` gets key `code`; the slot that had it gets the old key of `s`. */
export function bind(s, code) {
  if (!SLOTS.has(s) || !canBind(code)) return false;
  const other = slotOf.get(code);
  if (other && other !== s) keyOf.set(other, keyFor(s));
  keyOf.set(s, code);
  save();
  return true;
}
export function resetKeys() {
  keyOf = defaults();
  save();
}
