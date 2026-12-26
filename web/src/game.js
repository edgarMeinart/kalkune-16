import * as THREE from 'three';
import { partCounts } from './houses.js';
import { createNet, PROTO } from './net.js';
import { BUFFER, Track, createPlayout } from './remote.js';
import { ACTS, doAct } from './actors.js';
import { KINDS as NADES, SMOKE, W_GRENADE, createGrenades } from './grenades.js';
import { THROW, arc } from './grenadeFlight.js';
import { createThrowView } from './throwView.js';
import { doorTime, driftFrom, rideIn, rideOut, stepDrift, stepRide } from './ride.js';
import {
  MAX_FLIGHT, stepBullet,
  MAX_RICOCHETS, RICOCHET_DRAG, MIN_RICOCHET_SPEED, ROCKET_GLANCE, bulletRicochet, rocketGlance,
  rocketStage, rocketDist, rocketSpeed, rocketTime,
} from './ballistics.js';
import { drawIcon, drawSeatIcon } from './icons.js';
import { WEATHER_ICONS, fill, gunIcon, icon } from './glyphs.js';
import { MODE_ICONS } from './hud.js';
import { createWheel } from './wheel.js';
import { createFlight } from './deathView.js';
import {
  FREE_GUNS, GUNS, HELD, SIGHT, MUZZLE, UNDER, SIDE, MAG, SKIN, C4, RPG as BAZOOKA,
  carried, defaultMods, effective, gunName, isBullet, isHeld, loadKit, mod, options, sanitizeKit, saveKit,
} from './arsenal.js';
import { createDevices } from './devices.js';
import { VGUNS, createVehicleGuns, isVgun, roundOf, vgun } from './btrGuns.js';
import { CHIPPED, GROUNDS, THROWN } from './ground.js';
import { pause } from './pause.js';
import { lang, onLang, plural, t } from './i18n.js';
import { profile } from './profile.js';
import { BODY_ID, createZombies } from './zombies.js';
import { killName } from './zombieKinds.js';
import { createQuests } from './quests.js';
import { createAmbush } from './ambush.js';
import { createFolk } from './folk.js';

// Multiplayer layer: the other players, weapons, armor, items, rockets, C4 charges and the combat HUD.
// The server (repo kalkune-16-server) owns HP, armor, the magazines, items, deaths, respawns, charges, wall holes and
// broken glass. This client owns its movement, counts its own rounds and reloads (the server checks them), and
// reports its hits and the glass panes its shots break. The guns, their modules and all their numbers are in
// arsenal.js (the server has the same table); the kit (5 carried weapons, the modules of all guns) is chosen in
// inventory.js. Characters are actors.js, bullet holes and particles fx.js, glass glass.js; holes and blasts
// destruction.js; the weapon wheel wheel.js with the icons of icons.js.

const DUMMY_ID = 60000;                // offline test players (k16.test.dummy) start here
const ARMOR_KIND = 5;                  // the only item kind: the vest
const RESTORE_NAME = 'SuperEdgar';     // the player who can restore the map (RESTORE_NAME of the server)
const NO_WEAPON = 255;
const FUSES = [0, 5, 10, 20, 30];      // C4 fuse choices in seconds; 0 = radio
const DEFUSE_REACH = 2.2;
const SEND_DT = 1 / 30;                // state rate = server tick
const SPEC_DT = 0.25;       // s between two eyes of a spectator
const RESPAWN = 5;                     // seconds, as on the server
const TWO_PI = 2 * Math.PI;
const STREAK = 2.5, TRACER_STREAK = 6;  // m: length of the visible streak of a bullet, of a tracer
const LAMP_REACH = 60, LASER_REACH = 60;     // m: the lights and the lasers of the other players nearer than this are drawn
const KIT_WAIT = 300;                  // ms: the kit goes to the server this long after the last change
// lying down: factors of the view climb, the spread from the hip, in the sights, the heat of a burst and the breath sway
const PRONE = { kick: 0.65, hip: 0.6, ads: 0.6, heat: 1, sway: 0.45 };
const BIPOD = { kick: 0.25, hip: 0.35, ads: 0.5, heat: 0.5, sway: 0.15 };
// the gun on a window sill (key V): on its bipod it has the numbers of BIPOD, a gun without one only lies on the frame
const REST = { kick: 0.55, hip: 0.55, ads: 0.6, heat: 0.7, sway: 0.35 };
const STAND = { kick: 1, hip: 1, ads: 1, heat: 1, sway: 1 };
const LEGS_WAIT = 0.25;                // s without a move before the bipod opens; it opens in the same time
const BURST = 3;
const HEAT_MAX = 0.01, HEAT_DECAY = 0.01;
// the view returns RECOVER_DELAY s after the last shot; for an automatic weapon 1.5 shot intervals, so that a burst
// climbs and the climb returns after it
const RECOVER_DELAY = 0.08, RECOVER_TAU = 0.18;

const round2 = (n) => Math.round(n * 100) / 100;
const point = (v) => [round2(v.x), round2(v.y), round2(v.z)];
const unit = (v) => [Math.round(v.x * 1e4) / 1e4, Math.round(v.y * 1e4) / 1e4, Math.round(v.z * 1e4) / 1e4];
const clock = () => performance.now() / 1000;
// the car (vehicles.js): the seats of the seat wheel, the kill causes of the server (`kill.w` 200 and 201)
const SEATS = [
  ['seat.0', 'seat.1', 'seat.2', 'seat.3', 'seat.4'],
  ['seat.0', 'btr.commander', 'btr.gunner', 'btr.troop1', 'btr.troop2', 'btr.troop3', 'btr.troop4', 'btr.troop5'],
];
const CREW = 3;                        // the seats 0..2 of the BTR; behind them the troops
const MOVE_WAIT = 3;                   // s from the wish for another seat of the BTR to the answer of the server
const KILL_NAMES = { 100: 'btr.kpvt', 101: 'btr.pkt', 210: 'kill.f1', 211: 'kill.rgd5', 200: 'car.blast', 201: 'car.name' };
const DROWNED = 202;
const CAR_NAMES = ['car.name', 'btr.name'], CAR_ICONS = ['car', 'btr'];
const CAR_BLAST = 7;                   // m: BOOM_R of the server
// a bullet slower than 80 m/s stops in a panel of a car body (`keep` of arsenal.json: the speed behind it)
const MAX_CAR_PANELS = 4, MAX_CAR_PANES = 8;

