import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { AJAR, CLASSES, frameOf, GATE, ownWalls, partOf, PANEL, thingId, thingMeshes, thingsOf } from '../src/thingKinds.js';

// The physics and three.js are stand-ins or real modules of the page; nothing here needs a browser.
const near = (a, b, e = 1e-6) => assert.ok(Math.abs(a - b) <= e, `${a} is not ${b}`);

test('a thing has the number of its place, the same in the server', () => {
  // game/tests.rs `thing`: ((x + 4352) * 8) * 65536 + (z + 2304) * 8
  assert.equal(thingId(-4352, -2304), 0);
  assert.equal(thingId(0.13, 0), (34816 + 1) * 65536 + 18432);
  const { tiles: T } = JSON.parse(readFileSync(new URL('../public/town_meta.json', import.meta.url)));
  assert.deepEqual([T.x0, T.z0], [-4352, -2304], 'the corner of the numbers is the corner of the tiles');
  const last = thingId(T.x0 + T.size * T.cols - 0.01, T.z0 + T.size * T.rows - 0.01);
  assert.ok(last < 2 ** 32 && Math.floor(last / 65536) < 65536 && last % 65536 < 65536, 'it fits in 32 bits at the far corner');
});

test('a panel is known by its middle, a wicket that stands open by the middle of its opening', () => {
  const panel = [10, 1, 20, 0.7, 1, 1.2, 1, 1, 0.1], wicket = [10, 1, 20, 0.7 + AJAR, 1, 1.25];
  const [p, w] = thingsOf([[{ yf_picket: [panel], yw_picket: [wicket] }, null]]);
  const L = PANEL * 1.2;
  assert.equal(p.id, thingId(10 + Math.cos(0.7) * L / 2, 20 - Math.sin(0.7) * L / 2));
  assert.equal(w.id, thingId(10 + Math.cos(0.7) * 0.625, 20 - Math.sin(0.7) * 0.625));
  near(w.yaw, 0.7);
  assert.ok(w.gate && !w.boxes.length, 'a wicket is a door, not a wall');
  // the box follows the slope of the ground
  const b = p.boxes[0];
  near(b[1 * 3 + 1] - b[1], 0.1 * L);
});

test('two rows in one place are one thing of the stronger class', () => {
  const things = thingsOf([[{ sign: [[5, 0, 5, 0]] }, null], [{ yp_brick_posts: [[5, 0, 5, 0, 1]] }, null]]);
  assert.equal(things.length, 1);
  assert.equal(things[0].c, 'brick');
  assert.deepEqual(things[0].parts, [['sign', 0, 0], ['yp_brick_posts', 0, 1]]);
});

test('the walls of the generator go for each fence, and only those', () => {
  const row = [100, 2, 50, 0.4, 0.95], f = frameOf(row);
  const inst = { fence_picket_green: [row], gate_sheet_grey: [[100, 2, 60, 0.4, 1]], hay_roll: [[100, 2, 50, 0, 1]] };
  const own = ownWalls([[inst, null]]);
  // detail_street.py `_fence_run`: col.box(0, -0.3, -t, ln, h * s, t + 0.05)
  const box = (g, L, h, t) => [[0, -0.3, -t], [L, -0.3, -t], [L, h, t + 0.05], [0, h, t + 0.05]].flatMap(([x, y, z]) => [g[0] + Math.cos(g[3]) * x + Math.sin(g[3]) * z, g[1] + y, g[2] - Math.sin(g[3]) * x + Math.cos(g[3]) * z]);
  const fence = Float32Array.from(box(row, PANEL * 0.95, 1.3 * 0.95, 0.06)), gate = Float32Array.from(box(inst.gate_sheet_grey[0], GATE, 1.8, 0.06));
  assert.ok(own(fence, 0, 1, 2) && own(gate, 0, 2, 3));
  const beside = Float32Array.from([...f.at(1, 0, 0), ...f.at(1, 1, 0), ...f.at(1, 0.5, 0.9)]);
  assert.ok(!own(beside, 0, 1, 2), 'a bush that touches the fence stays');
});

test('a generator can bring a new part, and a part without a class stands for ever', () => {
  const brk = { lamp_sv: { c: 'lamp_steel', box: [-0.1, 0, -0.1, 0.1, 6, 0.1] }, odd: { c: 'cheese', box: [0, 0, 0, 1, 1, 1] } };
  assert.equal(partOf('lamp_sv', brk).c, 'lamp_steel');
  assert.equal(partOf('odd', brk), null);
  assert.equal(partOf('hunting_tower'), null);
});

test('wire and rails let a bullet through, a board does not', () => {
  const things = thingsOf([[{ yf_wire: [[0, 0, 0, 0, 1]], yf_picket: [[0, 0, 10, 0, 1]], yf_rail: [[0, 0, 20, 0, 1]] }, null]]);
  const meshes = thingMeshes(things);
  assert.deepEqual(meshes.map((m) => [m.material, m.thru]).sort(), [['k16_dt_st_metal', true], ['k16_dt_st_wood', false], ['k16_dt_st_wood', true]]);
  for (const m of meshes) {
    assert.equal(m.thing.length, m.pos.length / 3);
    assert.equal(m.idx.length, 36 - 6, 'no face at the ground');
  }
});
