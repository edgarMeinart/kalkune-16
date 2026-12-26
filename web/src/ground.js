// What the ground is made of: the kind of each ground material, how a blast digs it, and what flies out of it. The
// craters (terrain.js), the blasts (destruction.js, fx.js) and the lying pieces (rubble.js) read it here.

/** The kinds; the numbers are in the map of the shader too (terrain.js `k16tKind`). */
export const SOIL = 0, ASPHALT = 1, SETT = 2, PAVER = 3, CONCRETE = 4, GRAVEL = 5, SAND = 6;
/** The site in game coordinates: [x0, z0, x1, z1]; the tiles of the territory begin outside it. */
export const SITE_RECT = [-240, -240, 304, 240];
/** A curb: it goes with the ground, but it is not the height of the ground. */
export const CURB = 100;

const NAMES = {
  [SOIL]: ['grass', 'dirt', 'soil', 'gar_dirt', 'park_floor', 'pond_mud', 'kv_soil', 'kv_track', 'town_grass', 'town_dirt', 'lake_soil', 'lake_bed', 'sands_turf',
    'dt_rd_dirt', 'dt_rd_mud', 'dt_rd_puddle', 'dt_rd_ploughed', 'dt_rd_stubble', 'dt_rd_winter'],
  [ASPHALT]: ['asphalt', 'kv_asphalt_old', 'kv_asphalt_lot', 'town_asphalt', 'dt_rd_asphalt', 'dt_rd_asphalt_old', 'dt_rd_tar'],
  [SETT]: ['dt_rd_sett'],
  [PAVER]: ['town_pavement', 'dt_rd_paver'],
  [CONCRETE]: ['dt_rd_concrete_slab'],
  [GRAVEL]: ['town_ballast', 'lake_gravel', 'sands_road', 'dt_rd_gravel'],
  [SAND]: ['kv_sand', 'lake_sand', 'sands_sand', 'sands_cliff'],
  [CURB]: ['town_curb', 'dt_rd_curb', 'curb'],
};
const OF = new Map();
for (const [kind, names] of Object.entries(NAMES)) for (const n of names) OF.set(`k16_${n}`, +kind);

/** The kind of the ground of a material (`CURB` for a curb), undefined for all that is not ground. */
export const groundOf = (materialName) => OF.get(materialName);

/**
 * `hard`: a cover that breaks with an edge (else the ground rises in a soft rim). `wide`, `deep`: the size of the bowl
 * against that in soil.
 */
export const GROUNDS = [
  { hard: false, wide: 1, deep: 1 },
  { hard: true, wide: 0.92, deep: 0.85 },
  { hard: true, wide: 0.95, deep: 0.8 },
  { hard: true, wide: 0.95, deep: 0.85 },
  { hard: true, wide: 0.78, deep: 0.62 },
  { hard: false, wide: 1.02, deep: 0.85 },
  { hard: false, wide: 1.12, deep: 0.9 },
];
/** The colour (linear) of what a blast throws over the ground of each kind: earth, or the crushed bed of the cover. */
export const TONES = [[0.062, 0.044, 0.031], [0.15, 0.137, 0.12], [0.27, 0.222, 0.16], [0.3, 0.262, 0.21], [0.36, 0.335, 0.3], [0.16, 0.145, 0.125], [0.3, 0.235, 0.15]];
/** A blast in a pit that is there: the cover is gone. */
export const PIT = 7;

/**
 * What a blast throws out. `dust`: the 2 colours of the cloud, `cloud` its amount, `up` its lift. `pieces`: [set of
 * destruction.js, number, smallest and largest size in m]. `lie`: [set, number, sizes] of the pieces that stay round the
 * crater (rubble.js). `sparks`: stone on steel.
 */
export const THROWN = [
  { dust: [0x3e3126, 0x8a7c68], cloud: 1, up: 1, pieces: [['soil', 36, 0.03, 0.17]], lie: [['soil', 14, 0.04, 0.1]], sparks: 0 },
  { dust: [0x2f2e2c, 0x85807a], cloud: 0.9, up: 0.8, pieces: [['asphalt', 24, 0.06, 0.26], ['gravel', 26, 0.02, 0.06], ['soil', 8, 0.03, 0.1]], lie: [['asphalt', 20, 0.09, 0.34], ['gravel', 14, 0.03, 0.07]], sparks: 10 },
  { dust: [0x6f675b, 0xb3a994], cloud: 0.85, up: 0.85, pieces: [['sett', 26, 0.065, 0.095], ['gravel', 14, 0.02, 0.05]], lie: [['sett', 26, 0.07, 0.1], ['gravel', 8, 0.03, 0.06]], sparks: 34 },
  { dust: [0x8d8576, 0xc4bcae], cloud: 0.95, up: 0.85, pieces: [['paver', 24, 0.05, 0.14], ['gravel', 14, 0.02, 0.05]], lie: [['paver', 20, 0.07, 0.17], ['gravel', 8, 0.03, 0.06]], sparks: 8 },
  { dust: [0x99948a, 0xd2cdc4], cloud: 1.15, up: 0.75, pieces: [['concrete', 34, 0.04, 0.2], ['gravel', 14, 0.02, 0.05]], lie: [['concrete', 20, 0.06, 0.24], ['gravel', 10, 0.03, 0.06]], sparks: 14 },
  { dust: [0x6e685e, 0xb1aa9d], cloud: 1, up: 0.9, pieces: [['gravel', 70, 0.02, 0.07]], lie: [['gravel', 30, 0.03, 0.08]], sparks: 14 },
  { dust: [0x9a835d, 0xd0bf9b], cloud: 1.5, up: 1.15, pieces: [['sand', 26, 0.02, 0.07]], lie: [], sparks: 0 },
  { dust: [0x4a3b2c, 0x958570], cloud: 1.1, up: 1.1, pieces: [['soil', 30, 0.03, 0.16], ['gravel', 14, 0.02, 0.06]], lie: [], sparks: 4 },
];

/** The same for a wall, a slab, a roof (`surfaceOf` of fx.js) that a blast does not break through. */
export const CHIPPED = {
  plaster: { dust: [0xa49a8a, 0xd6d0c5], cloud: 0.6, up: 0.4, pieces: [['concrete', 22, 0.02, 0.1]], sparks: 6 },
  brick: { dust: [0x8c4f3a, 0xc39783], cloud: 0.7, up: 0.4, pieces: [['brick', 26, 0.03, 0.11]], sparks: 4 },
  tile: { dust: [0xb0aca4, 0xdedad2], cloud: 0.5, up: 0.4, pieces: [['concrete', 24, 0.02, 0.06]], sparks: 6 },
  wood: { dust: [0x6c5237, 0xab9274], cloud: 0.4, up: 0.5, pieces: [['wood', 34, 0.03, 0.12]], sparks: 0 },
  metal: { dust: [0x4a4846, 0x8d8b88], cloud: 0.25, up: 0.5, pieces: [], sparks: 90 },
  soft: { dust: [0x574a3d, 0x8f8272], cloud: 0.4, up: 0.5, pieces: [], sparks: 0 },
  asphalt: { dust: [0x2f2e2c, 0x85807a], cloud: 0.6, up: 0.6, pieces: [['asphalt', 16, 0.04, 0.14], ['gravel', 16, 0.02, 0.05]], sparks: 10 },
  grass: { dust: [0x3e3126, 0x8a7c68], cloud: 0.6, up: 0.8, pieces: [['soil', 18, 0.03, 0.1]], sparks: 0 },
};
