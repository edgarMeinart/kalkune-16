/** The numbers of the triangles of a cut of the builders: `t` = all of them, `r` = [first, how many, first, how many, ...]. */
export function trisOf(cut) {
  const out = new Set(cut.t);
  for (let k = 0; cut.r && k < cut.r.length; k += 2) for (let q = 0; q < cut.r[k + 1]; q++) out.add(cut.r[k] + q);
  return out;
}
