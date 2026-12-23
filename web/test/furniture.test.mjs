import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { Box3, Group, Vector3 } from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { MeshoptDecoder } from 'three/addons/libs/meshopt_decoder.module.js';
import { house20 } from '../src/house20.js';
import { setupFurniture } from '../src/furniture.js';

const file = name => readFileSync(new URL('../public/' + name, import.meta.url));
const json = name => JSON.parse(file(name));

// Use the production transforms without decoding the textures of both buildings.
function loadCells(root, name) {
  const b = file(name), doc = JSON.parse(b.toString('utf8', 20, 20 + b.readUInt32LE(12)));
  for (const id of doc.scenes[doc.scene ?? 0].nodes) {
    const node = doc.nodes[id];
    if (!/^(col|deco__)/.test(node.name)) continue;
    const o = new Group();
    o.name = node.name;
    if (node.translation) o.position.fromArray(node.translation);
    if (node.rotation) o.quaternion.fromArray(node.rotation);
    if (node.scale) o.scale.fromArray(node.scale);
    root.add(o);
  }
}

test('the 219 apartments have one model each with a matching collision box in their house', async () => {
  const meta = json('k16_meta.json');
  const h12 = json('kvartal.json').parts.find(p => p.id === 'H12');
  const houses = { 12: h12, 14: meta.k14, 16: meta, 18: meta.k18, 20: meta };
  const expected = new Set();
  for (const [house, source] of Object.entries(houses)) {
    for (const level of Object.values(source.levels)) {
      for (const r of level.rooms) if (r.apt) expected.add(house + ':' + r.apt);
    }
  }
  assert.equal(expected.size, 219);
  const root = new Group(), frame = house20(meta.k20);
  loadCells(root, 'k16.glb');
  loadCells(root, 'kvartal.glb');
  const binary = file('furniture.glb');
  const shapes = await new GLTFLoader().setMeshoptDecoder(MeshoptDecoder)
    .parseAsync(binary.buffer.slice(binary.byteOffset, binary.byteOffset + binary.length), '');
  const { placements } = json('furniture.json');
  assert.equal(placements.length, expected.size);
  setupFurniture(root, [{ ...frame, key: '20' }], shapes.scene, placements);
  root.updateMatrixWorld(true);
  const visual = [], collision = [];
  for (const cell of root.children) {
    (cell.name.startsWith('col') ? collision : visual).push(...cell.children);
  }
  assert.equal(visual.length, 219);
  assert.equal(collision.length, 219);
  assert.equal(new Set(visual.map(m => m.geometry)).size, 3);

  for (const { house, flat, room, xyz } of placements) {
    const key = house + ':' + flat;
    assert.ok(expected.delete(key), key);
    const level = house === '12' ? h12.levels[Math.floor((Number(flat.split(' ').at(-1)) - 1) % 6 / 2)]
      : houses[house].levels[flat.split('-')[1]];
    const rooms = level.rooms.filter(r => r.apt === flat && r.name === room);
    const [x, y, z] = xyz;
    assert.ok(Math.abs(y - (level.z + (house === '12' ? h12.y : 0) + .01)) < .001, key);
    const pos = new Vector3(x, y, z);
    if (house === '20') {
      [pos.x, pos.z] = frame.world(x, z);
      pos.y += frame.y;
    }
    const model = visual.find(m => m.getWorldPosition(new Vector3()).distanceTo(pos) < .001);
    assert.ok(model, key);
    const bounds = model.geometry.boundingBox;
    const box = new Box3().setFromObject(model);
    // A fully gathered drape can reach 0.125 + 2 * 1.25 * 0.014 * 2.8 m
    // into the room. Include the folds throughout the opening animation.
    const source = { 16: 0, 20: 0, 14: 3, 18: 1 }[house];
    for (const w of meta.curtains.filter(w => w.h === source && w.apt === flat && w.k === 'room')) {
      const corners = [];
      for (const u of [bounds.min.x, bounds.max.x]) for (const v of [bounds.min.z, bounds.max.z]) {
        let { x, z } = model.localToWorld(new Vector3(u, 0, v));
        if (house === '20') [x, z] = frame.local(x, z);
        const project = axis => (x - w.p[0]) * axis[0] + (z - w.p[2]) * axis[1];
        corners.push({ along: project(w.d), depth: project(w.n) });
      }
      if (corners.every(c => c.along < -w.c[0]) || corners.every(c => c.along > w.c[1])) continue;
      if (corners.every(c => c.depth < 0)) continue;
      const clearance = Math.min(...corners.map(c => c.depth));
      assert.ok(clearance >= .224, key + ' intersects a curtain');
    }
    const match = collision.find(c => {
      const other = new Box3().setFromObject(c);
      return box.min.distanceTo(other.min) < .001 && box.max.distanceTo(other.max) < .001;
    });
    assert.ok(match, key);
    for (const u of [bounds.min.x, bounds.max.x]) for (const v of [bounds.min.z, bounds.max.z]) {
      let { x, z } = model.localToWorld(new Vector3(u, 0, v));
      if (house === '20') [x, z] = frame.local(x, z);
      if (house === '12') {
        const c = Math.cos(h12.yaw), s = Math.sin(h12.yaw), dx = x - h12.x, dz = z - h12.z;
        x = c * dx - s * dz;
        z = s * dx + c * dz;
      }
      assert.ok(rooms.some(r => x >= r.X0 - .025 && x <= r.X1 + .025 && z >= r.Y0 - .025 && z <= r.Y1 + .025), key);
    }
  }
  assert.equal(expected.size, 0);
});
