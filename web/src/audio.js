import * as THREE from 'three';
import { asset } from './assets.js';
import ARSENAL from './arsenal.json';

// Sound effects. tools/fetch_sounds.py makes the files in public/sfx/ and the list of them (index.json).
// A sound with a position is heard from that place (PannerNode). A sound without a position is a sound of the
// own player: it has no direction.
//
// The way of a sound with a position to the ears (`route`): it arrives distance / 343 m/s later; the air takes its
// high tones away with the distance (`airCut`); a wall between it and the ears muffles it (`occlusion`); a part goes
// into the reverb of the place of the ears (a room or the yard between the houses, `REVERB`), and that part falls off
// slower than the direct sound, so a far sound is mostly echo. A shot is a blend of 3 recordings by the distance to
// the shooter (`SHOT_LAYERS`). Loud sounds of others near the ears dull the hearing for some seconds, and a near blast
// makes the ears ring (`deafen`); the own shots and the blasts of the own rockets do not.
// Ears under water (`submerge`) hear the world dull and low, with the hum of the water and the own breath clear over it.

// Surface class of each building material that does not sound like a wall.
const SURFACES = {
  wood: ['door_planks', 'bench_wood', 'parquet', 'boards', 'door_white', 'door_apartment', 'handrail', 'frame', 'sash', 'k18_door', 'k14_door', 'furn_veneer', 'furn_laminate', 'door_leather', 'pond_bark', 'pond_cut', 'dt_ex_boards_h', 'dt_ex_boards_v', 'dt_ex_boards_peel', 'dt_ex_boards_green', 'dt_ex_log', 'dt_ex_trim', 'dt_in_floor_planks', 'dt_in_wood', 'dt_in_wood_dark', 'dt_st_wood'],
  metal: ['galvanized', 'grate', 'drip', 'metal_dark', 'flashing', 'vent', 'sign', 'k18_gutter', 'wt_tank', 'wt_tank_low', 'wt_rust', 'wt_booth', 'wt_roof', 'wt_door', 'wt_mesh', 'wt_red', 'wt_white', 'wt_rru', 'wt_dish', 'wt_louvre', 'wt_rack', 'wt_beacon', 'furn_enamel', 'furn_metal', 'door_brass', 'dt_ex_metal', 'dt_ex_roof_metal', 'dt_in_metal', 'dt_in_enamel', 'dt_st_metal', 'dt_st_sign', 'dt_st_lamp', 'dt_st_mesh', 'dt_st_wire', 'dt_st_rust'],
  soft: ['linoleum', 'mat', 'furn_fabric', 'furn_bedding', 'furn_carpet', 'dt_in_floor_lino', 'dt_in_floor_lino_brown', 'dt_in_fabric', 'dt_in_carpet', 'dt_in_carpet_wall', 'dt_st_hay', 'dt_st_film'],
  glass: ['glass', 'stair_glass', 'basement_glass', 'furn_dark'],
  grass: ['grass', 'dirt', 'soil', 'leaf', 'petal', 'pond_mud', 'pond_willow', 'park_floor', 'dt_rd_dirt', 'dt_rd_mud', 'dt_rd_puddle', 'dt_rd_stubble', 'dt_rd_ploughed'],
};
const SURFACE_OF = new Map();
for (const [s, names] of Object.entries(SURFACES)) for (const n of names) SURFACE_OF.set(n, s);

/** Surface class of a building material: wood, metal, soft, glass, grass or plaster (each hard wall and floor). */
export function surfaceOf(materialName = '') {
  return SURFACE_OF.get(materialName.replace(/^k16_/, '')) ?? 'plaster';
}

// Sound of a bullet on a surface, and of a foot on a floor. A surface that is not here is a wall or concrete.
const IMPACT = { flesh: 'hit_flesh', armor: 'hit_armor', wood: 'hit_wood', glass: 'hit_glass', metal: 'hit_metal' };
const STEP = { wood: 'step_wood', soft: 'step_wood', grass: 'step_grass', metal: 'step_ladder' };
// The shot of each gun of arsenal.json: the recording near the shooter, at mid distance and far away; `rate` = the
// speed of the near and the mid recording (a short barrel sounds higher, a heavy one deeper); the volume and the
// speed of the far recording (a pistol is lighter, the SVD deeper); the dulling of near ears; `clank` = the volume
// of the bolt and the belt over the near recording.
const SHOT_LAYERS = {
  pm: { near: 'pistol', mid: 'pistol_mid', far: 'shot_far', rate: 1, farGain: 0.55, farRate: 1.15, expose: 0.05 },
  ak74m: { near: 'ak', mid: 'ak_mid', far: 'shot_far', rate: 1, farGain: 0.85, farRate: 1, expose: 0.06 },
  svd: { near: 'rifle', mid: 'rifle_mid', far: 'shot_far', rate: 1, farGain: 1, farRate: 0.9, expose: 0.12 },
  rpg7: { near: 'rocket_launch', mid: 'rocket_launch', far: 'explosion_far', rate: 1, farGain: 0.6, farRate: 1.25, expose: 0.35 },
  tt: { near: 'tt', mid: 'tt_mid', far: 'shot_far', rate: 1, farGain: 0.6, farRate: 1.12, expose: 0.05 },
  deagle: { near: 'magnum', mid: 'magnum_mid', far: 'shot_far', rate: 0.85, farGain: 0.75, farRate: 1, expose: 0.09 },
  m16: { near: 'ar', mid: 'ar_mid', far: 'shot_far', rate: 1, farGain: 0.85, farRate: 1.05, expose: 0.06 },
  aks74u: { near: 'ak', mid: 'ak_mid', far: 'shot_far', rate: 1.08, farGain: 0.8, farRate: 1.08, expose: 0.07 },
  mp5: { near: 'smg', mid: 'smg_mid', far: 'shot_far', rate: 1, farGain: 0.55, farRate: 1.15, expose: 0.045 },
  rpk74m: { near: 'ak', mid: 'ak_mid', far: 'shot_far', rate: 0.95, farGain: 0.9, farRate: 0.97, expose: 0.06 },
  pkp: { near: 'rifle', mid: 'rifle_mid', far: 'shot_far', rate: 1, farGain: 1, farRate: 0.9, expose: 0.08, clank: 0.4 },
  m249: { near: 'ar', mid: 'ar_mid', far: 'shot_far', rate: 0.95, farGain: 0.9, farRate: 0.97, expose: 0.065, clank: 0.4 },
  kpvt: { near: 'kpvt', mid: 'kpvt_mid', far: 'kpvt_far', rate: 0.88, farGain: 1, farRate: 0.72, expose: 0.1, clank: 0.5 },
  pkt: { near: 'rifle', mid: 'rifle_mid', far: 'shot_far', rate: 1, farGain: 1, farRate: 0.9, expose: 0.08, clank: 0.3 },
};
const VEHICLE_GUNS = { 100: { id: 'kpvt' }, 101: { id: 'pkt' } };      // the guns of a BTR by their number `w` (btrGuns.js)
// A new belt in a gun of a BTR: [part of the time of the change, sound]; `BELT_RATE` = the speed (light parts are higher)
const BELT_CHANGE = [[0.03, 'kpvt_cover'], [0.2, 'kpvt_belt'], [0.45, 'kpvt_belt'], [0.72, 'kpvt_cover'], [0.86, 'kpvt_bolt']];
const BELT_RATE = { kpvt: 0.85, pkt: 1.1 };
// The blasts: the near and the far recording, the volume of the far one, the radius (m) that dulls the ears; `over` = a
// second recording over the near one, `dirt` = the earth that falls back
const BLASTS = {
  rocket: { near: 'explosion', far: 'explosion_far', farGain: 0.75, R: 14 },
  c4: { near: 'explosion', far: 'explosion_far', farGain: 1, R: 30, over: 'c4_blast' },
  grenade: { near: 'nade_blast', far: 'nade_blast_far', farGain: 0.8, R: 10, dirt: true },
};
// The own hands with a grenade: the events of throwView.js -> [sound, volume]
const THROW = {
  gun_down: ['cloth', 1], grab: ['nade_grab', 1], pin: ['nade_pin', 1], lever: ['nade_lever', 1], throw: ['nade_throw', 1],
  gun_up: ['weapon_switch', 0.7],
};
/**
 * What a BTR plays, as `ENGINE_LOOPS` and `ENGINE_BANDS` of vehicles.js: [name, the engine speed of the recording], and
 * the engine speeds between which two neighbours mix (tools/fetch_sounds.py FLAT: a V8, rpm = 15 × ignitions per second).
 */
