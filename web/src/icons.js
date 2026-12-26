import * as THREE from 'three';

// Icons of the weapons for the weapon wheel (wheel.js), drawn from the models of the game into 2D canvases: an
// orthographic view, flat shaded triangles in depth order (painter's algorithm), light grey on a transparent ground.
// No GPU work: the icons are ready at the start and cost no shader program.

const LIGHT = new THREE.Vector3(-0.45, 0.75, 0.5).normalize();
const _m = new THREE.Matrix4(), _r = new THREE.Matrix4(), _v = new THREE.Vector3(), _box = new THREE.Box3();
const _a = new THREE.Vector3(), _b = new THREE.Vector3(), _c = new THREE.Vector3(), _n = new THREE.Vector3();
const _part = new THREE.Box3();

/**
 * The icon of `model` in a canvas of `width` × `height` CSS pixels (× `ratio` device pixels).
 * `view`: 'side' = a gun from the side, the long axis across the icon and its muzzle (the empty with the role
 * `muzzle`) on the right;
 * { yaw, pitch } (rad) = a view from that turn (a 3/4 view of a charge).
 */
export function drawIcon(model, view, width, height, ratio = 1) {
  model.updateMatrixWorld(true);
  _r.copy(model.matrixWorld).invert();          // the model in its own frame
  _r.premultiply(viewTurn(model, view));
  // the triangles in view space: [depth, shade, x0, y0, x1, y1, x2, y2]
  const tris = [];
  _box.makeEmpty();
  model.traverse((o) => {
    if (!o.isMesh || !o.visible || o.userData.window) return;
    _m.multiplyMatrices(_r, o.matrixWorld);
    const pos = o.geometry.attributes.position, index = o.geometry.index;
    const n = index ? index.count : pos.count;
    const at = (i, out) => out.fromBufferAttribute(pos, index ? index.getX(i) : i).applyMatrix4(_m);
    for (let i = 0; i + 2 < n; i += 3) {
      at(i, _a);
      at(i + 1, _b);
      at(i + 2, _c);
      _n.subVectors(_c, _b).cross(_v.subVectors(_a, _b)).normalize();
      if (_n.z < 0) _n.negate();                // the face toward the viewer, also with a mixed winding
      const lit = 0.42 + 0.58 * Math.max(0, _n.dot(LIGHT));
      tris.push([(_a.z + _b.z + _c.z) / 3, lit, _a.x, _a.y, _b.x, _b.y, _c.x, _c.y]);
      _box.expandByPoint(_a).expandByPoint(_b).expandByPoint(_c);
    }
  });
  const canvas = document.createElement('canvas');
  canvas.width = Math.round(width * ratio);
  canvas.height = Math.round(height * ratio);
  if (!tris.length) return canvas;
  const g = canvas.getContext('2d');
  const pad = 4 * ratio, w = canvas.width - 2 * pad, h = canvas.height - 2 * pad;
  const sx = _box.max.x - _box.min.x || 1, sy = _box.max.y - _box.min.y || 1;
  const k = Math.min(w / sx, h / sy);
  const ox = pad + (w - sx * k) / 2 - _box.min.x * k, oy = pad + (h - sy * k) / 2 + _box.max.y * k;
  tris.sort((p, q) => p[0] - q[0]);             // far first
  g.lineJoin = 'round';
  g.lineWidth = 0.7 * ratio;                    // closes the hairline seams between the triangles
  for (const t of tris) {
    const c = Math.round(255 * t[1]);
    g.fillStyle = g.strokeStyle = `rgb(${c},${c},${c})`;
    g.beginPath();
    g.moveTo(ox + t[2] * k, oy - t[3] * k);
    g.lineTo(ox + t[4] * k, oy - t[5] * k);
    g.lineTo(ox + t[6] * k, oy - t[7] * k);
    g.closePath();
    g.fill();
    g.stroke();
  }
  return canvas;
}

// The turn from the frame of the model into the view (x right, y up, z to the viewer).
function viewTurn(model, view) {
  const turn = new THREE.Matrix4();
  if (view !== 'side') return turn.makeRotationFromEuler(new THREE.Euler(view.pitch, view.yaw, 0, 'XYZ'));
  // the box of the model in its own frame: the long axis goes across the icon
  _box.makeEmpty();
  model.traverse((o) => {
    if (!o.isMesh) return;
    if (!o.geometry.boundingBox) o.geometry.computeBoundingBox();
    _box.union(_part.copy(o.geometry.boundingBox).applyMatrix4(_m.multiplyMatrices(_r, o.matrixWorld)));
  });
  const size = _box.getSize(_v);
  turn.makeRotationY(size.x >= size.z ? 0 : Math.PI / 2);
  // the muzzle to the right: else the other side of the gun (weapons.glb marks the empty with the extra `role`)
  let muzzle = null;
  model.traverse((o) => { if (!muzzle && o.userData.role === 'muzzle') muzzle = o; });
  if (muzzle) {
    _a.setFromMatrixPosition(muzzle.matrixWorld).applyMatrix4(_r).applyMatrix4(turn);
    _box.getCenter(_b).applyMatrix4(turn);
    if (_a.x < _b.x) turn.premultiply(_m.makeRotationY(Math.PI));
  }
  return turn;
}

