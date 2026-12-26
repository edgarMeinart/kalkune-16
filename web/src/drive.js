/**
 * The driver, the engine and the gearbox of a vehicle (vehicles.js): pure functions on the state `D` of one vehicle and the
 * numbers `E` of its engine (CAR_ENGINE; btr.js has those of the BTR).
 *
 * D: { gear (0 = reverse, 1..), rpm, shiftT, holdT, stopT, load, pedal, demand, foot, steer }. The gearbox is an automatic one
 * over the real ratios: it shifts by the speed of the engine and by `demand` (the pedal of the last seconds: a driver
 * who taps the key to hold a speed keeps his gear), holds a gear for `hold` s, and goes up only when the next gear can
 * carry the vehicle (drag and slope). So it does not hunt between two gears. The gears below `first` are crawlers (the low
 * range of the BTR): it goes there only when `first` cannot carry the load.
 */
const DEMAND_UP = 0.9, DEMAND_DOWN = 0.12;                // 1/s
const REVERSE_WAIT = 0.25;                                // s at a stop with S before the reverse gear

export const CAR_ENGINE = {
  torque: [[800, 70], [1500, 88], [2500, 100], [3600, 108], [4500, 104], [5200, 96], [5800, 91], [6200, 80]],     // rpm, N m
  idle: 800, cutoff: 6300,
  gears: [3.39, 3.49, 2.04, 1.33, 1.00],                  // index 0 = reverse
  names: ['R', '1', '2', '3', '4'], first: 1,
  final: 4.22, eff: 0.88, radius: 0.30,
  engineBrake: 25,                                        // N m
  reverseMax: 25 / 3.6,
  // Per gear, [no demand, full demand]: the engine speed to go up and to go down. The speed after a change up is always
  // above the limit to go down again, with each demand: up[g] / (gears[g] / gears[g + 1]) > down[g + 1].
  up: [null, [2600, 5400], [2500, 5100], [2500, 4500]],
  down: [null, null, [1200, 2000], [1350, 2300], [1400, 2400]],
  margin: 1.15,                                           // the next gear must pull this much more than the load
  shift: 0.3, bite: 0.15, hold: 1.0, holdBraking: 0.45,   // s
  clutch: 1700,                                           // rpm over idle that the clutch lets the engine turn at a start
  rev: [8000, 6500],                                      // rpm/s: the engine that follows a new gear, up and down
  foot: [7, 12],                                          // 1/s: the brakes come on, let go
  wheelbase: 2.4,
  lock: 0.52,                                             // rad: a circle of about 11 m, as the real car
  // the part of the grip for a turn at speed: about 0.65 g, as the real car; with the whole grip it rolls over in a swerve
  turnGrip: 0.55,
  steerS: 0.4, steerBack: 1.6,                            // s from the middle to the lock; the way back is faster
};

const clamp = (x, a, b) => Math.min(b, Math.max(a, x));
const mix = ([a, b], t) => a + (b - a) * t;
const glide = (x, to, up, down) => x + clamp(to - x, -down, up);
const toRpm = (E) => E.final / E.radius * 60 / (2 * Math.PI);
const toForce = (E) => E.final * E.eff / E.radius;

export const newDrive = (E = CAR_ENGINE) => ({ gear: E.first, rpm: 0, shiftT: 0, holdT: 0, stopT: 0, load: 0, pedal: 0, demand: 0, foot: 0, steer: 0 });

function torqueAt(E, rpm) {
  let [r0, t0] = E.torque[0];
  if (rpm <= r0) return t0;
  for (const [r1, t1] of E.torque) {
    if (rpm <= r1) return t0 + (t1 - t0) * (rpm - r0) / (r1 - r0);
    r0 = r1;
    t0 = t1;
  }
  return t0 * clamp((E.cutoff - rpm) / (E.cutoff - r0), 0, 1);
}
/** The force (N) at the driven wheels with the full pedal in gear `g` at `v` m/s. */
export const pull = (g, v, E = CAR_ENGINE) => torqueAt(E, Math.max(E.idle, v * toRpm(E) * E.gears[g])) * E.gears[g] * toForce(E);

// the full pedal in gear `g` does not carry the load
const weak = (E, D, g, v) => D.pedal > 0.5 && pull(g, v, E) < 0.98 * D.load;

// a heavy vehicle loses speed on a slope while the clutch is open: after the change it must not go back at once
const keeps = (E, D, g, v) => !E.mass || g <= E.first || (v - D.load / E.mass * (E.shift + E.bite)) * toRpm(E) * E.gears[g] > mix(E.down[g], D.demand);

