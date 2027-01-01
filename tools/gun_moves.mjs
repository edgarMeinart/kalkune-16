// What the hands do with the guns that are modelled by us: data for tools/gun_clips.mjs (its frame: mm in the axes of the gun; keys [time in s, value]).
//   from   the gun whose body, sway and fingers it takes; was = the palms of that gun (grip_r and grip_l of its model)
//   r, l   the palms at rest; shift = how the gun stands against the gun `from`; pivot = the point about which a part turns
//   cycle  mm that the bolt goes back at a shot; spin = the turn of a part at a shot (the part looks the same after it); clips = our own clips (the rest is the clip of `from` with the hands on this gun)
// A clip: gun (move and turn about the shoulder), r and l (hands), rf and lf (fingers: grip, fist, open, or [a, b, share]), parts (move and turn), show (when a hidden part is seen)
const AK = { r: { p: [14.5, -97.6, -93.7], f: [-0.019, 0.988, 0.153], n: [-0.986, -0.044, 0.159] }, l: { p: [-19.3, 241.9, -11.1], f: [0.716, 0.697, -0.041], n: [-0.002, 0.061, 0.998] } };
const ZERO = [0, 0, 0];

// ---- SKS: the clip with ten rounds into the open carrier
const SKS_HANDLE = { p: [45, 160, 33], f: [-0.62, 0.70, -0.35], n: [-0.50, -0.75, -0.43], on: 'bolt' };
const SKS_CLIP = { p: [20, 92, 92], f: [-0.45, 0.72, -0.52], n: [-0.80, 0.05, -0.60], on: 'clip' };
const SKS_PUSH = { p: [14, 86, 112], f: [-0.30, 0.80, -0.52], n: [-0.42, -0.42, -0.80], on: 'clip' };
const sksReload = {
  dur: 3.2, events: [[0.5, 'bolt'], [1.35, 'mag_out'], [2.05, 'mag_in'], [2.75, 'bolt']], show: { clip: [0.75, 2.4] },
  gun: [[0, ZERO, ZERO], [0.35, [-10, -20, 25], [8, -16, 6]], [1.3, [-10, -22, 30], [10, -24, 8]], [1.95, [-8, -22, 18], [6, -22, 7]], [2.4, [-10, -20, 28], [9, -20, 7]], [3.2, ZERO, ZERO]],
  parts: {
    bolt: [[0, ZERO], [0.38, ZERO], [0.58, [0, -92, 0]], [2.66, [0, -92, 0]], [2.72, [0, 0, 0]], [3.2, ZERO]],
    clip: [[0, [150, -120, -330]], [0.75, [150, -120, -330]], [1.3, [6, -4, 44], [0, 6, 0]], [1.45, [0, 0, 4]], [1.52, ZERO], [1.95, [0, 0, -82]], [2.1, [0, 0, -82]], [2.25, [40, 0, 20], [0, 30, 0]], [2.4, [160, -60, -200], [0, 80, 0]], [3.2, [160, -60, -330]]],
  },
  r: [[0, 'grip'], [0.33, SKS_HANDLE], [0.6, SKS_HANDLE], [0.9, SKS_CLIP], [1.5, SKS_CLIP], [1.6, SKS_PUSH], [2.0, SKS_PUSH], [2.14, SKS_CLIP], [2.4, { p: [60, 120, 60], f: [-0.6, 0.7, -0.4], n: [-0.6, -0.5, -0.6] }], [2.6, SKS_HANDLE], [2.68, SKS_HANDLE], [3.1, 'grip'], [3.2, 'grip']],
  rf: [[0, 'grip'], [0.3, 'fist'], [0.6, 'fist'], [0.8, ['fist', 'open', 0.45]], [1.5, ['fist', 'open', 0.45]], [1.6, ['fist', 'open', 0.7]], [2.4, ['fist', 'open', 0.4]], [2.6, 'fist'], [2.75, 'fist'], [3.1, 'grip'], [3.2, 'grip']],
};

