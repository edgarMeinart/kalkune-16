import { bytes } from './assets.js';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { KTX2Loader } from 'three/addons/loaders/KTX2Loader.js';
import { MeshoptDecoder } from 'three/addons/libs/meshopt_decoder.module.js';

// The two character files request the same KTX2 URLs concurrently. Share one decode,
// then give each glTF material its own sampler and colour-space settings.
class SharedKTX2Loader extends KTX2Loader {
  images = new Map();

  load(url, onLoad, onProgress, onError) {
    if (!url.includes('shared/')) return super.load(url, onLoad, onProgress, onError);
    if (!this.images.has(url)) {
      const image = new Promise((resolve, reject) => super.load(url, resolve, onProgress, reject));
      this.images.set(url, image);
      image.catch(() => this.images.delete(url));
    }
    this.images.get(url).then(texture => onLoad(texture.clone()), onError);
  }
}

/** The GLTFLoader of the game: KTX2 textures and meshopt buffers (tools/pack_glb.sh). The Basis transcoder is the one of
 * three (KTX2Loader finds it with import.meta.url; Vite copies it into the build). */
export function createGltfLoader(renderer) {
  const ktx2 = new SharedKTX2Loader().detectSupport(renderer);
  return new GLTFLoader().setKTX2Loader(ktx2).setMeshoptDecoder(MeshoptDecoder);
}

/** The model `name` of public/ from its bytes (assets.js). The empty path: `shared/*.ktx2` lies beside the page. */
export const loadModel = async (loader, name) => loader.parseAsync(await bytes(name), '');
