import * as THREE from 'three';

// The lasers and the lights on the guns of all players (key N): the red dot where the shot line meets the first surface,
// a faint beam in front of the gun, and the light of the lamp as one held light (lights.js FLASHES `torch`) near the
// surface that it points at. `set` in each frame for each holder with a device that is on; `sweep` drops the others.

const LASER_RANGE = 120, BEAM = 3;      // m
const TORCH_REACH = 5;                  // m: the light stands at most this far from the eye

function dotTexture() {
  const c = document.createElement('canvas');
  c.width = c.height = 64;
  const g = c.getContext('2d'), gr = g.createRadialGradient(32, 32, 0, 32, 32, 32);
  for (const [t, a] of [[0, 1], [0.25, 0.9], [0.5, 0.25], [1, 0]]) gr.addColorStop(t, `rgba(255,255,255,${a})`);
  g.fillStyle = gr;
  g.fillRect(0, 0, 64, 64);
  return new THREE.CanvasTexture(c);
}

/**
 * @param {object} o
 * @param {THREE.Scene} o.scene
 * @param {THREE.Camera} o.camera
 * @param {object} o.lights                                    lights.js (`flash`)
 * @param {(o: THREE.Vector3, d: THREE.Vector3, range: number, id: number) => number} o.trace  the distance to the first
 *   surface or player on the ray; `id` = the holder (not hit)
 */
export function createDevices({ scene, camera, lights, trace }) {
  const map = dotTexture();
  const add = { map, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, fog: false };
  const dotMat = new THREE.SpriteMaterial({ ...add, color: new THREE.Color(7, 0.35, 0.2) });
  const glowMat = new THREE.SpriteMaterial({ ...add, color: new THREE.Color(1.6, 1.5, 1.3) });
  const beamMat = new THREE.LineBasicMaterial({ vertexColors: true, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending });
  const holders = new Map();      // id -> { kind, dot, beam, glow, light, seen }
  const _p = new THREE.Vector3();

  function make(kind) {
    const h = { kind, dot: null, beam: null, glow: null, light: null, seen: true };
    if (kind === 'laser') {
      h.dot = new THREE.Sprite(dotMat);
      const g = new THREE.BufferGeometry();
      g.setAttribute('position', new THREE.BufferAttribute(new Float32Array(6), 3));
      g.setAttribute('color', new THREE.BufferAttribute(new Float32Array([0.12, 0.005, 0.003, 0, 0, 0]), 3));
      h.beam = new THREE.Line(g, beamMat);
      h.beam.frustumCulled = false;
      scene.add(h.dot, h.beam);
    } else {
      h.glow = new THREE.Sprite(glowMat);
      h.glow.scale.setScalar(0.14);
      scene.add(h.glow);
    }
    return h;
  }
  function drop(id) {
    const h = holders.get(id);
    if (!h) return;
    h.light?.end();
    h.dot?.removeFromParent();
    h.glow?.removeFromParent();
    if (h.beam) { h.beam.removeFromParent(); h.beam.geometry.dispose(); }
    holders.delete(id);
  }

  return {
    /**
     * The device of holder `id` is on in this frame. `kind` = 'laser' | 'light'; `from` = the front of the device
     * (world); `eye`, `dir` = the line of the shot; `own` = the own player (no glow of the lamp in the own eyes);
     * `reach` = how far (m) from the eye the light stands: near, it lights the front of who comes.
     */
    set(id, kind, from, eye, dir, own, reach = TORCH_REACH) {
      let h = holders.get(id);
      if (h && h.kind !== kind) { drop(id); h = null; }
      if (!h) holders.set(id, h = make(kind));
      h.seen = true;
      if (kind === 'laser') {
        const d = trace(eye, dir, LASER_RANGE, id);
        h.dot.visible = d < LASER_RANGE;
        // a little toward the eye of the shooter; the dot stays visible far away
        h.dot.position.copy(eye).addScaledVector(dir, Math.max(0, d - 0.015));
        h.dot.scale.setScalar(Math.max(0.022, 0.0045 * h.dot.position.distanceTo(camera.position)));
        const pos = h.beam.geometry.attributes.position;
        _p.copy(eye).addScaledVector(dir, d).sub(from);
        const len = _p.length();
        _p.multiplyScalar(Math.min(BEAM, len) / (len || 1)).add(from);
        pos.setXYZ(0, from.x, from.y, from.z);
        pos.setXYZ(1, _p.x, _p.y, _p.z);
        pos.needsUpdate = true;
        return;
      }
      const at = Math.max(0.3, Math.min(reach, trace(eye, dir, reach + 0.5, id) - 0.4));
      _p.copy(eye).addScaledVector(dir, at);
      if (h.light) h.light.pos.copy(_p);
      else h.light = lights.flash('torch', _p);
      h.glow.visible = !own;
      h.glow.position.copy(from);
    },
    /** After the `set` calls of a frame: the devices that are off now go out. */
    sweep() {
      for (const [id, h] of holders) {
        if (h.seen) h.seen = false;
        else drop(id);
      }
    },
    /** For the shader queue: the dot and the beam of a laser, the glow of a light. */
    samples() {
      const g = new THREE.BufferGeometry();
      for (const name of ['position', 'color']) g.setAttribute(name, new THREE.BufferAttribute(new Float32Array(6), 3));
      return [new THREE.Sprite(dotMat), new THREE.Line(g, beamMat), new THREE.Sprite(glowMat)];
    },
    clear() { for (const id of [...holders.keys()]) drop(id); },
    get count() { return holders.size; },
  };
}
