import * as THREE from 'three';
import { LAMP_KINDS } from './lights.js';

// The light of the lamps at the measured roads (blender/detail_things.py, parts `lamp_<post>_<arms>_<head>`). Their glass
// glows in its material (town.js patchLamp); the light on the ground comes from the nearest ones, which take turns in the
// free places that lights.js keeps in the list of its yard lamps.

const REACH = 90, FADE = 25;            // m from the camera: a lamp comes in over the last FADE metres, not at once
const ON = 16.6667, OFF = 7.3333;       // hours, as the glass (patchLamp)
const HEIGHT = { concrete: 9.0, steel: 8.5, wood: 8.0 };      // HEIGHT of detail_things.py
const TIP = { concrete: 1.75, steel: 1.75, wood: 1.6 };       // the glass is so far from the post
const COLOUR = { sodium: new THREE.Color(LAMP_KINDS.street.color), led: new THREE.Color(0xfff0dc) };

export function createRoadLamps({ camera, lights, autumn, things }) {
  const tiles = new Map();               // "i,j" -> [{ post: [x, z], pos, color, def, k, level }]
  const near = [];
  let wait = 0;
  return {
    /** `inst` of the extras of a detail tile. */
    addTile(key, inst) {
      const list = [];
      for (const [name, rows] of Object.entries(inst ?? {})) {
        const m = /^lamp_(\w+)_([12])_(sodium|led)$/.exec(name);
        if (!m) continue;
        const [, post, arms, head] = m;
        for (const [x, y, z, yaw, s = 1, , sy = 1] of rows) {
          for (const k of arms === '2' ? [1, -1] : [1]) {
            const r = TIP[post] * k;
            list.push({ post: [x, z], pos: new THREE.Vector3(x + Math.sin(yaw) * r, y + (HEIGHT[post] - 0.25) * s * sy, z + Math.cos(yaw) * r), color: COLOUR[head], def: LAMP_KINDS.street, k: 'street', level: 0, lit: false });
          }
        }
      }
      if (list.length) tiles.set(key, list);
      wait = 0;
    },
    removeTile(key) { tiles.delete(key); wait = 0; },
    update(dt) {
      wait -= dt;
      if (wait > 0) return;
      wait = 0.25;
      near.length = 0;
      const env = autumn.state(), cam = camera.position, on = env.hour >= ON || env.hour < OFF ? 1 - env.day : 0;
      if (on > 0.02) {
        for (const list of tiles.values()) {
          for (const l of list) {
            l.far = Math.hypot(l.pos.x - cam.x, l.pos.z - cam.z);
            if (l.far > REACH || things.near(l.post[0], l.post[1], 0.3).some((t) => t.down)) continue;
            near.push(l);
          }
        }
        near.sort((a, b) => a.far - b.far);
        near.length = Math.min(near.length, lights.ROAD_LAMPS);
        // the last one of a full list fades with the first one that has no place
        const end = near.length === lights.ROAD_LAMPS ? Math.min(REACH, near.at(-1).far + 1) : REACH;
        for (const l of near) l.level = on * THREE.MathUtils.clamp((end - l.far) / FADE, 0, 1);
      }
      lights.setRoadLamps(near);
    },
    state: () => ({ lamps: [...tiles.values()].reduce((n, l) => n + l.length, 0), lit: near.length }),
  };
}