export const BTR_SOUNDS = {
  loops: [['btr_idle', 680], ['btr_low', 1260], ['btr_high', 1680]], bands: [[850, 1050], [1400, 1600]],
  sounds: { start: 'btr_start', stop: 'btr_stop', open: 'hatch_open', close: 'hatch_close', horn: 'car_horn', skid: 'car_skid', crash: 'car_crash' },
};
const INSIDE_RPM = 700;         // the engine speed of the recording in the cabin
const QUIET_EXPOSE = 0.01;      // the dulling of near ears by a shot with a suppressor
const NEAR_END = [15, 50];      // m: the near recording fades out between these distances
const FAR_START = [90, 250];    // m: the far recording fades in between these distances
// The sounds of the magazine and the action at the events of the first-person clips (actors.js), for each gun: the
// sound, or [sound, speed]. The feed cover of a machine gun is the magazine of the AK, slower.
const PM_FOLEY = { mag_out: 'pm_mag_out', mag_in: 'pm_mag_in', bolt: 'pm_slide' };
const AK_FOLEY = { mag_out: 'ak_mag_out', mag_in: 'ak_mag_in', bolt: 'ak_bolt' };
const AR_FOLEY = { mag_out: 'ar_mag_out', mag_in: 'ar_mag_in', bolt: 'ar_bolt' };
const BELT_FOLEY = { cover_open: ['ak_mag_out', 0.75], cover_close: ['ak_mag_in', 0.75], belt: 'shell', bolt: 'lmg_bolt' };
const FOLEY = {
  pm: PM_FOLEY, tt: PM_FOLEY, deagle: PM_FOLEY,
  ak74m: AK_FOLEY, svd: AK_FOLEY, val: AK_FOLEY, aks74u: AK_FOLEY, mp5: AK_FOLEY, rpk74m: AK_FOLEY,
  m16: AR_FOLEY,
  pkp: { ...AK_FOLEY, ...BELT_FOLEY }, m249: { ...AR_FOLEY, ...BELT_FOLEY },
  rpg7: { round_in: 'rpg_round_in', mag_in: 'rpg_seat' },
};
const FOLEY_RATE = { svd: 0.9, deagle: 0.85, mp5: 1.15 };      // heavier parts sound lower, light ones higher