// ---- Mosin: the bolt after each shot; single rounds under the scope
const KNOB = { p: [47, 62, -37], f: [-0.35, 0.90, -0.10], n: [-0.90, -0.33, 0.05], on: 'bolt' };
const LIFT = [0, -90, 0], BACK = [0, -105, 0];
const mosinFire = {
  dur: 1.5, events: [[0.45, 'bolt'], [0.95, 'bolt']],
  gun: [[0, ZERO, ZERO], [0.06, [0, -24, 4], [3.5, 0, 0.6]], [0.3, [0, -4, 0], [1, 0, 0]], [0.55, [-6, -12, 12], [5, -10, 3]], [0.95, [-6, -10, 12], [5, -10, 3]], [1.3, [0, 0, 2], [1, -2, 0]], [1.5, ZERO, ZERO]],
  parts: { bolt: [[0, ZERO, ZERO], [0.42, ZERO, ZERO], [0.56, ZERO, LIFT], [0.72, BACK, LIFT], [0.80, BACK, LIFT], [0.97, ZERO, LIFT], [1.1, ZERO, ZERO], [1.5, ZERO, ZERO]] },
  r: [[0, 'grip'], [0.16, 'grip'], [0.40, KNOB], [1.12, KNOB], [1.4, 'grip'], [1.5, 'grip']],
  rf: [[0, 'grip'], [0.16, 'grip'], [0.38, ['fist', 'open', 0.25]], [1.1, ['fist', 'open', 0.25]], [1.4, 'grip'], [1.5, 'grip']],
};
/** One round after the other by hand: out of the pouch at the belt, over the port, down with the thumb. */
function singles(n, at, each, out, hold, press) {
  const parts = [], r = [], show = [];
  for (let i = 0; i < n; i++) {
    const t = at + i * each;
    parts.push([t, out[0], out[1]], [t + each * 0.50, [0, 6, 22], [6, 0, 0]], [t + each * 0.62, ZERO, ZERO], [t + each * 0.78, press, ZERO], [t + each * 0.98, press, ZERO]);
    r.push([t, hold], [t + each * 0.62, hold], [t + each * 0.78, { ...hold, p: hold.p.map((x, j) => x + [-2, 0, 5][j]) }]);
    show.push([+(t + 0.02).toFixed(3), +(t + each * 0.94).toFixed(3)]);
  }
  return { parts, r, show };
}
const MS = singles(5, 0.95, 0.56, [[120, -170, -260], [0, 0, 20]], { p: [22, 84, 18], f: [-0.55, 0.72, -0.42], n: [-0.72, 0.10, -0.68], on: 'round' }, [0, 0, -14]);
const mosinReload = {
  dur: 5.0, events: [[0.45, 'bolt'], ...[0, 1, 2, 3, 4].map((i) => [+(0.95 + i * 0.56 + 0.40).toFixed(2), 'round_in']), [4.15, 'bolt']], show: { round: MS.show },
  gun: [[0, ZERO, ZERO], [0.4, [-10, -20, 22], [7, -14, 6]], [0.9, [-14, -26, 30], [10, -24, 9]], [3.8, [-14, -26, 30], [10, -24, 9]], [4.3, [-6, -14, 14], [5, -12, 4]], [5.0, ZERO, ZERO]],
  parts: { bolt: [[0, ZERO, ZERO], [0.40, ZERO, ZERO], [0.54, ZERO, LIFT], [0.72, BACK, LIFT], [4.0, BACK, LIFT], [4.2, ZERO, LIFT], [4.34, ZERO, ZERO], [5.0, ZERO, ZERO]], round: [[0, [120, -170, -260]], ...MS.parts, [5.0, [120, -170, -260]]] },
  r: [[0, 'grip'], [0.36, KNOB], [0.74, KNOB], ...MS.r, [3.95, KNOB], [4.36, KNOB], [4.8, 'grip'], [5.0, 'grip']],
  rf: [[0, 'grip'], [0.34, ['fist', 'open', 0.25]], [0.74, ['fist', 'open', 0.25]], [0.95, ['fist', 'open', 0.5]], [3.75, ['fist', 'open', 0.5]], [3.95, ['fist', 'open', 0.25]], [4.36, ['fist', 'open', 0.25]], [4.8, 'grip'], [5.0, 'grip']],
};

