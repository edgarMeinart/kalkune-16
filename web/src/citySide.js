// What the tiles of the territory leave to the city (city.js): the other bank of the Daugava, the wood outside the fence
// that would hide it, and the two bridges, which are models of their own. No three.js: the tile worker uses it too.

import { borderGone } from './border.js';

// the middle of the river, upstream first (RIVER of tools/build_city.py), closed over the city
const RIVER = [[300, -4150], [-250, -3780], [-726, -3324], [-1100, -2830], [-1489, -2369], [-1738, -2081], [-1985, -1870], [-2380, -1735], [-2935, -1802],
  [-3315, -1725], [-3644, -1499], [-3894, -1230], [-4113, -793], [-4300, -200]];
const SIDE = [...RIVER, [-9000, -200], [-9000, -9000], [300, -9000]];
// the fence at the river (town_meta.json `fence`), and the land in front of it whose wood would stand in the view
const FENCE = [[-3877.88, -1018.68], [-3282.75, -1638.25], [-1669.21, -1906.03], [2639.91, 153.49], [-356.66, 2783.86], [-2574.65, 576.89]];
const VIEW = [-9000, -9000, -250, -1019];
// [x, z, angle, from, to, half width, lowest y]: along the bridge, over the water only (the ways to it stay)
const BRIDGES = [[-1618.8, -2213.2, 0.629, -148, 148, 12, -20], [-1618.8, -2213.2, 0.629, -138, 108, 25, -26.9], [-3279.5, -1721.1, 1.169, -141, 127, 7, -22]];

function inRing(p, x, z) {
  let hit = false;
  for (let i = 0, j = p.length - 1; i < p.length; j = i++) {
    const [ax, az] = p[i], [bx, bz] = p[j];
    if ((az > z) !== (bz > z) && x < ax + (z - az) / (bz - az) * (bx - ax)) hit = !hit;
  }
  return hit;
}

/** The point is on the other bank: the city draws the ground, the houses and the trees there. */
export const cityOwns = (x, z) => z < -200 && inRing(SIDE, x, z);
/** A tree of the wood outside the fence that stands between the river bank and the city. */
export const hidesCity = (x, z) => x < VIEW[2] && z < VIEW[3] && !inRing(FENCE, x, z);
/** A part of a road or a rail on one of the two bridges. */
export function onBridge(x, y, z) {
  for (const [cx, cz, a, u0, u1, w, low] of BRIDGES) {
    if (y < low) continue;
    const dx = x - cx, dz = z - cz, c = Math.cos(a), s = Math.sin(a), u = dx * c + dz * s;
    if (u > u0 && u < u1 && Math.abs(dz * c - dx * s) < w) return true;
  }
  return false;
}
/** A panel of the fence that stands in the river, by the height of its foot: only its wall is there, else it hides the bank. */
export const fenceInRiver = (x, y, z) => y < -25.4 && z < VIEW[3];
/** A rectangle [x0, z0, x1, z1] of the territory can hold something of the above. */
export const nearCity = ([, z0]) => z0 < -700;

/** The index without the triangles that the city replaces; `what` = 'wood', 'fence' (the far layer). The same array when nothing goes. */
export function withoutCity(pos, idx, what = '') {
  const out = new idx.constructor(idx.length);
  let n = 0;
  for (let t = 0; t < idx.length; t += 3) {
    const a = 3 * idx[t], b = 3 * idx[t + 1], c = 3 * idx[t + 2];
    const x = (pos[a] + pos[b] + pos[c]) / 3, y = (pos[a + 1] + pos[b + 1] + pos[c + 1]) / 3, z = (pos[a + 2] + pos[b + 2] + pos[c + 2]) / 3;
    if (cityOwns(x, z) || onBridge(x, y, z) || (what === 'wood' && hidesCity(x, z)) || (what === 'fence' && (fenceInRiver(x, y - 1.3, z) || borderGone(x, z)))) continue;
    out[n++] = idx[t]; out[n++] = idx[t + 1]; out[n++] = idx[t + 2];
  }
  return n === idx.length ? idx : out.slice(0, n);
}

/** The index of the far tree lines without the ones on the site (`rect`): its own trees stand there at each distance. */
export function withoutSite(pos, idx, [x0, z0, x1, z1]) {
  // the middle of the segment, the same for the 2 triangles of its quad
  const mid = (a, b, c) => (Math.min(pos[a], pos[b], pos[c]) + Math.max(pos[a], pos[b], pos[c])) / 2;
  const out = [];
  for (let t = 0; t < idx.length; t += 3) {
    const a = 3 * idx[t], b = 3 * idx[t + 1], c = 3 * idx[t + 2], x = mid(a, b, c), z = mid(a + 2, b + 2, c + 2);
    if (x < x0 || x > x1 || z < z0 || z > z1) out.push(idx[t], idx[t + 1], idx[t + 2]);
  }
  return out.length === idx.length ? idx : idx.constructor.from(out);
}