// name: [volume, distance with the full volume (m), distance where the sound is not played (m)]
const MIX = {
  pistol: [0.9, 10, 700], ak: [0.9, 12, 900], rifle: [1, 14, 1200],
  pistol_mid: [0.9, 10, 700], ak_mid: [0.9, 12, 900], rifle_mid: [1, 14, 1200], shot_far: [0.35, 14, 1500],
  ar: [0.9, 12, 900], smg: [0.9, 10, 700], tt: [0.9, 10, 700], magnum: [1, 12, 900],
  ar_mid: [0.9, 12, 900], smg_mid: [0.9, 10, 700], tt_mid: [0.9, 10, 700], magnum_mid: [1, 12, 900],
  supp_pistol: [0.45, 4, 160], supp_rifle: [0.5, 5, 250], lmg_clank: [1, 4, 60],
  rocket_launch: [0.9, 12, 1200], rocket_fly_loop: [0.6, 6, 600], explosion: [1, 25, 2500], explosion_far: [0.6, 25, 3000],
  c4_blast: [1, 40, 2500], c4_beep: [0.35, 1.5, 25], collapse: [1, 40, 1500], ear_ring: [0.35, 0, 0],
  // the grenades
  nade_grab: [0.4, 1, 10], nade_pin: [0.6, 1, 12], nade_lever: [0.5, 1, 15], nade_throw: [0.5, 1.5, 15],
  nade_bounce_hard: [0.6, 2.5, 45], nade_bounce_soft: [0.5, 2, 25],
  nade_blast: [1, 22, 2000], nade_blast_far: [0.65, 22, 2500], dirt_rain: [0.5, 5, 60],
  smoke_start: [0.35, 4, 60], smoke_loop: [1, 3.5, 50],
  // the BTR: its guns, the turret, the hull that is hit, the engine, the tyres, the hatches
  kpvt: [1, 22, 2000], kpvt_mid: [1, 22, 2000], kpvt_far: [0.9, 22, 2500],
  kpvt_belt: [0.6, 2, 30], kpvt_cover: [0.6, 2, 30], kpvt_bolt: [0.8, 2.5, 40], kpvt_dry: [0.6, 1.5, 20],
  turret_loop: [0.28, 3, 60], turret_stop: [0.4, 3, 50],
  heavy_hit_metal: [0.9, 7, 200], heavy_hit_earth: [0.8, 6, 150], armor_hit: [1, 6, 150],
  btr_idle: [0.6, 7, 250], btr_low: [0.8, 8, 300], btr_high: [0.8, 8, 300], btr_start: [0.9, 7, 250], btr_stop: [0.8, 7, 200],
  btr_roll_loop: [0.55, 6, 160], btr_inside_loop: [0.35, 0, 0], hatch_open: [0.7, 3, 60], hatch_close: [0.8, 3.5, 80],
  shop_buy: [0.5, 0, 0], shop_no: [0.45, 0, 0],
  pm_mag_out: [0.6, 1.5, 20], pm_mag_in: [0.65, 1.5, 20], pm_slide: [0.7, 1.5, 25],
  ak_mag_out: [0.6, 1.5, 20], ak_mag_in: [0.7, 1.5, 25], ak_bolt: [0.7, 1.5, 25], rpg_round_in: [0.6, 1.5, 20], rpg_seat: [0.6, 1.5, 20],
  ar_mag_out: [0.6, 1.5, 20], ar_mag_in: [0.7, 1.5, 25], ar_bolt: [0.7, 1.5, 25], lmg_bolt: [0.75, 1.5, 25],
  bipod: [0.5, 1.5, 20], light_click: [0.4, 1, 12],
  dry_fire: [0.5, 1, 10], shell: [0.25, 1, 10], weapon_pickup: [0.6, 2, 15], weapon_switch: [0.45, 1.5, 12], armor_pickup: [0.6, 2, 15],
  hit_flesh: [0.8, 3, 40], hit_armor: [0.8, 3, 40], hit_wall: [0.7, 3, 50], wall_debris: [0.4, 2, 25], hit_wood: [0.7, 3, 50],
  tree_crack: [1, 8, 160], tree_fall: [1, 9, 180], tree_snap: [0.7, 4, 70],
  hit_glass: [0.7, 3, 50], glass_break: [0.9, 5, 70], glass_shards: [0.6, 3, 40], glass_crunch: [0.4, 1.5, 12],
  hit_metal: [0.7, 4, 60], ricochet: [0.55, 4, 70], bullet_whiz: [0.8, 1, 12], bullet_crack: [0.9, 1.5, 40],
  rocket_glance: [1, 8, 150], scrape: [0.7, 4, 60],
  step_concrete: [0.35, 1.5, 22], step_wood: [0.35, 1.5, 22], step_grass: [0.35, 1.5, 22], step_wet: [0.35, 1.5, 22], step_ladder: [0.4, 1.5, 22],
  jump: [0.3, 1.5, 15], land: [0.6, 2, 25], cloth: [0.3, 1, 8], punch: [0.8, 2, 25],
  hurt: [0.7, 2.5, 30], death: [0.8, 3, 40], body_fall: [0.6, 2, 25],
  door_open: [0.5, 2, 30], door_close: [0.6, 2.5, 35], door_creak: [0.3, 2, 25], switch: [0.5, 1, 12], spark: [0.6, 2, 35],
  car_idle: [0.5, 4, 120], car_low: [0.6, 5, 200], car_rev: [0.7, 5, 250], car_start: [0.8, 4, 120],
  car_door_open: [0.6, 2, 40], car_door_close: [0.7, 2, 50],
  car_horn: [0.9, 8, 400], car_skid: [0.6, 5, 150], car_crash: [1, 8, 400],
  tire_burst: [0.9, 6, 250], car_fire_loop: [0.7, 4, 150],
  // the water: the player, bullets and blasts in it, the car, the shore
  water_in: [0.8, 3, 60], swim: [0.45, 2, 35], step_wade: [0.45, 1.5, 28], under_loop: [0.35, 0, 0],
  bubbles: [0.45, 1, 15], gasp: [0.6, 1.5, 20], choke: [0.8, 1.5, 15],
  bullet_water: [0.7, 4, 90], blast_water: [1, 20, 1500], shore_loop: [0.9, 5, 90], stream_loop: [0.4, 3, 40],
  car_splash: [1, 7, 250], car_wade_loop: [0.35, 4, 90], car_fill_loop: [1, 2.5, 40], car_sink_loop: [0.8, 4, 60], air_up_loop: [0.5, 3, 50],
  rain_loop: [0.25, 0, 0], ui_hit: [0.5, 0, 0], ui_kill: [0.5, 0, 0], ui_click: [0.4, 0, 0],
  // the ambience (ambience.js): nature, traffic far away, the flats
  wind_trees_loop: [0.55, 8, 120], wind_loop: [0.22, 0, 0],
  bird_crow: [0.55, 6, 300], bird_jackdaw: [0.5, 5, 220], bird_magpie: [0.5, 5, 180], bird_tit: [0.4, 3, 80],
  bird_sparrow: [0.4, 3, 70], owl: [0.5, 8, 400], dog_far: [0.45, 30, 1200],
  traffic_far_loop: [0.55, 80, 3000], car_pass: [0.6, 15, 800],
  flat_tv_loop: [0.5, 1.5, 40], flat_music_loop: [0.45, 1.5, 40], flat_vacuum_loop: [0.4, 1.5, 40], flat_wash_loop: [0.35, 1.5, 40],
  flat_talk: [0.5, 1.5, 40], flat_laugh: [0.5, 1.5, 40], flat_argue: [0.6, 2, 45], flat_baby: [0.55, 2, 45],
  flat_dog: [0.6, 2, 50], flat_kids: [0.5, 2, 45], flat_dishes: [0.45, 1.5, 35], flat_flush: [0.45, 1.5, 30],
  flat_thump: [0.6, 2, 35], flat_cough: [0.45, 1.5, 35],
  // the siege: the zombies (`_f` = a woman, thin and fat = the voices of these kinds), what they do, the bosses, the music
  z_idle: [0.55, 3, 60], z_idle_f: [0.42, 3, 60], z_thin: [0.55, 2, 40], z_fat: [0.8, 3, 70], z_alert: [0.7, 5, 120],
  z_attack: [0.7, 4, 80], z_attack_f: [0.95, 4, 80], z_hurt: [0.8, 3, 60], z_death: [0.8, 4, 90], z_death_f: [0.7, 4, 90],
  z_run: [0.7, 4, 90], z_crawl: [0.7, 2, 35], z_lurk: [0.3, 1, 9], z_leap: [1, 5, 120], z_scream: [1, 10, 500],
  z_fat_burst: [1, 8, 250], z_eat_loop: [0.8, 2, 30], z_bite: [0.9, 2, 40], z_claw: [0.9, 3, 45], z_swing: [0.5, 2, 25],
  z_limb: [1, 4, 70], z_gore: [0.9, 3, 50], z_step: [0.35, 1.5, 25], z_door: [0.9, 6, 150], z_dig: [0.9, 5, 100],
  z_acid: [0.9, 4, 70], z_horde_loop: [0.6, 60, 2000],
  boss_brute_roar: [1, 14, 700], boss_brute_step: [1, 8, 200], boss_brute_charge: [1, 12, 400], boss_brute_slam: [1, 16, 700],
  boss_brute_hurt: [0.7, 10, 250], boss_brute_death: [1, 14, 700],
  boss_siren_weep_loop: [0.6, 8, 250], boss_siren_scream: [1, 14, 800], boss_siren_hurt: [0.8, 8, 250], boss_siren_death: [1, 12, 600],
  boss_glutton_idle: [0.9, 8, 180], boss_glutton_spit: [1, 8, 180], boss_glutton_hurt: [0.8, 8, 200], boss_glutton_death: [1, 14, 600],
  siege_start: [0.5, 0, 0], siege_wave: [0.6, 0, 0], siege_boss: [0.8, 0, 0], siege_win: [0.5, 0, 0], siege_lose: [0.6, 0, 0],
  siege_tension_loop: [0.3, 0, 0], siege_battle_loop: [0.4, 0, 0],
  siege_howl: [1, 90, 3000], siege_howl_near: [1, 25, 600], siege_heart: [0.8, 0, 0], siege_warn: [0.6, 0, 0],
  // an ambush on the road: the omen in the fog, the attack, the relief; a call for help: the radio, the rocket, the people
  amb_fog_loop: [0.5, 0, 0], amb_breath: [0.6, 1.5, 20], amb_whisper: [0.45, 1.5, 18], amb_twig: [0.7, 2, 35], amb_crows: [0.8, 8, 250],
  amb_howl: [0.9, 40, 1500], amb_sting: [0.7, 0, 0], amb_lift: [0.5, 0, 0], amb_engine: [0.8, 3, 60], amb_lure_loop: [0.9, 3, 70],
  call_radio: [0.4, 0, 0], call_radio_loop: [0.15, 0, 0], call_flare: [1, 20, 1500], call_flare_loop: [0.5, 6, 200], call_fight_far: [1, 120, 3000],
  call_shout_m: [0.9, 6, 250], call_shout_f: [0.8, 6, 250], call_pain_m: [0.8, 3, 60], call_pain_f: [0.6, 3, 60], call_bandage: [0.7, 1.5, 20],
  call_relief_m: [0.6, 2, 25], call_relief_f: [0.6, 2, 25],
};
const HRTF_RANGE = 40;      // m; a sound farther than this uses the cheap panner
const SOUND_SPEED = 343;    // m/s; the delay of a sound, and a faster bullet cracks
const AIR = 200;            // m; the air takes the high tones: the cut-off falls by e for each AIR m
const AIR_MIN = 500;        // Hz; the lowest cut-off of the air
const OCC_RANGE = 120;      // m; nearer sounds test the line to the ears (one ray); farther: indoors or not
const OCC_CUT = 700;        // Hz; the cut-off of a sound behind a wall
const OCC_GAIN = 0.45;      // its volume
const REVERB = { room: { wet: 0.55, own: 0.35 }, yard: { wet: 0.3, own: 0.18 } };     // sends of the 2 places of the ears
const DOPPLER_MAX = 0.5;    // s/s; the fastest change of the delay of a moving loop: the pitch stays in 0.67 .. 2
const DEAF_TAU = 4;         // s; the dulled hearing comes back with this time constant
const DEAF_CUT = 350;       // Hz; the cut-off of the hearing at full dulling
const RING_AT = 0.32;       // a dulling step above this makes the ears ring (a blast)
const SHOT_DEAF_MAX = 0.55; // shots alone dull the hearing at most this much: long fire stays audible
const FLYBY_CRACK = 12;     // m; the crack of a bullet that passes the ears nearer than this
const FLYBY_WHIZ = 4;       // m; the whiz of a bullet that passes nearer than this
const FLYBY_SWEEP = 3;      // m; the whiz moves this far before and after the nearest point
const RICO_SWEEP = 15;      // m; the whine of a ricochet moves this far along the new path
const UNDER = { cut: 550, gain: 0.7 };      // ears under water: the cut-off (Hz) and the volume of the world above
const CLEAR = new Set(['bubbles', 'choke']);      // the own sounds that the water does not dull
const SWIM_DEPTH = 1.2;     // m of water over the feet: no steps, the strokes of a swimmer (SWIM_OUT of main.js)
const RAIN_INDOORS = 0.3;   // part of the rain volume that comes through the walls
const OUT_INDOORS = [0.3, 650];      // the sounds of the open air (ambience.js) in a house: volume, cut-off (Hz)

const smooth = (a, b, x) => THREE.MathUtils.smoothstep(x, a, b);
const airCut = (d) => Math.max(AIR_MIN, 20000 * Math.exp(-d / AIR));

/**
 * An impulse response for a ConvolverNode (2 channels): `early` = [[time s, gain]] reflections (the facades of the
 * yard, the walls of a room), then a diffuse tail that falls 60 dB in `rt60` s and loses its high tones (`damp`
 * per s). Normalised to unit energy. Deterministic: a fixed seed.
 */
