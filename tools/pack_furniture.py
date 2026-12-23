"""Pack only GPA4's three Poly Haven CC0 meshes. The shipped GLB needs no external source to run.

Rebuild with Python 3 and gltfpack 1.3. Pass the path of public/furniture/gpa-shapes.js as the only argument.
The source is data, never evaluated as JavaScript. No product catalog entries are read.
"""
from hashlib import sha256
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile

SOURCE = '406b1e9651546cdf0bec7da5519ec61a286c665847036b890c74416e086c31ed'
OUTPUT = Path(__file__).resolve().parents[1] / 'web/public/furniture.glb'


def pack(source):
    raw = source.read_bytes()
    if sha256(raw).hexdigest() != SOURCE:
        raise ValueError('Check the source geometry and licence before updating this digest')
    shapes = json.loads(raw.decode().split('export const gpaShapes = ', 1)[1].strip().rstrip(';'))
    buf = bytearray()
    views, accessors, nodes, meshes = [], [], [], []

    def store(values, components, fmt):
        end = len(buf)
        buf.extend(struct.pack(f'<{len(values)}{fmt}', *values))
        views.append(dict(buffer=0, byteOffset=end, byteLength=len(buf) - end))
        buf.extend(bytes(-len(buf) % 4))
        a = dict(bufferView=len(views)-1, componentType=5126 if fmt == 'f' else 5123,
                 count=len(values) // components, type={1: 'SCALAR', 3: 'VEC3', 4: 'VEC4'}[components])
        if components == 3:
            a.update(min=[min(values[i::3]) for i in range(3)], max=[max(values[i::3]) for i in range(3)])
        accessors.append(a)
        return len(accessors)-1

    for name in ('chair', 'coffee', 'diningChair'):
        shape = shapes[name]
        # Undo the Z reflection of prepare-heirlooms.mjs. GPA4 kept the original glTF index order.
        pos = shape['positions']
        pos[2::3] = [-z for z in pos[2::3]]
        attrs = dict(POSITION=store(pos, 3, 'f'), COLOR_0=store(shape['colors'], 4, 'f'))
        indices = store(shape['indices'], 1, 'H')
        nodes.append(dict(name=name, mesh=len(meshes)))
        meshes.append(dict(primitives=[dict(attributes=attrs, indices=indices)]))
    doc = dict(asset=dict(version='2.0'), scene=0, scenes=[dict(nodes=[0, 1, 2])], nodes=nodes,
               meshes=meshes, buffers=[dict(byteLength=len(buf))], bufferViews=views, accessors=accessors)
    text = json.dumps(doc, separators=(',', ':')).encode()
    text += b' ' * (-len(text) % 4)
    header = struct.pack('<4sIII4s', b'glTF', 2, 28 + len(text) + len(buf), len(text), b'JSON')
    with tempfile.TemporaryDirectory() as tmp:
        model = Path(tmp) / 'source.glb'
        model.write_bytes(header + text + struct.pack('<I4s', len(buf), b'BIN\0') + buf)
        subprocess.run(['gltfpack', '-i', model, '-o', OUTPUT, '-kn', '-c', '-noq'], check=True)


if __name__ == '__main__':
    pack(Path(sys.argv[1]))
