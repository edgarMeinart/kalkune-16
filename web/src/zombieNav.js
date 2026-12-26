// The way of the zombies to a player: a flow field. A search (Dijkstra) goes out from the feet of the player over the
// floors that a body can walk on; each place knows the next place toward him. All zombies that this page simulates
// hunt its own player, so one field is enough for all of them.
//
// The places are made when the search reaches them: a grid of CELL m, more than one floor above each other. A place is
// the floor under the middle of its cell; where a wall is near, the place moves aside (a doorway is narrower than the
// grid). They stay in the memory until a hole or a crater changes them (`forget`). The work of a frame has a limit.

export const CELL = 0.5;
const RANGE = 55;             // m of way: farther zombies walk straight (zombies.js)
const JUMP = 12;              // m: the player cannot walk this far while a field is in the making
const DOOR_COST = 5;          // m: a closed door on the way (they beat it open)
const REACH = [[1, 0], [-1, 0], [0, 1], [0, -1], [1, 1], [1, -1], [-1, 1], [-1, -1]];
const key = (i, k, y) => ((i + 8192) * 16384 + (k + 8192)) * 512 + Math.round(y * 2) + 200;

/**
 * @param {object} probe   the world:
 *   floor(x, y, z) -> the height of the floor under y + 1 and over y - 0.7, or null
 *   stand(x, y, z, out) -> true if a body can stand on the floor y at (x, z); `out` = [x, z], moved away from a wall
 *   open(a, b) -> true if no wall is between 2 places ({ x, y, z })
 *   door(a, b) -> the door leaf between them, or null
 *   shut(door) -> true while it stops a body
 */
