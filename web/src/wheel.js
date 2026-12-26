// The weapon wheel (middle mouse button, as in GTA V): a ring of sectors, one for each weapon, with its icon
// (icons.js) and the rounds in its magazine. The mouse moves a virtual pointer from the middle of the ring; the
// sector in its direction is selected. The canvas is in the HUD and does not take mouse events.

const SIZE = 560;                 // CSS px of the canvas
const R_IN = 92, R_OUT = 262;     // the ring
const PICK = 28;                  // px of mouse travel before a sector follows the pointer
const REACH = 140;                // the pointer stays within this radius
const GAP = 0.018;                // rad between the sectors
const ICON_W = 150, ICON_H = 62;  // CSS px of an icon

/**
 * @param {HTMLCanvasElement} canvas
 * @param {object[]} slots  one entry per sector, clockwise from the top: { name, key (text of its number key), icon (canvas) }
 */
export function createWheel(canvas, slots) {
  const ratio = Math.min(2, window.devicePixelRatio || 1);
  canvas.width = canvas.height = SIZE * ratio;
  const g = canvas.getContext('2d');
  const n = slots.length, step = (2 * Math.PI) / n;
  let open = false, hover = 0, travel = 0;
  const ptr = { x: 0, y: 0 };
  let ammoText = () => '';

  // sector i spans the angle (i - 0.5) * step .. (i + 0.5) * step, clockwise from the top
  const mid = (i) => i * step - Math.PI / 2;

  function draw() {
    g.setTransform(ratio, 0, 0, ratio, 0, 0);
    g.clearRect(0, 0, SIZE, SIZE);
    const c = SIZE / 2;
    for (let i = 0; i < n; i++) {
      const a0 = mid(i) - step / 2 + GAP, a1 = mid(i) + step / 2 - GAP, on = i === hover;
      g.beginPath();
      g.arc(c, c, R_OUT + (on ? 10 : 0), a0, a1);
      g.arc(c, c, R_IN, a1, a0, true);
      g.closePath();
      g.fillStyle = on ? 'rgba(224, 180, 90, 0.34)' : 'rgba(12, 22, 15, 0.78)';
      g.fill();
      g.lineWidth = on ? 3 : 1;
      g.strokeStyle = on ? 'rgba(240, 214, 150, 0.95)' : 'rgba(255, 255, 255, 0.18)';
      g.stroke();
      // icon, magazine, key
      const r = (R_IN + R_OUT) / 2 + (on ? 6 : 0);
      const x = c + Math.cos(mid(i)) * r, y = c + Math.sin(mid(i)) * r;
      const s = slots[i];
      g.globalAlpha = on ? 1 : 0.8;
      g.drawImage(s.icon, x - ICON_W / 2, y - ICON_H / 2 - 12, ICON_W, ICON_H);
      g.globalAlpha = 1;
      g.textAlign = 'center';
      g.textBaseline = 'middle';
      g.font = "600 20px 'Fira XC', system-ui, sans-serif";
      g.fillStyle = '#fff';
      g.fillText(ammoText(i), x, y + 34);
      g.font = "600 16px 'Fira XC', system-ui, sans-serif";
      g.fillStyle = 'rgba(255, 255, 255, 0.55)';
      g.fillText(s.key, x, y - ICON_H / 2 - 22);
    }
    // the middle: the name of the selected weapon
    g.beginPath();
    g.arc(c, c, R_IN - 8, 0, 2 * Math.PI);
    g.fillStyle = 'rgba(12, 22, 15, 0.84)';
    g.fill();
    g.fillStyle = '#fff';
    g.font = "800 27px 'Fira XC', system-ui, sans-serif";
    g.fillText(slots[hover].name, c, c - 10, 2 * (R_IN - 16));
    g.font = "600 19px 'Fira XC', system-ui, sans-serif";
    g.fillStyle = 'rgba(240, 214, 150, 0.95)';
    g.fillText(ammoText(hover), c, c + 16);
  }

  return {
    get open() { return open; },
    /** The selected sector. */
    get hover() { return hover; },
    /** True after the pointer went far enough to select by direction (a hold-and-release gesture). */
    get moved() { return travel >= PICK; },
    /** Opens the wheel on sector `at`; `text(i)` = the magazine text of sector i. */
    show(at, text) {
      ammoText = text;
      hover = at >= 0 && at < n ? at : 0;
      ptr.x = ptr.y = travel = 0;
      open = true;
      canvas.classList.add('open');
      draw();
    },
    hide() {
      open = false;
      canvas.classList.remove('open');
    },
    /** Mouse movement in CSS px. */
    move(dx, dy) {
      if (!open) return;
      ptr.x += dx;
      ptr.y += dy;
      travel += Math.hypot(dx, dy);
      const len = Math.hypot(ptr.x, ptr.y);
      if (len > REACH) {
        ptr.x *= REACH / len;
        ptr.y *= REACH / len;
      }
      if (len < PICK) return;
      const a = Math.atan2(ptr.y, ptr.x) + Math.PI / 2;           // 0 at the top, clockwise
      const i = ((Math.round(a / step) % n) + n) % n;
      if (i !== hover) {
        hover = i;
        draw();
      }
    },
    /** Draws again (the magazine changed). */
    redraw() { if (open) draw(); },
  };
}