export function setupGame(ctx) {
  const { scene, camera, world, destruction, c4Models, fx, glass, actors, audio } = ctx;
  const V = ctx.vehicles;        // the cars (vehicles.js)
  const carBuf = new Uint8Array(36);
  let lastCarSend = 0;
  let seatWheel = null, seatCar = -1;     // the seat wheel (key E at a car) and its car
  const seatWheels = [];                  // of each kind of vehicle
  let moving = -9;                        // the time of the last wish for another seat of the same BTR
  /** The own player sits in a BTR: the vehicle, else null. */
  const inBtr = () => { const s = ctx.seatState?.(), C = s && V?.cars[s.c]; return C?.kind ? C : null; };
  let activeWheel = null;                 // the open wheel: the weapon wheel or the seat wheel
  let selfActor = null, selfLook = -1;    // the own body, seen from outside in a car (views tp and drone)
  const HIP_FOV = camera.fov;
  const $ = (id) => document.getElementById(id);
  const { hud } = ctx;           // the pictograms of the HUD (hud.js)
  const ui = { online: $('online'), hurt: $('hurt'), cross: $('cross'), blood: $('blood') };

  let mode = 'menu', alive = false, welcomed = false, myId = 0, myName = '', myLook = 0;
  let hp = 0, armor = 0, cur = -1;
  let access = {}, signed = false;      // what the next `join` sends for the profile; this connection has a profile
  let kit = loadKit();           // { k: [main 1, main 2, pistol], m: the modules of each gun } (arsenal.js)
  let list = carried(kit);       // the 5 carried weapons: the keys 1 to 5, the sectors of the wheel
  let kitTimer = 0;              // the kit waits for its way to the server
  let sentCur = -1;              // the weapon of the last state frame
  let pref = kit.k[0];           // the weapon that goes into the hand at a spawn: the last one in the hand
  const E = (w) => effective(w, kit.m[w]);      // the numbers of an own weapon with its modules
  const ammo = GUNS.map(() => -1);     // rounds in the magazine of each weapon; -1 = dead
  const modeAt = GUNS.map(() => 0);    // the fire mode of each gun (index in `modes`)
  const fireMode = (w) => E(w).modes[modeAt[w]] ?? 'semi';
  let burst = 0;                 // shots left of a burst
  let device = false;            // the laser or the light of the gun is on
  let torch = false;             // the lamp on the chest is on (key N with a gun that has no device)
  let hidden = false;            // the inventory is open: no arms, no weapon in the hand
  let deployed = false, stillFor = 0, legsOpen = false;     // on the bipod (lying or at a sill, still, legs open)
  let reload = null;             // { w, t0, end } (clock times): the magazine of weapon w is full at `end`
  let rocketRule = null, c4Rule = null;   // from `welcome`
  let firing = false, active = false, lastSend = 0, lastWheel = 0, kick = 0;
  const lastFire = GUNS.map(() => 0);  // clock time of the last shot of each weapon (`cd` of each, as the server)
  let killer = 0, killerW = -1, deadUntil = 0, retryTimer = 0;
  let fuse = 0;                  // index in FUSES
  let detonatorShow = 0;         // seconds the detonator stays in the hand after a press
  let wheel = null;              // the weapon wheel (middle mouse button), made with the first weapon icons
  let death = null;              // after the own death: { t0 (clock time), flight (deathView.js), body (the own body, an actor) }
  // the purse as the server tells it: money, the guns that are his (bit = number), the grenades of each kind
  const purse = { money: 0, own: FREE_GUNS, gren: [1, 1, 1] };
  let nade = 0;                  // the kind that key G throws
  let gripping = false;          // key G is down
  let soft = false;              // the throw on its way goes from below
  let throwing = false;          // throwView was active in the last frame
  let throwView = null;          // the hands that throw (throwView.js), made with the first arms
  const punch = { pitch: 0, yaw: 0, t: 0 };   // view punch of a hit, visual only
  let lastBlast = null;          // { p, t } of the last rocket or C4 blast: the push of a ragdoll
  let fp = null;                 // first-person arms and weapon (actors.js)
  let testWeapon = -1, testMods = null;      // k16.test.equip without the server
  let aimHeld = false;           // right mouse button
  let ads = 0, adsE = 0, adsW = -1;   // aim down the sights: 0 = hip .. 1 = at the eye; eased; weapon of the aim
  let heat = 0;                  // spread of a burst (rad)
  let debt = 0, since = 1;       // recoil the view takes back by itself (rad); seconds since the last shot
  let recoverDelay = RECOVER_DELAY;
  let shotSeq = 0;               // number of the last own bullet (`s` in `fire` and `land`)
  let castShadows = false;       // graphics option: items, rockets and charges cast shadows
  let serverLights = false;      // the server knows the clock, the weather, the switches and the lamps
  let shade = null, shadeLook = -1;      // the body that casts the shadow of the own player (actors.js)
  const mv = { speed: 0, onFloor: true, crouched: false, prone: false, mounted: false };   // own movement of the last update: the spread

  const players = new Map();     // id -> remote player
  const items = new Map();       // id -> { id, k, p, mesh, asked }
  // rid -> { owner, o, d (start and direction of the current leg), t0 (launch), t1 (start of the leg), v (speed),
  // turns (glances), spin (tumble after a glance), s, reach, mesh, sound, light }
  const rockets = new Map();
  const charges = new Map();     // id -> { id, by, p, n, end (clock time, 0 = radio), group, led, screen }
  const lastHit = new Map();     // victim id -> { dir, point, part, w, t }: the push of a ragdoll
  // bullets in flight: { own, s, id (shooter), w, o (start of the current leg: the muzzle or the last ricochet), p, v,
  // k (drag), e (the numbers of the gun with its modules at the shot), t, flown, rico (ricochets), leg (`flown` at the start of the leg), g (panes broken), line, whizzed, from,
  // stopped }
  const bullets = [];
  const streaks = [];            // pooled lines

  const tracerMat = new THREE.LineBasicMaterial({ color: 0xffe9a8, transparent: true, opacity: 0.6 });
  const brightMat = new THREE.LineBasicMaterial({ color: new THREE.Color(9, 2.2, 0.7), transparent: true, opacity: 1, blending: THREE.AdditiveBlending, depthWrite: false });
  const UP = new THREE.Vector3(0, 1, 0);

  const rc = new THREE.Raycaster();
  rc.layers.enable(ctx.leafLayer);       // the meshes of the door leaves: drawn in batches, on a layer of their own (main.js)
  const _ray = new THREE.Ray();
  const _o = new THREE.Vector3(), _d = new THREE.Vector3(), _p = new THREE.Vector3(), _a = new THREE.Vector3(), _c = new THREE.Vector3();
  const _n = new THREE.Vector3(), _q = new THREE.Quaternion();
  const _right = new THREE.Vector3(), _up = new THREE.Vector3(), _seg = new THREE.Vector3(), _out = new THREE.Vector3();
  const _sa = new THREE.Vector3(), _sd = new THREE.Vector3();
  if (c4Models) actors.setCharge(c4Models.charge);

  // ---------------------------------------------------------------- C4 looks
  // The charge is a CC0 model (data/c4, tools/make_c4.py). The timer module and the radio receiver on top of it
  // are built here: the timer display shows the real countdown.
  const moduleMat = new THREE.MeshStandardMaterial({ color: 0x1b1d1e, roughness: 0.55, metalness: 0.2 });
  ctx.lights.patch(moduleMat);
  const moduleGeo = new THREE.BoxGeometry(0.075, 0.026, 0.05);
  const antennaGeo = new THREE.CylinderGeometry(0.0025, 0.0018, 0.16, 6).translate(0, 0.08, 0);
  const ledGeo = new THREE.SphereGeometry(0.005, 8, 6);
  const screenGeo = new THREE.PlaneGeometry(0.056, 0.028).rotateX(-Math.PI / 2);
  const chargeTop = c4Models ? new THREE.Box3().setFromObject(c4Models.charge).max.y : 0.08;

  // ---------------------------------------------------------------- first-person C4 and detonator
  // The guns are held by the first-person arms (actors.js). The charge lies in the right palm, the radio
  // detonator in the left hand; all on the first-person layer, drawn over the world (no cut into a near wall).
  const hand = new THREE.Group();
  hand.position.set(0.22, -0.2, -0.45);
  const c4Hand = c4Models ? c4Models.charge.clone() : new THREE.Group();
  c4Hand.position.set(-0.02, -0.03, 0.05);
  c4Hand.rotation.set(0.5, 0.25, 0);
  c4Hand.visible = false;
  hand.add(c4Hand);
  const detonator = c4Models ? c4Models.detonator.clone() : new THREE.Group();
  detonator.position.set(-0.4, -0.08, 0.06);
  detonator.rotation.set(0.25, 0.35, 0.1);
  detonator.visible = false;
  hand.add(detonator);
  hand.traverse((o) => {
    o.layers.set(ctx.fpLayer);
    if (o.isMesh) o.castShadow = false;
  });
  camera.add(hand);

  function setLook(look) {
    if (fp && fp.look === look) return;
    fp?.dispose();
    fp = actors.createFirstPerson(look);
    fp.onEvent = clipEvent;
    if (!throwView) makeThrowView();
  }

  // An event of a first-person clip: the sounds of the magazine and the bolt, the grenade in the tube.
  function clipEvent(name) {
    audio.foley(fp?.weapon, name);
    if (name === 'round_in') fp?.setRound(true);
  }

  // The own player has a body: it walks (also on the start panel of ?debug) and is not a spectator.
  const hasBody = () => mode === 'menu' || (mode === 'play' && alive);
  const _own = { pos: null, yaw: 0, pitch: 0, crouched: false, prone: false, mounted: false, sill: undefined, swims: false, ladder: null, vel: null, onFloor: true };
  const mine = { ride: null, drift: null };      // the own body on its way into a car or out of it
  const _ownLadder = { yaw: 0, h: 0 }, _stLadder = { yaw: 0, h: 0 };
  const ladderField = (out, l, feet) => {
    out.yaw = l.yaw;
    out.h = feet.y - l.Z0;
    return out;
  };
  // The shadow of the own player: a body of the own look that no camera draws, moved as the own player.
  function moveShade(dt, motion) {
    if (!hasBody()) {
      if (shade) shade.group.visible = false;
      return;
    }
    if (shadeLook !== myLook) {
      shade?.dispose();
      shade = actors.createShadow(myLook);
      shadeLook = myLook;
    }
    const v = ctx.view();
    _own.pos = ctx.feet();
    _own.yaw = v.yaw;
    _own.pitch = v.pitch;
    _own.crouched = v.crouched;
    _own.prone = !!v.prone;
    _own.swims = v.swims;
    _own.ladder = v.ladder ? ladderField(_ownLadder, v.ladder, _own.pos) : null;
    _own.mounted = v.mounted;
    _own.peek = v.peek ?? 0;
    _own.sill = v.sill;
    _own.vel = ctx.velocity;
    _own.onFloor = motion.onFloor;
    const w = testWeapon >= 0 ? testWeapon : mode === 'play' ? cur : -1;
    shade.setWeapon(w, ownMods(w));
    shade.setArmor(armor > 0);
    if (!players.size) actors.beginFrame(camera);      // else movePlayers did it
    const seat = ctx.seatState();
    if (!rideFields(mine, _own, dt)) seatFields(_own, seat, v.yaw, false);
    shade.update(dt, _own);
    // the own body in the car, for the views from outside
    if (seat && seat.view !== 'fp') {
      if (selfLook !== myLook) {
        selfActor?.dispose();
        selfActor = actors.create(myLook);
        selfLook = myLook;
      }
      selfActor.group.visible = true;
      selfActor.setWeapon(seat.s !== 0 && !inBtr() ? w : -1, ownMods(w));
      selfActor.setArmor(armor > 0);
      selfActor.update(dt, _own);
    } else if (selfActor) selfActor.group.visible = false;
  }

  // The fields of a seated actor (actors.js `update`): `seat` ('drive' | 'sit'), `pos` (the seat point), `quat` (the
  // car), `relYaw` (the yaw of the head against the car), `seatDead`. `st.seat` = undefined: not in a car.
  const _seatPos = new THREE.Vector3(), _seatQ = new THREE.Quaternion(), _feetAt = [new THREE.Vector3(), new THREE.Vector3()];
  function seatFields(st, seat, yaw, dead) {
    st.ride = undefined;
    if (!seat || !V?.cars[seat.c]) {
      st.seat = undefined;
      st.seatDead = false;
      return false;
    }
    st.seat = seat.s === 0 ? 'drive' : 'sit';
    // shared temporaries: the actor copies them at once
    st.pos = V.seatPose(seat.c, seat.s, !!seat.lean, _seatPos, _seatQ);
    st.quat = _seatQ;
    st.feet = V.footPoints(seat.c, seat.s, _feetAt);
    const turn = yaw - V.yaw(seat.c) - V.facing(seat.c, seat.s);
    st.relYaw = turn - TWO_PI * Math.round(turn / TWO_PI);
    st.seatDead = dead;
    return true;
  }

  // The way into a seat and out of it (ride.js): `who` = a player or `mine`, { ride, drift }.
  const upright = (C) => _p.set(0, 1, 0).applyQuaternion(C.quat).y > 0.85 && C.flood < 0.3;
  function sitDown(who, c, s, feet, yaw) {
    const C = V.cars[c];
    // from one seat to another of the same car: no way outside
    const moved = who.ride?.dir < 0 && who.ride.c === c && who.ride.t < 0.2;
    who.drift = null;
    who.ride = !moved && !C.kind && upright(C) ? rideIn(C, c, s, V.exitPoint(c, s), feet, yaw) : null;
    if (who.ride) V.holdDoor(c, s, doorTime(who.ride));
  }
  function getOut(who, c, s) {
    const C = V.cars[c];
    who.drift = null;
    who.ride = !C.kind && upright(C) ? rideOut(C, c, s, V.exitPoint(c, s)) : null;
    if (who.ride) V.holdDoor(c, s, doorTime(who.ride));
  }
  function stopRide(who) { who.ride = who.drift = null; }
  const _ride = { k: 0, at: null, right: false, pos: new THREE.Vector3(), vel: new THREE.Vector3(), yaw: 0 }, _drifted = new THREE.Vector3();
  /** The fields of the actor on that way; `st.pos` = the real feet before it. False: it has none (now `seatFields`). */
  function rideFields(who, st, dt) {
    const r = who.ride, C = r && V?.cars[r.c];
    if (C) {
      const phase = stepRide(r, dt, C, st.pos, _ride);
      if (phase === 'walk') {
        Object.assign(st, { seat: undefined, ride: undefined, seatDead: false, pos: _ride.pos, vel: _ride.vel, yaw: _ride.yaw, pitch: 0, crouched: false, prone: false, mounted: false, swims: false, ladder: null, onFloor: true });
        return true;
      }
      if (phase === 'seat') {
        seatFields(st, r, V.yaw(r.c), false);
        st.ride = _ride;
        return true;
      }
      who.ride = null;
      if (r.dir < 0) who.drift = driftFrom(r.at, st.pos);
    }
    if (who.drift && !stepDrift(who.drift, dt, st.pos = _drifted.copy(st.pos))) who.drift = null;
    return false;
  }

  // ---------------------------------------------------------------- HUD (hud.js; the names come from other users: text nodes only)
  function flasher(el, cls, ms) {
    let timer = 0;
    return () => {
      el.classList.add(cls);
      clearTimeout(timer);
      timer = setTimeout(() => el.classList.remove(cls), ms);
    };
  }
  const flashHit = flasher(ui.cross, 'hit', 120);
  const flashHurt = flasher(ui.hurt, 'on', 200);

  /** A note under the crosshair: `parts` = pictograms and short texts, `text` = the same in words for a screen reader. */
  const toast = (parts, text) => hud.note(parts, text);
  /** A line of the feed, top left. */
  const feed = (parts, text) => hud.feed(parts, text);
  // the picture of a kill cause: the gun, the car, its fire, the water
  const causeIcon = (w) => (w === W_GRENADE || w === W_GRENADE + 1 ? icon(`gr${w - W_GRENADE}`) : GUNS[w] ? gunIcon(w) : icon(isVgun(w) ? vgun(w).id : w === DROWNED ? 'water' : w === 200 ? 'boom' : 'car'));

  const myRadio = () => [...charges.values()].filter((c) => c.by === myId && !c.end).length;
  const fuseName = (s) => (s ? t('c4.timer', { n: s }) : t('c4.radio'));
  const fuseParts = (s) => (s ? [icon('timer'), String(s)] : [icon('radio')]);

  // The magazine of weapon `w` as text: rounds / full magazine, or the reload. The reserve has no end.
  function magText(w) {
    if (ammo[w] < 0) return '';
    if (reload?.w === w) return t('hud.reloading');
    return `${ammo[w]} / ${E(w).mag}`;
  }

  function showBody() {
    if (mode !== 'play' || !welcomed || !alive) { hud.body(null); return; }
    const v = ctx.view();
    hud.body(v.prone || v.swims ? 'prone' : v.crouched ? 'crouch' : 'stand', hp, armor);
  }

  // The gun in the hand with its magazine; the driver has none.
  function showGun() {
    const w = cur;
    hud.nades(mode === 'play' && welcomed && alive && !ctx.seatState() ? purse.gren : null, nade);
    if (mode !== 'play' || !welcomed || !alive || w < 0 || ctx.seatState()?.s === 0 || inBtr()) { hud.gun(null); return; }
    const S = E(w);
    hud.gun({
      w, n: Math.max(0, ammo[w]), max: S.mag, mode: S.modes.length ? fireMode(w) : '', c4: w === C4, fuse: FUSES[fuse], radio: myRadio(), legs: deployed, rest: mv.mounted && !deployed, device,
      reload: reload?.w === w ? Math.min(1, (clock() - reload.t0) / (reload.end - reload.t0)) : null,
    });
  }

  function showStats() {
    showBody();
    showGun();
    wheel?.redraw();
  }

  // The car of the own seat (hud.js): speed, gear, lamps, handbrake, engine, tyres, seats.
  function showCar(seat) {
    const C = seat && V?.cars[seat.c];
    if (C && !C.kind) hud.car(V.hud(seat.c), seat.s, C.seats, C.lights, seat.c, V.locked(seat.c));
    else hud.car(null);
    if (!C?.kind) { hud.crew(null); hud.sight(null); return; }
    const fires = vguns.mine() === C;
    hud.crew({
      ...V.hud(seat.c), id: seat.c, s: seat.s, ids: C.seats, lights: C.lights, turret: C.turret.yaw, look: ctx.lookYaw() - V.yaw(seat.c), pitch: C.turret.pitch,
      fires, gun: vguns.gun, belts: vguns.belt(C), swims: C.wade > 1.1,
    });
    hud.sight(fires ? { ...vguns.mark, zoom: ctx.sightZoom(), dist: vguns.dist, gun: vguns.gun } : null);
  }

  // on the sheet of the map (key M)
  function showOnline() {
    if (!welcomed) { ui.online.replaceChildren(); return; }
    const n = players.size + (mode === 'play' ? 1 : 0);
    fill(ui.online, [icon('people'), String(n)], plural('hud.players', n));
  }

  function showWeapon() {
    // in a car: the first-person weapon only in the view from the eye, not for the driver
    const seat = ctx.seatState?.();
    const hands = !ctx.boarding?.() && !inBtr() && (!seat || (seat.view === 'fp' && seat.s !== 0));
    const free = hands && !hidden && alive && !throwView?.active;
    c4Hand.visible = free && cur === C4;
    detonator.visible = free && (cur === C4 || detonatorShow > 0);
    if (!fp) return;
    const w = testWeapon >= 0 ? testWeapon : alive && hands && isHeld(cur) ? cur : -1;
    fp.setWeapon(w, ownMods(w));
    fp.setVisible(w >= 0 && !hidden);
    if (w === BAZOOKA) fp.setRound(testWeapon >= 0 || ammo[BAZOOKA] > 0);
  }

  /** The modules of the own weapon `w`. */
  const ownMods = (w) => (w === testWeapon && testMods) || kit.m[w];
  /** The modules of weapon `w` in the hands of another player; undefined for empty hands. */
  const modsOf = (pl, w) => (GUNS[w] ? pl?.mods?.[w] ?? defaultMods(w) : undefined);

  const nameOf = (id) => (id === myId ? myName : players.get(id)?.name) ?? t('hud.player', { id });

  // ---------------------------------------------------------------- remote players
  /** `title` = what he earned in the yard, a second line. */
  function nameSprite(name, title = '') {
    const canvas = document.createElement('canvas');
    canvas.width = 256;
    canvas.height = title ? 104 : 64;
    const g = canvas.getContext('2d');
    g.font = 'bold 36px system-ui, sans-serif';
    g.textAlign = 'center';
    g.textBaseline = 'middle';
    g.lineWidth = 6;
    g.lineJoin = 'round';
    g.strokeStyle = '#000';
    g.fillStyle = '#fff';
    g.strokeText(name, 128, 34, 244);
    g.fillText(name, 128, 34, 244);
    if (title) {
      g.font = '600 26px system-ui, sans-serif';
      g.fillStyle = '#e8b84a';
      g.strokeText(title, 128, 78, 244);
      g.fillText(title, 128, 78, 244);
    }
    const map = new THREE.CanvasTexture(canvas);
    map.colorSpace = THREE.SRGBColorSpace;
    const sprite = new THREE.Sprite(new THREE.SpriteMaterial({ map, depthWrite: false }));
    sprite.scale.set(1.2, 1.2 * canvas.height / 256, 1);
    sprite.visible = false;
    return sprite;
  }

  /** `mods` = the modules of each gun of this player (`m` of `welcome.players`, `joined`, `kit`). */
  function addPlayer(id, name, look = 0, mods = null) {
    const tag = nameSprite(name);
    scene.add(tag);
    const pl = {
      id, name, look, actor: actors.create(look), tag, alive: false, crouched: false, prone: false, device: false, mods, weapon: NO_WEAPON, armored: false,
      ride: null, drift: null, sill: null, track: new Track(), pos: new THREE.Vector3(), vel: new THREE.Vector3(), yaw: 0, pitch: 0, walk: audio.walker(false),
    };
    // the magazine and the action of a remote reload, at the hands
    pl.actor.onEvent = (ev) => audio.foley(pl.actor.weapon, ev, _p.copy(pl.pos).setY(pl.pos.y + 1.3));
    players.set(id, pl);
  }

  function dropTag(pl) {
    scene.remove(pl.tag);
    pl.tag.material.map.dispose();
    pl.tag.material.dispose();
  }
  function setTitle(id, title) {
    const pl = players.get(id);
    if (!pl) return;
    dropTag(pl);
    scene.add(pl.tag = nameSprite(pl.name, title));
  }

  // Away from its ground grid the server has only the height of a mate: the ground of this page, if it is loaded there
  const _gr = new THREE.Vector3();
  function groundY([x, y, z]) {
    for (const up of [1, 4, 12]) {
      const f = fx.floorUnder(_gr.set(x, y + up, z), up + 14);
      if (f > -1e8) return Math.abs(f - y) < 0.3 ? y : f;
    }
    return y;
  }

  /** The player stands at this place (a spawn, a dummy): no walk from the last place. */
  function putPlayer(pl, x, y, z, yaw, vx = 0, vz = 0) {
    stopRide(pl);
    pl.track.reset(x, y, z, yaw, vx, 0, vz);
    pl.pos.set(x, y, z);
    pl.vel.set(vx, 0, vz);
    pl.yaw = yaw;
  }

  function removePlayer(pl) {
    pl.actor.dispose();
    dropTag(pl);
    players.delete(pl.id);
    lastHit.delete(pl.id);
  }

  function setPose(pl, isCrouched, isAlive, weapon, armored, isProne = false, device = false) {
    pl.alive = isAlive;
    // alive again without a `spawn` (joined while the player was dead): a fresh body
    if (isAlive && !pl.actor.alive) pl.actor.respawn();
    pl.crouched = isCrouched;
    pl.prone = isProne;
    pl.device = device;
    if (pl.weapon !== weapon) {
      pl.weapon = weapon;
      pl.actor.setWeapon(weapon, modsOf(pl, weapon));
    }
    if (pl.armored !== armored) {
      pl.armored = armored;
      pl.actor.setArmor(armored);
    }
    if (!isAlive && pl.actor.alive) {
      pl.actor.group.visible = false;       // dead before this client saw the kill: no body
      pl.tag.visible = false;
    }
  }

  // The time line of the other players (remote.js): a snapshot has the server time `t` of its tick and the players
  // whose pose changed; `age` of an entry = how long before the tick the server got this pose (ms).
  const playout = createPlayout();
  function onSnapshot(view) {
    const t = view.getFloat64(1, true), count = view.getUint8(9);
    if (view.byteLength < 10 + 20 * count) return;
    playout.arrive(t, clock());
    for (let i = 0, at = 10; i < count; i++, at += 20) {
      const pl = players.get(view.getUint16(at, true));
      if (!pl) continue;                      // the own id
      // positions as int32 cm (protocol 5: the territory reaches 4 km from the site)
      pl.track.push(
        t - view.getUint8(at + 19) / 1000,
        view.getInt32(at + 2, true) / 100, view.getInt32(at + 6, true) / 100, view.getInt32(at + 10, true) / 100,
        view.getInt16(at + 14, true) / 10000,
      );
      pl.pitch = view.getInt8(at + 16) / 80;
      const flags = view.getUint8(at + 17);
      setPose(pl, (flags & 1) !== 0, (flags & 2) !== 0, view.getUint8(at + 18), (flags & 4) !== 0, (flags & 16) !== 0, (flags & 32) !== 0);
      // b3: leans out of the window of a car (the window goes down)
      const lean = (flags & 8) !== 0;
      pl.swims = (flags & 64) !== 0;
      // on foot b3 is the look round a corner, and b7 with it its side (net.js sendState)
      const right = (flags & 128) !== 0;
      pl.peek = lean && !pl.seat ? (right ? 1 : -1) : 0;
      pl.mounted = right && !pl.peek;
      if (lean !== !!pl.lean) {
        pl.lean = lean;
        if (pl.seat && V.seatPane(pl.seat.s) >= 0) V.lowerWindow(pl.seat.c, V.seatPane(pl.seat.s), lean);
      }
    }
  }

  // The cars that changed (binary type 7): [7][t f64][count u8], then 36 B each: [c][age ms][the 34 body bytes].
  function onCars(view) {
    if (!V) return;
    const t = view.getFloat64(1, true), count = view.getUint8(9);
    if (view.byteLength < 10 + 36 * count) return;
    playout.arrive(t, clock());
    for (let i = 0, at = 10; i < count; i++, at += 36) {
      const c = view.getUint8(at);
      if (V.isMine(c)) continue;
      V.applyRemote(c, t - view.getUint8(at + 1) / 1000, view, at + 2);
    }
  }

  const _st = { pos: null, yaw: 0, pitch: 0, crouched: false, prone: false, mounted: false, sill: undefined, swims: false, ladder: null, vel: null, onFloor: true, thrown: undefined };

  /** The own player does something with the body (actors.js ACTS): his shadow does it, and the others see it. */
  function act(name) {
    if (mode !== 'play' || !alive) return;
    if (shade) doAct(shade, name);
    net.send({ t: 'act', a: ACTS.indexOf(name) });
  }

  // Player `pl` flies out of a car from `at` (vehicles.throwPoint). The actor goes there at once: a `kill` of the same
  // crash makes a ragdoll of it, outside the car and with its velocity.
  function throwPlayer(pl, at) {
    pl.seat = null;
    stopRide(pl);
    pl.track.reset(at.x, at.feet, at.z, pl.yaw, at.v.x, at.v.y, at.v.z);
    pl.pos.set(at.x, at.feet, at.z);
    pl.vel.copy(at.v);
    const dir = new THREE.Vector3(at.v.x, 0, at.v.z);
    if (dir.lengthSq() < 0.01) dir.set(-Math.sin(pl.yaw), 0, -Math.cos(pl.yaw));
    dir.normalize();
    pl.thrown = { axis: new THREE.Vector3(dir.z, 0, -dir.x), yaw: Math.atan2(-dir.x, -dir.z), k: 1, h: 1.45, rest: 0, age: 0, down: false, up: 0 };
    Object.assign(_st, { pos: pl.pos, yaw: pl.thrown.yaw, swims: false, ladder: null, prone: false, pitch: pl.pitch, crouched: pl.crouched, vel: pl.vel, onFloor: false, seat: undefined, ride: undefined, thrown: pl.thrown });
    pl.actor.update(0.001, _st);
  }
  // The body flies head first, face down, slides on its belly, and gets up when it lay still for 0.6 s.
  function moveThrownPlayer(pl, dt, onFloor) {
    const T = pl.thrown;
    if (!T) return undefined;
    T.age += dt;
    T.rest = pl.vel.lengthSq() < 0.49 ? T.rest + dt : 0;
    if ((onFloor && T.age > 0.15) || T.age > 7) T.down = true;
    T.h += ((T.down ? 0.2 : 0.9) - T.h) * (1 - Math.exp(-8 * dt));
    if (T.down) T.k = Math.max(0, T.k - dt / 0.25);
    if (T.down && (T.rest > 0.6 || T.age > 7)) T.up += dt;
    _st.prone = T.down && !T.up;
    _st.yaw = T.yaw + Math.min(1, T.up) * wrapAngle(pl.yaw - T.yaw);
    if (T.up >= 1) pl.thrown = null;
    return T.k > 0 ? T : undefined;
  }
  const wrapAngle = (a) => a - 2 * Math.PI * Math.round(a / (2 * Math.PI));

  // Does another player stand on something? The speed up or down alone does not tell a stair from a jump.
  function onGround(pl, dt) {
    const vy = pl.vel.y;
    pl.level = Math.abs(vy) < 0.5 ? (pl.level ?? 0) + dt : 0;
    if (!pl.air && pl.level) return true;
    if (pl.level > 0.3) pl.air = false;      // on something that the ray does not know: a car, a thing of the yard
    else {
      _ray.origin.copy(pl.pos).y += 0.4;
      _ray.direction.set(0, -1, 0);
      pl.air = world.rayDistance(_ray, 1) > (vy > 1 ? 0.52 : 0.75);
    }
    return !pl.air;
  }
  // How high over his feet the sill is on which another player has his gun: the window before him, found once.
  function sillOf(pl) {
    if (!pl.mounted) {
      pl.sill = null;
      return undefined;
    }
    if (!pl.sill || Math.hypot(pl.sill.x - pl.pos.x, pl.sill.z - pl.pos.z) > 0.1) {
      const w = ctx.windowAt(pl.pos, pl.yaw);
      pl.sill = { x: pl.pos.x, z: pl.pos.z, h: w ? w.sill - pl.pos.y : undefined };
    }
    return pl.sill.h;
  }
  function movePlayers(now, dt) {
    if (!players.size) return;
    actors.beginFrame(camera);
    const rt = playout.time(now, dt);
    for (const pl of players.values()) {
      if (!pl.alive) {
        // dead in a car: the body stays in the seat until the server frees it (`seat` with `eject`)
        if (pl.seat && seatFields(_st, { ...pl.seat, lean: pl.lean }, pl.yaw, true)) {
          pl.actor.group.visible = true;
          _st.pitch = pl.pitch;
          pl.actor.update(dt, _st);
          continue;
        }
        // a ragdoll
        if (!pl.actor.alive) pl.actor.update(dt, null);
        continue;
      }
      if (pl.track.s.length) {
        pl.yaw = pl.track.sample(rt, pl.pos, _c);
        // one pose: the velocity that came with it (a dummy); else the velocity of the way, smoothed
        if (pl.track.s.length < 2) pl.vel.copy(_c);
        else pl.vel.lerp(_c, 1 - Math.exp(-12 * dt));
      }
      _st.pos = pl.pos;
      _st.yaw = pl.yaw;
      _st.pitch = pl.pitch;
      _st.crouched = pl.crouched;
      _st.prone = pl.prone;
      _st.mounted = !!pl.mounted;
      _st.peek = pl.peek ?? 0;
      _st.swims = !!pl.swims;
      const l = pl.seat || pl.swims ? null : ctx.ladderAt(pl.pos);
      _st.ladder = l && ladderField(_stLadder, l, pl.pos);
      _st.vel = pl.vel;
      _st.onFloor = !!l || onGround(pl, dt);
      _st.thrown = moveThrownPlayer(pl, dt, _st.onFloor);
      _st.sill = sillOf(pl);
      if (!rideFields(pl, _st, dt) && seatFields(_st, pl.seat && { ...pl.seat, lean: pl.lean }, pl.yaw, false)) pl.pos.copy(_st.pos);
      pl.actor.update(dt, _st);
      pl.actor.updateWounds();
      pl.walk(pl.pos, dt, pl.crouched || pl.prone);
      // in the closed hull of a BTR nobody sees him from afar
      const hull = pl.seat && V.cars[pl.seat.c]?.kind ? V.cars[pl.seat.c] : null;
      if (hull && hull !== inBtr() && hull.pos.distanceToSquared(camera.position) > 144) pl.actor.group.visible = false;
      pl.tag.visible = pl.actor.group.visible && !hull;
      if (pl.tag.visible) pl.actor.tagPos(pl.tag.position);
    }
  }

  // ---------------------------------------------------------------- items
  // The vest (the only item: each player has all weapons), real size, on its back on the floor.
  function addItem(it) {
    const mesh = new THREE.Group();
    const model = actors.vestItem() ?? new THREE.Group();
    mesh.add(model);
    mesh.position.fromArray(it.p);
    mesh.rotation.y = it.id * 2.39996;
    mesh.updateMatrixWorld(true);
    model.position.y = it.p[1] - new THREE.Box3().setFromObject(model).min.y + 0.002;
    mesh.traverse((o) => {
      if (o.isMesh) {
        o.castShadow = castShadows;
        o.receiveShadow = true;
      }
    });
    scene.add(mesh);
    ctx.lods.add(mesh);
    items.set(it.id, { id: it.id, k: it.k, p: it.p, mesh, asked: 0 });
  }

  function removeItem(id) {
    const it = items.get(id);
    if (!it) return;
    scene.remove(it.mesh);
    items.delete(id);
  }

  function pickNear(now) {
    if (armor >= 100) return;      // same rule as the server
    const f = ctx.feet();
    for (const it of items.values()) {
      const dx = f.x - it.p[0], dz = f.z - it.p[2];
      if (dx * dx + dz * dz >= 0.64 || Math.abs(f.y - it.p[1]) >= 1.2 || now - it.asked <= 0.5) continue;
      it.asked = now;
      net.send({ t: 'pick', id: it.id });
      act('Take');
    }
  }

  // ---------------------------------------------------------------- shots
  // A door leaf that stands: not hidden (distance) and not inside a wall hole.
  const doorStands = (h) => h.object.userData.door.node.visible && world.sdf(h.point.x, h.point.y, h.point.z) > 0;

  // The first wall or door leaf on the ray, not more than `range` away; holes let it pass. Glass is glass.js.
  // { dist, point, normal (against the ray), surface (fx.js name, null = nothing in reach), door }
  const _tri = { tri: null };
  // `cars` = false: the cars do not stop the ray (the bullets trace them by themselves: panes, panels)
  function reachInfo(o, d, range, cars = true) {
    _ray.origin.copy(o);
    _ray.direction.copy(d);
    const info = { dist: 0, point: new THREE.Vector3(), normal: new THREE.Vector3(), surface: null, door: null };
    info.dist = world.rayDistance(_ray, range, info.normal, _tri);
    if (_tri.tri) info.surface = _tri.tri.surface ?? 'plaster';
    info.thing = _tri.tri?.k16thing ?? null;
    rc.set(o, d);
    rc.far = info.dist;
    // the wire mesh of a gate does not stop a shot; the leaves of the water tower are steel
    const door = rc.intersectObjects(ctx.doorsOn(o, d, info.dist), false).find((h) => h.object.userData.pane === undefined && !h.object.material.userData.seeThrough && doorStands(h));
    if (door) {
      info.dist = door.distance;
      info.door = door.object.userData.door;
      info.thing = info.door.thing ?? null;
      info.surface = /^k16_(wt_|drip|galvanized|dt_st_metal)/.test(door.object.material.name) ? 'metal' : 'wood';
      info.normal.copy(door.face.normal).transformDirection(door.object.matrixWorld);
      if (info.normal.dot(d) > 0) info.normal.negate();
    }
    // the counter and the crates of a dealer
    const tent = ctx.shops?.ray(o, d, info.dist);
    if (tent) Object.assign(info, { dist: tent.dist, door: null, thing: null, surface: tent.surface, normal: tent.normal });
    // the first solid part of a car (body or wheel): steel
    if (cars && V) {
      const hits = V.ray(o, d, info.dist);
      const solid = hits.length && hits[hits.length - 1].kind !== 'pane' ? hits[hits.length - 1] : null;
      if (solid && solid.t < info.dist) {
        info.dist = solid.t;
        info.door = info.thing = null;
        info.surface = 'metal';
        info.normal.copy(solid.normal);
        info.car = solid;
        info.carNode = V.cars[solid.c].group;
      }
    }
    info.point.copy(o).addScaledVector(d, info.dist);
    return info;
  }

  // The surface under the point `p` of a ricochet or a glance that another client reported (normal `n`).
  function surfaceAt(p, n) {
    const info = reachInfo(_sa.copy(p).addScaledVector(n, 0.1), _sd.copy(n).negate(), 0.3);
    return info.surface ? info : { point: p, normal: n, surface: 'plaster', door: null };
  }

  // Distance to the first wall, door leaf or glass pane on the ray (rockets).
  function reach(o, d, range) {
    const dist = reachInfo(o, d, range).dist;
    const pane = glass.firstPane(o, d, dist), town = ctx.detail?.rayParts(o, d, dist).find((x) => x.kind === 'g');
    return Math.min(dist, pane?.t ?? Infinity, town?.dist ?? Infinity);
  }

  // Nearest living remote player or zombie on the ray within `far`, not one in vehicle `skip`: { pl or z, h: { dist, part, point } } or null.
  function firstLiving(o, d, far, skip = -1) {
    _ray.origin.copy(o);
    _ray.direction.copy(d);
    let best = null;
    for (const pl of players.values()) {
      if (!pl.alive || !pl.actor.alive || (skip >= 0 && pl.seat?.c === skip)) continue;
      const h = pl.actor.raycast(_ray, best ? best.h.dist : far);
      if (h) best = { pl, h };
    }
    return Z.raycast(_ray, best ? best.h.dist : far) ?? best;
  }

  /**
   * Everything a bullet meets: walls/doors, the player it hits, the glass, the lamps and the meters it breaks before
   * that. A meter is 2 cm behind the front of the panel body that stops the bullet. `skip` = the vehicle whose gun fired.
   */
  function traceShot(o, d, range, skip = -1) {
    const info = reachInfo(o, d, range, false);
    const target = firstLiving(o, d, info.dist, skip);
    let dist = target ? target.h.dist : info.dist;
    // the cars on the way: their panes, and the first panel or wheel (`stop`: the bullet ends or goes through there)
    const car = V ? V.ray(o, d, dist, skip) : [];
    const last = car[car.length - 1];
    const stop = last && last.kind !== 'pane' ? last.t : Infinity;
    const before = (x) => o.distanceTo(x.point) <= stop;
    const panes = glass.rayPanes(o, d, Math.min(dist, stop)).filter(before);
    const lamps = ctx.lights.rayLamps(o, d, Math.min(dist, stop)).filter(before);
    const meters = ctx.lights.rayMeters(o, d, Math.min(range, dist + 0.15, stop)).filter(before);
    const town = (ctx.detail?.rayParts(o, d, Math.min(dist, stop)) ?? []).filter(before);
    return { info, target, dist, panes, lamps, meters, town, car, carStop: stop };
  }

  // ---------------------------------------------------------------- bullets in flight
  // A bullet starts at the eye and flies with gravity and drag (ballistics.js). The own client traces each step of
  // its own bullets against walls, doors, glass and the other players, and reports the end (`land`). The bullets of
  // the others fly here only for the look and the flyby sound; their `rico` and `land` events show the ricochets and the
  // hit.
  function streak() {
    let line = streaks.find((t) => !t.userData.used);
    if (!line) {
      line = new THREE.Line(new THREE.BufferGeometry().setAttribute('position', new THREE.BufferAttribute(new Float32Array(6), 3)), tracerMat);
      line.frustumCulled = false;
      line.visible = false;
      scene.add(line);
      streaks.push(line);
    }
    line.userData.used = true;
    line.userData.until = 0;
    return line;
  }

  /** `mods` = the modules of the gun at the shot; `skip` = the vehicle whose gun fired (−1 = none). */
  function addBullet(own, s, id, w, o, d, from, mods, skip = -1) {
    const e = isVgun(w) ? roundOf(w, s) : effective(w, mods);
    const b = {
      own, s, id, w, skip, o: o.clone(), p: o.clone(), prev: new THREE.Vector3(), v: d.clone().normalize().multiplyScalar(e.v0), k: e.k, e,
      t: 0, flown: 0, rico: 0, leg: 0, g: [], l: [], m: [], th: [], tr: [], town: { g: [], l: [] }, cg: [], cp: [],
      line: streak(), whizzed: false, from, stopped: false,
    };
    b.line.material = e.tracer ? brightMat : tracerMat;
    bullets.push(b);
    return b;
  }

  // `show` = the bullet ends in sight: its last streak stays for two frames (a near hit has no other streak).
  function dropBullet(b, show = false) {
    const i = bullets.indexOf(b);
    if (i >= 0) bullets.splice(i, 1);
    if (show && !b.stopped) {
      drawStreak(b);
      b.line.userData.until = clock() + 0.03;
    } else {
      b.line.visible = false;
      b.line.userData.used = false;
    }
  }

  // The streak: from the muzzle on the first frame, then the last STREAK metres of the path.
  function drawStreak(b) {
    const pos = b.line.geometry.attributes.position;
    if (b.from) {
      pos.setXYZ(0, b.from.x, b.from.y, b.from.z);
      b.from = null;
    } else {
      _a.copy(b.v).normalize().multiplyScalar(-Math.min(b.e.tracer ? TRACER_STREAK : STREAK, b.flown - b.leg)).add(b.p);
      pos.setXYZ(0, _a.x, _a.y, _a.z);
    }
    pos.setXYZ(1, b.p.x, b.p.y, b.p.z);
    pos.needsUpdate = true;
    b.line.visible = true;
  }

  /**
   * Moves a bullet for `dt`. Own bullets: the glass on the step breaks at once; returns { tr, at, d } when the bullet
   * hits a player, a wall or a door on this step (`at`, `d` = start and direction of the step), { tr: null, at, d } at
   * the end of the range or of the flight time, else null. Remote bullets return null.
   */
  const _scratch = [];      // the bullets of a frame (the list changes while they fly)
  function advance(b, dt) {
    const prev = b.prev.copy(b.p);
    stepBullet(b.p, b.v, b.k, dt);
    b.t += dt;
    const d = _seg.subVectors(b.p, prev);
    let len = d.length();
    d.divideScalar(len || 1);
    const { range } = b.e;
    let end = b.t >= (b.e.flight ?? MAX_FLIGHT);
    if (b.flown + len >= range) {
      len = Math.max(0, range - b.flown);
      b.p.copy(prev).addScaledVector(d, len);
      end = true;
    }
    if (!b.own) {
      // stop the streak at a wall; the `land` event follows
      _ray.set(prev, d);
      const wall = world.rayDistance(_ray, len);
      if (wall < len) {
        b.p.copy(prev).addScaledVector(d, wall);
        len = wall;
        end = true;
      }
      b.stopped = end;
      passEar(b, prev, d, len);
      b.flown += len;
      return null;
    }
    const tr = traceShot(prev, d, len, b.skip);
    const stops = !!(tr.target || tr.info.surface);
    if (b.rico) passEar(b, prev, d, stops ? tr.dist : len);      // the own bullet is heard after a ricochet only
    for (const x of tr.panes) {
      if (b.g.length >= 8) break;
      glass.breakPane(x.i, x.point, d, 1, prev);
      glassSound(x.point);
      b.g.push(x.i);
    }
    for (const x of tr.lamps) {
      if (b.l.length >= 4) break;       // as the server (MAX_LAMPS_SHOT)
      ctx.lights.breakLamp(x.i, d);
      b.l.push(x.i);
    }
    for (const x of tr.meters) {
      if (b.m.length >= 2) break;       // as the server (MAX_METERS_SHOT)
      ctx.lights.breakMeter(x.i, d);
      b.m.push(x.i);
    }
    // the panes and lamps of the detailed houses
    for (const x of tr.town) {
      const list = b.town[x.kind];
      if (list.length >= 8) continue;
      ctx.detail.breakParts({ [x.kind]: [x.i] }, d);
      list.push(x.i);
    }
    // the fences: a bullet flies through wire, mesh and rails, and wears them; the other ones stop it (landOwn)
    ctx.things.thru(prev, d, Math.min(tr.dist, tr.carStop), b.th);
    ctx.treeFall.thru(prev, d, Math.min(tr.dist, tr.carStop, len), b.e.dmg, b.tr);
    // the cars: the panes break, a panel lets the bullet through (slower), a wheel or the engine or the tank stops it
    for (const h of tr.car) {
      if (h.kind !== 'pane' || h.t > tr.dist) continue;
      const key = h.c * 8 + h.pane;
      if (b.cg.length < MAX_CAR_PANES && !b.cg.includes(key)) b.cg.push(key);
      V.breakPane(h.c, h.pane, h.point, d);
      if (h.pane !== 0) glassSound(h.point);
    }
    const ch = tr.carStop < tr.dist ? tr.car[tr.car.length - 1] : null;
    if (ch) {
      b.flown += ch.t;
      const hull = V.cars[ch.c];
      if (hull.K.armour && ch.kind === 'body') {      // no bullet goes through the armour: it glances off or stops
        if (glance(b, d, { point: ch.point, normal: ch.normal, surface: 'metal', door: hull })) {
          b.from ??= prev;
          audio.armorHit(ch.point);
          return null;
        }
        audio.armorHit(ch.point);
        fx.sparks(ch.point, _a.copy(d).reflect(ch.normal), 8, [4, 12], 0.022);
      }
      fx.impact(ch.point, ch.normal, 'metal', d, hull.group);
      if (!hull.K.armour) audio.impact('metal', ch.point);
      if (b.w === VGUNS[0].w) vguns.strike({ point: ch.point, normal: ch.normal, surface: 'metal' }, d);
      const speed = b.v.length(), keep = b.e.keep;
      if (!hull.K.armour && ch.kind === 'body' && ch.part === 0 && b.cp.length < MAX_CAR_PANELS && speed * keep >= 80) {
        b.cp.push(ch.c);
        // the shell is a closed surface: a panel has an outer and an inner wall; the bullet goes on behind both
        _a.copy(ch.point).addScaledVector(d, 0.005);
        const exit = V.ray(_a, d, 0.25).find((h) => h.c === ch.c && h.kind === 'body');
        b.p.copy(exit ? exit.point : ch.point).addScaledVector(d, 0.02);
        b.v.multiplyScalar(keep);
        b.from ??= prev;
        return null;
      }
      b.p.copy(ch.point);
      return { tr, at: prev, d: d.clone(), car: { c: ch.c, part: ch.part } };
    }
    if (stops) {
      b.p.copy(prev).addScaledVector(d, tr.dist);
      b.flown += tr.dist;
      // a player never deflects a bullet; the glass, lamps and meters of this step broke already
      if (!tr.target && glance(b, d, tr.info)) {
        b.from ??= prev;      // the streak of this frame ends at the ricochet
        return null;
      }
      return { tr, at: prev, d: d.clone() };
    }
    b.flown += len;
    return end ? { tr: null, at: prev, d: d.clone() } : null;
  }

  // The step from `prev` along `d` (`len` m) passes the ears: the crack and the whiz, once per leg.
  function passEar(b, prev, d, len) {
    if (b.whizzed || _c.subVectors(camera.position, prev).dot(d) > len) return;
    b.whizzed = true;
    audio.flyby(prev, d, len, b.v.length(), b.o, b.rico ? 1 : 8);
  }

  // Sparks, scrape, light and the whine of a ricochet at `p` on `surface` (normal `n`); the bullet flies on along `out`.
  function ricochetFx(p, n, surface, out, doorNode = null) {
    if (fx.ricochet(p, n, surface, out, doorNode)) ctx.lights.flash('rico', p);
    audio.ricochet(surface, p, out);
  }

  /**
   * An own bullet along `d` meets the surface `info` (reachInfo): it glances off (bulletRicochet) or stops. On a
   * ricochet the bullet flies on from the surface, the server and the others get `rico`, and true is returned.
   */
  function glance(b, d, info) {
    if (b.rico >= MAX_RICOCHETS) return false;
    const speed = b.v.length();
    if (speed < MIN_RICOCHET_SPEED) return false;
    const keep = bulletRicochet(d, info.normal, info.surface, Math.random, _out);
    if (!keep) return false;
    b.rico++;
    b.p.copy(info.point).addScaledVector(info.normal, 0.01);
    b.v.copy(_out).multiplyScalar(speed * keep);
    b.k *= RICOCHET_DRAG;
    b.o.copy(b.p);
    b.leg = b.flown;
    b.whizzed = false;
    net.send({ t: 'rico', s: b.s, p: point(b.p), d: unit(_out), n: unit(info.normal), v: Math.round(speed * keep) });
    ricochetFx(b.p, info.normal, info.surface, _out, info.door?.node ?? info.door?.group);
    return true;
  }

  /** Tells the server which panes `g` and lamps `l` of the detailed houses the own player broke. */
  function sendBroken({ g, l }) {
    if (g.length || l.length) net.send({ t: 'tbreak', g, l });
  }

  // The end of an own bullet: tell the server, then show the hit.
  function landOwn(b, res, send = true) {
    const target = res.car ? null : res.tr?.target, hit = target?.pl?.id ?? null;
    const z = target?.z ? Z.shot(target.z, target.h, res.d, GUNS[b.w].id) : null;
    if (send) {
      const ev = { t: 'land', s: b.s, p: point(b.p), hit, g: b.g, l: b.l, m: b.m };
      if (res.car) { ev.car = res.car.c; ev.part = res.car.part; }
      if (b.cp.length) ev.cp = b.cp;
      if (b.cg.length) ev.cg = b.cg;
      if (z) ev.z = z;
      const thing = res.car || target ? null : res.tr?.info.thing, hp = thing ? ctx.things.strength(thing) : 0;
      if (hp && !b.th.some(([i]) => i === thing.id)) b.th.push([thing.id, hp]);
      if (b.th.length) ev.th = b.th.slice(-3);      // as the server
      if (b.tr.length) ev.tr = b.tr.slice(0, 3);
      net.send(ev);
      sendBroken(b.town);
    }
    dropBullet(b, true);
    // a car stopped it: the impact showed in `advance`
    if (!res.car && !z) shotLand(res.at, res.d, b.p, b.w, hit, null, res.tr);
    return hit;
  }

  function moveBullets(dt) {
    const now = clock();
    for (const line of streaks) {
      if (line.userData.until && now > line.userData.until) {
        line.visible = false;
        line.userData.used = false;
        line.userData.until = 0;
      }
    }
    if (dt <= 0) return;
    _scratch.length = 0;
    for (const b of bullets) _scratch.push(b);
    for (const b of _scratch) {
      if (b.own) {
        const res = advance(b, dt);
        if (res) landOwn(b, res);
        else drawStreak(b);
        if (b.skip >= 0 && b.e.tracer) vguns.glow(b);
      } else if (b.t >= (b.e.flight ?? MAX_FLIGHT)) dropBullet(b);
      else if (b.stopped) {
        b.t += dt;
        b.line.visible = false;
      } else {
        advance(b, dt);
        drawStreak(b);
        if (b.skip >= 0 && b.e.tracer) vguns.glow(b);
      }
    }
  }

  /** The factors of the own stance: on the bipod, on a window sill, lying, or upright. */
  const lying = () => (deployed ? BIPOD : mv.mounted ? REST : mv.prone ? PRONE : STAND);

  // The gun that lies on a sill: each one that fires bullets (not the RPG-7: its back blast needs room; not C4).
  function restGun() {
    const w = testWeapon >= 0 ? testWeapon : mode === 'play' && alive ? cur : -1;
    return !hidden && isHeld(w) && isBullet(w) ? w : -1;
  }
  /**
   * The own body or the barrel goes through the pane of window `win` (windows.js) at `at` along `dir`: a whole one
   * breaks (the server tells the others), of a broken one the last shards fall.
   */
  function smash(win, at, dir) {
    if (win.town) {
      if (ctx.detail.isBroken(win.i)) return;
      ctx.detail.breakParts({ g: [win.i] }, dir);
      sendBroken({ g: [win.i], l: [] });
      return;
    }
    if (glass.isBroken(win.i)) {
      if (glass.knockOut(win.i)) audio.play('glass_shards', at);
      return;
    }
    glass.breakPane(win.i, at, dir, 1, null, false, true);
    glassSound(at);
    net.send({ t: 'smash', g: [win.i] });
  }

  // Direction of an own shot: the view, the spread of the stance and the movement, the breath sway in the sights;
  // a bullet is raised by the zero angle of its sights. `exact` = no spread and no sway (k16.test.shoot).
  function aimDir(out, w, exact) {
    camera.updateMatrixWorld();
    out.set(0, 0, -1).transformDirection(camera.matrixWorld);
    _right.setFromMatrixColumn(camera.matrixWorld, 0).normalize();
    _up.setFromMatrixColumn(camera.matrixWorld, 1).normalize();
    if (!exact) {
      const W = E(w), L = lying();
      const m = (mv.crouched ? 0.7 : 1) * (mv.onFloor ? 1 : 2.5) * (1 + Math.min(mv.speed / 3, 2) * (adsE > 0.5 ? 3 : 1));
      const spread = THREE.MathUtils.lerp(W.hip * L.hip, W.ads * L.ads, adsE) * m + heat * (adsE > 0.5 ? 1 : 0.5);
      const r = spread * Math.sqrt(Math.random()), phi = TWO_PI * Math.random();
      out.addScaledVector(_right, r * Math.cos(phi)).addScaledVector(_up, r * Math.sin(phi));
      const off = fp?.aimOff;
      if (off) out.addScaledVector(_up, off.pitch).addScaledVector(_right, -off.yaw);
      out.normalize();
    }
    if (isBullet(w)) out.applyAxisAngle(_right, effective(w, ownMods(w)).angle);
    return out;
  }

  // The view climbs with each shot; most of the climb returns by itself unless the player pulls down.
  function recoil(w) {
    const W = E(w), L = lying();
    const mult = (adsE < 0.5 ? 1.25 : 1) * (mv.crouched ? 0.8 : 1) * L.kick;
    const kp = W.kick[0] * mult;
    ctx.turn(-(W.kick[2] + (Math.random() * 2 - 1) * W.kick[1]) * mult, kp);
    debt += 0.7 * kp;
    since = 0;
    recoverDelay = W.auto ? Math.max(RECOVER_DELAY, 1.5 * W.cd) : RECOVER_DELAY;
    heat = Math.min(HEAT_MAX, heat + W.heat * L.heat);
  }

  // The rules of a seat in a car (server: on_fire, on_plant): the driver does not shoot, the drone view does not
  // shoot, the RPG-7 only out of the window, no C4 from a car. A toast says why; true = the shot is allowed.
  function seatAllows(seat) {
    if (!seat) return true;
    if (seat.s === 0) return false;
    if (seat.view === 'drone') { toast([icon('cam'), icon('fire', 'ban')], t('car.droneFire')); return false; }
    if (cur === BAZOOKA && !seat.lean) { toast([gunIcon(BAZOOKA), icon('lean')], t('car.rpg')); return false; }
    if (cur === C4) { toast([icon('car'), icon('c4', 'ban')], t('car.noC4')); return false; }
    return true;
  }

  function tryFire(now) {
    if (throwView?.active) { burst = 0; return; }
    if (mode !== 'play' || !alive || !active || hidden || cur < 0 || reload || activeWheel?.open || ctx.thrown() || ctx.boarding()) { burst = 0; return; }
    const seat = ctx.seatState();
    if (!seatAllows(seat)) {
      firing = false;
      burst = 0;
      return;
    }
    if (ammo[cur] <= 0) {
      burst = 0;
      startReload(cur);
      return;
    }
    const e = E(cur);
    if (now - lastFire[cur] < e.cd) return;
    flushKit();
    if (cur === C4) {
      plant(now);
      return;
    }
    lastFire[cur] = now;
    ammo[cur]--;
    if (burst > 0) burst--;
    kick = 0.05;
    ctx.shotOrigin(_o);
    aimDir(_d, cur, false);
    if (seat && seat.view === 'tp') {
      // the view from behind the car: the shot goes from the eye of the seat to the point under the crosshair
      _a.copy(camera.position);
      const far = Math.min(reachInfo(_a, _d, 300, false).dist, V.ray(_a, _d, 300, seat.c).find((h) => h.kind !== 'pane')?.t ?? 300);
      _d.copy(_a.addScaledVector(_d, far)).sub(_o).normalize();
    }
    audio.shot(cur, null, e.quiet);
    fp?.fire();
    if (cur === BAZOOKA) net.send({ t: 'fire', w: cur, o: point(_o), d: unit(_d) });
    else {
      const from = seat && seat.view !== 'fp' ? _o.clone() : fp?.muzzleWorld(new THREE.Vector3()) ?? camera.localToWorld(new THREE.Vector3(0.22, -0.18, -0.8));
      const b = addBullet(true, ++shotSeq, myId, cur, _o, _d, from, kit.m[cur]);
      net.send({ t: 'fire', w: cur, o: point(_o), d: unit(_d), s: b.s });
      if (!e.quiet) muzzleLight(cur, from, _d, _o);
    }
    recoil(cur);
    if (ammo[cur] === 0) startReload(cur);      // the magazine is empty: a new one at once
    showStats();
  }

  // ---------------------------------------------------------------- magazines
  // A reload takes `reload` s (arsenal.js); the server fills its count a little earlier (RELOAD_SLACK) and refuses a
  // shot of weapon w until then. A change of the weapon stops the reload; the magazine keeps its rounds.
  function startReload(w) {
    if (throwView?.active) return;
    if (mode !== 'play' || !alive || w < 0 || reload || ammo[w] < 0 || ammo[w] >= E(w).mag) return;
    const now = clock(), dur = E(w).reload;
    burst = 0;
    flushKit();
    reload = { w, t0: now, end: now + dur };
    net.send({ t: 'reload', w });
    if (w === C4) audio.play('weapon_pickup');      // a new charge out of the bag
    else {
      // the clip of the weapon gives the sounds of the magazine (clipEvent); the shadow body does the same
      fp?.reload(ammo[w] === 0, dur);
      shade?.reloadAnim(ammo[w] === 0, dur);
    }
    showStats();
  }

  function endReload(now) {
    if (!reload || now < reload.end) return;
    ammo[reload.w] = E(reload.w).mag;
    if (reload.w === C4) audio.play('weapon_switch');
    if (reload.w === BAZOOKA) fp?.setRound(true);
    reload = null;
    showStats();
  }

  // 0 at rest .. 1 in the middle of a reload of C4: a new charge comes out of the bag.
  function reloadDip(now) {
    if (!reload) return 0;
    const k = Math.min(1, (now - reload.t0) / (reload.end - reload.t0));
    return Math.sin(Math.PI * Math.min(1, k * 1.15));
  }

  // The light of a muzzle flash: a little in front of the muzzle `from`; it shines also in the room of the eye `o`.
  function muzzleLight(w, from, d, o) {
    ctx.lights.flash(GUNS[w].id, _p.copy(from).addScaledVector(d, 0.25), [o]);
  }

  /** A bullet of another player leaves the muzzle. */
  function shotStart(o, d, w, shooter, s) {
    const pl = players.get(shooter);
    let from = null;
    if (isVgun(w)) {      // the crew of a BTR
      const C = pl?.seat && V?.cars[pl.seat.c];
      if (C?.kind) vguns.shot(C, w - VGUNS[0].w, o.clone(), d.clone());
      audio.shot(w, o);
      addBullet(false, s, shooter, w, o, d, null, undefined, pl?.seat?.c ?? -1);
      return;
    }
    if (!GUNS[w]) return;
    if (pl?.alive && pl.actor.weapon) {
      pl.actor.fireAnim(GUNS[w].id);
      from = pl.actor.muzzleWorld(new THREE.Vector3());
    }
    const mods = modsOf(pl, w), { quiet } = effective(w, mods);
    audio.shot(w, o, quiet);      // heard far away: audio.js blends the recordings by the distance
    if (!isBullet(w)) return;
    addBullet(false, s, shooter, w, o, d, from, mods);
    if (!quiet) muzzleLight(w, from ?? o, d, o);
  }

  /**
   * The end of a bullet: broken glass (`g`: panes to break here; the own bullets broke theirs in flight), a wound
   * with blood and a flinch, or a bullet hole with dust. `o`, `d` = a point before the end and the direction there;
   * `tr` = the trace of an own bullet.
   */
  function shotLand(o, d, p, w, hit, g, tr = null) {
    const wid = GUNS[w]?.id ?? (isVgun(w) ? vgun(w).wid : 'pm');
    o = o.clone();
    d = d.clone().normalize();
    p = p.clone();
    const len = o.distanceTo(p);
    // glass on the way
    if (g?.length) {
      const along = glass.rayPanes(o, d, len + 0.5);
      for (const i of g) {
        const at = along.find((x) => x.i === i)?.point ?? null;
        glass.breakPane(i, at, d, 1, o);
        glassSound(at ?? p);
      }
    }
    // a player
    const victim = hit != null ? players.get(hit) : null;
    if (victim) {
      hitPlayer(victim, o, d, p, wid, tr?.target?.h);
      return;
    }
    if (hit === myId) return;           // the own body: `hurt` shows it
    // in the water: the splash where the bullet went in, not the bottom
    const deep = ctx.waterOver(p.x, p.z, p.y);
    if (deep > 0.1) {
      _a.copy(p).addScaledVector(d, -Math.min(len, deep / Math.max(0.05, -d.y)));
      audio.play('bullet_water', _a.setY(p.y + deep));
    }
    // the surface: the path bends, so look only along its last metre
    const near = Math.min(len, 1);
    const info = tr ? tr.info : reachInfo(_a.copy(p).addScaledVector(d, -near), d, near + 0.05);
    if (!info.surface || info.point.distanceTo(p) > 0.1) return;
    fx.impact(info.point, info.normal, info.surface, d, info.door?.node ?? info.carNode);
    if (deep > 0.1) return;
    if (w === VGUNS[0].w) vguns.strike(info, d);
    else if (info.car && V.cars[info.car.c].K.armour) audio.armorHit(info.point);
    else audio.impact(info.surface, info.point);
  }

  function glassSound(at) {
    audio.impact('glass', at);
    audio.play('glass_break', at);
    audio.play('glass_shards', at, 1, 0.25);
  }

  function hitPlayer(pl, o, d, p, wid, h) {
    const actor = pl.actor;
    if (!actor.alive) return;
    _ray.origin.copy(o);
    _ray.direction.copy(d);
    h ??= actor.raycast(_ray, o.distanceTo(p) + 1) ?? actor.nearestPart(p);
    if (!h.dist) h.dist = o.distanceTo(h.point);
    // the visible surface: clothes, skin or the vest
    const ref = actor.refine(_ray, h.dist + 0.4);
    const at = ref ? ref.point : h.point;
    if (ref) actor.wound(ref);
    if (ref?.kind === 'vest') fx.armorHit(at, _n.copy(d).negate(), d);
    else fx.blood(at, d, wid);
    audio.impact(ref?.kind === 'vest' ? 'armor' : 'flesh', at);
    actor.hitReact(h.part, d, wid);
    lastHit.set(pl.id, { dir: d.clone(), point: at.clone(), part: h.part, w: wid, t: clock() });
  }

  // ---------------------------------------------------------------- rockets
  const FORWARD = new THREE.Vector3(0, 0, -1);
  const OWN_ROCKET_SHOW = 1.5;
  // Power of the motor light for each stage (rocketStage): the grenade coasts out of the tube, the motor burns, the tracer.
  const MOTOR_GAIN = [0.15, 1, 0.3];
  // Distance flown on the current leg at `now`, and the time from the start of the leg to `s` m: the first leg follows
  // the PG-7V (rocketDist), a leg after a glance keeps the speed of the glance.
  const legDist = (r, now) => (r.turns ? (now - r.t1) * r.v : rocketDist(rocketRule, now - r.t0));
  const legTime = (r, s) => (r.turns ? s / r.v : rocketTime(rocketRule, s));
  function addRocket(ev, now) {
    const o = new THREE.Vector3().fromArray(ev.o);
    const d = new THREE.Vector3().fromArray(ev.d).normalize();
    const mesh = actors.pg7v();
    mesh.quaternion.setFromUnitVectors(FORWARD, d);
    mesh.position.copy(o);
    mesh.traverse((x) => { if (x.isMesh) x.castShadow = castShadows; });
    scene.add(mesh);
    ctx.lods.add(mesh);
    if (ev.id !== myId) {
      players.get(ev.id)?.actor.fireAnim('rpg7');      // with the flames and the smoke at the tube (fx.muzzle)
      audio.shot(BAZOOKA, o);      // the own launch sounded in tryFire()
    } else {
      mesh.visible = false;        // the own rocket starts at the eye: it shows after OWN_ROCKET_SHOW m
      fx.muzzle(fp?.muzzleWorld(new THREE.Vector3()) ?? o, d, 'rpg7', true);
    }
    ctx.lights.flash('rpg7', o);
    const light = ctx.lights.flash('rocket', o);      // the flame of the motor
    light.gain = MOTOR_GAIN[0];
    rockets.set(ev.rid, {
      owner: ev.id, o, d, t0: now, t1: now, v: 0, turns: 0, spin: null, s: 0, prev: o.clone(), stage: 0,
      reach: reach(o, d, rocketDist(rocketRule, rocketRule.life)), mesh,
      sound: audio.loop('rocket_fly_loop', o), light,
    });
  }

  /**
   * Scorch and chips on the surface a blast at `p` came from (rocket: along `d`; C4: into its normal `n`), and the
   * light of the blast (`kind` of FLASHES in lights.js): in front of the surface, and in the room behind it.
   * `heat` = a shaped charge: sparks back and along `d`.
   */
  const SKY = new THREE.Vector3(0, 1, 0);
  // what a blast at `p` meets along `d`, before it breaks
  const blastHit = (p, d) => reachInfo(_o.copy(p).addScaledVector(d, -0.3), d, 0.8);
  /**
   * The marks of a blast. `ground` = the kind of the ground that it dug (null = none): the pit has its own look. A wall, a slab
   * or a roof that still stands there gets a pit of `size` m. `was` = what stood there before the blast (`blastHit`): the soot round a hole.
   */
  function blastMark(p, d, kind, heat, ground, size, was = null, hole = 0) {
    ctx.lights.flash(kind, _o.copy(p).addScaledVector(d, -0.25), [_a.copy(p).addScaledVector(d, 0.7)]);
    _o.copy(p).addScaledVector(d, -0.3);
    const info = reachInfo(_o, d, 0.8);
    if (ground !== null) {
      fx.sparks(_a.copy(p).setY(p.y + 0.1), SKY, THROWN[ground].sparks * (heat ? 1 : 2), [6, 16], 0.03);
      if (GROUNDS[ground]?.hard) audio.play('wall_debris', p, 1, 0.3);
      if (heat) fx.blast(p, SKY, 'grass', d, false);
      return;
    }
    // a house that is not ready gets its hole later: the wall seems to stand
    const stands = !hole && info.surface && !info.door && !info.car && !info.thing && Math.abs(info.dist - 0.3) < 0.25;
    if (stands) fx.sparks(info.point, info.normal, (CHIPPED[info.surface] ?? CHIPPED.plaster).sparks, [5, 14], 0.03);
    const wall = was?.surface && !was.door && !was.car && !stands ? was : info.surface ? info : null;
    fx.blast(wall === was && was ? was.point : p, wall?.normal ?? null, wall?.surface ?? null, heat ? d : null, !(stands && fx.pit(info.point, info.normal, info.surface, size)));
  }

  /** Glass panes in sight of a blast. */
  function blastGlass(p, radius) {
    return glass.panesNear(_c.fromArray(p), radius);
  }

  function removeRocket(rid) {
    const r = rockets.get(rid);
    if (!r) return;
    r.sound?.stop();
    r.light.end();
    scene.remove(r.mesh);
    rockets.delete(rid);
  }

  // Line of sight from the blast to the chest of a player.
  function exposed(from, p, feet, isCrouched, isProne, radius = rocketRule.radius) {
    _c.copy(feet);
    _c.y += isProne ? 0.25 : isCrouched ? 0.45 : 0.9;      // `chest` of the server
    if (_c.distanceTo(p) >= radius) return false;
    const dist = _c.distanceTo(from);
    if (dist < 0.3) return true;
    _ray.origin.copy(from);
    _ray.direction.subVectors(_c, from).divideScalar(dist);
    return world.rayDistance(_ray, dist) >= dist - 0.3;
  }

  // Only the owner of a rocket decides where it explodes, who is in sight of the blast and which glass, lamps and
  // meters break.
  function explode(rid, r, at) {
    _p.copy(r.o).addScaledVector(r.d, at);
    fx.trail(r.prev, _p, r.d, rocketStage(rocketRule, clock() - r.t0), false);     // the last metres up to the blast
    _a.copy(_p).addScaledVector(r.d, -0.1);   // a step back out of the wall
    const v = [];
    for (const pl of players.values()) if (pl.alive && exposed(_a, _p, pl.pos, pl.crouched, pl.prone)) v.push(pl.id);
    if (alive && exposed(_a, _p, ctx.feet(), ctx.view().crouched, ctx.view().prone)) v.push(myId);
    const g = blastGlass(point(_a), rocketRule.radius);
    const { lamps: l, meters: m } = ctx.lights.blastHits(_a, rocketRule.radius, rocketRule.hole);
    // the server knows the ground of the site only: `d` = at the ground of the territory
    const d = destruction.terrain.digs(..._p.toArray(), rocketRule.hole);
    net.send({ t: 'boom', id: rid, p: point(_p), v, g, l, m, d });
    if (ctx.detail) {
      const parts = ctx.detail.blastParts(_a, rocketRule.radius, rocketRule.hole);
      ctx.detail.breakParts(parts);
      sendBroken(parts);
    }
    // the server answers with `boom`; until then the rocket stays where it hit
    r.mesh.visible = false;
    r.sound?.stop();
    r.sound = null;
    r.exploded = clock();
  }

  /**
   * The own rocket reached the surface at the end of its leg: it glances off (rocketGlance) when its graze angle is
   * low, the fuze does not fire. Glass always fires the fuze. True = it glanced; the server and the others get `deflect`.
   */
  function glanceRocket(rid, r, now) {
    if (r.turns >= ROCKET_GLANCE.count) return false;
    _o.copy(r.o).addScaledVector(r.d, Math.max(0, r.reach - 0.5));
    const info = reachInfo(_o, r.d, 0.6);
    if (!info.surface || glass.firstPane(_o, r.d, info.dist) || ctx.detail?.rayParts(_o, r.d, info.dist).some((x) => x.kind === 'g')) return false;
    const out = new THREE.Vector3();
    if (!rocketGlance(r.d, info.normal, Math.random, out)) return false;
    const p = info.point.clone().addScaledVector(info.normal, 0.08);
    net.send({ t: 'deflect', id: rid, p: point(p), d: unit(out), n: unit(info.normal) });
    turnRocket(r, p, out, info, now);
    return true;
  }

  // A rocket glanced off the surface `at` (reachInfo or surfaceAt) and flies on from `p` along `d`: a new leg, slower
  // and tumbling; scorch, sparks, light and sound.
  function turnRocket(r, p, d, at, now) {
    fx.trail(r.prev, p, r.d, rocketStage(rocketRule, now - r.t0), false);         // the last metres up to the surface
    r.prev.copy(p);
    r.v = ROCKET_GLANCE.keep * (r.turns ? r.v : rocketSpeed(rocketRule, now - r.t0));
    r.o.copy(p);
    r.d.copy(d);
    r.t1 = now;
    r.turns++;
    r.s = 0;
    r.reach = reach(p, d, r.v * Math.max(0, rocketRule.life - (now - r.t0)));
    r.mesh.quaternion.setFromUnitVectors(FORWARD, d);
    r.spin = { axis: new THREE.Vector3().randomDirection().cross(d).normalize(), rate: 10 + 10 * Math.random() };
    fx.glance(at.point, at.normal, at.surface, d);
    audio.glance(p, d);
    ctx.lights.flash('glance', p);
  }

  const REMOTE_HOLD = 1;      // s: a remote rocket waits at the wall this long for `boom` or `deflect`
  function moveRockets(now, dt) {
    for (const [rid, r] of rockets) {
      if (r.exploded) {
        if (now - r.exploded > 2) removeRocket(rid);      // the server refused the blast
        continue;
      }
      let s = legDist(r, now);
      if (r.owner === myId) {
        let at = -1;
        const end = Math.min(s, r.reach);
        if (end > r.s) {
          _o.copy(r.o).addScaledVector(r.d, r.s);
          const h = firstLiving(_o, r.d, end - r.s);
          if (h) at = r.s + h.h.dist;
          const trunk = r.s + ctx.treeFall.wall(_o, r.d, end - r.s);
          if (trunk < end && !(at >= 0 && at < trunk)) at = Math.max(r.s, trunk - 0.05);
        }
        if (at < 0 && s >= r.reach) {
          if (glanceRocket(rid, r, now)) continue;
          at = r.reach - 0.05;
        }
        if (at >= 0) { explode(rid, r, at); continue; }
      } else {
        if (now - r.t1 - legTime(r, r.reach) > REMOTE_HOLD || now - r.t0 > rocketRule.life) { removeRocket(rid); continue; }
        s = Math.min(s, r.reach);
      }
      r.s = s;
      r.mesh.position.copy(r.o).addScaledVector(r.d, s);
      if (r.spin && dt > 0) r.mesh.quaternion.premultiply(_q.setFromAxisAngle(r.spin.axis, r.spin.rate * dt));
      if (s > OWN_ROCKET_SHOW) r.mesh.visible = true;
      r.light.pos.copy(r.mesh.position).addScaledVector(r.d, -0.5);
      r.sound?.move(r.mesh.position);
      // At 294 m/s a frame is 5 m or more: the trail covers the whole way of the frame (fx.trail), not a point.
      const stage = rocketStage(rocketRule, now - r.t0);
      r.light.gain = MOTOR_GAIN[stage];
      if (dt > 0) {
        const ign = rocketDist(rocketRule, rocketRule.ignite);
        if (stage > 0 && r.stage === 0 && (r.turns || s >= ign)) {
          // the sustainer starts 11 m from the tube (after an early glance: where the rocket is)
          if (r.turns) _a.copy(r.mesh.position);
          else _a.copy(r.o).addScaledVector(r.d, ign);
          fx.ignite(_a, r.d);
          fx.trail(_a, r.mesh.position, r.d, stage);
        } else fx.trail(r.prev, r.mesh.position, r.d, stage);
        r.prev.copy(r.mesh.position);
        r.stage = stage;
      }
    }
  }

  // ---------------------------------------------------------------- hand grenades (grenades.js, throwView.js)
  // Key G down: the pin; up: the throw over the shoulder, with the right mouse button from below. The page of the
  // thrower owns the way; the server the number of the grenades, the fuse and the damage. Without a server (?debug)
  // all is local.
  const offlineEnds = [];
  let offlineId = -1;
  const online = () => mode === 'play' && welcomed;
  const grenades = createGrenades({
    scene, camera, fx, audio, lights: ctx.lights, lods: ctx.lods,
    reach: (o, d, len) => reachInfo(o, d, len),
    through(o, d, len) {
      const pane = glass.firstPane(o, d, len);
      if (pane) {
        glass.breakPane(pane.i, pane.point ?? null, d, 1, o.clone());
        glassSound(o.clone());
        net.send({ t: 'smash', g: [pane.i] });
        return true;
      }
      const parts = (ctx.detail?.rayParts(o, d, len) ?? []).filter((x) => x.kind === 'g').map((x) => x.i);
      if (!parts.length) return false;
      ctx.detail.breakParts({ g: parts }, d);
      sendBroken({ g: parts, l: [] });
      return true;
    },
    tell: (ev) => net.send(ev),
    ended: endGrenade,
  });
  function makeThrowView() {
    throwView = createThrowView({ camera, fp: () => fp, data: actors.throwData, fpLayer: ctx.fpLayer });
    if (ctx.gear) throwView.setModels(ctx.gear);
    throwView.onRelease = launch;
    throwView.onEvent = (name) => audio.throwEvent?.(name);
  }
  /** The models of gear.glb: { f1, rgd5, rdg2 }. */
  function setGear(gear) {
    ctx.gear = gear;
    grenades.models = NADES.map((k) => gear[k.id]);
    actors.setGrenades(gear);
    throwView?.setModels(gear);
  }
  /** Why the player cannot throw now; null = he can. */
  function handsBusy() {
    const v = ctx.view();
    return !ctx.gear || hidden || !fp || !throwView || throwView.active || ctx.seatState() || ctx.boarding() || ctx.thrown() || v.swims || v.ladder || v.mounted || activeWheel?.open || (mode === 'play' ? !alive || !active : mode !== 'menu');
  }
  function grip(down) {
    if (!down) {
      if (!gripping) return;
      gripping = false;
      soft = aimHeld;
      throwView.release(soft);
      act(soft ? 'Under' : 'Over');
      return;
    }
    if (handsBusy()) return;
    if (!purse.gren[nade]) {
      const other = purse.gren.findIndex((n) => n > 0);
      if (other < 0) { toast([icon(`gr${nade}`, 'ban'), icon('shop')], t('hud.noNades')); return; }
      nade = other;
    }
    if (reload) { reload = null; fp.stopReload(); }
    firing = false;
    burst = 0;
    gripping = true;
    throwView.start(nade);
    act(`Pin${nade}`);
    showStats();
  }
  /** The grenade goes back to the vest; `now`: without the way of the hands (a death, a seat, the inventory). */
  function dropGrip(now = false) {
    const held = throwView?.phase === 'draw' || throwView?.phase === 'hold';
    gripping = false;
    throwView?.cancel(now);
    if (held) act('Unpin');
  }
  const _go = new THREE.Vector3(), _from2 = new THREE.Vector3();
  /** The start and the velocity of a throw from the point `p` of the hand. */
  function throwLine(p, under) {
    camera.getWorldDirection(_go);
    const lift = under ? THROW.liftUnder : THROW.liftOver, flat = Math.hypot(_go.x, _go.z) || 1e-6;
    const up = Math.min(1.45, Math.atan2(_go.y, flat) + lift * Math.cos(Math.atan2(_go.y, flat)));
    _go.set(_go.x / flat * Math.cos(up), Math.sin(up), _go.z / flat * Math.cos(up)).multiplyScalar(under ? THROW.under : THROW.over);
    // the throw has a part of the way of the thrower
    _go.addScaledVector(ctx.velocity, 0.6);
    // not through a wall in front of the hand
    camera.getWorldPosition(_from2);
    const way = _sd.subVectors(p, _from2), len = way.length();
    if (len > 1e-3) {
      const wall = reachInfo(_from2, way.divideScalar(len).clone(), len + 0.05);
      if (wall.surface) p.copy(_from2).addScaledVector(way, Math.max(0, wall.dist - 0.08));
    }
    return _go;
  }
  /** The grenade leaves the hand. */
  function launch() {
    const p = throwView.releasePoint.p.clone(), v = throwLine(p, soft).clone(), k = nade;
    grenades.launch(k, p, v);
    purse.gren[k] = Math.max(0, purse.gren[k] - 1);
    if (online()) net.send({ t: 'throw', k, o: point(p), v: point(v) });
    else grenades.add({ id: offlineId--, by: myId, k, o: p.toArray(), v: v.toArray(), fuse: k === SMOKE ? 2 : 3.8 }, true);
    showStats();
  }
  /** The fuse of an own grenade burnt down: who and what is in sight of its splinters. */
  function endGrenade(g) {
    const p = g.p.clone(), from = p.clone(), v = [], K = NADES[g.k];
    from.y += 0.12;
    if (g.k === SMOKE || !online()) {
      if (online()) net.send({ t: 'gboom', id: g.id, p: point(p) });
      else offlineEnds.push({ id: g.id, by: myId, k: g.k, p: point(p) });
      return;
    }
    for (const pl of players.values()) if (pl.alive && exposed(from, p, pl.pos, pl.crouched, pl.prone, K.radius)) v.push(pl.id);
    if (alive && exposed(from, p, ctx.feet(), ctx.view().crouched, ctx.view().prone, K.radius)) v.push(myId);
    const { lamps: l, meters: m } = ctx.lights.blastHits(from, 3, 0.3);
    net.send({ t: 'gboom', id: g.id, p: point(p), v, g: blastGlass(point(from), 4.5).slice(0, 32), l, m });
    if (ctx.detail) {
      const parts = ctx.detail.blastParts(from, 3, 0.3);
      ctx.detail.breakParts(parts);
      sendBroken(parts);
    }
  }
  function onGrenadeEnd(ev) {
    const p = grenades.end(ev);
    if (ev.k === SMOKE) return;
    for (const i of ev.g ?? []) glass.breakPane(i, null, null, 2, p);
    if (ev.g?.length) glassSound(p);
    for (const i of ev.l ?? []) ctx.lights.breakLamp(i, null);
    for (const i of ev.m ?? []) ctx.lights.breakMeter(i, null);
    ctx.things.blast(p, 2.5, ev.by === myId);
    ctx.treeFall.blast(p, 2.5, ev.by === myId);
    lastBlast = { p, t: clock() };
    // the blast shakes the view of a player near it
    const d = p.distanceTo(camera.position);
    if (d < 18) {
      const k = (1 - d / 18) ** 2;
      punch.pitch += 0.07 * k * (Math.random() < 0.5 ? 1 : -1);
      punch.yaw += 0.09 * k * (Math.random() * 2 - 1);
      punch.t = 0.45;
    }
  }
  // the arc of the throw while the hand waits: dots that fade with the way
  const ARC_DOTS = 40;
  const arcGeo = new THREE.BufferGeometry().setAttribute('position', new THREE.BufferAttribute(new Float32Array(3 * ARC_DOTS), 3));
  const arcMat = new THREE.PointsMaterial({ color: 0xf1ecdd, size: 5, sizeAttenuation: false, transparent: true, opacity: 0.75, depthWrite: false, fog: false });
  const arcDots = new THREE.Points(arcGeo, arcMat);
  arcDots.frustumCulled = false;
  arcDots.visible = false;
  scene.add(arcDots);
  function moveThrow(dt) {
    if (throwView) {
      if (throwView.active && (hidden || ctx.seatState() || (mode === 'play' && !(alive && active)) || ctx.view().swims)) dropGrip(true);
      throwView.update(dt);
      if (throwView.active !== throwing) { throwing = throwView.active; showWeapon(); }      // the C4 in the hand
    }
    const show = gripping && throwView?.phase === 'hold';
    arcDots.visible = show;
    if (show) {
      camera.updateMatrixWorld();
      _a.set(-0.12, 0.05, -0.55).applyMatrix4(camera.matrixWorld);
      const o = _a.clone(), v = throwLine(o, aimHeld), { points } = arc(o, v, NADES[nade].r, (a, b, len) => reachInfo(a, b, len));
      const at = arcGeo.attributes.position;
      let n = 0;
      for (let i = 2; i < points.length && n < ARC_DOTS; i += 2) points[i].toArray(at.array, 3 * n++);
      if (n < ARC_DOTS && points.length > 2) points[points.length - 1].toArray(at.array, 3 * n++);
      at.needsUpdate = true;
      arcGeo.setDrawRange(0, n);
    }
    grenades.update(dt);
    for (const ev of offlineEnds.splice(0)) onGrenadeEnd(ev);
  }
  /** The purse of the server. A gun that he does not own leaves the kit. */
  function setPurse(ev) {
    const fresh = ev.own & ~purse.own;
    purse.money = ev.money;
    purse.own = ev.own;
    purse.gren = [...ev.gren];
    const clean = sanitizeKit(kit, purse.own);
    if (clean.k.join() !== kit.k.join()) setKit(clean, false);
    if (ev.gain) {
      hud.purse(ev.money, ev.gain);
      if (ev.why === 'buy') audio.play('shop_buy');
    }
    showStats();
    ctx.shopView?.()?.bought(ev.why === 'buy' && fresh ? 31 - Math.clz32(fresh) : -1);
  }

  // ---------------------------------------------------------------- C4
  // Plant the charge in the hand on the wall, floor or ceiling in front of the player.
  function plant(now) {
    _o.copy(camera.position);
    camera.getWorldDirection(_d);
    _ray.set(_o, _d);
    const max = c4Rule.reach - 0.5;          // the server measures from the chest, this from the eye
    const dist = world.rayDistance(_ray, max + 0.01, _n);
    // a car nearer than the wall: the charge sticks to its body (the server keeps it in the frame of the car)
    const carHit = V?.ray(_o, _d, Math.min(dist, max + 0.01)).find((h) => h.kind !== 'pane') ?? null;
    if (carHit) {
      const C = V.cars[carHit.c];
      if (C.st !== 0) {
        toast([icon('fire2', 'bad'), icon('c4', 'ban')], t('car.burning'));
        return;
      }
      lastFire[C4] = now;
      kick = 0.08;
      _q.copy(C.quat).invert();
      _p.copy(carHit.point).sub(C.pos).applyQuaternion(_q);
      _n.copy(carHit.normal).applyQuaternion(_q);
      net.send({ t: 'plant', p: point(_p), n: unit(_n), fuse: FUSES[fuse], car: carHit.c });
      return;
    }
    rc.set(_o, _d);
    rc.far = dist;
    if (dist > max || rc.intersectObjects(ctx.doorsOn(_o, _d, dist), false).some(doorStands)) {
      toast([icon('c4'), icon('right'), icon('wall')], t('c4.near'));
      return;
    }
    lastFire[C4] = now;
    kick = 0.08;
    _p.copy(_o).addScaledVector(_d, dist);
    net.send({ t: 'plant', p: point(_p), n: unit(_n), fuse: FUSES[fuse] });
  }

  function screenTexture() {
    const canvas = document.createElement('canvas');
    canvas.width = 128;
    canvas.height = 64;
    const map = new THREE.CanvasTexture(canvas);
    map.colorSpace = THREE.SRGBColorSpace;
    return map;
  }

  function drawScreen(c, text) {
    const map = c.screen.material.map;
    const g = map.image.getContext('2d');
    g.fillStyle = '#120403';
    g.fillRect(0, 0, 128, 64);
    g.font = 'bold 46px ui-monospace, Menlo, Consolas, monospace';
    g.textAlign = 'center';
    g.textBaseline = 'middle';
    g.fillStyle = '#ff2a12';
    g.fillText(text, 64, 34);
    map.needsUpdate = true;
  }

  function addCharge(ev, now) {
    const group = new THREE.Group();
    if (c4Models) group.add(c4Models.charge.clone());
    // the module on top: a timer with a display, or a radio receiver with an antenna
    const module = new THREE.Mesh(moduleGeo, moduleMat);
    module.position.set(0, chargeTop + 0.013, 0.02);
    group.add(module);
    const led = new THREE.Mesh(ledGeo, new THREE.MeshBasicMaterial({ color: 0x220000 }));
    led.position.set(0.027, chargeTop + 0.027, 0.036);
    group.add(led);
    const c = { id: ev.id, by: ev.by, p: ev.p, n: ev.n, end: ev.fuse > 0 ? now + ev.fuse : 0, group, led, screen: null, shown: '' };
    if (c.end) {
      c.screen = new THREE.Mesh(screenGeo, new THREE.MeshBasicMaterial({ map: screenTexture(), toneMapped: false }));
      c.screen.position.set(-0.006, chargeTop + 0.0265, 0.018);
      group.add(c.screen);
    } else {
      const antenna = new THREE.Mesh(antennaGeo, moduleMat);
      antenna.position.set(-0.028, chargeTop + 0.026, 0.035);
      antenna.rotation.z = 0.25;
      group.add(antenna);
    }
    group.traverse((o) => { if (o.isMesh) o.castShadow = castShadows; });
    group.position.fromArray(ev.p).addScaledVector(_n.fromArray(ev.n), 0.004);
    group.quaternion.setFromUnitVectors(UP, _n.normalize()).multiply(_q.setFromAxisAngle(UP, ev.id * 2.39));
    // on a car: `p` and `n` are in the frame of the car; the charge moves with it, `c.p` and `c.n` follow (moveCharges)
    const car = ev.car != null && V?.cars[ev.car];
    if (car) {
      c.car = ev.car;
      c.p = [...ev.p];
      c.n = [...ev.n];
      car.group.add(group);
      carChargePose(c);
    } else scene.add(group);
    ctx.lods.add(group);
    charges.set(ev.id, c);
  }

  // the place of a charge on a car in the game frame
  function carChargePose(c) {
    c.group.updateWorldMatrix(true, false);
    c.group.getWorldPosition(_c).toArray(c.p);
    _a.copy(UP).transformDirection(c.group.matrixWorld).toArray(c.n);
  }

  function removeCharge(id) {
    const c = charges.get(id);
    if (!c) return;
    c.group.removeFromParent();
    c.led.material.dispose();
    if (c.screen) {
      c.screen.material.map.dispose();
      c.screen.material.dispose();
    }
    charges.delete(id);
  }

  function moveCharges(now) {
    for (const c of charges.values()) {
      if (c.car !== undefined) carChargePose(c);
      let on;
      if (c.end) {
        const left = Math.max(0, c.end - now);
        const text = `0:${String(Math.ceil(left)).padStart(2, '0')}`;
        if (text !== c.shown) drawScreen(c, c.shown = text);
        const period = left < 3 ? 0.15 : left < 10 ? 0.5 : 1;
        on = (now % period) < period * 0.35;
        if (on && !c.lit) audio.play('c4_beep', _c.fromArray(c.p));      // the timer beeps with its lamp
        c.lit = on;
      } else on = (now % 1.2) < 0.12;
      c.led.material.color.setHex(on ? (c.end ? 0xff2010 : 0x20ff40) : 0x1a0a08);
    }
  }

  // The charge under the crosshair, in reach and not behind a wall.
  function aimedCharge() {
    if (!charges.size || mode !== 'play' || !alive) return null;
    _o.copy(camera.position);
    camera.getWorldDirection(_d);
    _ray.set(_o, _d);
    const wall = world.rayDistance(_ray, DEFUSE_REACH);
    let best = null, bestT = Infinity;
    for (const c of charges.values()) {
      _c.fromArray(c.p);
      const t = _c.sub(_o).dot(_d);
      if (t < 0 || t > DEFUSE_REACH || t > wall + 0.25 || t >= bestT) continue;
      if (_ray.distanceSqToPoint(_a.fromArray(c.p)) < 0.2 * 0.2) {
        best = c;
        bestT = t;
      }
    }
    return best;
  }

  // ---------------------------------------------------------------- session
  function clearWorld() {
    for (const pl of [...players.values()]) if (pl.id < DUMMY_ID) removePlayer(pl);
    for (const id of [...items.keys()]) removeItem(id);
    for (const rid of [...rockets.keys()]) removeRocket(rid);
    for (const id of [...charges.keys()]) removeCharge(id);
    for (const b of [...bullets]) dropBullet(b);
    grenades.clear();
    gripping = false;
    throwView?.cancel(true);
    playout.reset();
    Z.clear();
    quests.clear();
    folk.clear();
    ambush.clear();
    devices.clear();
    device = torch = false;
    wheel?.hide();
    seatWheel?.hide();
    activeWheel = null;
    ctx.land();
    // the cars: back to this page (offline), no seats
    if (V && !V.offline) {
      const seat = ctx.seatState();
      if (seat) ctx.exitSeat(seat.c, seat.s, false);
      V.offline = true;
      V.me = 0xffff;
      for (const C of V.cars) { C.seats.fill(0); V.setAuth(C.c, 0); }
    }
    welcomed = false;
    alive = false;
    firing = false;
    burst = 0;
    clearTimeout(kitTimer);
    kitTimer = 0;
    ads = adsE = 0;
    heat = debt = 0;
    hp = 0;
    armor = 0;
    ammo.fill(-1);
    reload = null;
    cur = -1;
    deadUntil = 0;
    endDeath();
    showWeapon();
    showStats();
    showOnline();
  }

  /** The server refused this page: back to the menu with the text `key`. */
  function refused(key) {
    net.close();
    clearWorld();
    mode = 'menu';
    ctx.onMode('menu', key);
  }

  function onClose() {
    access = {};
    clearWorld();
    if (mode === 'play') {
      mode = 'menu';
      ctx.onMode('menu', 'net.offline');
    } else if (mode === 'spec') retryTimer = setTimeout(() => { if (mode === 'spec') net.connect(); }, 3000);
  }

  // The parts of the houses that a player sets and that all players see in the same state (`TABLES` in tables.rs of
  // the server): the event `set {k, i, v, at?}` and the rows `[i, v, at?]` of `welcome.tables[k]`. A new part of this
  // sort needs a row here and a row in the table of the server.
  const TABLES = {
    door: (i, v) => { if (ctx.doors[i] && !ctx.doors[i].broken) ctx.doors[i].target = v; },      // v = the angle of the leaf, 0 = closed
    sw: (i, v, at) => ctx.lights.setOverride(i, v !== 0, at),            // 1 = on; at = the game hour of the change
    panel: (i, v) => ctx.lights.setPanel(i, v !== 0),                    // 1 = open
    meter: (i, v) => ctx.lights.setMeter(i, v !== 0),                    // 1 = off
    curtain: (i, v) => ctx.curtains.set(i, v),                           // 1 = open
  };
  // The radius of the wall hole of a blast: a hole in the territory (`town`) shows only at the detailed houses.
  const holeOf = (ev) => (ev.town && !ctx.detail?.addHole(ev.p, ev.hole) ? 0 : ev.hole);
  const sendSet = (k, i, v) => net.send({ t: 'set', k, i, v });

  // the things of the streets: this page tells what its car or its rocket felled, and which gate its player used
  ctx.things.onFell = (f, v) => { if (mode === 'play') net.send({ t: 'tfell', f, v }); };
  ctx.treeFall.onLean = (f, v) => { if (mode === 'play') net.send({ t: 'trees', f, v }); };
  ctx.things.onGate = (i, open) => { if (mode === 'play') net.send({ t: 'tset', k: 'gate', i, v: open }); };

  function onEvent(ev) {
    if (Z.onEvent(ev) || quests.onEvent(ev) || folk.onEvent(ev) || ambush.onEvent(ev)) return;
    switch (ev.t) {
      case 'welcome': {
        if (!ev.tables) {       // a server before protocol 2 that does not check the version
          refused('net.updating');
          break;
        }
        clearWorld();
        myId = ev.id;
        rocketRule = ev.rocket;
        c4Rule = ev.c4;
        welcomed = true;
        for (const p of ev.players) {
          if (p.id === myId) myName = p.name;
          else addPlayer(p.id, p.name, p.look ?? 0, p.m);
        }
        glass.setBroken(ev.glass ?? []);
        for (const it of ev.items) addItem(it);
        const tb = ev.tables;
        ctx.garages.mend();
        for (const d of ctx.doors) d.target = 0;
        for (const [i, v] of tb.door) TABLES.door(i, v);
        ctx.garages.snap();
        // the houses as the server has them: holes and craters
        destruction.setHoles(ev.holes, ev.craters);
        ctx.garages.wreck();
        // the clock, the weather, the used switches and the broken lamps (a server without them sends nothing)
        serverLights = !!ev.env;
        if (ev.env) ctx.autumn.setEnv(ev.env);
        ctx.lights.setServer({
          sw: tb.sw.map(([i, v, at]) => [i, v !== 0, at]), lamps: ev.lamps ?? [],
          panels: tb.panel.map(([i]) => i), off: tb.meter.map(([i]) => i), meters: ev.meters ?? [],
        });
        ctx.curtains.setServer(tb.curtain);
        ctx.detail?.setServer(ev.town);
        ctx.things.setServer(ev.town);
        ctx.treeFall.setServer(ev.town);
        // the cars as the server has them: places, seats, authority, damage
        if (V) {
          V.me = myId;
          if (ev.cars) V.fromWelcome(ev.cars);
          for (const e of ev.cars ?? []) {
            e.seats.forEach((id, s) => {
              const pl = players.get(id);
              if (pl) pl.seat = { c: e.c, s };
            });
          }
        }
        const now = clock();
        for (const c of ev.charges) addCharge(c, now);
        Z.welcome(ev);
        quests.welcome(ev);
        folk.welcome(ev.folk);
        ambush.welcome(ev.ambush);
        for (const s of ev.smokes ?? []) grenades.addCloud(new THREE.Vector3().fromArray(s.p), s.left);
        showStats();
        showOnline();
        break;
      }
      case 'seat': {        // a seat of a car is taken (id) or free (id 0); `eject` = its player died or left
        if (!V?.cars[ev.c]) break;
        const was = V.cars[ev.c].seats[ev.s];
        V.setSeat(ev.c, ev.s, ev.id);
        if (was && was !== ev.id) {
          // (from seat to seat in the BTR: the event of the new seat follows, he stays inside)
          if (was === myId && !(V.cars[ev.c].kind && !ev.eject && clock() - moving < MOVE_WAIT)) {
            ctx.exitSeat(ev.c, ev.s, !!ev.eject && !alive);
            if (alive) getOut(mine, ev.c, ev.s);
          }
          const pl = players.get(was);
          if (pl?.seat?.c === ev.c && pl.seat.s === ev.s) {
            pl.seat = null;
            if (pl.lean && V.seatPane(ev.s) >= 0) V.lowerWindow(ev.c, V.seatPane(ev.s), false);
            if (pl.alive) getOut(pl, ev.c, ev.s);
            else { pl.actor.group.visible = false; pl.tag.visible = false; }      // the body in the seat is gone
          }
        }
        if (ev.id === myId) {
          moving = -9;
          sitDown(mine, ev.c, ev.s, ctx.feet(), ctx.view().yaw);
          ctx.enterSeat(ev.c, ev.s);
        }
        else if (ev.id) {
          const pl = players.get(ev.id);
          if (pl) {
            pl.seat = { c: ev.c, s: ev.s };
            pl.thrown = null;
            sitDown(pl, ev.c, ev.s, pl.pos, pl.yaw);
          }
        }
        if (seatWheel?.open && seatCar === ev.c) seatWheel.redraw();
        break;
      }
      case 'gren':
        grenades.add(ev, ev.by === myId);
        break;
      case 'gmove':
        grenades.move(ev);
        break;
      case 'gblast':
        onGrenadeEnd(ev);
        break;
      case 'title': setTitle(ev.id, ev.text); break;
      case 'purse':
        setPurse(ev);
        break;
      case 'nobuy':
        ctx.shopView?.()?.refused(ev.why);
        audio.play('shop_no');
        break;
      case 'crash':
        V?.crash(ev.c, ev);
        break;
      case 'throw': {       // a player flies out of a crashing car; the seat is free
        if (!V?.cars[ev.c]) break;
        const at = V.throwPoint(ev.c, ev.s, ev.way, ev.v);
        V.setSeat(ev.c, ev.s, 0, true);
        const pl = players.get(ev.id);
        if (ev.id === myId) {
          stopRide(mine);
          ctx.throwOut(ev.c, ev.s, at);
        }
        else if (pl) {
          if (pl.lean && V.seatPane(ev.s) >= 0) V.lowerWindow(ev.c, V.seatPane(ev.s), false);
          throwPlayer(pl, at);
        }
        if (seatWheel?.open && seatCar === ev.c) seatWheel.redraw();
        break;
      }
      case 'carms':
        vguns.belts(ev);
        break;
      case 'cover':
        V?.cover(ev.c, ev.left);
        break;
      case 'cauth':
        V?.setAuth(ev.c, ev.id);
        break;
      case 'cdmg':
        V?.setDamage(ev.c, ev);
        break;
      case 'flood':
        V?.setFlood(ev.c, ev.v, ev.deep);
        break;
      case 'cfire':
        V?.fire(ev.c, ev.left);
        break;
      case 'cboom': {
        const p = new THREE.Vector3().fromArray(ev.p);
        V?.boom(ev.c, ev.p);
        V?.push(ev.p, 'car');
        ctx.things.blast(p, CAR_BLAST, ev.by === myId);
        ctx.treeFall.blast(p, CAR_BLAST, ev.by === myId);
        lastBlast = { p, t: clock() };
        { const kind = V?.cars[ev.c]?.kind ?? 0; feed([...(ev.by ? [nameOf(ev.by)] : []), icon('boom'), icon(CAR_ICONS[kind])], t('car.exploded', { car: t(CAR_NAMES[kind]) })); }
        break;
      }
      case 'cspawn':
        V?.respawn(ev.c, ev.home);
        break;
      case 'gates':        // gates of the garages that nobody saw stand at another angle now
        ctx.garages.snap(ev.d);
        break;
      case 'knock':        // a car ran over the own player
        ctx.knock(new THREE.Vector3().fromArray(ev.v));
        break;
      case 'full':
        refused(mode === 'spec' ? 'net.fullSpec' : 'net.full');
        break;
      case 'stale':
        console.warn('stale', ev.v, PROTO);
        refused('net.stale');
        break;
      case 'auth':
        if (ev.ok) {
          signed = true;
          profile.accept(myName, ev.token);
        } else {
          refused('');
          profile.refuse(ev.why);
        }
        break;
      case 'profile':       // before `welcome`: the look and the weapons of the profile; later: new numbers
        if (!profile.load(ev)) net.send({ t: 'save', look: myLook });
        else if (!welcomed && actors.looks[ev.look]) setLook(myLook = ev.look);
        if (!welcomed && ev.kit) setKit(ev.kit);
        break;
      case 'joined':
        addPlayer(ev.id, ev.name, ev.look ?? 0, ev.m);
        showOnline();
        break;
      case 'kit': {         // another player changed the modules of his guns
        const pl = players.get(ev.id);
        if (!pl) break;
        pl.mods = ev.m;
        if (pl.alive) pl.actor.setWeapon(pl.weapon, modsOf(pl, pl.weapon));
        break;
      }
      case 'left': {
        const pl = players.get(ev.id);
        if (pl) removePlayer(pl);
        showOnline();
        break;
      }
      case 'spawn': {
        if (ev.id === myId) {
          ctx.place(ev.p[0], groundY(ev.p), ev.p[2], ev.yaw);
          alive = true;
          deadUntil = 0;
          endDeath();
          lastSend = 0;
          showWeapon();
          break;
        }
        const pl = players.get(ev.id);
        if (!pl) break;
        pl.actor.respawn();
        pl.thrown = null;
        pl.weapon = NO_WEAPON;
        pl.armored = false;
        putPlayer(pl, ev.p[0], ev.p[1], ev.p[2], ev.yaw);
        setPose(pl, false, true, NO_WEAPON, false);
        break;
      }
      case 'next':           // the place where the own dead player comes back
        death?.flight.aim([ev.p[0], groundY(ev.p), ev.p[2]], ev.yaw);
        break;
      case 'inv': {
        if (ev.ammo[C4] < ammo[C4] && cur === C4) toast([icon('c4'), icon('check')], t('c4.planted'));
        hp = ev.hp;
        armor = ev.armor;
        const spawned = ammo[0] < 0 && ev.ammo[0] >= 0;
        // The own count wins while it is lower: the server has not yet seen the last shots. The magazine of a
        // reload stays as it is until the reload ends.
        for (let i = 0; i < ammo.length; i++) {
          if (reload?.w === i) continue;
          ammo[i] = ammo[i] < 0 || ev.ammo[i] < 0 ? ev.ammo[i] : Math.min(ammo[i], ev.ammo[i]);
        }
        if (spawned) cur = pref;          // all weapons with full magazines: the last weapon into the hand
        if (ammo[0] < 0) cur = -1;
        if (cur === C4 && ammo[C4] === 0) startReload(C4);       // the last charge is on the wall
        showWeapon();
        showStats();
        break;
      }
      case 'shot':
        shotStart(_o.fromArray(ev.o), _d.fromArray(ev.d), ev.w, ev.id, ev.s);
        break;
      case 'land': {
        // a late joiner has no bullet for it: then only the end shows
        const b = bullets.find((x) => !x.own && x.id === ev.id && x.s === ev.s);
        if (b) dropBullet(b, true);
        _o.fromArray(ev.o);
        _p.fromArray(ev.p);
        shotLand(_o, _d.subVectors(_p, _o).normalize(), _p, ev.w, ev.hit ?? null, ev.g, null);
        // the own bullets broke their lamps and meters in flight
        for (const i of ev.l ?? []) ctx.lights.breakLamp(i, _d);
        for (const i of ev.m ?? []) ctx.lights.breakMeter(i, _d);
        break;
      }
      case 'rico': {
        // a late joiner has no bullet for it: then only the ricochet shows
        const p = new THREE.Vector3().fromArray(ev.p);
        const d = new THREE.Vector3().fromArray(ev.d).normalize();
        const n = new THREE.Vector3().fromArray(ev.n).normalize();
        const b = bullets.find((x) => !x.own && x.id === ev.id && x.s === ev.s);
        if (b) {
          b.p.copy(p).addScaledVector(n, 0.02);      // `p` has cm: lift it off the surface
          b.v.copy(d).multiplyScalar(ev.v);
          b.k *= RICOCHET_DRAG;
          b.rico++;
          b.o.copy(b.p);
          b.leg = b.flown;
          b.whizzed = false;
          b.stopped = false;
        }
        const s = surfaceAt(p, n);
        ricochetFx(s.point, s.normal, s.surface, d, s.door?.node);
        break;
      }
      case 'rocket':
        addRocket(ev, clock());
        break;
      case 'reload': {      // another player changes the magazine
        const pl = players.get(ev.id);
        if (pl?.alive && GUNS[ev.w]) pl.actor.reloadAnim(!!ev.full, effective(ev.w, modsOf(pl, ev.w)).reload);
        break;
      }
      case 'deflect': {
        const p = new THREE.Vector3().fromArray(ev.p);
        const d = new THREE.Vector3().fromArray(ev.d).normalize();
        const s = surfaceAt(p, new THREE.Vector3().fromArray(ev.n).normalize());
        const r = rockets.get(ev.rid);
        if (r) turnRocket(r, p, d, s, clock());
        else {
          fx.glance(s.point, s.normal, s.surface, d);
          audio.glance(p, d);
          ctx.lights.flash('glance', p);
        }
        break;
      }
      case 'boom': {
        const r = rockets.get(ev.rid);
        const p = new THREE.Vector3().fromArray(ev.p);
        removeRocket(ev.rid);
        const jet = r ? r.d : new THREE.Vector3(0, -1, 0);      // the PG-7V is a shaped charge: its jet goes on along the flight
        const was = blastHit(p, jet), hole = holeOf(ev);      // in this order: `holeOf` cuts a house of the territory
        const ground = destruction.blast(ev.p, 1, hole, ev.crater ?? 0, jet, was);
        Z.worldChanged(p, 3);
        if (ev.crater) V?.tracks.cut(ev.p[0], ev.p[2], ev.crater);
        if (hole > 0) ctx.garages.wreck(p, hole);
        ctx.things.blast(p, rocketRule.radius, r?.owner === myId);
        ctx.treeFall.blast(p, rocketRule.radius, r?.owner === myId);
        blastMark(p, jet, 'heat', true, ground, 0.62, was, hole);
        for (const i of ev.g ?? []) glass.breakPane(i, null, null, 3, p);
        if (ev.g?.length) glassSound(p);
        for (const i of ev.l ?? []) ctx.lights.breakLamp(i, null);
        for (const i of ev.m ?? []) ctx.lights.breakMeter(i, null);
        lastBlast = { p, t: clock() };
        audio.blast('rocket', p, r?.owner === myId);
        if (hole > 0) audio.play('wall_debris', p, 1, 0.3);
        V?.push(ev.p, 'rocket');
        break;
      }
      case 'charge':
        addCharge(ev, clock());
        (ev.by === myId ? shade : players.get(ev.by)?.actor)?.plant();
        audio.play('weapon_pickup', ev.by === myId ? null : _p.fromArray(ev.p));
        showStats();
        break;
      case 'blast': {
        const c = charges.get(ev.id);
        removeCharge(ev.id);
        const p = new THREE.Vector3().fromArray(ev.p), into = c ? new THREE.Vector3().fromArray(c.n).negate() : new THREE.Vector3(0, -1, 0);
        const was = blastHit(p, into), hole = holeOf(ev);
        const ground = destruction.blast(ev.p, 3, hole, ev.crater ?? 0, null, was);
        if (ev.crater) V?.tracks.cut(ev.p[0], ev.p[2], ev.crater);
        Z.worldChanged(p, 6);
        if (ev.hole > 0) ctx.garages.wreck(p, ev.hole);
        ctx.things.blast(p, GUNS[C4].range, c?.by === myId);
        ctx.treeFall.blast(p, GUNS[C4].range, c?.by === myId);
        blastMark(p, into, 'c4', false, ground, 1.35, was, hole);
        // the server keeps only the panes, lamps and meters of shots and rockets: those of a C4 blast break on each
        // client
        const panes = blastGlass(ev.p, c4Rule.hole);
        for (const i of panes) glass.breakPane(i, null, null, 3, p);
        if (panes.length) glassSound(p);
        const wreck = ctx.lights.blastHits(p, GUNS[C4].range, c4Rule.hole);
        for (const i of wreck.lamps) ctx.lights.breakLamp(i, null);
        for (const i of wreck.meters) ctx.lights.breakMeter(i, null);
        lastBlast = { p, t: clock() };
        ctx.detail?.breakParts(ctx.detail.blastParts(p, c4Rule.hole, c4Rule.hole));
        audio.blast('c4', p);
        if (hole > 0) audio.play('wall_debris', p, 1, 0.3);
        V?.push(ev.p, 'c4');
        showStats();
        break;
      }
      case 'zblast': {      // a «Громила» went through a wall
        const p = new THREE.Vector3().fromArray(ev.p), hole = holeOf(ev);
        destruction.blast(ev.p, 0.6, hole, ev.crater ?? 0);
        Z.worldChanged(p, 3);
        if (hole > 0) {
          ctx.garages.wreck(p, hole);
          audio.play('wall_debris', p, 1, 0.1);
          const panes = blastGlass(ev.p, hole);
          for (const i of panes) glass.breakPane(i, null, null, 2, p);
          if (panes.length) glassSound(p);
        }
        ctx.things.blast(p, 2, Z.all.get(ev.z)?.own === myId);
        audio.play('boss_brute_slam', p);
        destruction.quake(p, 0.6);
        break;
      }
      case 'act': {         // the body of a player does something: seen as late as his moves
        const pl = players.get(ev.id);
        if (pl && ACTS[ev.a]) setTimeout(() => { if (pl.alive) doAct(pl.actor, ACTS[ev.a]); }, BUFFER * 1000);
        break;
      }
      case 'smash': {       // a player went through the window, or put the gun on its sill
        const from = players.get(ev.id)?.pos.clone();
        if (from) from.y += 1.2;
        for (const i of ev.g) {
          const pane = glass.panes[i];
          if (!pane || pane.broken) continue;
          glass.breakPane(i, null, null, 1, from ?? null, false, true);
          glassSound(pane.c);
        }
        break;
      }
      case 'mend':
        glass.mend(ev.i);
        break;
      case 'env': {
        const now = ctx.autumn.state(), hour = now.goal, weather = now.weather;      // `state()` gives one object again and again
        ctx.autumn.setEnv(ev, false, ev.by != null);
        if (ev.by != null) {       // a player used the time and weather menu
          const what = [], words = [];
          if (Math.abs(now.goal - hour) > 0.05) { what.push(icon('timer'), now.goalClock); words.push(t('feed.time', { clock: now.goalClock })); }
          if (now.weather !== weather) { what.push(icon(WEATHER_ICONS[now.weather])); words.push(t('feed.weather', { weather: t(`weather.${now.weather}`) })); }
          if (what.length) feed([nameOf(ev.by), ...what], t('feed.set', { what: words.join(', ') }));
        }
        break;
      }
      case 'set':
        TABLES[ev.k]?.(ev.i, ev.v, ev.at);
        break;
      case 'tset':          // a door or a switch of a detailed house
        if (ev.k === 'gate') ctx.things.setGate(ev.i, ev.v);
        else if (ev.k === 'door') ctx.detail?.setDoor(ev.i, ev.v);
        else ctx.detail?.setSwitch(ev.i, ev.v !== 0, ev.at);
        break;
      case 'tbreak':
        ctx.detail?.breakParts(ev);
        break;
      case 'tfell':         // fences, posts, signs: felled by the car, the blast or the bullets of a player
        ctx.things.fall(ev.f, ev.v);
        break;
      case 'tstand':
        ctx.things.raise(ev.i);
        break;
      case 'trees':         // trees lean or fall: by the vehicle, the blast or the bullets of a player
        ctx.treeFall.lean(ev.f, ev.v);
        break;
      case 'treeset':
        ctx.treeFall.set(ev.f);
        break;
      case 'tmend':
        ctx.detail?.mendParts(ev);
        break;
      case 'theal':
        ctx.detail?.heal(ev.n);
        break;
      case 'treset':
        ctx.detail?.reset();
        ctx.things.reset();
        ctx.treeFall.reset();
        break;
      case 'relamp':
        ctx.lights.mend(ev.i ?? []);
        ctx.lights.mendMeters(ev.m ?? []);
        break;
      case 'defused': {
        const c = charges.get(ev.id);
        if (c && ev.by === myId) toast([icon('c4', 'ban'), icon('check')], t('c4.defused'));
        else if (c && c.by === myId && ev.by) toast([nameOf(ev.by), icon('c4', 'ban')], t('c4.defusedYours'));
        if (c) audio.play('weapon_switch', ev.by === myId ? null : _p.fromArray(c.p));
        removeCharge(ev.id);
        showStats();
        break;
      }
      case 'rebuild': {
        // player `by` restored the map: one `rebuild` for each house; no hole, crater or charge is left
        const h = ev.h;
        destruction.rebuild(h, []);
        ctx.onRebuild(h);
        glass.mendHouse(h);
        for (const id of [...charges.keys()]) removeCharge(id);
        if (h === 0) {
          for (const id of [...items.keys()]) removeItem(id);
          for (const it of ev.items) addItem(it);
          feed([nameOf(ev.by), icon('reload'), icon('house')], t('feed.restored'));
          toast([icon('reload'), icon('house')], t('hud.restored'));
        }
        showStats();
        break;
      }
      case 'hurt':
        flashHurt();
        hurtView(ev.by, ev.dmg);
        if (ev.by === myId && ctx.view().under) {      // he drowns
          audio.play('choke');
          break;
        }
        audio.impact(armor > 0 ? 'armor' : 'flesh', null);     // `armor` is the value before this hit
        if (!ev.by) Z.clawed();
        audio.play('hurt');
        break;
      case 'hitok':
        flashHit();
        audio.play('ui_hit');
        break;
      case 'kill': {
        const victim = nameOf(ev.id);
        const cause = GUNS[ev.w] ? gunName(ev.w) : killName(ev.w) ?? (KILL_NAMES[ev.w] ? t(KILL_NAMES[ev.w]) : '');
        const alone = ev.by === ev.id || ev.w === DROWNED;
        feed([...(alone ? [] : [ev.by ? nameOf(ev.by) : cause]), ev.by ? causeIcon(ev.w) : icon('skull'), victim], alone ? t('kill.died', { why: cause || t('kill.drowned') }) : t('kill.killed', { why: cause }));
        if (ev.by === myId && ev.id !== myId) audio.play('ui_kill');
        if (ev.id === myId) {
          if (ev.w === DROWNED) audio.play('choke');
          else {
            audio.play('death');
            audio.play('body_fall', null, 1, 0.5);
          }
          startDeath(ev.by, ev.w);
          Z.ate(ctx.feet());
          wheel?.hide();
          alive = false;
          firing = false;
          burst = 0;
          device = false;
          hp = 0;
          armor = 0;
          ammo.fill(-1);
          reload = null;
          cur = -1;
          killer = ev.by;
          killerW = ev.w;
          deadUntil = clock() + RESPAWN;
          heat = debt = 0;
          showWeapon();
          showStats();
        } else {
          const pl = players.get(ev.id);
          if (pl?.seat) {
            // in a car: no ragdoll, the body stays in the seat until the server frees it
            pl.alive = false;
            stopRide(pl);
            pl.tag.visible = false;
            _p.copy(pl.pos).y += 1;
            audio.play(ev.w === DROWNED ? 'bubbles' : 'death', _p);
          } else if (pl) {
            killActor(pl);
            _p.copy(pl.pos).y += 1;
            audio.play(ev.w === DROWNED ? 'bubbles' : 'death', _p);
            if (ev.w !== DROWNED) audio.play('body_fall', pl.pos, 1, 0.5);
          }
        }
        break;
      }
      case 'item':
        addItem(ev);
        break;
      case 'gone': {
        const it = items.get(ev.id);
        if (it && ev.by === myId) toast([icon('vest'), icon('check')], t('hud.vest'));
        if (it) audio.play('armor_pickup', ev.by === myId ? null : _p.fromArray(it.p));
        removeItem(ev.id);
        break;
      }
    }
  }

  // ---------------------------------------------------------------- deaths and hits of the own player
  function killActor(pl) {
    const now = clock();
    const lh = lastHit.get(pl.id);
    let cause = {};
    if (lh && now - lh.t < 0.5) cause = lh;
    else if (lastBlast && now - lastBlast.t < 0.5) cause = { blast: lastBlast.p };
    pl.alive = false;
    pl.thrown = null;
    stopRide(pl);
    pl.tag.visible = false;
    pl.actor.die(cause);
  }

  // The own player died: his body stays where he was, and the view leaves it (deathView.js). Call it before the state of
  // the living player is cleared: the body has his weapon and his vest.
  function startDeath(by, w) {
    endDeath();
    stopRide(mine);
    const eye = camera.position.clone(), v = ctx.view(), feet = ctx.feet(), att = players.get(by);
    _ray.origin.copy(eye);
    const room = world.rayDistance((_ray.direction.set(0, 1, 0), _ray), 6);
    _ray.origin.y += 90;
    const roof = _ray.origin.y - world.rayDistance((_ray.direction.set(0, -1, 0), _ray), 90);
    const body = actors.create(myLook);
    body.setWeapon(ctx.seatState() ? -1 : cur, ownMods(cur));
    body.setArmor(armor > 0);
    Object.assign(_own, { pos: feet, yaw: v.yaw, pitch: v.pitch, crouched: v.crouched, prone: !!v.prone, swims: v.swims, ladder: null, mounted: false, vel: ctx.velocity, onFloor: true });
    actors.beginFrame(camera);
    if (ctx.seatState()) seatFields(_own, ctx.seatState(), v.yaw, true);
    body.update(0.25, _own);      // the pose of the moment, past the crossfade from `Idle`
    if (!ctx.seatState()) {
      if (att && isBullet(w)) lastHit.set(myId, { dir: new THREE.Vector3().subVectors(feet, att.pos), point: eye.clone().setY(feet.y + 1.2), part: 'chest', w: GUNS[w].id, t: clock() });
      killActor({ id: myId, actor: body, tag: body.group });
      body.group.visible = true;
    }
    death = { t0: clock(), flight: createFlight({ eye, yaw: v.yaw, pitch: v.pitch, room, roof: roof > eye.y + 0.3 ? roof : null, total: RESPAWN }), body };
  }
  function endDeath() {
    if (!death) return;
    death.body.dispose();
    lastHit.delete(myId);
    death = null;
    hud.grade(0, 0);
  }
  function moveDeath(dt) {
    if (!death) return;
    const seat = ctx.seatState();
    if (!death.body.alive) death.body.update(dt, null);
    else if (seatFields(_own, seat, _own.yaw, true)) death.body.update(dt, _own);
  }

  // View punch away from the attacker and a blood vignette, by the damage.
  function hurtView(by, dmg) {
    const k = 0.04 * dmg / 25;
    const att = players.get(by);
    const v = ctx.view();
    if (att) {
      const f = ctx.feet();
      _v3.subVectors(f, att.pos).setY(0);
      if (by !== myId) hud.hurtFrom(Math.atan2(_v3.x, _v3.z));
      const len = _v3.length() || 1;
      const fx_ = -Math.sin(v.yaw), fz = -Math.cos(v.yaw);
      const along = (_v3.x * fx_ + _v3.z * fz) / len;            // + = the shot came from behind
      const right = (_v3.x * -fz + _v3.z * fx_) / len;           // + = pushed to the right
      punch.pitch += -along * k;
      punch.yaw += -right * k;
    } else punch.pitch += k;
    punch.t = 0.3;
    const el = ui.blood;
    el.classList.add('on');
    el.style.opacity = String(Math.min(0.8, dmg / 60));
    setTimeout(() => {
      el.classList.remove('on');
      el.style.opacity = '0';
    }, 60);
  }
  const _v3 = new THREE.Vector3();
  const _offset = { pitch: 0, yaw: 0 };
  const _casters = [];

  const net = createNet({
    onOpen: () => {
      net.send({ t: 'join', name: myName, spec: mode === 'spec', look: myLook, lang: lang(), v: PROTO, k: kit.k, m: kit.m, n: partCounts(ctx.meta), ...access });
      access = {};       // the code word does not stay in the memory
    },
    onClose,
    onEvent,
    onSnapshot,
    onCars,
    onZombies: (view) => Z.onPoses(view),
  });

  onLang((l) => {
    net.send({ t: 'lang', l });
    if (signed) net.send({ t: 'save', lang: l });
    showStats();
    showOnline();
  });

  // ---------------------------------------------------------------- the zombies (zombies.js)
  const _me = { id: 0, alive: false, feet: null, yaw: 0, prone: false, crouched: false, seat: null };
  let daze = 0;           // 0..1: a scream blurs the view
  const lampOn = () => { if (!torch && !device && ctx.autumn.state().day < 0.35) { torch = true; audio.play('light_click'); } };
  const folk = createFolk({ ...ctx, net, hud, icon, zombie: (id) => Z.all.get(id) ?? null, leads: (id) => quests.leads(id), needsBag: (id) => quests.needsBag(id), seated: (st, seat) => seatFields(st, seat, V ? V.yaw(seat.c) + V.facing(seat.c, seat.s) : 0, false) });
  const Z = createZombies({
    folk, nameSprite,
    ...ctx, net,
    me: () => {
      const v = ctx.view();
      _me.id = myId;
      _me.alive = mode === 'play' && alive;
      _me.feet = ctx.feet();
      _me.yaw = v.yaw;
      _me.prone = v.prone;
      _me.crouched = v.crouched;
      _me.seat = ctx.seatState();
      return _me;
    },
    playerAt: (id) => players.get(id)?.pos ?? null,
    openDoor(d, from) {
      d.target = d.openAngle;
      if (d.town !== undefined) { ctx.detail.useDoor(d); net.send({ t: 'tset', k: 'door', i: d.town, v: d.target }); }
      else sendSet('door', ctx.doors.indexOf(d), d.target);
      audio.play('wall_debris', _p.copy(from).setY(from.y + 1), 0.6);
    },
    hitMark(head) {
      flashHit();
      audio.play('ui_hit', null, head ? 1 : 0.6);
    },
    lastBlast: () => lastBlast && { p: lastBlast.p, age: clock() - lastBlast.t },
    /** The horde comes in the dark: the lamp goes on by itself. */
    lamp: lampOn,
    daze: (k) => { daze = Math.min(1, Math.max(daze, k)); },
  });

  // ---------------------------------------------------------------- the ambushes on the road, the survivors (ambush.js, folk.js)
  const ambush = createAmbush({ ...ctx, Z, me: () => _me, title: Z.title, lamp: () => lampOn(), lit: () => torch || device, daze: (k) => { daze = Math.min(1, Math.max(daze, k)); } });

  // ---------------------------------------------------------------- the people and the quests (quests.js)
  const quests = createQuests({
    ...ctx, net, me: () => Object.assign(_me, { id: myId, alive: mode === 'play' && alive, feet: ctx.feet(), yaw: ctx.view().yaw, seat: ctx.seatState() }),
    playerAt: (id) => players.get(id)?.pos ?? null, nameOf, siege: () => (Z.here() ? Z.state.st : 'idle'), lurkers: () => Z.lurkers(), folk, carAt: (c) => V?.cars[c]?.pos ?? null,
  });

  // ---------------------------------------------------------------- cars: the hooks of vehicles.js
  const _bodies = [];
  if (V) {
    V.onRun = (c, id, v) => net.send({ ...(id > BODY_ID ? { t: 'zrun', z: id - BODY_ID } : { t: 'run', id }), c, v: Math.round(v * 100) / 100 });
    V.onCrash = (m) => {
      if (net.connected) { net.send({ t: 'crash', ...m }); return; }
      // offline: the dents, nobody flies out
      for (const x of m.o ? [m, { ...m, ...m.o }] : [m]) V.crash(x.c, { ...x, lost: 0, dent: Math.abs(x.d[1]) <= 0.7 });
    };
    V.onWake = (c) => net.send({ t: 'cwake', c });
    V.onRest = (c) => net.send({ t: 'crest', c });
    V.onFlood = (c, v, deep) => net.send({ t: 'flood', c, v, deep });
    V.sendNow = (c) => net.sendCar(V.packState(c, carBuf));
    // the living remote players outside the cars: a car can run them over
    V.remoteBodies = () => {
      _bodies.length = 0;
      for (const pl of players.values()) if (pl.alive && !pl.seat && pl.id < DUMMY_ID) _bodies.push({ id: pl.id, pos: pl.pos, vel: pl.vel, crouched: pl.crouched });
      Z.carBodies(_bodies);
      return _bodies;
    };
  }

  // ---------------------------------------------------------------- the seat wheel (key E at a car)
  function makeSeatWheel(kind = 0) {
    const ratio = Math.min(2, window.devicePixelRatio || 1);
    seatWheel = seatWheels[kind] ??= createWheel($('wheel'), SEATS[kind].map((name, s) => ({ get name() { return t(name); }, key: String(s + 1), icon: drawSeatIcon(s, 150, 62, ratio, kind) })));
  }
  const seatText = (s) => {
    const id = V?.cars[seatCar]?.seats[s] ?? 0;
    return id ? nameOf(id) : '';
  };
  /** Key E at car `c`: the seat wheel, on the first free seat. */
  function openSeats(c) {
    if (!V?.cars[c] || (mode === 'play' && !alive)) return;
    const C = V.cars[c];
    if (C.st === 1) { toast([icon('car'), icon('fire2', 'bad')], t('car.burning')); return; }
    if (C.st === 2) { toast([icon('car', 'ban')], t('car.burnt')); return; }
    if (C.over) { toast([icon('car', 'over'), icon('boom', 'bad')], t('car.over')); return; }
    if (C.flood > 0.3) { toast([icon('car'), icon('water')], t('car.flooded')); return; }
    makeSeatWheel(C.kind);
    wheel?.hide();
    seatCar = c;
    firing = false;
    const free = C.seats.findIndex((id) => !id);
    seatWheel.show(Math.max(0, free), seatText);
    activeWheel = seatWheel;
    audio.play('ui_click');
  }
  function pickSeat(s) {
    seatWheel?.hide();
    activeWheel = null;
    const C = V?.cars[seatCar];
    if (!C || s < 0 || s >= C.seats.length) return;
    const old = ctx.seatState(), inside = !!old && old.c === seatCar;
    if (inside && old.s === s) return;
    if (C.seats[s]) { toast([icon('stand', 'ban')], t('car.taken')); return; }
    if (inside) moving = clock();
    if (mode === 'play' && welcomed) net.send({ t: 'sit', c: seatCar, s });
    else {
      // offline: at once
      if (inside) V.setSeat(seatCar, old.s, 0);
      V.setSeat(seatCar, s, V.me);
      sitDown(mine, seatCar, s, ctx.feet(), ctx.view().yaw);
      ctx.enterSeat(seatCar, s);
    }
  }
  /** The keys 1..5 in a BTR: the 3 seats of the crew, then the next free seat of the troops. */
  function moveSeat(i) {
    const at = ctx.seatState(), { seats } = V.cars[at.c];
    let to = i;
    if (i >= CREW) {
      const n = seats.length - CREW, from = at.s >= CREW ? at.s - CREW + 1 : 0;
      to = Array.from({ length: n }, (_, k) => CREW + (from + k) % n).find((s) => !seats[s]) ?? -1;
      if (to < 0) { toast([icon('stand', 'ban')], t('car.taken')); return; }
    }
    seatCar = at.c;
    pickSeat(to);
  }
  /** Key E in a car: out (the server frees the seat; offline at once). */
  function leaveSeat() {
    const seat = ctx.seatState();
    if (!seat) return;
    moving = -9;
    if (V.locked(seat.c)) { toast([icon('closed', 'ban'), icon('water'), `${Math.floor(V.cars[seat.c].flood * 100)}%`], t('car.stuck')); return; }
    if (mode === 'play' && welcomed) net.send({ t: 'unsit' });
    else {
      V.setSeat(seat.c, seat.s, 0);
      const { c, s } = seat;
      ctx.exitSeat(c, s, false);
      getOut(mine, c, s);
    }
  }
  const pickActive = (i) => (activeWheel === seatWheel ? pickSeat(i) : selectWeapon(list[i]));

  function start(newMode, name, look = 0, how = {}) {
    clearTimeout(retryTimer);
    clearWorld();
    access = how;
    signed = false;
    mode = newMode;
    myName = name;
    myLook = look;
    if (newMode === 'play') setLook(look);
    ctx.onMode(newMode);
    net.connect();
  }

  // ---------------------------------------------------------------- warm-up (loading, main.js)
  // The first use of a shader program stops the game while the driver compiles it: 0.1–0.8 s for a building
  // material. The loading shows the things of the first minute in front of the camera (the canvas is hidden): the
  // carried weapons, a player of each body, a rocket, the charges. `shaderSamples` has the rest: main.js compiles it
  // while the game runs.
  const WARM_ID = -1;           // charges, items and players of the warm-up have negative ids
  let warm = null;
  /** Starts the warm-up in front of `at` = { x, feet, z } (the view to +z). */
  function warmStart({ x, feet, z }) {
    warm = { shell: null, dummies: [], frame: 0, list: [] };     // `warmEnd` removes what is there, also after a fault
    audio.silent(true);
    const shell = warm.shell = actors.pg7v();
    shell.position.set(x - 1, feet + 1.5, z + 3);
    scene.add(shell);
    addCharge({ id: WARM_ID, by: 0, p: [x + 0.5, feet + 1.2, z + 2], n: [0, 0, -1], fuse: 10 }, clock());
    addCharge({ id: WARM_ID - 1, by: 0, p: [x + 0.8, feet + 1.2, z + 2], n: [0, 0, -1], fuse: 0 }, clock());
    addItem({ id: WARM_ID, k: ARMOR_KIND, p: [x - 2, feet, z + 3] });
    ['m', 'f'].forEach((body, i) => {
      const look = actors.looks.findIndex((l) => l.body === body);
      if (look < 0) return;
      const id = WARM_ID - i;
      addPlayer(id, '', look);
      const pl = players.get(id);
      putPlayer(pl, x - 1 + 2 * i, feet, z + 5, 0);
      setPose(pl, false, true, HELD[i], i === 0);
      warm.dummies.push(id);
    });
    setLook(myLook);
    warm.list = carried(kit).filter(isHeld).map((w) => ({ w, mods: kit.m[w] }));
    if (!wheel) makeWheel();        // the icons are drawn from the models once
    makeSeatWheel();
  }
  const WARM_FRAMES = 3;        // frames for each gun of the list
  /**
   * One frame of the warm-up: the first-person weapons in turn, with the muzzle flash, from the hip and in the sights,
   * the laser and the light on, and the C4 in the hand.
   */
  function warmFrame() {
    const i = Math.floor(warm.frame / WARM_FRAMES), g = warm.list[i % warm.list.length];
    testWeapon = g.w;
    testMods = g.mods;
    device = true;
    aimHeld = active = true;
    ads = adsE = warm.frame % WARM_FRAMES ? 1 : 0;
    adsW = g.w;
    warm.frame++;
    showWeapon();
    c4Hand.visible = detonator.visible = true;
    fp.flashT = 1;
  }
  function warmEnd() {
    if (!warm) return;
    if (warm.shell) scene.remove(warm.shell);
    removeCharge(WARM_ID);
    removeCharge(WARM_ID - 1);
    removeItem(WARM_ID);
    for (const id of warm.dummies) removePlayer(players.get(id));
    if (fp) fp.flashT = 0;
    testWeapon = -1;
    testMods = null;
    device = aimHeld = false;
    ads = adsE = 0;
    devices.clear();
    showWeapon();
    audio.silent(false);
    warm = null;
  }

  // Each gun as built, then each sight, muzzle and grip, the skins, the laser and the light.
  function allGuns() {
    const out = HELD.map((w) => ({ w, mods: defaultMods(w) }));
    const seen = new Set();
    for (const w of HELD) for (const s of [SIGHT, MUZZLE, UNDER, SIDE, SKIN]) for (const v of options(w, s)) {
      const key = `${s}|${v}`;
      if (!v || seen.has(key)) continue;
      seen.add(key);
      const mods = defaultMods(w);
      mods[s] = v;
      // modules of other slots that this gun shows first go on it too: fewer guns in the list
      const last = out[out.length - 1];
      if (out.length > HELD.length && last.w === w && !last.set.has(s)) { last.mods[s] = v; last.set.add(s); } else out.push({ w, mods, set: new Set([s]) });
    }
    return out;
  }
  /**
   * A group that no scene has, for the shader queue (main.js `prepareRest`): all guns with all modules and skins, and
   * what comes into the scene at its first use. It also draws the icons of the inventory.
   */
  async function shaderSamples() {
    const g = new THREE.Group(), line = new THREE.BufferGeometry().setAttribute('position', new THREE.BufferAttribute(new Float32Array(6), 3));
    // the led, the screen and the name of a player lose their materials with their owner: these keep the programs
    g.add(new THREE.Line(line, tracerMat), new THREE.Line(line, brightMat), nameSprite(''), new THREE.Mesh(ledGeo, new THREE.MeshBasicMaterial({ color: 0x220000 })),
      new THREE.Mesh(screenGeo, new THREE.MeshBasicMaterial({ map: screenTexture(), toneMapped: false })), ...devices.samples());
    for (const { w, mods } of allGuns()) {
      g.add(actors.fitted(w, mods).obj);
      await pause();
    }
    // the zombies download now: the game runs already
    await Z.preload()?.then(() => g.add(Z.bodies.samples()), (e) => console.error('zombies', e));
    g.traverse((o) => { if (o.isMesh) o.castShadow = true; });
    for (let w = 0; w < GUNS.length; w++) {
      iconOf(w, defaultMods(w));
      await pause();
    }
    return g;
  }

  // ---------------------------------------------------------------- scripted checks (k16.test, ?debug only)
  let nextDummy = DUMMY_ID;
  const test = {
    /** An offline player that stands still: { look, feet, yaw, weapon index (255 = none), armour, modules of the weapon }. */
    dummy(look, x, feet, z, yaw = 0, weapon = NO_WEAPON, armored = false, pitch = 0, mods = null) {
      const id = nextDummy++;
      addPlayer(id, t('hud.dummy', { n: id - DUMMY_ID + 1 }), look, GUNS.map((_, w) => (w === weapon && mods) || defaultMods(w)));
      const pl = players.get(id);
      putPlayer(pl, x, feet, z, yaw);
      pl.pitch = pitch;
      setPose(pl, false, true, weapon, armored);
      return id;
    },
    /** Moves a dummy (feet) with a velocity, for walk animations. */
    move(id, x, feet, z, yaw, vx = 0, vz = 0, crouched = false, prone = false) {
      const pl = players.get(id);
      putPlayer(pl, x, feet, z, yaw, vx, vz);
      pl.crouched = crouched;
      pl.prone = prone;
    },
    /** A dummy takes seat `s` of car `c`, or gets out (`s` < 0). */
    seat(id, c, s) {
      const pl = players.get(id);
      if (s < 0) {
        const was = pl.seat;
        V.setSeat(c, was.s, 0);
        const p = V.exitPoint(c, was.s);
        putPlayer(pl, p.x, p.feet, p.z, pl.yaw);
        pl.seat = null;
        getOut(pl, c, was.s);
      } else {
        V.setSeat(c, s, id);
        pl.seat = { c, s };
        sitDown(pl, c, s, pl.pos, pl.yaw);
      }
    },
    /** A dummy in water, with the gun on a sill, that looks round a corner (−1 or 1), or in the air (`vy`): what `move` does not say. */
    body(id, { swims = false, mounted = false, peek = 0, vy = 0 }) {
      const pl = players.get(id);
      Object.assign(pl, { swims, mounted, peek });
      pl.track.rest.y = vy;
    },
    /** A dummy does ACTS `name`, `plant`, `fire` or `reload`. */
    act(id, name) {
      const a = players.get(id).actor;
      if (name === 'reload') a.reloadAnim(false, 2.4);
      else if (name === 'plant') a.plant();
      else if (name === 'fire') a.fireAnim(a.weapon);
      else a.playAct(name);
    },
    actor: (id) => players.get(id).actor,
    /** The laser or the light of a dummy, or of the own gun (`id` null). */
    device(on, id = null) {
      if (id === null) device = on;
      else players.get(id).device = on;
    },
    remove(id) {
      const pl = players.get(id);
      if (pl) removePlayer(pl);
    },
    /** The first-person weapon without the server, with the modules `mods` (default: those of the kit); -1 = none. */
    equip(w, mods = null) {
      if (!fp) setLook(myLook);
      testWeapon = w;
      testMods = mods;
      showWeapon();
    },
    look(l) {
      myLook = l;
      setLook(l);
      showWeapon();
    },
    /**
     * Plays clip `name` (fire, reload, reload_empty, draw) of the first-person weapon (`dur` s, default its own
     * length); with `id` the clip of an offline player (dummy). False when the weapon has no such clip.
     */
    clip(name, dur = 0, id = null) {
      if (id !== null) {
        const a = players.get(id)?.actor;
        return a ? (name === 'fire' ? (a.fireAnim(a.weapon), true) : a.over.play(name, dur)) : false;
      }
      return fp ? fp.over.play(name, dur) : false;
    },
    /**
     * The local bullet of gun `w` along the view, without spread, sway, network and ammo. It flies to its
     * end at once (steps of 1/240 s).
     */
    shoot(w = 0) {
      camera.updateMatrixWorld(true);
      _o.copy(camera.getWorldPosition(new THREE.Vector3()));
      const b = addBullet(true, 0, myId, w, _o, aimDir(_d, w, true), null, ownMods(w));
      if (!effective(w, ownMods(w)).quiet) muzzleLight(w, fp?.muzzleWorld(new THREE.Vector3()) ?? _o, _d, _o);
      let res = null;
      while (!res) res = advance(b, 1 / 240);
      const tr = res.tr;
      const hit = landOwn(b, res, false);
      return {
        surface: tr && !tr.target ? tr.info.surface : null, panes: b.g, lamps: b.l, p: point(b.p), rico: b.rico,
        hit: tr?.target ? { id: hit, part: tr.target.h.part, uv: tr.target.pl.actor.lastWoundUv ?? null } : null,
      };
    },
    /** Injects a server event (for example `shot` and `rico` of a dummy). */
    event(ev) {
      onEvent(ev);
    },
    /** Screen position (NDC x, y) of the sight of the first-person weapon, or null. */
    sight: () => fp?.sightNdc() ?? null,
    kill(id) {
      const pl = players.get(id);
      if (pl) killActor(pl);
    },
    respawn(id) {
      const pl = players.get(id);
      if (!pl) return;
      pl.actor.respawn();
      setPose(pl, false, true, pl.weapon === NO_WEAPON ? NO_WEAPON : pl.weapon, pl.armored);
      pl.alive = true;
    },
    /** A rocket blast at a point, the rocket flew along (dx, dy, dz): effects, light, glass and the push of ragdolls, no damage; `c4` = a charge on a surface; `hole`, `crater` = as the server sends them. Local only. */
    blast(x, y, z, dx = 0, dy = -1, dz = 0, { c4 = false, hole = 0, crater = 0 } = {}) {
      const p = new THREE.Vector3(x, y, z), jet = new THREE.Vector3(dx, dy, dz).normalize();
      const was = blastHit(p, jet), ground = destruction.blast([x, y, z], c4 ? 3 : 1, hole, crater, c4 ? null : jet, was);
      blastMark(p, jet, c4 ? 'c4' : 'heat', !c4, ground, c4 ? 1.35 : 0.62, was, hole);
      for (const i of glass.panesNear(p, 5)) glass.breakPane(i, null, null, 3, p);
      lastBlast = { p, t: clock() };
    },
    stats() {
      let wounds = 0;
      for (const pl of players.values()) for (const rec of pl.actor.wounds.values()) wounds += rec.list.length;
      return { ...fx.stats(), ...glass.stats(), ...actors.stats(), wounds };
    },
    players,
  };

  // The weapon that can go to the eye now, or -1.
  function aimWeapon() {
    if (hidden || throwView?.active) return -1;
    if (testWeapon >= 0) return isHeld(testWeapon) ? testWeapon : -1;
    const seat = ctx.seatState();
    if (seat && (seat.view !== 'fp' || seat.s === 0 || inBtr())) return -1;      // the sights only from the eye, not at the wheel
    return mode === 'play' && alive && active && isHeld(cur) ? cur : -1;
  }
  const canAim = () => aimWeapon() >= 0;

  // The bipod: it opens by itself when the player lies still or puts the gun on a sill, and folds when he moves or gets up.
  let legsT = 0;
  function moveBipod(dt, motion) {
    const w = testWeapon >= 0 ? testWeapon : cur;
    const can = isHeld(w) && effective(w, ownMods(w)).bipod && (mv.prone || mv.mounted) && mv.onFloor && mv.speed < 0.2 && !hidden;
    stillFor = can ? stillFor + dt : 0;
    const open = stillFor > LEGS_WAIT;
    if (open !== legsOpen) {
      legsOpen = open;
      if (isHeld(w)) audio.play('bipod');
    }
    legsT = Math.max(0, Math.min(1, legsT + (open ? dt : -dt) / LEGS_WAIT));
    const on = open && legsT >= 1;
    if (on !== deployed) {
      deployed = on;
      showStats();
    }
  }

  // The weapon goes to the eye (or back) in `adsTime`; the view zooms with it. The recoil of the view returns.
  function updateAim(dt, motion) {
    const w = aimWeapon();
    if (w !== adsW) {
      ads = 0;
      adsW = w;
    }
    if (w >= 0) {
      const rate = dt / effective(w, ownMods(w)).adsTime;
      ads = aimHeld && !reload ? Math.min(1, ads + rate) : Math.max(0, ads - rate);      // no sights while it reloads
    }
    adsE = ads * ads * (3 - 2 * ads);
    const fov = ctx.sightFov(dt, HIP_FOV) ?? (w >= 0 ? THREE.MathUtils.lerp(HIP_FOV, effective(w, ownMods(w)).fov, adsE) : HIP_FOV);
    if (Math.abs(fov - camera.fov) > 1e-4) {
      camera.fov = ctx.fpCamera.fov = fov;
      camera.updateProjectionMatrix();
      ctx.fpCamera.updateProjectionMatrix();
    }
    heat = Math.max(0, heat - HEAT_DECAY * dt);
    since += dt;
    debt = Math.max(0, debt - Math.max(0, motion.dy));     // the player pulls the mouse down: less to return
    if (since > recoverDelay && debt > 0) {
      const rec = debt * (1 - Math.exp(-dt / RECOVER_TAU));
      debt -= rec;
      ctx.turn(0, -rec);
    }
  }

  function selectWeapon(i) {
    wheel?.hide();
    if (throwView?.active) {
      if (throwView.phase === 'draw' || throwView.phase === 'hold') dropGrip();      // the grenade goes back to the vest
      return;
    }
    if (!alive || !list.includes(i) || !(ammo[i] >= 0)) return;      // also an index that is not a weapon
    if (cur !== i) {
      burst = 0;
      hud.slots(list, i);
      audio.play('weapon_switch');
      if (reload) reload = null;                // the reload stops; the magazine keeps its rounds
    }
    cur = pref = i;
    showWeapon();
    if (ammo[i] === 0) startReload(i);
    showStats();
  }

  // ---------------------------------------------------------------- weapon wheel (middle mouse button)
  // Press and hold, point at a weapon, release: that weapon. A short click leaves the wheel open: then the left or the
  // middle button takes the weapon under the pointer, the right button closes it.
  function makeWheel() {
    const ratio = Math.min(2, window.devicePixelRatio || 1);
    wheel = createWheel($('wheel'), list.map((w, i) => ({ get name() { return gunName(w); }, key: String(i + 1), icon: iconOf(w, kit.m[w], ratio) })));
  }
  /** The icon (canvas) of weapon `w` with the modules `mods`; drawn once for each combination. */
  const icons = new Map();
  function iconOf(w, mods, ratio = Math.min(2, window.devicePixelRatio || 1)) {
    // the skin, the rounds and what the side view does not show make no new icon
    const key = `${w}|${mods.slice(0, MAG + 1).join()}`;
    let icon = icons.get(key);
    if (!icon) {
      const model = w === C4 ? (c4Models ? c4Models.charge.clone() : new THREE.Group()) : actors.fitted(w, mods).obj;
      icons.set(key, icon = drawIcon(model, w === C4 ? { yaw: -0.6, pitch: 0.55 } : 'side', 150, 62, ratio));
    }
    return icon;
  }

  // ---------------------------------------------------------------- the kit (inventory.js)
  /** The own kit becomes `next`: at once here, KIT_WAIT ms after the last change on the server. No magazine is filled. */
  function setKit(next, keep = true) {
    const old = kit;
    kit = sanitizeKit(next, purse.own);
    list = carried(kit);
    if (keep) saveKit(kit);
    for (let w = 0; w < GUNS.length; w++) {
      if (old.m[w].join() === kit.m[w].join()) continue;
      if (reload?.w === w) {
        reload = null;
        fp?.stopReload();
      }
      if (ammo[w] > E(w).mag) ammo[w] = E(w).mag;
    }
    if (!list.includes(pref)) pref = kit.k[0];
    if (cur >= 0 && !list.includes(cur)) {
      reload = null;
      cur = pref;
    }
    if (cur >= 0 && !E(cur).modes[modeAt[cur]]) modeAt[cur] = 0;
    burst = 0;
    if (cur < 0 || mod(kit.m[cur], SIDE).id === 'none') device = false;
    wheel?.hide();
    wheel = null;                // new sectors and icons at the next use
    showWeapon();
    showStats();
    if (mode !== 'play' || !welcomed) return;
    clearTimeout(kitTimer);
    kitTimer = setTimeout(flushKit, KIT_WAIT);
  }
  /** The changed kit goes to the server now: before a shot, a reload, a new weapon in the hand. */
  function flushKit() {
    if (!kitTimer) return;
    clearTimeout(kitTimer);
    kitTimer = 0;
    net.send({ t: 'kit', k: kit.k, m: kit.m });
    if (signed) net.send({ t: 'save', kit: { k: kit.k, m: kit.m } });
  }

  // ---------------------------------------------------------------- the laser and the light on the guns
  const devices = createDevices({
    scene, camera, lights: ctx.lights,
    trace(o, d, range, id) {
      let dist = reachInfo(o, d, range).dist;
      _ray.origin.copy(o);
      _ray.direction.copy(d);
      for (const pl of players.values()) {
        if (!pl.alive || pl.id === id || !pl.actor.alive) continue;
        const h = pl.actor.raycast(_ray, dist);
        if (h) dist = h.dist;
      }
      return Z.raycast(_ray, dist)?.h.dist ?? dist;
    },
  });
  const _from = new THREE.Vector3(), _eye = new THREE.Vector3(), _way = new THREE.Vector3();
  function moveDevices() {
    const w = testWeapon >= 0 ? testWeapon : cur;
    if (device && !hidden && fp && isHeld(w) && fp.beamWorld(_from)) {
      _eye.copy(camera.position);
      devices.set(-1, fp.S.side, _from, _eye, aimLine(_way), true);
    }
    if (torch && mode === 'play' && alive && !ctx.seatState()) devices.set(-2, 'light', _from.copy(camera.position), _eye.copy(camera.position), _way.set(0, 0, -1).transformDirection(camera.matrixWorld), true, 1.5);
    for (const pl of players.values()) {
      if (!pl.device || !pl.alive || pl.seat) continue;
      const side = pl.actor.S?.beam ? pl.actor.S.side : 'light';      // a gun without a device: the lamp on his chest
      if (pl.pos.distanceToSquared(camera.position) > (side === 'laser' ? LASER_REACH : LAMP_REACH) ** 2) continue;
      pl.actor.group.updateMatrixWorld(true);
      if (pl.actor.S?.beam) pl.actor.beamWorld(_from);
      else _from.copy(pl.pos).add(_way.set(-Math.sin(pl.yaw) * 0.2, pl.crouched ? 0.8 : 1.3, -Math.cos(pl.yaw) * 0.2));
      _eye.copy(pl.pos).y += pl.prone ? 0.42 : pl.crouched ? 0.76 : 1.63;
      const c = Math.cos(pl.pitch);
      _way.set(-Math.sin(pl.yaw) * c, Math.sin(pl.pitch), -Math.cos(pl.yaw) * c);
      devices.set(pl.id, side, _from, _eye, _way, false);
    }
    devices.sweep();
  }
  /** The line of the own shot without the spread and the zero angle: the view and the breath sway. */
  function aimLine(out) {
    out.set(0, 0, -1).transformDirection(camera.matrixWorld);
    const off = fp?.aimOff;
    if (off) {
      _right.setFromMatrixColumn(camera.matrixWorld, 0);
      _up.setFromMatrixColumn(camera.matrixWorld, 1);
      out.addScaledVector(_up, off.pitch).addScaledVector(_right, -off.yaw).normalize();
    }
    return out;
  }
  const canWheel = () => mode === 'play' && alive && welcomed;
  // ---------------------------------------------------------------- the guns of the BTR (btrGuns.js)
  const vguns = createVehicleGuns({
    V, world, camera, fx, audio, lights: ctx.lights, clock, seat: () => ctx.seatState(),
    reach(o, d, range, skip) {
      const t = Math.min(reachInfo(o, d, range, false).dist, V.ray(o, d, range, skip).find((h) => h.kind !== 'pane')?.t ?? range);
      return firstLiving(o, d, t, skip)?.h.dist ?? t;
    },
    ready: () => active && !hidden && !activeWheel?.open && !ctx.boarding() && (mode === 'play' ? alive : V.offline),
    send: (msg) => { if (mode !== 'play' || !welcomed) return false; net.send(msg); return true; },
    shoot(k, o, d, c) {
      const { w } = VGUNS[k], b = addBullet(true, ++shotSeq, myId, w, o, d, null, undefined, c);
      net.send({ t: 'fire', w, o: point(o), d: unit(d), s: b.s });
    },
  });
  // where the crews look: the turret of each BTR turns there
  if (V) {
    const own = { yaw: 0, pitch: 0 };
    V.lookOf = (id) => {
      if (id === V.me) return Object.assign(own, ctx.gunWay());
      return players.get(id) ?? null;
    };
  }

  function wheelDown() {
    if (activeWheel?.open) {
      pickActive(activeWheel.hover);
      return;
    }
    if (inBtr()) { openSeats(ctx.seatState().c); return; }      // inside: another seat
    if (!canWheel()) return;
    if (!wheel) makeWheel();
    firing = false;
    wheel.show(list.indexOf(cur), (i) => magText(list[i]));
    activeWheel = wheel;
    audio.play('ui_click');
  }
  function wheelUp() {
    if (activeWheel?.open && activeWheel.moved) pickActive(activeWheel.hover);
  }

  return {
    get mode() { return mode; },
    get alive() { return alive; },
    /** How the gun in the hand lies on a window sill: 'bipod', 'rest' (without a bipod), or null (it cannot). */
    get sillGun() {
      const w = restGun();
      return w < 0 ? null : effective(w, ownMods(w)).bipod ? 'bipod' : 'rest';
    },
    smash,
    /** The right mouse button is held and the weapon is (going) at the eye. */
    get aiming() { return aimHeld && ads > 0; },
    /** Aim down the sights, eased: 0 = hip .. 1 = at the eye. */
    get ads() { return adsE; },
    /** A magnifying sight is at the eye. */
    get scoped() { return adsW >= 0 && !!fp?.lens && adsE > 0.01; },
    /** Mouse turn factor: slower when the view is zoomed, and slower again in the scope. */
    get sensitivity() {
      return Math.tan(THREE.MathUtils.degToRad(camera.fov / 2)) / Math.tan(THREE.MathUtils.degToRad(HIP_FOV / 2)) * (this.scoped ? 0.6 : 1);
    },
    /** Walk speed factor: slower with the weapon at the eye. */
    get moveFactor() { return (aimHeld && canAim() ? 0.55 : 1) * (mode === 'play' && cur >= 0 ? E(cur).move : 1); },
    aim(down) { aimHeld = down; },
    /** The sights are asked for, also when the weapon cannot go to the eye yet. */
    get aimHeld() { return aimHeld; },
    /** Graphics option: items, rockets and charges cast shadows. */
    setShadows(on) {
      castShadows = on;
      const set = (root) => root.traverse((o) => { if (o.isMesh) o.castShadow = on; });
      for (const it of items.values()) set(it.mesh);
      for (const r of rockets.values()) set(r.mesh);
      for (const c of charges.values()) set(c.group);
      grenades.shadows = on;
    },
    /** Round trip to the server in ms, or null. */
    get ping() { return net.ping; },
    /** `access` = { pass } or { token } of the profile (profile.js), or nothing: a guest. */
    join: (name, look = 0, how = {}) => start('play', name, look, how),
    spectate: () => start('spec', ''),
    test,
    /** After the own death: puts the camera on its flight to the respawn. False = the player has his own eyes. */
    deathView() {
      if (!death) return false;
      const f = death.flight.at(clock() - death.t0);
      camera.position.copy(f.pos);
      camera.rotation.set(f.pitch, f.yaw, 0);
      hud.grade(f.gray, f.flash);
      return true;
    },
    /** Visual offsets of the view: the punch of a hit. */
    viewOffset() {
      _offset.pitch = punch.pitch + (throwView?.view.pitch ?? 0);
      _offset.yaw = punch.yaw + (throwView?.view.yaw ?? 0);
      return _offset;
    },
    fire(down) {
      if (down && activeWheel?.open) {        // the left button takes the sector of the open wheel
        pickActive(activeWheel.hover);
        return;
      }
      if (inBtr()) { firing = false; vguns.trigger(down); return; }
      firing = down;
      if (!down) return;
      if (burst > 0) return;            // a burst runs to its end
      if (cur >= 0 && fireMode(cur) === 'burst') burst = BURST;
      if (mode === 'play' && alive && active && cur >= 0 && ammo[cur] === 0 && !reload) audio.play('dry_fire');
      tryFire(clock());
    },
    /** Key R: a new magazine for the weapon in the hand, a new belt for the gun of the BTR. */
    reload() {
      if (inBtr()) vguns.reload();
      else if (cur >= 0) startReload(cur);
    },
    /** Key X in a BTR: the other gun. */
    nextVgun: () => vguns.next(),
    vguns,
    /** The weapon wheel or the seat wheel is open: the mouse moves its pointer, not the view. */
    get wheelOpen() { return !!activeWheel?.open; },
    /** Middle mouse button pressed / released. */
    wheelDown,
    wheelUp,
    /** Mouse movement (px) while the wheel is open. */
    wheelMove(dx, dy) { activeWheel?.move(dx, dy); },
    /** Closes the wheel without a change (right button, pause). */
    wheelClose() { activeWheel?.hide(); activeWheel = null; },
    /** Number key n (1..5 → 0..4): a seat of the open seat wheel, else a weapon. */
    digit(i) {
      if (activeWheel === seatWheel && seatWheel?.open) pickSeat(i);
      else if (inBtr()) moveSeat(i);
      else selectWeapon(list[i]);
    },
    openSeats,
    pickSeat,
    leaveSeat,
    /** Seat `s` of car `c` without the wheel (k16.vehicles.sit). */
    sitIn(c, s) {
      seatCar = c;
      pickSeat(s);
    },
    /** The page time line of the players and the cars: the server time to show now (no step of its clock). */
    serverTime: (now) => playout.peek(now),
    /** The weapon in the hand changed its visibility (a seat, a view). */
    refreshWeapon: () => showWeapon(),
    /** Key B: the next fire mode of the gun in the hand. */
    nextMode() {
      if (mode !== 'play' || !alive || cur < 0 || hidden) return;
      const { modes } = E(cur);
      if (modes.length < 2) return;
      modeAt[cur] = (modeAt[cur] + 1) % modes.length;
      burst = 0;
      audio.play('switch');
      toast([icon(MODE_ICONS[fireMode(cur)])], t('hud.mode', { mode: t(`mode.${fireMode(cur)}`) }));
      showStats();
    },
    /** Key N: the laser or the light of the gun in the hand on or off. */
    toggleDevice() {
      if (hidden || !(testWeapon >= 0 || (mode === 'play' && alive))) return;
      const w = testWeapon >= 0 ? testWeapon : cur;
      // a gun without a laser or a light: the lamp on the chest
      if (!isHeld(w) || mod(ownMods(w), SIDE).id === 'none') {
        device = false;
        torch = !torch;
      } else device = !device;
      audio.play('light_click');
      showGun();
    },
    // the inventory (inventory.js)
    get kit() { return kit; },
    setKit,
    flushKit,
    iconOf,
    /** The gun in the hand, or the one that comes at the next spawn. */
    get inHand() { return cur >= 0 ? cur : pref; },
    /** The inventory is open: the arms are away, no shot, no sights. */
    set hands(on) {
      hidden = !on;
      if (hidden) firing = aimHeld = false;
      showWeapon();
    },
    toast,
    /** Radio detonator: all own radio charges explode. */
    detonate() {
      if (mode !== 'play' || !alive) return;
      if (!myRadio()) {
        toast([icon('radio', 'ban')], t('c4.noRadio'));
        return;
      }
      detonatorShow = 0.8;
      showWeapon();
      audio.play('dry_fire');      // the button of the detonator
      net.send({ t: 'det' });
    },
    /** Next fuse for the charges planted from now on. */
    cycleFuse() {
      if (mode !== 'play' || !alive) return;
      fuse = (fuse + 1) % FUSES.length;
      audio.play('ui_click');
      toast([icon('c4'), ...fuseParts(FUSES[fuse])], t('c4.fuse', { fuse: fuseName(FUSES[fuse]) }));
      showStats();
    },
    act,
    /** Key G down (the pin) and up (the throw). */
    grip,
    /** Key H on foot: the next kind of grenade that he has. */
    nextNade() {
      if (throwView?.active) return;
      for (let i = 1; i <= NADES.length; i++) {
        const k = (nade + i) % NADES.length;
        if (!purse.gren[k]) continue;
        if (k !== nade) audio.play('ui_click');
        nade = k;
        break;
      }
      toast([icon(`gr${nade}`), String(purse.gren[nade])], t(`name.${NADES[nade].id}`));
      showStats();
    },
    setGear,
    grenades,
    get throwView() { return throwView; },
    ambush, folk,
    /** The points of ambushes and calls for help for the maps: { kind, x, z }. */
    signals: () => [...ambush.marks(), ...quests.calls()],
    /** { money, own, gren }: the purse as the server told it. */
    get purse() { return purse; },
    get armor() { return armor; },
    /** Buys item `id` in shop `s`; without a server at once and for nothing (?debug). */
    buy(s, id) {
      if (online()) { net.send({ t: 'buy', s, i: id }); return; }
      const w = GUNS.findIndex((g) => g.id === id), n = NADES.findIndex((k) => k.id === id), gren = [...purse.gren];
      if (n >= 0) gren[n]++;
      if (id === 'vest') armor = 100;
      const cost = GUNS[w]?.price ?? 0;
      setPurse({ money: purse.money - cost, own: w >= 0 ? purse.own | (1 << w) : purse.own, gren, gain: -cost, why: 'buy' });
    },
    /** E on a charge: defuse it. `true` = the key was used. */
    defuse() {
      const c = aimedCharge();
      if (!c) return false;
      net.send({ t: 'defuse', id: c.id });
      act('Use');
      return true;
    },
    /** The charge in reach: { parts (a function: the pictograms), text } or null. */
    chargeHint() {
      const c = aimedCharge();
      if (!c) return null;
      const left = c.end ? Math.max(0, Math.ceil(c.end - clock())) : 0;
      return {
        parts: () => [icon('c4', 'ban'), ...(c.end ? [icon('timer'), String(left)] : [icon('radio')])],
        text: t(c.by === myId ? 'c4.defuseOwn' : 'c4.defuse', { fuse: c.end ? t('c4.timer', { n: left }) : t('c4.radio') }),
      };
    },
    selectWeapon,
    cycleWeapon(dir) {
      const now = clock();
      if (!dir || now - lastWheel < 0.15) return;       // a trackpad sends a burst of wheel events
      lastWheel = now;
      if (inBtr()) { vguns.next(); return; }
      if (alive) selectWeapon(list[(Math.max(list.indexOf(cur), 0) + dir + list.length) % list.length]);
    },
    onDoor(i, a) {
      if (mode === 'play') sendSet('door', i, a);
    },
    /** The own player opened or closed curtain `i` (`a` = 1 open, 0 closed). */
    onCurtain(i, a) {
      if (mode === 'play') sendSet('curtain', i, a);
    },
    warmStart,
    warmFrame,
    /** Each gun and module of the warm-up was drawn. */
    get warmDone() { return !warm || warm.frame >= warm.list.length * WARM_FRAMES; },
    warmEnd,
    shaderSamples,
    zombies: Z, quests,
    /** 'start' = the own player can call the siege, 'stop' = one runs, null = neither. */
    get siegeCan() { return mode === 'play' && alive && welcomed ? (['prep', 'wave', 'rest'].includes(Z.state.st) ? 'stop' : Z.state.st === 'idle' ? 'start' : null) : null; },
    siege(on) { net.send({ t: 'siege', on }); },
    /** This connection has a profile: `forget` deletes it on the server; the player goes on as a guest. */
    get signed() { return signed && welcomed; },
    forget() {
      net.send({ t: 'forget' });
      signed = false;
      profile.clear(true);
    },
    /** The own player can restore the map: he has the profile RESTORE_NAME. */
    get canRestore() { return mode !== 'menu' && welcomed && signed && myName === RESTORE_NAME; },
    /** The button of the pause panel: the server rebuilds the houses and the yard and sends `rebuild` to all players. */
    restore() {
      if (this.canRestore) net.send({ t: 'restore' });
    },
    /** The own player can use the time and weather menu: not a spectator; alive, when the server has the clock. */
    get canSetEnv() { return mode === 'menu' || (mode === 'play' && (alive || !serverLights)); },
    /**
     * The time and weather menu: `change` = { hour (of the day, 0..24) } or { weather (index of WEATHERS) }.
     * `true` = the server sets it for all players (or the own player has no right); `false` = no server clock:
     * the caller sets it on this page.
     */
    sendEnv(change) {
      if (mode === 'spec') return true;
      if (mode === 'menu' || !serverLights) return false;
      if (alive) net.send({ t: 'env', ...change });
      return true;
    },
    /** The own player used wall switch `i`. */
    onSwitch(i, on) {
      if (mode === 'play' && serverLights) sendSet('sw', i, on ? 1 : 0);
    },
    /** The own player turned door `i` of a detailed house to the angle `a`, or used its switch `i`. */
    onTownDoor(i, a) {
      if (mode === 'play') net.send({ t: 'tset', k: 'door', i, v: a });
    },
    onTownSwitch(i, on) {
      if (mode === 'play' && serverLights) net.send({ t: 'tset', k: 'sw', i, v: on ? 1 : 0 });
    },
    /** The own player opened or closed stair panel `i`. */
    onPanel(i, open) {
      if (mode === 'play' && serverLights) sendSet('panel', i, open ? 1 : 0);
    },
    /** The own player switched meter `i` off or on. */
    onMeter(i, off) {
      if (mode === 'play' && serverLights) sendSet('meter', i, off ? 1 : 0);
    },
    /** The places of all that moves and casts a shadow: the own player, the other players, the bodies that fall. */
    casters() {
      _casters.length = 0;
      if (hasBody()) _casters.push(ctx.feet());
      for (const pl of players.values()) {
        if (pl.alive ? pl.actor.alive : pl.actor.ragdoll && !pl.actor.ragdoll.frozen) _casters.push(pl.pos);
      }
      // the cars that move near the camera
      for (const C of V?.cars ?? []) {
        if (C.vel.lengthSq() > 0.01 && C.pos.distanceToSquared(camera.position) < 3600) _casters.push(C.pos);
      }
      Z.casters(_casters);
      ctx.things.casters(_casters);
      return _casters;
    },
    /** The places [x, z] of all living players, the own one too, for the crowds of the world map (written into `out`). */
    crowd(out) {
      out.length = 0;
      if (mode === 'play' && alive) {
        const f = ctx.feet();
        out.push([f.x, f.z]);
      }
      for (const pl of players.values()) if (pl.alive && (pl.track.s.length || pl.seat)) out.push([pl.pos.x, pl.pos.z]);
      return out;
    },
    update(dt, now, isActive) {
      active = isActive;
      if (!active) firing = aimHeld = false;
      const motion = ctx.motion();
      mv.speed = motion.speed;
      mv.onFloor = motion.onFloor;
      mv.crouched = motion.crouched;
      mv.prone = !!motion.prone;
      mv.mounted = !!motion.mounted;
      moveBipod(dt, motion);
      updateAim(dt, motion);
      movePlayers(now, dt);
      Z.update(dt, now, playout.peek(now));
      if ((quests.people.size || folk.all.size) && !players.size) actors.beginFrame(camera);
      quests.update(dt, now);
      folk.update(dt);
      ambush.update(dt);
      if (daze > 0) {
        daze = Math.max(0, daze - dt / 2.5);
        punch.pitch += Math.sin(now * 23) * 0.004 * daze;
        punch.yaw += Math.sin(now * 17) * 0.004 * daze;
        punch.t = Math.max(punch.t, 0.1);
        if (!death) hud.grade(0.6 * daze, 0.12 * daze);
      }
      if (death && !players.size) actors.beginFrame(camera);
      moveDeath(dt);
      moveShade(dt, motion);
      moveRockets(now, dt);
      moveBullets(dt);
      vguns.update(dt, now);
      motion.sway = deployed || mv.mounted || mv.prone ? lying().sway : undefined;
      motion.legs = legsOpen;
      if (fp) fp.update(dt, motion, adsE);
      moveThrow(dt);
      moveDevices();
      ui.cross.classList.toggle('ads', adsE > 0.5);
      // the punch of a hit fades in 0.3 s
      if (punch.t > 0) {
        punch.t -= dt;
        const f = Math.exp(-dt / 0.1);
        punch.pitch *= f;
        punch.yaw *= f;
      } else punch.pitch = punch.yaw = 0;
      moveCharges(now);
      if (detonatorShow > 0) {
        detonatorShow -= dt;
        if (detonatorShow <= 0) showWeapon();
      }
      endReload(now);
      const dip = reloadDip(now);
      kick = Math.max(0, kick - 0.4 * dt);
      hand.position.z = -0.45 + kick;
      hand.position.y = -0.2 - 0.22 * (cur === C4 ? dip : 0);      // a new charge out of the bag
      // the thumb on the firing button
      detonator.position.z = 0.06 + (detonatorShow > 0.5 ? 0.04 : 0);
      if (wheel?.open && !canWheel()) wheel.hide();
      if (activeWheel && !activeWheel.open) activeWheel = null;
      const seat = ctx.seatState();
      if (mode === 'play' && alive) {
        if (!seat) pickNear(now);
        if (cur >= 0 && (burst > 0 || (firing && fireMode(cur) === 'auto'))) tryFire(now);
        if (now - lastSend >= SEND_DT) {
          // a steady 30 Hz also when the frames do not divide it (60 FPS: each 2nd frame)
          lastSend = now - lastSend > 2 * SEND_DT ? now : lastSend + SEND_DT;
          const f = ctx.feet(), v = ctx.view();
          // the server refuses a weapon that is not in the kit it knows
          if (cur !== sentCur) flushKit();
          sentCur = cur;
          const side = seat || Math.abs(v.peek) < 0.35 ? 0 : v.peek;
          net.sendState(f.x, f.y, f.z, v.yaw, v.pitch, (v.crouched ? 1 : 0) | (seat?.lean || side ? 2 : 0) | (v.prone ? 4 : 0) | (device || torch ? 8 : 0) | (v.under ? 16 : 0) | (v.swims ? 32 : 0) | (v.mounted || side > 0 ? 64 : 0), cur < 0 ? NO_WEAPON : cur);
        }
      }
      // the eye of a spectator: the server changes the garages only where nobody looks (no other page gets it)
      if (mode === 'spec' && net.connected && welcomed && now - lastSend >= SPEC_DT) {
        lastSend = now;
        const f = ctx.feet(), v = ctx.view();
        net.sendState(f.x, f.y, f.z, v.yaw, v.pitch, 0, NO_WEAPON);
      }
      // the cars that this page simulates: 30 frames a second while awake or driven
      if (V && net.connected && welcomed && now - lastCarSend >= SEND_DT) {
        lastCarSend = now - lastCarSend > 2 * SEND_DT ? now : lastCarSend + SEND_DT;
        for (const C of V.cars) {
          if (!V.isMine(C.c) || (C.asleep && !C.seats[0])) continue;
          net.sendCar(V.packState(C.c, carBuf));
        }
      }
      showCar(seat);
      showBody();
      showGun();
      hud.turn(ctx.lookYaw());
      const breath = fp && adsE > 0.9 ? fp.breath : null;
      hud.breath(breath === null ? null : Math.abs(breath), breath < 0);
      if (mode === 'play' && !alive && !welcomed) hud.dead(() => [icon('net')], 0, 0, t('net.connecting'));
      else if (mode === 'play' && !alive && deadUntil) {
        const own = killer === myId || killerW === DROWNED;
        const who = killName(killerW) ?? nameOf(killer), out = Z.here() && Z.state.lives === 0 && deadUntil <= now && ['wave', 'prep'].includes(Z.state.st);
        // no lives left in the siege: he waits for the rest
        if (out) hud.dead(() => [icon('skull'), t('siege.noLives')], 0, 0, t('siege.noLives'));
        else hud.dead(() => [icon('skull'), ...(own ? [] : [who]), ...(killName(killerW) ? [] : [causeIcon(killerW)])], Math.max(1, Math.ceil(deadUntil - now)), RESPAWN,
          own ? t('dead.own') : t('dead.by', { who }));
      } else hud.dead(null);
    },
    /** Dots on a floor plan; the 2D context is already in plan metres times `scale`. */
    drawOnPlan(g, levelZ, scale) {
      // wall holes: the cut of each sphere at the middle of the storey
      g.fillStyle = 'rgba(60, 20, 10, 0.45)';
      destruction.eachHole((x, y, z, r) => {
        const dy = y - (levelZ + 1.3);
        if (Math.abs(dy) >= r) return;
        g.beginPath();
        g.arc(x * scale, z * scale, Math.sqrt(r * r - dy * dy) * scale, 0, TWO_PI);
        g.fill();
      });
      for (const c of charges.values()) {
        if (c.p[1] < levelZ - 0.2 || c.p[1] >= levelZ + 2.6) continue;
        g.fillStyle = c.by === myId ? '#ff8a00' : '#7a4a00';
        g.fillRect(c.p[0] * scale - 3, c.p[2] * scale - 3, 6, 6);
      }
      for (const it of items.values()) {
        if (Math.abs(it.p[1] - levelZ) >= 0.1) continue;
        g.fillStyle = '#2c6fbb';
        g.beginPath();
        g.arc(it.p[0] * scale, it.p[2] * scale, 3, 0, TWO_PI);
        g.fill();
      }
      if (mode !== 'spec') return;
      g.fillStyle = '#111';
      for (const pl of players.values()) {
        const dy = pl.pos.y - levelZ;
        if (!pl.alive || dy < -0.6 || dy >= 2.2) continue;
        g.beginPath();
        g.arc(pl.pos.x * scale, pl.pos.z * scale, 3, 0, TWO_PI);
        g.fill();
      }
    },
    state: () => ({
      mode, alive, connected: net.connected, id: myId, hp, armor, ammo: [...ammo], cur, fuse: FUSES[fuse], ads: adsE, bullets: bullets.length,
      // the magazine of weapon `w` is full in `left` s; the weapon wheel and its selected sector
      reload: reload && { w: reload.w, left: Math.max(0, reload.end - clock()) }, wheel: wheel?.open ? wheel.hover : -1,
      carried: [...list], purse: { ...purse, gren: [...purse.gren] }, nade, throwing: throwView?.phase ?? 'idle', grenades: grenades.state(), fireMode: cur >= 0 ? fireMode(cur) : null, deployed, stance: { ...lying() }, device, torch, devices: devices.count, kit: structuredClone(kit),
      // of each house: [house 16, house 18, house 20, house 14, the water tower, house 22, the garages]
      holes: destruction.houses.map((house) => house.holes.length),
      charges: [...charges.values()].map((c) => ({ id: c.id, by: c.by, p: c.p, fuse: c.end ? Math.max(0, c.end - clock()) : 0 })),
      players: [...players.values()].map((pl) => ({ id: pl.id, weapon: pl.weapon, prone: pl.prone, mounted: !!pl.mounted, device: pl.device, mods: pl.mods?.[pl.weapon] ?? null, name: pl.name, look: pl.look, alive: pl.alive, armored: pl.armored, x: pl.pos.x, y: pl.pos.y, z: pl.pos.z })),
      items: [...items.values()].map((it) => ({ id: it.id, k: it.k, p: it.p })),
    }),
  };
}
