// The height of the drawn ground of the site as a grid of the form that terrain.js takes (`addGrid`). `ground` of k16_meta.json
// (the crater map, the same as on the server) ends inside the site: beyond it the height of its edge was 0.7 m wrong.

/**
 * @param {Iterable<{ pos: ArrayLike<number>, idx: ArrayLike<number> }>} meshes   the ground in game coordinates, one surface
 * @param {number[]} rect   [x0, z0, x1, z1] of the site
 * @returns {{ unit: 'm', x0: number, z0: number, cell: number, nx: number, nz: number, h: Float32Array }}   where there is no ground (a house) the height goes on from its edge
 */
export function siteGrid(meshes, [x0, z0, x1, z1], cell = 0.5) {
  const nx = Math.round((x1 - x0) / cell) + 1, nz = Math.round((z1 - z0) / cell) + 1, h = new Float32Array(nx * nz).fill(NaN);
  for (const { pos, idx } of meshes) {
    for (let t = 0; t < idx.length; t += 3) {
      const a = idx[t] * 3, b = idx[t + 1] * 3, c = idx[t + 2] * 3;
      const ax = pos[a], az = pos[a + 2], bx = pos[b], bz = pos[b + 2], cx = pos[c], cz = pos[c + 2];
      const i0 = Math.max(0, Math.ceil((Math.min(ax, bx, cx) - x0) / cell - 1e-6)), i1 = Math.min(nx - 1, Math.floor((Math.max(ax, bx, cx) - x0) / cell + 1e-6));
      if (i0 > i1) continue;
      const k0 = Math.max(0, Math.ceil((Math.min(az, bz, cz) - z0) / cell - 1e-6)), k1 = Math.min(nz - 1, Math.floor((Math.max(az, bz, cz) - z0) / cell + 1e-6));
      if (k0 > k1) continue;
      const d = (bz - cz) * (ax - cx) + (cx - bx) * (az - cz);
      if (Math.abs(d) < 1e-9) continue;      // upright
      for (let k = k0; k <= k1; k++) for (let i = i0; i <= i1; i++) {
        const x = x0 + i * cell, z = z0 + k * cell;
        const u = ((bz - cz) * (x - cx) + (cx - bx) * (z - cz)) / d, v = ((cz - az) * (x - cx) + (ax - cx) * (z - cz)) / d;
        if (u < -1e-4 || v < -1e-4 || u + v > 1.0001) continue;
        h[k * nx + i] = u * pos[a + 1] + v * pos[b + 1] + (1 - u - v) * pos[c + 1];
      }
    }
  }
  // ring by ring from the nodes that have a height
  let open = [];
  for (let a = 0; a < h.length; a++) if (h[a] !== h[a]) open.push(a);
  for (let left = -1; open.length && open.length !== left;) {
    left = open.length;
    const set = [];
    open = open.filter((a) => {
      let s = 0, n = 0;
      for (const [q, on] of [[a - 1, a % nx > 0], [a + 1, a % nx < nx - 1], [a - nx, a >= nx], [a + nx, a < h.length - nx]]) if (on && h[q] === h[q]) { s += h[q]; n++; }
      if (n) set.push(a, s / n);
      return !n;
    });
    for (let q = 0; q < set.length; q += 2) h[set[q]] = set[q + 1];
  }
  return { unit: 'm', x0, z0, cell, nx, nz, h };
}
