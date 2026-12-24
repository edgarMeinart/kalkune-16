// The collision tree off the main thread (octree.js `buildAsync`).
import { buildTree } from './octreeCore.js';

self.onmessage = ({ data: { verts, bounds, trianglesPerLeaf } }) => {
  const tree = buildTree(verts, bounds, trianglesPerLeaf);
  // without the reserve of the build
  tree.nodes = tree.nodes.slice();
  tree.refs = tree.refs.slice();
  self.postMessage(tree, [tree.nodes.buffer, tree.refs.buffer]);
};