/**
 * One step of the pedals, the engine and the gearbox. `inp` = the keys { throttle, brake, foot } (0..1): `brake` brakes
 * and is the pedal of the reverse gear at a stop, `foot` only brakes. `vf` = the forward speed (m/s), `load` = the force
 * against the vehicle in N (drag, slope), `on` = the engine runs, `grounded` = the driven wheels touch the ground.
 * Returns { force (N, + = forward), brake (0..1) }, the same object each time.
 */
const out = { force: 0, brake: 0 };
export function drive(D, inp, vf, load, on, grounded, dt, E = CAR_ENGINE) {
  const v = Math.abs(vf), perV = toRpm(E);
  // the direction: S at a stop = reverse, W in reverse at a stop = first
  D.stopT = inp.brake > 0 && !inp.throttle && !inp.foot && v < 0.5 ? D.stopT + dt : 0;
  if (D.gear !== 0 && D.stopT > REVERSE_WAIT) D.gear = 0;
  else if (D.gear === 0 && inp.throttle > 0 && vf > -1) D.gear = E.first;
  const rev = D.gear === 0;
  const stop = Math.max(inp.foot, rev ? inp.throttle : inp.brake, vf < -1 ? inp.throttle : 0);
  D.foot = glide(D.foot, stop, E.foot[0] * dt, E.foot[1] * dt);
  D.pedal = glide(D.pedal, stop > 0 ? 0 : rev ? inp.brake : inp.throttle, 5 * dt, 9 * dt);
  D.demand = glide(D.demand, D.pedal, DEMAND_UP * dt, DEMAND_DOWN * dt);
  D.load += (load - D.load) * Math.min(1, 2 * dt);
  out.brake = D.foot;
  out.force = 0;
  if (!on) {
    D.rpm = 0;
    D.shiftT = 0;
    return out;
  }
  // the gearbox
  D.shiftT = Math.max(0, D.shiftT - dt);
  D.holdT = Math.max(0, D.holdT - dt);
  if (!rev && grounded && D.holdT === 0) {
    const g = D.gear, rpm = v * perV * E.gears[g];
    if (g < E.gears.length - 1 && stop === 0 && (g < E.first || rpm > mix(E.up[g], D.demand)) && pull(g + 1, v, E) > E.margin * D.load && keeps(E, D, g + 1, v)) D.gear++;
    else if (g > E.first && (rpm < mix(E.down[g], D.demand) || (E.kick && weak(E, D, g, v) && v * perV * E.gears[g - 1] < E.kick))) D.gear--;
    else if (g > 1 && g === E.first && rpm < E.idle + E.clutch && weak(E, D, g, Math.max(v, (E.idle + E.clutch) / perV / E.gears[g]))) D.gear--;
    if (D.gear !== g) {
      D.shiftT = E.shift;
      D.holdT = stop > 0 ? E.holdBraking : E.hold;
    }
  }
  // the engine: at the speed of the wheels, or on the clutch at a start; its flywheel makes it follow a new gear
  const locked = v * perV * E.gears[D.gear];
  const clutch = D.gear <= E.first ? E.idle + E.clutch * D.pedal : E.idle;
  const rpm = Math.max(locked, clutch);
  D.rpm = D.rpm === 0 ? E.idle : glide(D.rpm, rpm, E.rev[0] * dt, E.rev[1] * dt);
  const bite = clamp((E.bite - D.shiftT) / E.bite, 0, 1);
  let force = torqueAt(E, rpm) * D.pedal * bite;
  if (rev) force *= -clamp((E.reverseMax - v) / 1.5, 0, 1);
  if (v > 1) force -= Math.sign(vf) * E.engineBrake * (1 - D.pedal) * bite;
  out.force = force * E.gears[D.gear] * toForce(E);
  return out;
}

/**
 * The steering angle (rad, + = left) for the key `key` (−1..1). The lock falls with the speed to the angle that the
 * grip `mu` can use: the front wheels do not slide over the road at speed. `slide` = the angle of the drift (rad, + = the
 * vehicle moves to the left of its nose): the wheels can turn into it by this much more.
 */
export function steer(D, key, vf, slide, mu, dt, E = CAR_ENGINE) {
  const v = Math.max(1, Math.abs(vf));
  let lock = Math.min(E.lock, Math.atan(E.wheelbase * E.turnGrip * mu * 9.81 / (v * v)));
  const rate = lock / E.steerS * dt;
  if (key * slide > 0) lock = Math.min(E.lock, lock + Math.abs(slide));
  const step = rate * (key * D.steer <= 0 && D.steer !== 0 ? E.steerBack : 1);
  D.steer = glide(D.steer, key * lock, step, step);
  // a vehicle that gets faster: its wheels must not stay at the angle of the slow turn
  D.steer -= Math.sign(D.steer) * Math.min(Math.max(0, Math.abs(D.steer) - lock), 4 * rate);
  return D.steer;
}
