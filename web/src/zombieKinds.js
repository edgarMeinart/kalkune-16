import { t } from './i18n.js';

// The kinds of zombies: the numbers that the page needs (the server has the health and the damage, src/game/siege.rs).
// The index is the wire number `k`.
//   speed: m/s; reach: m from the body to the chest of the victim; cd: s between two attacks; attacks: the clips
//   sense: m, a hidden one attacks from here; r, h: the capsule of the walk
export const KINDS = [
  { id: 'walker', get name() { return t(`z.${this.id}`); }, speed: 1.3, reach: 1.5, cd: 1.6, attacks: ['AttackR', 'AttackL', 'AttackBoth', 'Bite'], walk: ['Walk1', 'Walk3', 'Walk2'], r: 0.3, h: 1.7, voice: 'z_idle', cry: 'z_attack' },
  { id: 'runner', get name() { return t(`z.${this.id}`); }, speed: 5, reach: 1.5, cd: 1, attacks: ['AttackR', 'AttackL'], walk: ['Run1', 'Run2'], run: true, r: 0.27, h: 1.7, voice: 'z_thin', cry: 'z_run' },
  { id: 'fat', get name() { return t(`z.${this.id}`); }, speed: 1, reach: 1.7, cd: 2.2, attacks: ['AttackBoth', 'AttackR'], walk: ['BellyWalk'], r: 0.42, h: 1.75, voice: 'z_fat', cry: 'z_attack', rate: 0.8 },
  { id: 'crawler', get name() { return t(`z.${this.id}`); }, speed: 1, reach: 1.3, cd: 1.4, attacks: ['CrawlAttack'], walk: ['Crawl'], low: true, r: 0.3, h: 0.7, voice: 'z_crawl', cry: 'z_bite' },
  { id: 'maimed', get name() { return t(`z.${this.id}`); }, speed: 1.9, reach: 1.5, cd: 1.5, attacks: ['AttackR', 'Bite'], walk: ['Walk2'], r: 0.3, h: 1.7, voice: 'z_idle', cry: 'z_attack' },
  { id: 'lurker', get name() { return t(`z.${this.id}`); }, speed: 5.4, reach: 1.6, cd: 1.6, attacks: ['AttackBoth', 'AttackR'], walk: ['Run2'], run: true, r: 0.27, h: 1.7, voice: 'z_thin', cry: 'z_leap', leap: true },
  { id: 'screamer', get name() { return t(`z.${this.id}`); }, speed: 2.6, reach: 1.5, cd: 1.6, attacks: ['AttackR', 'Bite'], walk: ['Walk3'], r: 0.28, h: 1.6, voice: 'z_idle_f', cry: 'z_attack_f', scream: 15 },
  { id: 'brute', get name() { return t(`z.${this.id}`); }, boss: true, speed: 2.2, charge: 8, reach: 2.6, cd: 2.6, attacks: ['Slam', 'AttackR'], walk: ['BruteWalk'], r: 0.5, h: 2.3, voice: 'boss_brute_hurt', cry: 'boss_brute_roar', hurt: 'boss_brute_hurt', die: 'boss_brute_death' },
  { id: 'siren', get name() { return t(`z.${this.id}`); }, boss: true, speed: 3.2, rage: 6.5, reach: 2, cd: 1.4, attacks: ['AttackBoth', 'AttackR', 'AttackL'], walk: ['Walk3'], r: 0.32, h: 2, voice: null, cry: 'z_attack_f', scream: 16, hurt: 'boss_siren_hurt', die: 'boss_siren_death' },
  { id: 'glutton', get name() { return t(`z.${this.id}`); }, boss: true, speed: 1.1, reach: 2.4, cd: 2.8, attacks: ['AttackBoth', 'AttackR'], walk: ['BellyWalk'], r: 0.55, h: 2.1, voice: 'boss_glutton_idle', cry: 'boss_glutton_idle', spit: 5, hurt: 'boss_glutton_hurt', die: 'boss_glutton_death' },
];
export const KILL_ZOMBIE = 230, KILL_ACID = 240;      // `kill.w`: 230 + the kind
export const killName = (w) => (w === KILL_ACID ? t('z.acid') : KINDS[w - KILL_ZOMBIE]?.name);

export const HOW = { field: 0, dig: 1, dead: 2, hide: 3, stand: 4 };
export const MODE = { idle: 0, walk: 1, run: 2, crawl: 3, bash: 4, hidden: 5, dead: 6, rise: 7, air: 8, charge: 9, eat: 10, stagger: 11 };
export const ATTACK = { AttackR: 0, AttackL: 1, AttackBoth: 2, Bite: 3, CrawlAttack: 3, Slam: 4, Spit: 5, Scream: 6, Leap: 7, Roar: 8 };
export const ATTACK_CLIPS = ['AttackR', 'AttackL', 'AttackBoth', 'Bite', 'Slam', 'Spit', 'Scream', 'Leap', 'Roar'];

export const LOST = { head: 1, armL: 2, armR: 4, legL: 8, legR: 16 };
export const LEGS = LOST.legL | LOST.legR, ARMS = LOST.armL | LOST.armR;
/** The part on the wire of a body part of actors.js `BODY`. */
export function wirePart(part) {
  if (part === 'head') return 1;
  const left = part.endsWith('_l');
  if (/arm_[lr]$/.test(part)) return left ? 2 : 3;
  if (/^(thigh|calf)_/.test(part)) return left ? 4 : 5;
  return 0;
}
export const crawls = (z) => !!KINDS[z.k].low || (z.lost & LEGS) !== 0;