export function createNav(probe) {
  const places = new Map();        // key -> place, or null = nobody can stand there
  let front = null, back = null;   // { gen, heap, done, x, y, z }
  let gen = 0, sampled = 0, px = 0, pz = 0;
  const _at = [0, 0];

  function place(i, k, near) {
    const x = (i + 0.5) * CELL, z = (k + 0.5) * CELL;
    const y = probe.floor(x, near, z);
    if (y === null) return null;
    const id = key(i, k, y);
    let p = places.get(id);
    if (p !== undefined) return p;
    sampled++;
    _at[0] = x; _at[1] = z;
    p = probe.stand(x, y, z, _at) ? { i, k, x: _at[0], y, z: _at[1], links: null, g: [0, 0], d: [Infinity, Infinity], to: [null, null], door: [null, null], set: [0, 0] } : null;
    places.set(id, p);
    return p;
  }

  // The places beside `p` from which a body walks to `p`: [place, length, door]
  function links(p) {
    if (p.links) return p.links;
    const out = [], free = new Map();
    for (const [di, dk] of REACH) {
      // a diagonal only past two open sides: nobody cuts a corner
      if (di && dk && !(free.get(`${di},0`) && free.get(`0,${dk}`))) continue;
      const q = place(p.i + di, p.k + dk, p.y);
      if (!q || Math.abs(q.y - p.y) > 0.6 || !probe.open(q, p)) continue;
      const door = probe.door(q, p);
      if (!door) free.set(`${di},${dk}`, true);
      if (door && di && dk) continue;
      out.push([q, Math.hypot(q.x - p.x, q.y - p.y, q.z - p.z), door]);
    }
    return (p.links = out);
  }

  function push(heap, d, p) {
    let i = heap.length;
    heap.push([d, p]);
    while (i > 0) {
      const u = (i - 1) >> 1;
      if (heap[u][0] <= d) break;
      heap[i] = heap[u];
      i = u;
    }
    heap[i] = [d, p];
  }
  function pop(heap) {
    const top = heap[0], last = heap.pop();
    if (heap.length) {
      let i = 0;
      for (;;) {
        let c = 2 * i + 1;
        if (c >= heap.length) break;
        if (c + 1 < heap.length && heap[c + 1][0] < heap[c][0]) c++;
        if (heap[c][0] >= last[0]) break;
        heap[i] = heap[c];
        i = c;
      }
      heap[i] = last;
    }
    return top;
  }

  // A field uses one of 2 slots of each place (`g`, `d`, `to`, `door`, `set`): the old one serves until the new one is done.
  function begin(x, y, z) {
    const slot = front ? 1 - front.slot : 0;
    const f = { slot, gen: ++gen, heap: [], done: false, x, y, z };
    const i0 = Math.floor(x / CELL), k0 = Math.floor(z / CELL);
    for (let r = 0; r <= 2 && !f.heap.length; r++) {
      for (let i = i0 - r; i <= i0 + r; i++) for (let k = k0 - r; k <= k0 + r; k++) {
        const p = place(i, k, y);
        if (p) offer(f, p, Math.hypot(p.x - x, p.z - z), null, null);
      }
    }
    if (!f.heap.length) f.done = true;
    return f;
  }
  function offer(f, p, d, to, door) {
    const s = f.slot;
    if (p.g[s] === f.gen && p.d[s] <= d) return;
    p.g[s] = f.gen;
    p.d[s] = d;
    p.to[s] = to;
    p.door[s] = door;
    push(f.heap, d, p);
  }
  function run(f, until, now) {
    const s = f.slot;
    while (f.heap.length) {
      const [d, p] = pop(f.heap);
      if (d > p.d[s] || p.set[s] === f.gen) continue;
      p.set[s] = f.gen;
      if (d > RANGE) continue;
      for (const [q, len, door] of links(p)) offer(f, q, d + len + (door && probe.shut(door) ? DOOR_COST : 0), p, door);
      if (now() >= until) return;
    }
    f.done = true;
  }

  // a field to a place that the player left at one stroke (a new life, a car) leads nowhere
  const near = (f) => f && Math.hypot(f.x - px, f.z - pz) < JUMP;
  const settled = (f, p) => (near(f) && p.set[f.slot] === f.gen ? f.slot : -1);
  return {
    /** The player stands at (x, y, z): goes on with the search for at most `ms`. */
    update(x, y, z, ms, now = () => performance.now()) {
      const until = now() + ms;
      px = x; pz = z;
      if (back && !near(back)) back = null;
      if (!back) {
        const old = front;
        if (old && Math.hypot(x - old.x, z - old.z) < 0.7 && Math.abs(y - old.y) < 0.7 && !old.stale) return;
        back = begin(x, y, z);
      }
      run(back, until, now);
      if (back.done) {
        // a player on a car or in the air stands on no place: the last field stays
        if (back.heap.length || places.size) front = back;
        back = null;
      }
    },
    /**
     * The way from (x, y, z): writes the next point to `out` ({ x, y, z, door, left }: the door on the way there, the
     * m that are left). False = not in the field.
     */
    next(x, y, z, out) {
      const i0 = Math.floor(x / CELL), k0 = Math.floor(z / CELL);
      let best = null, slot = -1, bestD = Infinity;
      for (let i = i0 - 1; i <= i0 + 1; i++) for (let k = k0 - 1; k <= k0 + 1; k++) {
        const p = this.at(i, k, y);
        if (!p) continue;
        // the finished field first; the one in the making has the ways near the player
        let s = settled(front, p);
        if (s < 0) s = settled(back, p);
        if (s < 0) continue;
        const d = p.d[s] + 1.5 * Math.hypot(p.x - x, p.z - z);
        if (d < bestD && (Math.hypot(p.x - x, p.z - z) < 0.3 || probe.open({ x, y, z }, p))) { best = p; slot = s; bestD = d; }
      }
      if (!best) return false;
      // at the end of the old field, and the player is gone from there: straight to him
      const f = slot === front?.slot && best.g[slot] === front.gen ? front : back;
      if (best.d[slot] < 1 && Math.hypot(f.x - px, f.z - pz) > 1.5) return false;
      out.left = best.d[slot];
      out.door = null;
      let p = best;
      // at the place already: the next one; the door between them counts
      if (best.to[slot] && Math.hypot(best.x - x, best.z - z) < 0.45) {
        out.door = best.door[slot];
        p = best.to[slot];
      }
      out.x = p.x; out.y = p.y; out.z = p.z;
      return true;
    },
    /** The place of the cell (i, k) whose floor is at the height y (0.6 m more or less), or null. */
    at(i, k, y) {
      const b = Math.round(y * 2);
      for (const o of [0, 1, -1]) {
        const p = places.get(((i + 8192) * 16384 + (k + 8192)) * 512 + b + o + 200);
        if (p && Math.abs(p.y - y) <= 0.6) return p;
      }
      return null;
    },
    /** The world changed within `r` m of (x, z) (a hole, a crater): these places are made again. */
    forget(x, z, r) {
      for (const [id, p] of places) {
        const i = p ? p.x : (Math.floor(Math.floor(id / 512) / 16384) - 8192 + 0.5) * CELL;
        const k = p ? p.z : (Math.floor(id / 512) % 16384 - 8192 + 0.5) * CELL;
        if (Math.abs(i - x) <= r + 1 && Math.abs(k - z) <= r + 1) places.delete(id);
        else if (p && Math.abs(i - x) <= r + 2 && Math.abs(k - z) <= r + 2) p.links = null;
      }
      back = null;
      if (front) front.stale = true;
    },
    clear() { places.clear(); front = back = null; },
    stats: () => ({ places: places.size, sampled, busy: !!back }),
  };
}
