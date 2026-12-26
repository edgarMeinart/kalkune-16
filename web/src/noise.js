// Integer hash (pcg3d), value noise and seeded random numbers: the same numbers in GLSL and JS, on every client
// (destruction.js: the jagged hole edges and their liners; terrain.js: the crater shapes and the soil layers).

export const NOISE_GLSL = /* glsl */ `
uint k16dPcg(uvec3 v) {
  v = v * 1664525u + 1013904223u;
  v.x += v.y * v.z; v.y += v.z * v.x; v.z += v.x * v.y;
  v ^= v >> 16u;
  v.x += v.y * v.z; v.y += v.z * v.x; v.z += v.x * v.y;
  return (v.x ^ v.y ^ v.z) & 65535u;
}
float k16dVal(vec3 p) {
  p += 4096.0;
  vec3 i = floor(p), f = p - i;
  f = f * f * (3.0 - 2.0 * f);
  uvec3 u = uvec3(ivec3(i));      // below -4096 too (the west of the territory): a negative float has no uint
  float a = float(k16dPcg(u)), b = float(k16dPcg(u + uvec3(1u, 0u, 0u)));
  float c = float(k16dPcg(u + uvec3(0u, 1u, 0u))), d = float(k16dPcg(u + uvec3(1u, 1u, 0u)));
  float e = float(k16dPcg(u + uvec3(0u, 0u, 1u))), g = float(k16dPcg(u + uvec3(1u, 0u, 1u)));
  float h = float(k16dPcg(u + uvec3(0u, 1u, 1u))), k = float(k16dPcg(u + uvec3(1u, 1u, 1u)));
  return mix(mix(mix(a, b, f.x), mix(c, d, f.x), f.y), mix(mix(e, g, f.x), mix(h, k, f.x), f.y), f.z) / 65535.0;
}
float k16dJag(vec3 p) { return 0.34 * (k16dVal(p * 2.1) - 0.5) + 0.14 * (k16dVal(p * 5.3 + 31.0) - 0.5); }
`;

export function pcg(x, y, z) {
  x = (Math.imul(x, 1664525) + 1013904223) | 0;
  y = (Math.imul(y, 1664525) + 1013904223) | 0;
  z = (Math.imul(z, 1664525) + 1013904223) | 0;
  x = (x + Math.imul(y, z)) | 0; y = (y + Math.imul(z, x)) | 0; z = (z + Math.imul(x, y)) | 0;
  x ^= x >>> 16; y ^= y >>> 16; z ^= z >>> 16;
  x = (x + Math.imul(y, z)) | 0; y = (y + Math.imul(z, x)) | 0; z = (z + Math.imul(x, y)) | 0;
  return (x ^ y ^ z) & 65535;
}

export function valueNoise(x, y, z) {
  x += 4096; y += 4096; z += 4096;
  const ix = Math.floor(x), iy = Math.floor(y), iz = Math.floor(z);
  let fx = x - ix, fy = y - iy, fz = z - iz;
  fx = fx * fx * (3 - 2 * fx); fy = fy * fy * (3 - 2 * fy); fz = fz * fz * (3 - 2 * fz);
  const l = (a, b, t) => a + (b - a) * t;
  const v = (dx, dy, dz) => pcg(ix + dx, iy + dy, iz + dz);
  return l(l(l(v(0, 0, 0), v(1, 0, 0), fx), l(v(0, 1, 0), v(1, 1, 0), fx), fy),
    l(l(v(0, 0, 1), v(1, 0, 1), fx), l(v(0, 1, 1), v(1, 1, 1), fx), fy), fz) / 65535;
}

export const jag = (x, y, z) => 0.34 * (valueNoise(x * 2.1, y * 2.1, z * 2.1) - 0.5) + 0.14 * (valueNoise(x * 5.3 + 31, y * 5.3 + 31, z * 5.3 + 31) - 0.5);

/** Seeded random numbers in [0, 1): all clients get the same sequence. */
export function rng(seed) {
  let s = seed >>> 0 || 1;
  return () => {
    s = (s + 0x6d2b79f5) | 0;
    let t = Math.imul(s ^ (s >>> 15), 1 | s);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}
