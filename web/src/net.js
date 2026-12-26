// WebSocket link to the game server (repo kalkune-16-server).
// Text frames carry JSON events. Binary frames (little endian, byte 0 = type): 1 = the own state (out), 2 = the
// snapshot of the players that moved (in), 3 / 4 / 5 = `shot`, `land`, `rico` of the bullets of the other players (in),
// 6 = the state of a car that this page drives (out, 36 B), 7 = the states of the cars that changed (in),
// 8 = the poses of the zombies (in), 9 = the poses of the zombies that this page moves (out, zombies.js).

const PROD_URL = 'wss://k16.70-34-221-126.sslip.io/ws';
const DEV_URL = 'ws://127.0.0.1:8787/ws';
const TWO_PI = 2 * Math.PI;
export const PROTO = 16;        // number of the wire format (PROTO of the server): `join` sends it

const v3 = (view, at) => [view.getFloat32(at, true), view.getFloat32(at + 4, true), view.getFloat32(at + 8, true)];
function list(view, at, n) {
  const out = [];
  for (let i = 0; i < n; i++) out.push(view.getUint16(at + 2 * i, true));
  return out;
}

/** A binary bullet frame as the event object for `onEvent` (`encode_shot`, `encode_land`, `encode_rico` of the server). */
function bulletEvent(view) {
  const size = view.byteLength, type = view.getUint8(0);
  if (type === 3 && size >= 32) {
    return { t: 'shot', id: view.getUint16(1, true), w: view.getUint8(3), s: view.getUint32(4, true), o: v3(view, 8), d: v3(view, 20) };
  }
  if (type === 4 && size >= 37) {
    const ng = view.getUint8(34), nl = view.getUint8(35), nm = view.getUint8(36);
    if (size < 37 + 2 * (ng + nl + nm)) return null;
    const ev = {
      t: 'land', id: view.getUint16(1, true), w: view.getUint8(3), s: view.getUint32(4, true), o: v3(view, 8), p: v3(view, 20),
      g: list(view, 37, ng), l: list(view, 37 + 2 * ng, nl), m: list(view, 37 + 2 * (ng + nl), nm),
    };
    const hit = view.getUint16(32, true);
    if (hit) ev.hit = hit;
    return ev;
  }
  if (type === 5 && size >= 47) {
    return { t: 'rico', id: view.getUint16(1, true), s: view.getUint32(3, true), p: v3(view, 7), d: v3(view, 19), n: v3(view, 31), v: view.getFloat32(43, true) };
  }
  return null;
}

export function createNet({ onOpen, onClose, onEvent, onSnapshot, onCars, onZombies }) {
  const url = new URLSearchParams(location.search).get('server') ?? (import.meta.env.DEV ? DEV_URL : PROD_URL);
  const state = new DataView(new ArrayBuffer(18));
  state.setUint8(0, 1);
  const bytes = new Uint8Array(state.buffer), sent = new Uint8Array(18);
  let fresh = true;       // the server has no state of this connection yet
  const carSent = new Map();    // car id -> Uint8Array(36): the last car frame sent (vehicles.packState)
  let ws = null;
  let ping = null;        // round trip of the link in ms (smoothed), null = no answer yet
  const isOpen = () => ws !== null && ws.readyState === WebSocket.OPEN;

  // Keep-alive and round trip: the server answers `pong` with the same clock value at once. A hidden tab stops
  // requestAnimationFrame, and the server closes a link that is silent for 30 s.
  setInterval(() => { if (isOpen()) ws.send(`{"t":"ping","c":${performance.now()}}`); }, 2000);

  function close() {
    if (!ws) return;
    const s = ws;
    ws = null;          // the handlers of this socket stop here: a close that the caller asked for is not reported
    s.close();
  }

  return {
    connect() {
      close();
      const s = new WebSocket(url);
      s.binaryType = 'arraybuffer';
      ping = null;
      fresh = true;
      carSent.clear();
      s.onopen = () => {
        if (ws !== s) return;
        onOpen();
        s.send(`{"t":"ping","c":${performance.now()}}`);
      };
      s.onclose = () => { if (ws === s) { ws = null; onClose(); } };
      s.onmessage = (e) => {
        if (ws !== s) return;
        if (typeof e.data === 'string') {
          const ev = JSON.parse(e.data);
          if (ev.t === 'pong') {
            const rtt = performance.now() - ev.c;
            ping = ping === null ? rtt : ping + (rtt - ping) * 0.3;
          } else onEvent(ev);
        } else if (e.data.byteLength) {
          const view = new DataView(e.data);
          const type = view.getUint8(0);
          if (type === 2) {
            if (view.byteLength >= 10) onSnapshot(view);
          } else if (type === 7) {
            if (view.byteLength >= 10) onCars?.(view);
          } else if (type === 8) {
            if (view.byteLength >= 10) onZombies?.(view);
          } else {
            const ev = bulletEvent(view);
            if (ev) onEvent(ev);
          }
        }
      };
      ws = s;
    },
    close,
    send(obj) { if (isOpen()) ws.send(JSON.stringify(obj)); },
    /** A binary frame that the caller packed. */
    sendBytes(data) { if (isOpen()) ws.send(data); },
    /**
     * Feet position in metres, yaw and pitch in radians, flags bit0 = crouched, bit1 = leans out of a car window,
     * bit2 = lies, bit3 = the laser or the light of the gun is on, bit4 = the head is under water (the server counts the
     * air), bit5 = swims, bit6 = the gun lies on a window sill; on foot bit1 = looks round a corner, to the right with
     * bit6, else to the left (nobody does it at a sill), weapon = its number or 255. A state that is equal to the
     * last one is not sent: the server sends a player to the others only when its state changed.
     */
    sendState(x, y, z, yaw, pitch, flags, weapon) {
      if (!isOpen()) return;
      // positions as int32 cm: the territory reaches 4 km from the site (section 2j)
      state.setInt32(1, Math.round(x * 100), true);
      state.setInt32(5, Math.round(y * 100), true);
      state.setInt32(9, Math.round(z * 100), true);
      state.setInt16(13, Math.round((yaw - TWO_PI * Math.round(yaw / TWO_PI)) * 10000), true);
      state.setInt8(15, Math.round(pitch * 80));
      state.setUint8(16, flags);
      state.setUint8(17, weapon);
      let same = !fresh;
      for (let i = 1; same && i < 18; i++) same = bytes[i] === sent[i];
      if (same) return;
      sent.set(bytes);
      fresh = false;
      ws.send(state.buffer);
    },
    /**
     * A car frame (type 6, 36 B, byte 1 = the car): sent when bytes 2..35 differ from the last frame sent for that
     * car.
     */
    sendCar(frame) {
      if (!isOpen()) return;
      let last = carSent.get(frame[1]);
      if (last) {
        let same = true;
        for (let i = 2; same && i < 36; i++) same = frame[i] === last[i];
        if (same) return;
      } else carSent.set(frame[1], (last = new Uint8Array(36)));
      last.set(frame);
      ws.send(last);
    },
    get connected() { return isOpen(); },
    /** Round trip of the link in ms, or null (not connected, or no answer yet). */
    get ping() { return isOpen() ? ping : null; },
  };
}