// ---- TOZ-34: the lever, the barrels fall, two shells out, two in, shut
const OPEN = [-38, 0, 0], LEVER = { p: [20, -24, 12], f: [-0.45, 0.86, -0.18], n: [-0.55, -0.15, -0.82] };
const SHELLS = { p: [-28, 46, 8], f: [0.55, 0.78, 0.25], n: [0.80, -0.52, 0.10], on: 'mag' }, FOREND = { p: [-6, 235, -43], f: [0.716, 0.697, -0.041], n: [0, 0.06, 1], on: 'barrels' };
const toz = (empty) => ({
  dur: 2.8, events: [[0.32, 'mag_out'], [1.62, 'round_in'], [2.18, 'mag_in']],
  gun: [[0, ZERO, ZERO], [0.35, [-4, -12, 16], [14, -6, 4]], [0.62, [-10, -24, 30], [22, -12, 8]], [1.9, [-10, -24, 30], [21, -14, 8]], [2.2, [-2, -6, 8], [4, -4, 2]], [2.4, [0, 2, 2], [2, -1, 0]], [2.8, ZERO, ZERO]],
  parts: {
    barrels: [[0, ZERO, ZERO], [0.30, ZERO, ZERO], [0.56, ZERO, OPEN], [1.95, ZERO, OPEN], [2.16, ZERO, ZERO], [2.8, ZERO, ZERO]],
    mag: [[0, ZERO, ZERO], [0.30, ZERO, ZERO], [0.56, ZERO, OPEN], [0.60, [0, 0, 0], OPEN], [0.86, [-40, -230, -70], [-10, 20, 30]], [0.87, [-140, -140, -420], [-38, 0, 0]], [1.05, [-140, -140, -420], [-38, 0, 0]], [1.42, [-4, -76, 62], [-38, 0, 0]], [1.64, ZERO, OPEN], [1.95, ZERO, OPEN], [2.16, ZERO, ZERO], [2.8, ZERO, ZERO]],
  },
  r: [[0, 'grip'], [0.22, LEVER], [0.36, LEVER], [0.62, 'grip'], [2.8, 'grip']],
  l: [[0, FOREND], [0.62, FOREND], [1.02, SHELLS], [1.62, SHELLS], [1.9, FOREND], [2.8, FOREND]],
  lf: [[0, 'grip'], [0.62, 'grip'], [0.8, ['fist', 'open', 0.4]], [1.62, ['fist', 'open', 0.5]], [1.8, 'open'], [1.95, 'grip'], [2.8, 'grip']],
});

// ---- PPSh: the drum out below and a new one in; an open bolt is pulled back only after the last round
const DRUM = { p: [-56, 168, -144], f: [0.62, 0.62, 0.48], n: [0.70, 0.02, 0.72], on: 'mag' }, UNDER = { p: [-14, 92, -52], f: [0.716, 0.697, -0.041], n: [0.1, 0.06, 0.99] };
const PP_KNOB = { p: [50, 92, 12], f: [-0.45, 0.85, -0.28], n: [-0.80, -0.52, -0.30], on: 'bolt' };
const ppsh = (empty) => ({
  dur: 3.4, events: [[0.62, 'mag_out'], [1.95, 'mag_in'], ...(empty ? [[2.72, 'bolt']] : [])],
  gun: [[0, ZERO, ZERO], [0.4, [-6, -16, 24], [10, 14, 8]], [1.1, [-6, -18, 30], [13, 16, 9]], [1.7, [-6, -16, 26], [11, 14, 8]], [1.97, [-4, -14, 34], [12, 10, 7]], [2.2, [-6, -16, 22], [8, empty ? -8 : 6, 6]], [2.8, [-4, -12, 16], [6, empty ? -10 : 2, 4]], [3.4, ZERO, ZERO]],
  parts: {
    mag: [[0, ZERO, ZERO], [0.56, ZERO, ZERO], [0.74, [0, 0, -46], ZERO], [1.05, [-120, -140, -380], [-20, 0, 20]], [1.3, [-120, -140, -380], [-20, 0, 20]], [1.68, [-6, 4, -60], [-6, 0, 0]], [1.84, [0, 0, -14], ZERO], [1.95, ZERO, ZERO], [3.4, ZERO, ZERO]],
    ...(empty ? { bolt: [[0, ZERO], [2.52, ZERO], [2.70, [0, -78, 0]], [2.76, [0, -78, 0]], [2.84, ZERO], [3.4, ZERO]] } : {}),
  },
  l: [[0, 'grip'], [0.34, DRUM], [1.97, DRUM], [2.3, UNDER], [3.4, 'grip']],
  lf: [[0, 'grip'], [0.3, 'open'], [0.5, ['fist', 'open', 0.55]], [1.97, ['fist', 'open', 0.55]], [2.1, 'open'], [2.35, 'grip'], [3.4, 'grip']],
  ...(empty ? { r: [[0, 'grip'], [2.2, 'grip'], [2.50, PP_KNOB], [2.76, PP_KNOB], [3.15, 'grip'], [3.4, 'grip']], rf: [[0, 'grip'], [2.2, 'grip'], [2.48, ['fist', 'open', 0.2]], [2.76, ['fist', 'open', 0.2]], [3.15, 'grip'], [3.4, 'grip']] } : {}),
});

