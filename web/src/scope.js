import * as THREE from 'three';

// The magnifying sights (PSO-1, ACOG, NSPU) as a picture in the picture. A second camera at the eye lens draws the
// world into a texture; the lens (actors.js, `lens`) shows it with the reticle, a little colour fringe and the shadow of
// an eye that is not on the axis at the eye relief. `configure` sets the sight in the hand (`scope` in arsenal.json).

const RETICLE = 1024;            // px of the reticle texture
const NIGHT_GAIN = 12;           // the image tube of the NSPU: fixed, so by day the picture is overexposed
const VIEW_FIELD = 24;           // degrees: a field of 6 degrees counts as 4 times

// The reticle (an approximation of the real PSO-1 layout, not measured): the aim chevron, 3 chevrons for 1000,
// 1100 and 1200 m below it, the windage scale, the post below and the rangefinder for a 1.7 m target.
function psoReticle(g, MIL) {
  const C = RETICLE / 2;
  const X = (x) => C + x * MIL, Y = (y) => C + y * MIL;
  g.strokeStyle = '#000';
  g.fillStyle = '#000';
  g.lineWidth = 5;
  g.lineCap = 'round';
  const line = (x0, y0, x1, y1) => {
    g.beginPath();
    g.moveTo(X(x0), Y(y0));
    g.lineTo(X(x1), Y(y1));
    g.stroke();
  };
  const chevron = (y, k) => {
    g.beginPath();
    g.moveTo(X(-1.5 * k), Y(y + 2 * k));
    g.lineTo(X(0), Y(y));
    g.lineTo(X(1.5 * k), Y(y + 2 * k));
    g.stroke();
  };
  chevron(0, 1);
  for (const y of [3, 6, 9]) chevron(y, 0.6);
  g.font = `${Math.round(1.6 * MIL)}px sans-serif`;
  g.textAlign = 'center';
  g.textBaseline = 'top';
  for (let i = 1; i <= 10; i++) {
    const len = i % 5 ? 0.7 : 1.4;
    for (const s of [-1, 1]) line(s * i, 0, s * i, len);
  }
  for (const s of [-1, 1]) g.fillText('10', X(s * 10), Y(1.8));
  line(0, 10.5, 0, 50);
  // rangefinder: the target height (1.7 m) between the baseline and the curve gives the distance
  line(-16, 12, -2, 12);
  g.setLineDash([MIL * 0.5, MIL * 0.4]);
  g.beginPath();
  for (let D = 200; D <= 1000; D += 50) {
    const x = X(-15 + (D / 100 - 2) * 1.5), y = Y(12 - 1700 / D);
    if (D === 200) g.moveTo(x, y);
    else g.lineTo(x, y);
  }
  g.stroke();
  g.setLineDash([]);
  g.textBaseline = 'bottom';
  for (const D of [200, 400, 600, 800, 1000]) g.fillText(String(D / 100), X(-15 + (D / 100 - 2) * 1.5), Y(12 - 1700 / D - 0.4));
}

// ACOG: a red chevron whose tip is the 100 m point, and the drop lines for 300..800 m below it.
function acogReticle(g, MIL) {
  const C = RETICLE / 2, X = (x) => C + x * MIL, Y = (y) => C + y * MIL;
  g.lineCap = 'round';
  g.strokeStyle = '#d2160c';
  g.lineWidth = 9;
  g.beginPath();
  g.moveTo(X(-2.8), Y(3.4));
  g.lineTo(X(0), Y(0));
  g.lineTo(X(2.8), Y(3.4));
  g.stroke();
  g.strokeStyle = g.fillStyle = '#000';
  g.lineWidth = 4;
  g.beginPath();
  g.moveTo(X(0), Y(5));
  g.lineTo(X(0), Y(24));
  g.stroke();
  g.font = `${Math.round(2 * MIL)}px sans-serif`;
  g.textBaseline = 'middle';
  [[4, 3], [6.5, 4], [9.5, 5], [13, 6], [17, 7], [21.5, 8]].forEach(([y, d], i) => {
    const half = 4 - 0.5 * i;
    g.beginPath();
    g.moveTo(X(-half), Y(y + 1));
    g.lineTo(X(half), Y(y + 1));
    g.stroke();
    if (d % 2 === 0) g.fillText(String(d), X(half + 1), Y(y + 1));
  });
}