// The BTR-80 from above (7.65 × 2.9 m, the front on the right): the 8 wheels, the turret with its gun, the 3 seats of the
// crew and the 5 of the troops, back to back along the middle; the selected seat in red.
function drawBtrSeatIcon(seat, width, height, ratio) {
  const canvas = document.createElement('canvas');
  canvas.width = Math.round(width * ratio);
  canvas.height = Math.round(height * ratio);
  const g = canvas.getContext('2d');
  const k = Math.min(canvas.width * 0.86 / 7.65, canvas.height * 0.86 / 2.9), line = 'rgba(220, 225, 228, 0.9)';
  g.setTransform(k, 0, 0, k, canvas.width / 2, canvas.height / 2);
  const px = 1.2 * ratio / k;
  g.lineWidth = px;
  g.strokeStyle = line;
  g.fillStyle = 'rgba(150, 156, 160, 0.75)';
  for (const x of [2.2, 0.85, -0.6, -2]) for (const y of [-1.45, 1.17]) { g.beginPath(); g.roundRect(x - 0.52, y, 1.04, 0.28, 0.1); g.fill(); }
  g.beginPath();
  for (const [x, y] of [[3.8, -0.75], [3.8, 0.75], [2.7, 1.15], [-3.4, 1.15], [-3.8, 0.8], [-3.8, -0.8], [-3.4, -1.15], [2.7, -1.15]]) g.lineTo(x, y);
  g.closePath();
  g.fillStyle = 'rgba(40, 44, 46, 0.88)';
  g.fill();
  g.stroke();
  g.beginPath();
  g.arc(0.95, 0, 0.82, 0, 2 * Math.PI);
  g.moveTo(1.77, 0);
  g.lineTo(3.5, 0);
  g.stroke();
  // driver front left = the top of the icon; the troops look to the sides
  const seats = [[2.35, -0.5], [2.35, 0.5], [0.85, 0], [-0.75, -0.42], [-0.75, 0.42], [-1.55, -0.42], [-1.55, 0.42], [-2.35, -0.42]];
  seats.forEach(([x, y], s) => {
    g.beginPath();
    g.roundRect(x - 0.32, y - 0.32, 0.64, 0.64, 0.12);
    g.fillStyle = s === seat ? '#c8352c' : 'rgba(150, 156, 160, 0.9)';
    g.fill();
    if (s !== seat) return;
    g.strokeStyle = '#fff';
    g.lineWidth = 2 * ratio / k;
    g.stroke();
    g.strokeStyle = line;
    g.lineWidth = px;
  });
  return canvas;
}

/**
 * The icon of seat `seat` (0 driver, 1 front right, 2 rear left, 3 rear middle, 4 rear right) of the Moskvich-2140 for
 * the seat wheel: the car from above (4.165 × 1.55 m, the front on the right), the 2 front seats, the rear bench of 3,
 * the steering wheel; the selected seat in red. `width` × `height` CSS pixels (× `ratio`).
 */
export function drawSeatIcon(seat, width, height, ratio = 1, kind = 0) {
  if (kind) return drawBtrSeatIcon(seat, width, height, ratio);
  const canvas = document.createElement('canvas');
  canvas.width = Math.round(width * ratio);
  canvas.height = Math.round(height * ratio);
  const g = canvas.getContext('2d');
  const pad = 3 * ratio;
  const k = Math.min((canvas.width - 2 * pad) / 4.165, (canvas.height - 2 * pad) / 1.55);
  const cx = canvas.width / 2, cy = canvas.height / 2;
  // car x (m, + = front) and y (m, + = right side) into the canvas: the front on the right, the right side down
  const X = (x) => cx + x * k, Yc = (y) => cy + y * k;
  const rect = (x0, y0, x1, y1, r) => {
    g.beginPath();
    g.roundRect(X(x0), Yc(y0), (x1 - x0) * k, (y1 - y0) * k, r * k);
  };
  g.lineWidth = 1.2 * ratio;
  rect(-2.08, -0.775, 2.08, 0.775, 0.3);
  g.fillStyle = 'rgba(40, 44, 46, 0.85)';
  g.fill();
  g.strokeStyle = 'rgba(220, 225, 228, 0.9)';
  g.stroke();
  // the windshield and the tailgate glass
  g.beginPath();
  g.moveTo(X(0.95), Yc(-0.62));
  g.quadraticCurveTo(X(1.1), Yc(0), X(0.95), Yc(0.62));
  g.moveTo(X(-1.95), Yc(-0.6));
  g.lineTo(X(-1.95), Yc(0.6));
  g.stroke();
  // seats: driver front left = the top of the icon (the left side of the car); its front to the right
  const seats = [
    [0.05, -0.62, 0.62, -0.08], [0.05, 0.08, 0.62, 0.62],
    [-0.95, -0.66, -0.4, -0.24], [-0.95, -0.21, -0.4, 0.21], [-0.95, 0.24, -0.4, 0.66],
  ];
  seats.forEach(([x0, y0, x1, y1], s) => {
    rect(x0, y0, x1, y1, 0.08);
    g.fillStyle = s === seat ? '#c8352c' : 'rgba(150, 156, 160, 0.9)';
    g.fill();
    if (s === seat) {
      g.strokeStyle = '#fff';
      g.lineWidth = 2 * ratio;
      g.stroke();
      g.lineWidth = 1.2 * ratio;
      g.strokeStyle = 'rgba(220, 225, 228, 0.9)';
    }
  });
  // the steering wheel in front of seat 0
  g.beginPath();
  g.ellipse(X(0.78), Yc(-0.35), 0.06 * k, 0.2 * k, 0, 0, 2 * Math.PI);
  g.strokeStyle = '#e8e8e8';
  g.lineWidth = 2 * ratio;
  g.stroke();
  return canvas;
}