// ---- DP-27: the pan off to the left, a new one on, a press from above; then the handle
const RIM = { p: [-133, 236, 30], f: [0.28, 0.95, 0.06], n: [0.95, -0.28, 0.10], on: 'mag' }, PRESS = { p: [-26, 226, 52], f: [0.55, 0.80, -0.20], n: [0.05, -0.20, -0.98] };
const DP_KNOB = { p: [56, 78, 2], f: [-0.45, 0.86, -0.22], n: [-0.82, -0.50, -0.26], on: 'bolt' };
const LOW = ['grip', 'fist', 0.75];      // the thumb does not go up into the pan
const dp = (empty) => ({
  dur: 4.4, events: [[0.72, 'mag_out'], [2.45, 'mag_in'], ...(empty ? [[3.55, 'bolt']] : [])],
  gun: [[0, ZERO, ZERO], [0.45, [-4, -16, 14], [6, -10, 4]], [1.2, [-6, -20, 16], [8, -12, 5]], [2.2, [-6, -18, 14], [7, -11, 5]], [2.45, [-4, -16, 4], [4, -8, 4]], [2.75, [-4, -14, 10], [5, -8, 3]], [3.7, [-2, -8, 8], [4, -5, 2]], [4.4, ZERO, ZERO]],
  parts: {
    mag: [[0, ZERO, ZERO], [0.66, ZERO, ZERO], [0.86, [-6, 0, 42], [-6, -6, 0]], [1.25, [-300, -120, -160], [-10, -70, 0]], [1.5, [-320, -180, -420], [-10, -80, 0]], [1.55, [-320, -180, -420], [-10, -80, 0]], [1.95, [-90, -10, 86], [-8, -24, 0]], [2.22, [-3, 2, 26], [-5, -2, 0]], [2.45, ZERO, ZERO], [4.4, ZERO, ZERO]],
    ...(empty ? { bolt: [[0, ZERO], [3.30, ZERO], [3.52, [0, -112, 0]], [3.62, [0, -112, 0]], [3.74, ZERO], [4.4, ZERO]] } : {}),
  },
  l: [[0, 'grip'], [0.46, RIM], [2.46, RIM], [2.66, PRESS], [2.86, PRESS], [3.3, 'grip'], [4.4, 'grip']],
  lf: [[0, LOW], [0.34, 'open'], [0.55, ['fist', 'open', 0.5]], [2.46, ['fist', 'open', 0.5]], [2.62, 'open'], [2.9, 'open'], [3.3, LOW], [4.4, LOW]],
  ...(empty ? { r: [[0, 'grip'], [2.95, 'grip'], [3.26, DP_KNOB], [3.62, DP_KNOB], [4.1, 'grip'], [4.4, 'grip']], rf: [[0, 'grip'], [2.95, 'grip'], [3.24, ['fist', 'open', 0.2]], [3.62, ['fist', 'open', 0.2]], [4.1, 'grip'], [4.4, 'grip']] } : {}),
});