// NSPU: a chevron on a post and the windage line on both sides.
function nspuReticle(g, MIL) {
  const C = RETICLE / 2, X = (x) => C + x * MIL, Y = (y) => C + y * MIL;
  g.lineCap = 'round';
  g.strokeStyle = '#000';
  g.lineWidth = 7;
  const path = (...p) => { g.beginPath(); p.forEach(([x, y], i) => (i ? g.lineTo(X(x), Y(y)) : g.moveTo(X(x), Y(y)))); g.stroke(); };
  path([-2.2, 3], [0, 0], [2.2, 3]);
  path([0, 6], [0, 70]);
  path([-30, 0], [-8, 0]);
  path([8, 0], [30, 0]);
}

const RETICLES = { pso1: psoReticle, acog: acogReticle, nspu: nspuReticle };
const reticles = new Map();
/** The reticle texture of sight `id` for a field of `field` degrees. */
function reticleTexture(id, field) {
  let tex = reticles.get(id);
  if (tex) return tex;
  const canvas = document.createElement('canvas');
  canvas.width = canvas.height = RETICLE;
  // px per thousandth: the PSO-1 (6 degrees) is about 100 thousandths across
  RETICLES[id](canvas.getContext('2d'), RETICLE / (100 * field / 6));
  tex = new THREE.CanvasTexture(canvas);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.anisotropy = 4;
  reticles.set(id, tex);
  return tex;
}