function impulse(ctx, seconds, rt60, early, tail, damp) {
  const sr = ctx.sampleRate, n = Math.ceil(seconds * sr);
  const buf = ctx.createBuffer(2, n, sr);
  let seed = 0x2545f491;
  const rand = () => {
    seed ^= seed << 13; seed ^= seed >>> 17; seed ^= seed << 5;
    return (seed >>> 0) / 4294967296 * 2 - 1;
  };
  for (let ch = 0; ch < 2; ch++) {
    const data = buf.getChannelData(ch);
    let lp = 0, energy = 0;
    for (let i = 0; i < n; i++) {
      const t = i / sr;
      const fc = 9000 * Math.exp(-t * damp) + 300;
      const a = Math.exp(-2 * Math.PI * fc / sr);
      lp = lp * a + rand() * (1 - a);
      data[i] = lp * tail * 10 ** (-3 * t / rt60) * Math.min(1, t / 0.008);
    }
    for (const [t, g] of early) {
      const i0 = Math.floor((t + ch * 0.0007 * (1 + rand())) * sr);      // the two ears hear a wall a little apart
      for (let k = 0; k < 96 && i0 + k < n; k++) data[i0 + k] += g * rand() * Math.exp(-k / 18);
    }
    for (let i = 0; i < n; i++) energy += data[i] * data[i];
    const s = 1 / Math.sqrt(energy);
    for (let i = 0; i < n; i++) data[i] *= s;
  }
  return buf;
}

/**
 * @param {object} o
 * @param {THREE.Camera} o.camera   the ears
 * @param {Array} o.doors           doors of main.js (`node`, `angle`, `kind`)
 */