// ---- RG-6: the front swings aside with its barrel, six grenades go into the upper chamber, the cylinder turns on after each
const GL_GRIP = { p: [-8, 287, -62], f: [0.88, 0.42, 0.22], n: [0.14, 0.97, 0.05], on: 'barrels' }, NADE = { p: [-21, 258, -3], f: [0.50, 0.72, 0.48], n: [0.90, -0.42, -0.05], on: 'round' };
const SWUNG = [0, 96, 0], GL = { first: 1.2, each: 0.85, n: 6 };
const glReload = (() => {
  const round = [], mag = [], l = [], lf = [], show = [], away = [[-170, -130, -330], [25, 0, -30]];
  for (let i = 0; i < GL.n; i++) {
    const t = GL.first - 0.45 + i * GL.each;
    round.push([t, ...away], [t + 0.30, [0, 26, 0], [4, 0, 0]], [t + 0.36, [0, 10, 0], ZERO], [t + 0.45, [0, -104, 0], ZERO], [t + 0.60, [0, -112, 0], ZERO], [t + 0.84, [0, -112, 0], ZERO]);
    mag.push([t, ZERO, ZERO], [t + 0.56, ZERO, ZERO], [t + 0.74, ZERO, [0, 60, 0]], [t + 0.84, ZERO, [0, 60, 0]]);
    l.push([t, NADE], [t + 0.40, NADE], [t + 0.50, { ...NADE, p: [-20, 282, -3] }], [t + 0.66, { p: [-60, 250, -40], f: [0.5, 0.75, 0.4], n: [0.9, -0.4, 0] }]);
    show.push([+(t + 0.02).toFixed(3), +(t + 0.60).toFixed(3)]);
  }
  const end = GL.first - 0.45 + GL.n * GL.each;
  return {
    dur: 6.5, events: [[0.38, 'mag_out'], ...show.map((_, i) => [+(GL.first + i * GL.each).toFixed(2), 'round_in']), [end + 0.26, 'mag_in']], show: { round: show },
    gun: [[0, ZERO, ZERO], [0.35, [-6, -16, 18], [8, -10, 8]], [0.75, [-16, -34, 30], [14, -16, 18]], [end, [-16, -34, 30], [14, -16, 18]], [end + 0.28, [-4, -12, 10], [5, -4, 6]], [6.5, ZERO, ZERO]],
    parts: { barrels: [[0, ZERO, ZERO], [0.30, ZERO, ZERO], [0.60, ZERO, SWUNG], [end - 0.02, ZERO, SWUNG], [end + 0.26, ZERO, ZERO], [6.5, ZERO, ZERO]], round: [[0, ...away], ...round, [6.5, ...away]], mag: [[0, ZERO, ZERO], ...mag, [end + 0.01, ZERO, ZERO], [6.5, ZERO, ZERO]] },
    l: [[0, GL_GRIP], [0.58, GL_GRIP], ...l, [end, GL_GRIP], [6.5, GL_GRIP]],
    lf: [[0, 'fist'], [0.58, 'fist'], [0.75, ['fist', 'open', 0.45]], [end - 0.15, ['fist', 'open', 0.45]], [end, 'fist'], [6.5, 'fist']],
  };
})();

export const GUNS = {
  sks: { from: 'ak74m', was: AK, shift: [0, 0, 8], r: { p: [17.6, -96, -52], f: [-0.10, 0.90, -0.42], n: [-0.97, -0.08, 0.14] }, l: { p: [-16, 232, -36], f: [0.716, 0.697, -0.041], n: [0.12, 0.06, 0.99] }, cycle: 92,
    clips: { reload: sksReload, reload_empty: sksReload } },
  mosin: { from: 'ak74m', was: AK, shift: [0, 20, 6], r: { p: [17.0, -92, -52], f: [-0.10, 0.90, -0.42], n: [-0.97, -0.08, 0.14] }, l: { p: [-16, 222, -43], f: [0.716, 0.697, -0.041], n: [0.12, 0.06, 0.99] },
    clips: { fire: mosinFire, reload: mosinReload, reload_empty: mosinReload } },
  toz34: { from: 'ak74m', was: AK, shift: [0, 0, 6], r: { p: [18.0, -100, -46], f: [-0.10, 0.88, -0.46], n: [-0.97, -0.08, 0.14] }, l: { p: [-6, 235, -43], f: [0.716, 0.697, -0.041], n: [0, 0.06, 1] },
    pivot: { barrels: [0, 103, -30], mag: [0, 103, -30] }, clips: { reload: toz(false), reload_empty: toz(true) } },
  ppsh: { from: 'ak74m', was: AK, shift: [0, 0, 6], r: { p: [17.6, -98, -66], f: [-0.10, 0.90, -0.42], n: [-0.97, -0.08, 0.14] }, l: UNDER, cycle: 78, clips: { reload: ppsh(false), reload_empty: ppsh(true) } },
  dp27: { from: 'ak74m', was: AK, shift: [0, 0, -14], r: { p: [17.8, -98, -40], f: [-0.10, 0.90, -0.42], n: [-0.97, -0.08, 0.14] }, l: { p: [-12, 205, -40], f: [0.716, 0.697, -0.041], n: [0.1, 0.06, 0.99] }, cycle: 112, cls: 'heavy', fingers: { l: LOW },
    pivot: { mag: [0, 259, 34] }, spin: { role: 'mag', turn: [0, 0, -360 / 49], from: 0, to: 0.09 }, clips: { reload: dp(false), reload_empty: dp(true) } },
  gl6: { from: 'ak74m', was: AK, shift: [0, -36, -14], r: { p: [15.2, -94, -42], f: [-0.019, 0.988, 0.153], n: [-0.986, -0.044, 0.159] }, l: { ...GL_GRIP, on: undefined }, fingers: { l: 'fist' }, cls: 'heavy',
    pivot: { mag: [0, 0, -45], barrels: [0, 0, 36] }, spin: { role: 'mag', turn: [0, 60, 0], from: 0.1, to: 0.26 }, clips: { reload: glReload, reload_empty: glReload } },
};