const LensShader = {
  vertexShader: /* glsl */ `
    varying vec2 vUv;
    void main() { vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
  fragmentShader: /* glsl */ `
    uniform sampler2D tScene;
    uniform sampler2D tReticle;
    uniform vec3 uEye;
    uniform float uRelief;
    uniform float uNight;
    uniform float uTime;
    varying vec2 vUv;
    void main() {
      vec2 uvc = vUv * 2.0 - 1.0;
      vec2 c = vUv - 0.5;
      vec3 col = vec3(
        texture2D(tScene, 0.5 + c * 1.004).r,
        texture2D(tScene, 0.5 + c).g,
        texture2D(tScene, 0.5 + c * 0.996).b);
      if (uNight > 0.0) {
        // the image tube: amplified light on a green phosphor, grain, a darker edge
        float lum = dot(max(col, 0.0), vec3(0.3, 0.6, 0.1)) * uNight;
        vec2 cell = floor(vUv * 420.0);
        float n = fract(sin(dot(cell, vec2(12.9898, 78.233)) + uTime * 61.7) * 43758.5453);
        lum = lum * (0.8 + 0.4 * n) + 0.012 * n;
        col = vec3(0.16, 1.0, 0.28) * lum * (1.0 - 0.45 * dot(uvc, uvc));
      }
      // the exit pupil: an eye off the axis or off the eye relief sees a dark crescent
      float off = length(uEye.xy);
      float e = off / 0.003;
      float dz = abs(uEye.z - uRelief) / 0.03;
      vec2 dir = uEye.xy / max(off, 1e-6);
      float vis = 1.0 - smoothstep(0.85 - 0.35 * dz, 1.0 - 0.35 * dz, length(uvc - dir * e * 0.6));
      vis *= 1.0 - smoothstep(0.88, 1.0, length(uvc));
      vec4 ret = texture2D(tReticle, vUv);
      col = mix(col, ret.rgb * 2.0, ret.a);
      gl_FragColor = vec4(col * vis, 1.0);
    }`,
};

/** `hdr` = the type (and format) of the HDR targets (autumn.js `hdrFormat`). */
export function createScope(hdr = { type: THREE.HalfFloatType }) {
  // near 0.25: below the capsule radius (a muzzle at a wall does not see through it), and no z-fighting far away
  const camera = new THREE.PerspectiveCamera(6, 1, 0.25, 1200);
  const rt = new THREE.WebGLRenderTarget(512, 512, { ...hdr });
  const material = new THREE.ShaderMaterial({
    uniforms: {
      tScene: { value: rt.texture }, tReticle: { value: reticleTexture('pso1', 6) }, uEye: { value: new THREE.Vector3() },
      uRelief: { value: 0.068 }, uNight: { value: 0 }, uTime: { value: 0 },
    },
    vertexShader: LensShader.vertexShader,
    fragmentShader: LensShader.fragmentShader,
    fog: false,
    depthWrite: true,
  });
  const _p = new THREE.Vector3(), _sz = new THREE.Vector2(), _lp = new THREE.Vector3(), _ep = new THREE.Vector3(), _ws = new THREE.Vector3();
  return {
    camera,
    rt,
    material,
    /** The lens mesh of the weapon in the hand (actors.js), or null. */
    lens: null,
    /** The scope is at the eye: draw its picture this frame. */
    active: false,
    /** Called with the size of the picture before it is drawn (autumn.js: the city on the other bank). */
    beforeRender: null,
    /** The render scale of the main view (autumn.js): the picture follows the pixels of the lens on the screen. */
    renderScale: 1,
    /** The enlargement for the levels of detail: a far thing in the sight counts as nearer (main.js `zoom`). */
    zoom: VIEW_FIELD / 6,
    /** The radius of the lens on the screen, in view heights at a view field of 55 degrees (the sharp middle). */
    radius: 0.25,
    /**
     * The sight in the hand: `id` (`pso1`, `acog`, `nspu`), its `def` = { field (degrees), relief (m), night } and the
     * radius `r` (m) of its eye lens.
     */
    configure(id, def, r) {
      camera.fov = def.field;
      camera.updateProjectionMatrix();
      const u = material.uniforms;
      u.uRelief.value = def.relief;
      u.uNight.value = def.night ? NIGHT_GAIN : 0;
      u.tReticle.value = reticleTexture(id, def.field);
      this.zoom = VIEW_FIELD / def.field;
      this.radius = Math.min(0.42, r / def.relief / (2 * Math.tan(THREE.MathUtils.degToRad(55 / 2))));
    },
    /** Draws the world through the scope (before the main view). */
    render(renderer, scene, viewCamera) {
      const lens = this.lens;
      if (!this.active || !lens) return;
      lens.updateWorldMatrix(true, false);
      lens.matrixWorld.decompose(camera.position, camera.quaternion, _p);
      camera.updateMatrixWorld();
      material.uniforms.uEye.value.copy(lens.worldToLocal(viewCamera.getWorldPosition(_p)));
      material.uniforms.uTime.value = (performance.now() / 1000) % 10;
      // the lens has the radius as scale: the eye position in metres
      material.uniforms.uEye.value.multiplyScalar(lens.scale.x);
      // the texture size follows the diameter of the lens on the screen (256..1024 px, steps of 64)
      const H = renderer.getDrawingBufferSize(_sz).y, d = lens.getWorldPosition(_lp).distanceTo(viewCamera.getWorldPosition(_ep));
      const rpx = lens.getWorldScale(_ws).x / Math.max(d, 0.01) / Math.tan(THREE.MathUtils.degToRad(viewCamera.fov / 2)) * H / 2;
      const want = Math.min(1024, Math.max(256, Math.ceil(2 * rpx * this.renderScale / 64) * 64));
      if (Math.abs(want - rt.width) >= 64) rt.setSize(want, want);
      this.beforeRender?.(rt.width, rt.height);
      const prev = renderer.getRenderTarget();
      renderer.setRenderTarget(rt);
      renderer.render(scene, camera);
      renderer.setRenderTarget(prev);
    },
    /** MSAA of the picture in the scope: 4, or 0 for none (graphics option). */
    setSamples(samples) {
      if (rt.samples === samples) return;
      rt.samples = samples;
      rt.dispose();
    },
  };
}