export function setupAudio({ camera, doors }) {
  let ctx = null, master = null, rainGain = null, rainFilter = null, outCut = null, outGain = null, outWet = null;
  let dry = null, wetIn = null, places = null, hearCut = null, hearGain = null, ringBus = null;
  let deaf = 0, lastUpdate = 0, place = 'yard';     // place: the reverb of the place of the ears (REVERB)
  const pendingDeaf = [];        // [time of arrival, step]: a blast dulls the ears when its sound arrives
  let quiet = false;      // the warm-up of the loading (game.warmStart): nothing makes a sound
  let rainLevel = 0, wetness = 0, rainMix = -1, rainInside = false;      // the weather of autumn.js: `weather(rain, wet)`
  const buffers = new Map();     // name -> AudioBuffer of each take
  const lastTake = new Map();
  const hisses = new Set();      // the smoke grenades that burn: { at, v (a voice, or null out of the reach), t }
  const played = {};             // name -> number of sounds started
  const floors = [];             // floor finishes: { tri, y, x0, x1, z0, z1, surface }
  let house = null;              // destruction.js: `world` (collision, triangles carry `surface`)
  let water = () => 0;           // main.js `waterOver`: m of water over a game point
  let submerged = false, underGain = null;      // the ears are under water; the volume of its hum
  let volume = 1, outVolume = null;             // the option of the player: all sounds, after the limiter
  let doorAngles = new Float32Array(0);

  const _ray = new THREE.Ray(new THREE.Vector3(), new THREE.Vector3(0, -1, 0)), _below = { tri: null };
  const _v = new THREE.Vector3(), _w = new THREE.Vector3(), _tri = new THREE.Triangle();
  const _x = new THREE.Vector3(), _y = new THREE.Vector3();

  // A browser starts the sound only after an action of the user.
  const wake = () => { if (ctx?.state === 'suspended') ctx.resume(); };
  addEventListener('pointerdown', wake);
  addEventListener('keydown', wake);

  // name -> number of takes. The sounds of the siege are 95 MB in the memory: they load when the first one starts.
  let index = null, siege = null;
  const SIEGE = /^(z|boss|siege|amb|call)_/;
  async function take(want) {
    await Promise.all(Object.entries(await index).filter(([name]) => want(name)).map(async ([name, count]) => {
      buffers.set(name, await Promise.all(Array.from({ length: count }, async (_, i) => {
        const file = await fetch(asset(`sfx/${name}${count > 1 ? `_${i + 1}` : ''}.ogg`));
        return ctx.decodeAudioData(await file.arrayBuffer());
      })));
    }));
  }
  async function load() {
    ctx = new AudioContext({ latencyHint: 'interactive' });
    // many shots at one time must not clip
    const limiter = new DynamicsCompressorNode(ctx, { threshold: -6, knee: 3, ratio: 12, attack: 0.002, release: 0.15 });
    master = new GainNode(ctx, { gain: 0.8 });
    // the hearing: all sounds but the ringing of the ears go through it (dulled after a loud sound)
    hearCut = new BiquadFilterNode(ctx, { type: 'lowpass', frequency: 20000, Q: 0.5 });
    hearGain = new GainNode(ctx, { gain: 1 });
    outVolume = new GainNode(ctx, { gain: volume });
    master.connect(hearCut).connect(hearGain).connect(limiter).connect(outVolume).connect(ctx.destination);
    ringBus = new GainNode(ctx, { gain: 1 });
    ringBus.connect(limiter);
    dry = master;
    // the reverb of the place of the ears: a room (short, dense) or the yard (echoes of the facades, long tail)
    wetIn = new GainNode(ctx, { gain: 1 });
    places = {
      room: { conv: new ConvolverNode(ctx, { buffer: impulse(ctx, 1.4, 0.75, [[0.004, 0.5], [0.009, 0.4], [0.013, 0.35], [0.021, 0.3], [0.029, 0.2]], 1, 3), disableNormalization: true }) },
      yard: { conv: new ConvolverNode(ctx, { buffer: impulse(ctx, 2.8, 1.7, [[0.045, 0.9], [0.08, 0.7], [0.13, 0.55], [0.2, 0.45], [0.29, 0.3], [0.41, 0.2]], 0.35, 1.2), disableNormalization: true }) },
    };
    for (const [k, p] of Object.entries(places)) {
      p.gain = new GainNode(ctx, { gain: k === place ? 1 : 0 });
      wetIn.connect(p.gain).connect(p.conv).connect(master);
    }
    // the sounds of the open air: dull and low in a house
    outCut = new BiquadFilterNode(ctx, { type: 'lowpass', frequency: 20000, Q: 0.5 });
    outGain = new GainNode(ctx, { gain: 1 });
    outCut.connect(outGain).connect(master);
    outWet = new GainNode(ctx, { gain: 1 });
    outWet.connect(wetIn);
    index = (await fetch(asset('sfx/index.json'))).json();
    await take((name) => !SIEGE.test(name));
    rainFilter = new BiquadFilterNode(ctx, { type: 'lowpass' });
    rainGain = new GainNode(ctx, { gain: 0 });
    const rain = new AudioBufferSourceNode(ctx, { buffer: buffers.get('rain_loop')[0], loop: true });
    rain.connect(rainFilter).connect(rainGain).connect(master);
    rain.start();
    underGain = new GainNode(ctx, { gain: 0 });
    const hum = new AudioBufferSourceNode(ctx, { buffer: buffers.get('under_loop')[0], loop: true });
    hum.connect(underGain).connect(ringBus);
    hum.start();
  }

  function panner(at, ref, far) {
    const near = at.distanceToSquared(camera.position) < HRTF_RANGE * HRTF_RANGE;
    return new PannerNode(ctx, {
      panningModel: near ? 'HRTF' : 'equalpower', distanceModel: 'inverse', refDistance: ref, maxDistance: far,
      positionX: at.x, positionY: at.y, positionZ: at.z,
    });
  }

  // 1 = a wall is between `at` and the ears, 0 = the line is free. Farther than OCC_RANGE: a sound indoors heard
  // outdoors (or the other way) is behind a wall.
  const _oray = new THREE.Ray();
  function occlusion(at, d) {
    if (!house || d < 0.6) return 0;
    if (d > OCC_RANGE) return indoors(at) !== indoors(camera.position) ? 1 : 0;
    _oray.origin.copy(camera.position);
    _oray.direction.subVectors(at, camera.position).divideScalar(d);
    return house.world.rayDistance(_oray, d - 0.3) < d - 0.3 ? 1 : 0;      // the muzzle or the hit is at a surface
  }

  /**
   * The way from `at` to the ears for the node `out` (the gain of a take): the cut of the air, a wall, the panner
   * to the dry bus, and the send to the reverb of the place of the ears (it falls off slower than the panner, so a
   * far sound is mostly echo). Returns the delay of the sound on its way (s) and its filter and send (for a loop).
   */
  function route(out, at, ref, far) {
    const d = at.distanceTo(camera.position);
    const air = new BiquadFilterNode(ctx, { type: 'lowpass', frequency: airCut(d), Q: 0.5 });
    let node = out.connect(air);
    if (occlusion(at, d)) {
      node = node.connect(new BiquadFilterNode(ctx, { type: 'lowpass', frequency: OCC_CUT, Q: 0.5 }))
        .connect(new GainNode(ctx, { gain: OCC_GAIN }));
    }
    const pan = panner(at, ref, far);
    node.connect(pan).connect(dry);
    const send = new GainNode(ctx, { gain: REVERB[place].wet * ref / (ref + 0.3 * d) });
    node.connect(send).connect(wetIn);
    return { d, pan, air, send };
  }

  /**
   * Plays one take of the sound `name`. `at` (Vector3) = the place; null = a sound of the own player.
   * `delay` in seconds (the way to the ears adds its own). With `to` (Vector3) the sound moves from `at` to `to` while
   * the take plays. `rate` = the speed of the take (a deeper or higher sound). Does nothing before the sounds are
   * loaded, and for a place that is too far.
   */
  function play(name, at = null, volume = 1, delay = 0, to = null, rate = 1) {
    const takes = buffers.get(name);
    if (!takes || quiet || ctx.state !== 'running' || volume <= 0) return;
    const [gain, ref, far] = MIX[name];
    if (at && at.distanceToSquared(camera.position) > far * far) return;
    let i = Math.floor(Math.random() * takes.length);
    if (i === lastTake.get(name)) i = (i + 1) % takes.length;      // not the same take two times in sequence
    lastTake.set(name, i);
    const source = new AudioBufferSourceNode(ctx, { buffer: takes[i], playbackRate: rate * (0.95 + Math.random() * 0.1) });
    const out = source.connect(new GainNode(ctx, { gain: gain * volume }));
    let pan = null, t0 = ctx.currentTime + delay;
    if (at) {
      const way = route(out, at, ref, far);
      pan = way.pan;
      t0 += way.d / SOUND_SPEED;
    } else {
      const clear = CLEAR.has(name);
      out.connect(clear ? ringBus : dry);
      if (ref > 0 && !clear) out.connect(new GainNode(ctx, { gain: REVERB[place].own })).connect(wetIn);      // not the HUD
    }
    if (pan && to) {
      const t1 = t0 + takes[i].duration / source.playbackRate.value;
      for (const [param, a, b] of [[pan.positionX, at.x, to.x], [pan.positionY, at.y, to.y], [pan.positionZ, at.z, to.z]]) {
        param.setValueAtTime(a, t0);
        param.linearRampToValueAtTime(b, t1);
      }
    }
    source.start(t0);
    played[name] = (played[name] ?? 0) + 1;
  }

  /**
   * An ambient voice (ambience.js): a take of `name` at `at` (a game point; null = round the ears, no direction).
   * The way: the take, its volume, a low-pass of `cut` Hz (a door, a window, a wall), the panner, and a send to the
   * reverb of the place of the ears. `outdoor`: a sound of the open air, dull and low when the ears are in a house.
   * `loop`: the take loops from a random point. `fade` s: the fade in. `to`: the voice moves from `at` to `to` while
   * the take plays (a car). `take`: the take index (else a random one). No delay of the way: an ambient sound has no
   * moment that the eyes see. Returns { gain, cut, pan, send, source, set(volume, cut, s), move(at, s), stop(fade) },
   * or null before the sounds are loaded and in the warm-up.
   */
  function voice(name, at, { loop = false, volume = 1, cut = 20000, fade = 0, rate = 1, outdoor = false, to = null, take = -1 } = {}) {
    const takes = buffers.get(name);
    if (!takes || quiet || ctx.state !== 'running') return null;
    const [gain, ref, far] = MIX[name];
    const i = take >= 0 ? take % takes.length : Math.floor(Math.random() * takes.length);
    const buffer = takes[i];
    const source = new AudioBufferSourceNode(ctx, { buffer, loop, playbackRate: rate });
    const g = new GainNode(ctx, { gain: fade > 0 ? 0 : gain * volume });
    const lp = new BiquadFilterNode(ctx, { type: 'lowpass', frequency: cut, Q: 0.5 });
    const now = ctx.currentTime;
    if (fade > 0) g.gain.setTargetAtTime(gain * volume, now, fade / 3);
    source.connect(g).connect(lp);
    let pan = null, send = null;
    if (at) {
      pan = panner(at, ref, far);
      lp.connect(pan).connect(outdoor ? outCut : dry);
      const d = at.distanceTo(camera.position);
      send = new GainNode(ctx, { gain: REVERB[place].wet * ref / (ref + 0.3 * d) });
      lp.connect(send).connect(outdoor ? outWet : wetIn);
      if (to) {
        const t1 = now + buffer.duration / rate;
        for (const [param, a, b] of [[pan.positionX, at.x, to.x], [pan.positionY, at.y, to.y], [pan.positionZ, at.z, to.z]]) {
          param.setValueAtTime(a, now);
          param.linearRampToValueAtTime(b, t1);
        }
      }
    } else lp.connect(outdoor ? outCut : dry);
    source.start(now, loop ? Math.random() * buffer.duration : 0);
    played[name] = (played[name] ?? 0) + 1;
    let stopped = false;
    return {
      gain: g, cut: lp, pan, send, source,
      /** The volume (a part of the MIX volume) and the cut-off, reached in about `s` s. */
      set(v, c = lp.frequency.value, s = 0.5) {
        const t = ctx.currentTime;
        g.gain.setTargetAtTime(gain * v, t, s / 3);
        lp.frequency.setTargetAtTime(c, t, s / 3);
      },
      /** Moves a voice with a place (a slot of ambience.js that follows the ears). */
      move(p, s = 1) {
        if (!pan) return;
        const t = ctx.currentTime;
        pan.positionX.setTargetAtTime(p.x, t, s / 3);
        pan.positionY.setTargetAtTime(p.y, t, s / 3);
        pan.positionZ.setTargetAtTime(p.z, t, s / 3);
        send.gain.setTargetAtTime(REVERB[place].wet * ref / (ref + 0.3 * p.distanceTo(camera.position)), t, s / 3);
      },
      stop(f = 0.5) {
        if (stopped) return;
        stopped = true;
        const t = ctx.currentTime;
        g.gain.setTargetAtTime(0, t, f / 3);
        source.stop(t + f + 0.05);
      },
    };
  }

  /**
   * Starts a loop at `at` that moves (a rocket). Its sound comes over a delay line of distance / 343 m/s: a source
   * that comes near is heard higher, one that goes away lower (Doppler; the change of the delay is limited to
   * DOPPLER_MAX s/s). Returns { move(at), stop(), rate(r), gain(g) }, or null before the sounds are loaded: `rate`
   * sets the playback rate, `gain` the volume as a part of the MIX volume (both glide, 0.05 s).
   */
  function loop(name, at) {
    const takes = buffers.get(name);
    if (!takes || quiet) return null;
    const [gain, ref, far] = MIX[name];
    const source = new AudioBufferSourceNode(ctx, { buffer: takes[0], loop: true });
    const line = new DelayNode(ctx, { maxDelayTime: 4 });
    const level = new GainNode(ctx, { gain });
    const way = route(source.connect(level).connect(line), at, ref, far);
    let delay = Math.min(3.9, way.d / SOUND_SPEED), t = ctx.currentTime;
    line.delayTime.value = delay;
    source.start();
    return {
      move(p) {
        const now = ctx.currentTime, dt = Math.max(1e-3, now - t), d = p.distanceTo(camera.position);
        t = now;
        delay = THREE.MathUtils.clamp(Math.min(3.9, d / SOUND_SPEED), delay - DOPPLER_MAX * dt, delay + DOPPLER_MAX * dt);
        line.delayTime.setTargetAtTime(delay, now, 0.02);
        way.air.frequency.setTargetAtTime(airCut(d), now, 0.05);
        way.send.gain.setTargetAtTime(REVERB[place].wet * ref / (ref + 0.3 * d), now, 0.05);
        way.pan.positionX.value = p.x;
        way.pan.positionY.value = p.y;
        way.pan.positionZ.value = p.z;
      },
      stop() { source.stop(ctx.currentTime + delay); },      // the sound on its way still arrives
      rate(r) { source.playbackRate.setTargetAtTime(r, ctx.currentTime, 0.05); },
      gain(g) { level.gain.setTargetAtTime(gain * g, ctx.currentTime, 0.05); },
    };
  }

  /**
   * The hearing dulls by `step` (0..1, at the time `at` of the AudioContext): the high tones go and the volume falls,
   * and come back in DEAF_TAU s. A step above RING_AT makes the ears ring for some seconds.
   */
  function deafen(step, at = 0, max = 1) {
    if (step <= 0 || quiet) return;
    if (at > ctx.currentTime + 0.01) {
      pendingDeaf.push([at, step, max]);
      return;
    }
    if (deaf < max) deaf = Math.min(max, deaf + step * (1 - deaf));      // each step dulls less of what is left
    if (step < RING_AT) return;
    const now = ctx.currentTime, len = 3 + 8 * Math.min(1, step);
    const g = new GainNode(ctx, { gain: 0 });
    g.gain.setTargetAtTime(Math.min(1, step) * MIX.ear_ring[0] * 0.25, now, 0.05);
    g.gain.setTargetAtTime(0, now + 0.4, len / 4);
    g.connect(ringBus);
    // a high whistle that drifts a little, with the recording of a ringing over it
    for (const [f, a] of [[3900 + Math.random() * 600, 1], [7900 + Math.random() * 800, 0.25]]) {
      const osc = new OscillatorNode(ctx, { type: 'sine', frequency: f });
      osc.frequency.linearRampToValueAtTime(f * 0.97, now + len);
      osc.connect(new GainNode(ctx, { gain: a })).connect(g);
      osc.start(now);
      osc.stop(now + len + 1);
    }
    const takes = buffers.get('ear_ring');
    if (takes) {
      const s = new AudioBufferSourceNode(ctx, { buffer: takes[0] });
      s.connect(new GainNode(ctx, { gain: Math.min(1, step) * MIX.ear_ring[0] })).connect(ringBus);
      s.start(now);
    }
  }

  /**
   * A shot of gun `w` (the index in arsenal.json, or a number of VEHICLE_GUNS). `at` = the muzzle of another player;
   * null = the own shot. A shot of another player blends its 3 recordings by the distance and dulls the ears near it;
   * the own shot does not dull them. `quiet` = the gun has a suppressor (a built-in one is known here): one recording,
   * not heard far away.
   */
  function shot(w, at = null, quiet = false) {
    const gun = ARSENAL.guns[w] ?? VEHICLE_GUNS[w];
    if (!gun) return;
    const L = SHOT_LAYERS[gun.id];
    const supp = (quiet || gun.quiet) && (gun.cls === 'pistol' || gun.id === 'mp5' ? 'supp_pistol' : 'supp_rifle');
    if (!L && !supp) return;
    if (!at) {
      if (supp) play(supp);
      else {
        play(L.near, null, 1, 0, null, L.rate);
        if (L.clank) play('lmg_clank', null, L.clank);
      }
      return;
    }
    const d = at.distanceTo(camera.position);
    if (supp) play(supp, at);
    else {
      const near = 1 - smooth(NEAR_END[0], NEAR_END[1], d), far = smooth(FAR_START[0], FAR_START[1], d);
      if (near > 0) {
        play(L.near, at, near, 0, null, L.rate);
        if (L.clank) play('lmg_clank', at, near * L.clank);
      }
      if (L.mid !== L.near) play(L.mid, at, Math.max(0, 1 - near - far), 0, null, L.rate);
      else if (near < 1) play(L.near, at, 1 - near - far, 0, null, L.rate);
      if (far > 0) play(L.far, at, far * L.farGain, 0, null, L.farRate);
    }
    if (d < 5) deafen((supp ? QUIET_EXPOSE : L.expose) * 0.6 * (1 - d / 5), ctx.currentTime + d / SOUND_SPEED, SHOT_DEAF_MAX);
  }

  /**
   * A blast (`kind` of BLASTS) at `at`: the near and the far recording by the distance, and the ears dull
   * (and ring) when the sound arrives: more for C4, less behind a wall. `own` = the own rocket: the ears stay clear.
   */
  function blast(kind, at, own = false) {
    if (!ctx || quiet) return;
    const d = at.distanceTo(camera.position), B = BLASTS[kind];
    const far = smooth(60, 220, d);
    // in the water: a dull thump and the column of water that falls back
    const deep = water(at.x, at.z, at.y), wet = deep > 0.3;
    if (wet) play('blast_water', _x.copy(at).setY(at.y + deep), 1 - 0.5 * far);
    play(B.near, at, (1 - 0.7 * far) * (wet ? 0.35 : 1));
    if (B.over && !wet) play(B.over, at, 1 - 0.5 * far);
    if (B.dirt && !wet && !indoors(at)) play('dirt_rain', at, 1, 0.7);
    if (far > 0) play(B.far, at, far * B.farGain);
    if (own) return;
    const step = THREE.MathUtils.clamp(B.R / Math.max(d, 1) - 0.25, 0, 1.2) * (wet || occlusion(at, d) ? 0.4 : 1);
    deafen(step, ctx.currentTime + d / SOUND_SPEED);
  }

  // ---------------------------------------------------------------- the grenades
  /** The own hands with a grenade: `name` = gun_down, grab, pin, lever, throw or gun_up; another name is silent. */
  function throwEvent(name) {
    const sound = THROW[name];
    if (sound) play(sound[0], null, sound[1]);
  }

  /** A grenade hits a surface at `at`: a `hard` one or earth; `level` 0..1 = how fast it was. */
  function grenadeBounce(at, hard, level = 1) {
    play(hard ? 'nade_bounce_hard' : 'nade_bounce_soft', at, THREE.MathUtils.clamp(level, 0.08, 1), 0, null, hard ? 1.12 : 1);
  }

  /** A hand grenade explodes at `at`: near and far, the earth that falls back, the ears dull. */
  function grenadeBlast(at) {
    blast('grenade', at);
  }

  /** A smoke grenade burns at `at`: the charge flares up, then it hisses until `stop()`. */
  function smoke(at) {
    const h = { at: at.clone(), v: null, t: 0 };
    play('smoke_start', h.at);
    hisses.add(h);
    return {
      stop() {
        hisses.delete(h);
        h.v?.stop(1.5);
        h.v = null;
      },
    };
  }

  // The voices of the smoke grenades: only near ones have one; the ears move, so the air and the walls change.
  function hiss(now) {
    for (const h of hisses) {
      if (now < h.t) continue;
      h.t = now + 0.2;
      const d = h.at.distanceTo(camera.position), on = d < MIX.smoke_loop[2];
      if (on) h.v ??= voice('smoke_loop', h.at, { loop: true, fade: 1.5 });
      else if (h.v) { h.v.stop(0.3); h.v = null; }
      if (!h.v) continue;
      const wall = occlusion(h.at, d);
      h.v.set(wall ? OCC_GAIN : 1, wall ? OCC_CUT : airCut(d), 0.6);
      h.v.move(h.at, 0.6);
    }
  }

  // ---------------------------------------------------------------- the BTR
  /** The crew changes the belt of gun `id` ('kpvt' or 'pkt') at `at` (null = the own hands) in `s` seconds. */
  function beltChange(id, at = null, s = 7) {
    for (const [part, name] of BELT_CHANGE) play(name, at, 1, part * s, null, BELT_RATE[id]);
  }

  /** A shot of gun `id` without a belt: the bolt goes home on nothing. */
  function dryGun(id, at = null) {
    play('kpvt_dry', at, 1, 0, null, BELT_RATE[id]);
  }

  /** A 14.5 mm bullet hits `surface` (a class of surfaceOf) at `at`. */
  function heavyImpact(surface, at) {
    if (surface === 'metal') play('heavy_hit_metal', at);
    else {
      play('heavy_hit_earth', at);
      impact(surface, at);
    }
  }

  /** A bullet hits the armour of a BTR at `at`; `out` (a unit vector) = it glances off that way, with its whine. */
  function armorHit(at, out = null) {
    play('armor_hit', at);
    if (out) play('ricochet', at, 1, 0, _x.copy(at).addScaledVector(out, RICO_SWEEP));
  }

  /**
   * The loops of a BTR besides its engine, in each frame: `S` = the object of its loops (`C.sounds` of vehicles.js, whose
   * owner stops them with the engine), `at` = its place, `speed` in m/s, `turn` 0..1 = the speed of the turret drive (its
   * end has a clank), `rpm` = the engine speed, `inside` = the own player sits in it: the hum of the cabin.
   */
  function btrLoops(S, at, { speed = 0, turn = 0, rpm = 0, inside = false }) {
    const d = at.distanceTo(camera.position);
    const roll = smooth(0.5, 16, speed);
    if (roll > 0 && d < MIX.btr_roll_loop[2]) {
      S.roll ??= loop('btr_roll_loop', at);
      S.roll?.move(at);
      S.roll?.rate(0.7 + 0.35 * roll);      // a tall, heavy tyre: deeper than that of the car in the recording
      S.roll?.gain(roll);
    } else if (S.roll) { S.roll.stop(); S.roll = null; }
    if (turn > (S.turret ? 0.08 : 0.15) && d < MIX.turret_loop[2]) {
      S.turret ??= loop('turret_loop', at);
      S.turret?.move(at);
      S.turret?.rate(0.6 + 0.4 * Math.min(1, turn));
      S.turret?.gain(0.4 + 0.6 * Math.min(1, turn));
    } else if (S.turret) {
      S.turret.stop();
      S.turret = null;
      play('turret_stop', at);
    }
    if (inside && rpm > 0) {
      S.inside ??= voice('btr_inside_loop', null, { loop: true, fade: 0.6 });
      S.inside?.source.playbackRate.setTargetAtTime(Math.min(1.8, rpm / INSIDE_RPM), ctx.currentTime, 0.1);
    } else if (S.inside) { S.inside.stop(0.4); S.inside = null; }
  }

  /** The sound of the magazine or the action of gun `id` (arsenal.json) at the clip event `event`. */
  function foley(id, event, at = null) {
    const sound = FOLEY[id]?.[event];
    if (!sound) return;
    const [name, rate] = Array.isArray(sound) ? sound : [sound, FOLEY_RATE[id] ?? 1];
    play(name, at, 1, 0, null, rate);
  }

  /** A bullet hits `surface` (a class of surfaceOf, 'flesh' or 'armor') at `at`; null = the own body. */
  function impact(surface, at) {
    play(IMPACT[surface] ?? 'hit_wall', at, surface === 'soft' || surface === 'grass' ? 0.5 : 1);
    if (!at || surface === 'soft' || surface === 'grass' || surface in IMPACT) return;
    if (Math.random() < 0.3) play('wall_debris', at, 1, 0.1);
  }

  /**
   * A bullet flies the straight step from `a` along unit `d` for `len` m at `speed` m/s; `from` = the start of its leg
   * (the muzzle or the last ricochet). Within `skip` m of `from` the shot or the ricochet itself is heard. A step that
   * passes the ears: the crack of a supersonic bullet (within FLYBY_CRACK m) and the whiz (within FLYBY_WHIZ m),
   * which moves along the path past the ears: HRTF gives the side.
   */
  function flyby(a, d, len, speed, from, skip) {
    const t = _w.subVectors(camera.position, a).dot(d);
    if (t < 0 || t > len || from.distanceToSquared(camera.position) < skip * skip) return;
    _v.copy(a).addScaledVector(d, t);
    const miss = _v.distanceTo(camera.position);
    const sonic = speed > SOUND_SPEED;
    if (sonic && miss < FLYBY_CRACK) play('bullet_crack', _v, THREE.MathUtils.clamp(1.5 / (miss + 0.5), 0.2, 1));
    if (miss < FLYBY_WHIZ) {
      play('bullet_whiz', _x.copy(_v).addScaledVector(d, -FLYBY_SWEEP), (1 - miss / FLYBY_WHIZ) ** 0.7 * (sonic ? 0.6 : 1), 0,
        _y.copy(_v).addScaledVector(d, FLYBY_SWEEP));
    }
  }

  /** A bullet glanced off `surface` at `at` and flies on along `out`: the hit and the whine that flies away. */
  function ricochet(surface, at, out) {
    play(IMPACT[surface] ?? 'hit_wall', at, surface === 'soft' || surface === 'grass' ? 0.4 : 0.7);
    play('ricochet', at, 1, 0, _x.copy(at).addScaledVector(out, RICO_SWEEP));
  }

  /** A rocket glanced off a surface at `at` along `out`: a clang and a scrape. */
  function glance(at, out) {
    play('rocket_glance', at);
    play('scrape', at, 0.8, 0.03, _x.copy(at).addScaledVector(out, 3));
  }

  // ---------------------------------------------------------------- floors
  /**
   * Reads the floor finishes (parquet, linoleum, tile, asphalt, grating) from the `deco__` cells of the loaded model.
   * They are not in the collision model. Call it before the cells go into the batches. `destruction` gives the
   * collision model and tells when the house is down.
   */
  function scan(root, destruction) {
    house = destruction;
    root.updateWorldMatrix(true, true);
    // the cell nodes, at the root or below the group of a house; not their meshes (a cell of several materials has
    // meshes with the name of the cell and a number)
    root.traverse((node) => {
      if (!node.name.startsWith('deco__') || node.parent.name.startsWith('deco__')) return;
      node.traverse((o) => {
        // furniture tops are no floors (the rug is: it sounds soft)
        if (!o.isMesh || /^k16_furn_(?!carpet)/.test(o.material.name)) return;
        const pos = o.geometry.attributes.position, index = o.geometry.index;
        const surface = surfaceOf(o.material.name);
        for (let i = 0, n = index ? index.count : pos.count; i < n; i += 3) {
          _tri.a.fromBufferAttribute(pos, index ? index.getX(i) : i).applyMatrix4(o.matrixWorld);
          _tri.b.fromBufferAttribute(pos, index ? index.getX(i + 1) : i + 1).applyMatrix4(o.matrixWorld);
          _tri.c.fromBufferAttribute(pos, index ? index.getX(i + 2) : i + 2).applyMatrix4(o.matrixWorld);
          if (_tri.getNormal(_v).y < 0.9) continue;
          const { a, b, c } = _tri;
          floors.push({
            tri: _tri.clone(), y: (a.y + b.y + c.y) / 3, surface,
            x0: Math.min(a.x, b.x, c.x), x1: Math.max(a.x, b.x, c.x), z0: Math.min(a.z, b.z, c.z), z1: Math.max(a.z, b.z, c.z),
          });
        }
      });
    });
  }

  // Surface class of the floor below the feet: the floor finish, else the collision model.
  function floorAt(feet) {
    for (const f of floors) {
      if (feet.x < f.x0 || feet.x > f.x1 || feet.z < f.z0 || feet.z > f.z1 || Math.abs(feet.y - f.y) > 0.25) continue;
      if (f.tri.containsPoint(_v.set(feet.x, f.y, feet.z))) return f.surface;
    }
    _ray.origin.set(feet.x, feet.y + 0.3, feet.z);
    house.world.rayDistance(_ray, 0.8, null, _below);
    return _below.tri?.surface ?? 'plaster';
  }

  // Inside the walls of house 16 or 20, or of house 18, 14 or 22 below its roof (`k18`, `k14` and `k22` of
  // k16_meta.json and the frame of house 20, given by `shelter`).
  let k18 = null, k20 = null, k14 = null, k22 = null, inGarage = null, roofed = null;
  const inRects = (rects, p) => rects.some(([x0, z0, x1, z1]) => p.x > x0 && p.x < x1 && p.z > z0 && p.z < z1);
  const indoors = (p) => (p.x > 0 && p.x < 64 && p.z > 0 && p.z < 9.8) || (!!k18 && p.y < k18.roof - 0.3 && inRects(k18.boxes, p))
    || (!!k20 && k20.inside(p.x, p.z)) || (!!k14 && p.y < k14.roof - 0.3 && inRects(k14.boxes, p))
    || (!!k22 && p.y < k22.roof - 0.3 && inRects(k22.boxes, p)) || !!inGarage?.(p) || !!roofed?.(p);
  // The floor of a loggia of house 18 is under the roof too: it stays dry.
  const onLoggia = (p) => !!k18 && p.y > k18.floors.F1 - 0.5 && p.y < k18.roof - 0.3 && inRects(k18.loggias, p);

  /**
   * Steps of one player. Returns the function to call in each frame with the feet position:
   * move(feet, dt, crouched, onFloor, onLadder). `own` = the own player: the sounds have no direction, and a jump
   * and a landing have a sound. For another player `onFloor` is not known: omit it. In deep water: the splash of the
   * fall into it and the strokes.
   */
  function walker(own) {
    const prev = new THREE.Vector3(Infinity, 0, 0);
    let walked = 0, climbed = 0, air = false, fall = 0, low = false, wasDeep = Infinity;
    return (feet, dt, crouched, onFloor = null, onLadder = false) => {
      if (dt <= 0) return;
      const run = Math.hypot(feet.x - prev.x, feet.z - prev.z), vy = (feet.y - prev.y) / dt;
      prev.copy(feet);
      if (!(run < 1)) {          // the first frame, a new place after a death
        walked = 0;
        air = false;
        low = crouched;
        wasDeep = Infinity;
        return;
      }
      const at = own ? null : feet;
      const deep = water(feet.x, feet.z, feet.y + 0.02);
      if (deep > 0.3 && wasDeep <= 0.3 && vy < -1.5) {
        play('water_in', at, THREE.MathUtils.clamp(-vy / 7, 0.25, 1));
        walked = -3;      // m: the fall goes on under water, no strokes yet
      }
      wasDeep = deep;
      if (deep > SWIM_DEPTH) {
        air = false;
        low = crouched;
        walked += Math.hypot(run, vy * dt);
        if (walked > 1.3) {
          walked = 0;
          play('swim', at, deep < 1.8 ? 1 : 0.5);
        }
        return;
      }
      if (low !== crouched) {
        low = crouched;
        play('cloth', at);
      }
      if (onLadder) {
        air = false;
        climbed += Math.abs(vy) * dt;
        if (climbed > 0.3) {     // one rung
          climbed = 0;
          play('step_ladder', at);
        }
        return;
      }
      const floor = onFloor ?? Math.abs(vy) < 3.5;
      if (own && !air && !floor && vy > 2) play('jump');
      if (own && air && floor && fall < -3) play('land', null, Math.min(1, -fall / 8));
      air = !floor;
      if (!floor) {
        fall = vy;
        return;
      }
      walked += run;
      const speed = run / dt;
      if (walked < 0.7 + 0.16 * speed) return;      // the stride becomes longer with the speed
      walked = 0;
      const surface = floorAt(feet);
      if (deep > 0.15) {
        play('step_wade', at, THREE.MathUtils.clamp(speed / 4, 0.4, 1));
        return;
      }
      const wet = deep > 0 || (wetness > 0.5 && !indoors(feet) && !onLoggia(feet) && surface !== 'wood' && surface !== 'grass');
      play(wet ? 'step_wet' : STEP[surface] ?? 'step_concrete', at, THREE.MathUtils.clamp(speed / 5, 0.3, 1) * (crouched ? 0.5 : 1));
    };
  }

  // ---------------------------------------------------------------- each frame
  function doorSounds() {
    if (doorAngles.length !== doors.length) {
      doorAngles = Float32Array.from(doors, (d) => d.angle);
      return;
    }
    for (let i = 0; i < doors.length; i++) {
      const d = doors[i];
      if (d.angle === doorAngles[i]) continue;
      if (d.silent) {      // the server moved a gate that nobody saw (garages.js snap)
        d.silent = false;
        doorAngles[i] = d.angle;
        continue;
      }
      // the latch at the start of the opening and at the end of the closing
      if (doorAngles[i] === 0 || d.angle === 0) {
        const heavy = d.kind === 'entrance' || d.kind === 'basement' || d.kind === 'garage' || d.kind === 'lift' ? 1 : 0.7;
        _w.copy(d.at).y += 1;
        if (d.angle === 0) play('door_close', _w, heavy);
        else {
          play('door_open', _w, heavy);
          if (Math.random() < 0.4) play('door_creak', _w, heavy, 0.1);
        }
      }
      doorAngles[i] = d.angle;
    }
  }

  /** Moves the ears to the camera, and plays the doors and the rain. Call it in each frame. */
  function update() {
    if (!rainGain) return;
    const now = ctx.currentTime, l = ctx.listener, p = camera.position;
    _v.set(0, 0, -1).applyQuaternion(camera.quaternion);
    _w.set(0, 1, 0).applyQuaternion(camera.quaternion);
    if (l.positionX) {
      l.positionX.value = p.x;
      l.positionY.value = p.y;
      l.positionZ.value = p.z;
      l.forwardX.value = _v.x;
      l.forwardY.value = _v.y;
      l.forwardZ.value = _v.z;
      l.upX.value = _w.x;
      l.upY.value = _w.y;
      l.upZ.value = _w.z;
    } else {                     // Firefox
      l.setPosition(p.x, p.y, p.z);
      l.setOrientation(_v.x, _v.y, _v.z, _w.x, _w.y, _w.z);
    }
    const inside = indoors(p);
    // the reverb of the place of the ears
    const where = inside ? 'room' : 'yard';
    if (where !== place) {
      place = where;
      for (const [k, v] of Object.entries(places)) v.gain.gain.setTargetAtTime(k === place ? 1 : 0, now, 0.25);
    }
    // a blast dulls the ears when its sound arrives; the hearing comes back
    for (let i = pendingDeaf.length - 1; i >= 0; i--) {
      if (pendingDeaf[i][0] > now) continue;
      deafen(pendingDeaf[i][1], 0, pendingDeaf[i][2]);
      pendingDeaf.splice(i, 1);
    }
    deaf *= Math.exp(-Math.max(0, now - lastUpdate) / DEAF_TAU);
    lastUpdate = now;
    hearCut.frequency.setTargetAtTime(Math.min(submerged ? UNDER.cut : 20000, 20000 * (DEAF_CUT / 20000) ** deaf), now, 0.03);
    hearGain.gain.setTargetAtTime((1 - 0.7 * deaf) * (submerged ? UNDER.gain : 1), now, 0.03);
    const mix = rainLevel > 0 ? (0.65 + rainLevel) * (inside ? RAIN_INDOORS : 1) : 0;
    if (Math.abs(mix - rainMix) > 0.01 || inside !== rainInside) {
      if (inside !== rainInside) {
        outCut.frequency.setTargetAtTime(inside ? OUT_INDOORS[1] : 20000, now, 0.4);
        outGain.gain.setTargetAtTime(inside ? OUT_INDOORS[0] : 1, now, 0.4);
        outWet.gain.setTargetAtTime(inside ? 0.15 : 1, now, 0.4);
      }
      rainMix = mix;
      rainInside = inside;
      rainGain.gain.setTargetAtTime(mix * MIX.rain_loop[0], now, 0.4);
      rainFilter.frequency.setTargetAtTime(inside ? 700 : 20000, now, 0.4);
    }
    if (hisses.size) hiss(now);
    doorSounds();
  }

  return {
    load, scan, update, play, loop, voice, shot, blast, foley, impact, flyby, ricochet, glance, walker, indoors,
    /** The sounds of the siege (zombies.js). */
    loadSiege: () => (siege ??= index ? take((name) => SIEGE.test(name)) : null) ?? Promise.resolve(),
    /** The sound `name` is loaded. */
    has: (name) => buffers.has(name),
    /** A scream dulls the ears by `step` (0..1). */
    deafen(step) { if (ctx) deafen(step, 0, 0.8); },
    throwEvent, grenadeBounce, grenadeBlast, smoke, beltChange, dryGun, heavyImpact, armorHit, btrLoops,
    /**
     * House 18 (`k18` of k16_meta.json): `boxes`, `loggias`, `roof`, `floors`. House 20: its frame (house20.js).
     * House 14 (`k14` of k16_meta.json): `boxes`, `roof`.
     */
    shelter(house18, frame20, house14, house22) {
      k18 = house18;
      k20 = frame20;
      k14 = house14;
      k22 = house22;
    },
    /** `fn(p)`: a game point under a roof of the quarter at Jubilejas iela (kvartal.js). */
    roofs(fn) {
      roofed = fn;
    },
    /** `fn(p)`: a game point in a box of the garages (garages.js `inside`). */
    garages(fn) {
      inGarage = fn;
    },
    /** `fn(x, z, y)`: the water over a game point (m): wet steps, strokes, a blast in it. */
    water(fn) {
      water = fn;
    },
    /** The ears are under water, or above it again. */
    submerge(on) {
      if (on === submerged || !underGain) return;
      submerged = on;
      underGain.gain.setTargetAtTime(on ? MIX.under_loop[0] : 0, ctx.currentTime, 0.06);
    },
    /** The volume of all sounds, 0..1 (settings of the player). */
    set volume(v) {
      volume = v;
      outVolume?.gain.setTargetAtTime(v, ctx.currentTime, 0.03);
    },
    /** The weather: `rain` 0..1 sets the volume of the rain, `wet` above 0.5 makes the steps on the street wet. */
    weather(rain, wet) {
      rainLevel = rain;
      wetness = wet;
    },
    state: () => ({ context: ctx?.state ?? 'none', sounds: buffers.size, floors: floors.length, raining: rainLevel > 0, played: { ...played }, deaf, place, submerged }),
    /** The time of the AudioContext (s), 0 before the sounds are loaded. */
    now: () => ctx?.currentTime ?? 0,
    /** `on` = `play` makes no sound (the warm-up of the loading). */
    silent(on) { quiet = on; },
  };
}
