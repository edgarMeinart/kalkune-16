// The fence of the territory goes round the water mill (AGENTS.md section 2w, no. 10; requirement 48). The polygon of the owner cuts
// the yard of the mill in two: the brick store is inside, the ruin on the stream outside. The base tiles still have the straight
// fence; the workers and the far layer take this piece out and get the way round (`polygon` in town.json, `fence` in town_meta.json).

const WAY = [[732, -758.385], [732, -828], [842, -827], [874, -820.8], [876.5, -795], [884, -760], [884, -685.737]];
const A = WAY[0], B = WAY[WAY.length - 1], LEN = Math.hypot(B[0] - A[0], B[1] - A[1]), UX = (B[0] - A[0]) / LEN, UZ = (B[1] - A[1]) / LEN;

/** A point of the straight piece that went (`near`: metres from its line). */
export function borderGone(x, z, near = 1) {
  const s = (x - A[0]) * UX + (z - A[1]) * UZ;
  return s > 0 && s < LEN && Math.abs((z - A[1]) * UX - (x - A[0]) * UZ) < near;
}

/** The part [t0, t1] of a segment in the rectangle, or null. */
function clip([ax, az], [bx, bz], { x0, z0 }, size) {
  let t0 = 0, t1 = 1;
  for (const [p, d, lo] of [[ax, bx - ax, x0], [az, bz - az, z0]]) {
    if (Math.abs(d) < 1e-9) { if (p < lo || p >= lo + size) return null; continue; }
    const a = (lo - p) / d, b = (lo + size - p) / d;
    t0 = Math.max(t0, Math.min(a, b));
    t1 = Math.min(t1, Math.max(a, b));
  }
  return t1 - t0 > 1e-6 ? [t0, t1] : null;
}

/** The fence rows ({a, b, s0, end}) of a tile, with the way round the mill. */
export function borderOf(rows, tile, size) {
  const out = [];
  for (const f of rows ?? []) {
    const s = ([x, z]) => (x - A[0]) * UX + (z - A[1]) * UZ;
    if (!borderGone((f.a[0] + f.b[0]) / 2, (f.a[1] + f.b[1]) / 2, 2) && !borderGone(...f.a, 2) && !borderGone(...f.b, 2)) { out.push(f); continue; }
    const s0 = s(f.a), s1 = s(f.b);
    if (s0 < 0) out.push({ ...f, b: A, end: true });
    if (s1 > LEN) out.push({ a: B, b: f.b, s0: 0, end: f.end });
  }
  for (let k = 0; k + 1 < WAY.length; k++) {
    const a = WAY[k], b = WAY[k + 1], L = Math.hypot(b[0] - a[0], b[1] - a[1]), t = clip(a, b, tile, size);
    const at = (q) => [a[0] + (b[0] - a[0]) * q, a[1] + (b[1] - a[1]) * q];
    if (t) out.push({ a: at(t[0]), b: at(t[1]), s0: t[0] * L, end: t[1] === 1 });
  }
  return out;
}

/** A point on the way round: no tree of the base tiles stands there. */
export function onBorder(x, z, near) {
  for (let k = 0; k + 1 < WAY.length; k++) {
    const [ax, az] = WAY[k], [bx, bz] = WAY[k + 1], dx = bx - ax, dz = bz - az, t = Math.max(0, Math.min(1, ((x - ax) * dx + (z - az) * dz) / (dx * dx + dz * dz)));
    if (Math.hypot(x - ax - t * dx, z - az - t * dz) < near) return true;
  }
  return false;
}
