import * as THREE from 'three';

// The room planner uses the local wall normal (axis, sign). Houses 14 and 18
// swap the axes. C and D of the long block mirror the plan of A and B.
function facing({ house, flat, face: [axis, sign] }) {
  const x = axis === 0 ? sign : 0, z = axis === 1 ? sign : 0;
  if (house === '12') return Math.atan2(x, z) - 140 * Math.PI / 180;
  if (house === '14' || house === '18') return Math.atan2(z, x);
  return Math.atan2('CD'.includes(flat[0]) ? -x : x, z);
}

function cellName({ house, flat }) {
  if (house === '12') {
    // The exported upper cell also contains the top floor.
    const no = Number(flat.split(' ').at(-1));
    return (no - 1) % 6 < 2 ? 'deco__V19_L0' : 'deco__V19_L1';
  }
  const [section, floor] = flat.split('-');
  const prefix = {
    16: section, 20: 'K' + ('ABCD'.indexOf(section) + 6),
    18: 'K' + section.slice(1), 14: 'J' + section.slice(1),
  };
  return 'deco__' + prefix[house] + '_' + floor;
}

const COLLISION = { 12: 'col__V', 14: 'col__K14', 16: 'col', 18: 'col__K18', 20: 'col__K20' };

// Run before buildOctree and batchCells. setCell gives each mesh its own cell
// attribute while the three source shapes share the other attributes.
export function setupFurniture(root, houses, shapes, placements) {
  const nodes = new Map(root.children.map(node => [node.name, node]));
  const prototypes = new Map();
  const cloth = new THREE.MeshBasicMaterial({ name: 'k16_furn_fabric' });
  const wood = new THREE.MeshBasicMaterial({ name: 'k16_furn_veneer' });
  for (const mesh of shapes.children) {
    const g = mesh.geometry;
    g.computeVertexNormals();
    g.computeBoundingBox();
    const { x, y, z } = g.boundingBox.getSize(new THREE.Vector3());
    prototypes.set(mesh.name, { g, box: new THREE.BoxGeometry(x, y, z), height: y });
  }
  const paint = new THREE.MeshStandardMaterial({
    name: 'k16_furn_cc0', vertexColors: true, roughness: 0.8, side: THREE.DoubleSide,
  });
  const warm = paint.clone();
  warm.color.setRGB(0.94, 0.92, 0.87);
  root.updateMatrixWorld(true);
  const h20 = houses.find(h => h.key === '20');
  const inverse = new THREE.Matrix4();

  for (const item of placements) {
    const { house, shape, scale, xyz } = item;
    const { g, box, height } = prototypes.get(shape);
    const pos = new THREE.Vector3(...xyz);
    let yaw = facing(item);
    if (house === '20') {
      [pos.x, pos.z] = h20.world(pos.x, pos.z);
      pos.y += h20.y;
      yaw += h20.yaw;
    }
    function attach(parent, geometry, material, lift) {
      const node = nodes.get(parent);
      if (!node) throw new Error('Missing furniture cell ' + parent + ' for ' + item.flat);
      const mesh = new THREE.Mesh(geometry, material);
      mesh.position.copy(pos);
      mesh.position.y += lift;
      mesh.rotation.y = yaw;
      mesh.scale.setScalar(scale);
      mesh.applyMatrix4(inverse.copy(node.matrixWorld).invert());
      node.add(mesh);
    }
    attach(cellName(item), g, house === '20' ? warm : paint, 0);
    attach(COLLISION[house], box, shape === 'chair' ? cloth : wood, height * scale / 2);
  }
}
