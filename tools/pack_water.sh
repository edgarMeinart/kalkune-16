#!/usr/bin/env bash
# Packs the waters of the territory (blender/detail_water.py, data/glb/water/, not in git) into web/public/water/w_<i>_<j>.glb
# (meshopt, no textures) and writes web/public/water.json from the files that are there. Without arguments it packs the raw
# files that are newer than their packed ones (--all: all of them); `--index` only writes the index.
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd)
RAW="$ROOT/data/glb/water"
PUB="$ROOT/web/public"
GLTFPACK=${GLTFPACK:-$(command -v gltfpack || echo "$HOME/.local/bin/gltfpack")}
PACK_VERSION="gltfpack 1.3"
have=$("$GLTFPACK" -h 2>&1 | head -n 1 || true)
[ "$have" = "$PACK_VERSION" ] || { echo "pack_water.sh: need '$PACK_VERSION', found '$have' ($GLTFPACK)" >&2; exit 1; }
mkdir -p "$PUB/water"
if [ "${1:-}" != "--index" ]; then
  for f in "$RAW"/w_*.glb; do
    [ -f "$f" ] || continue
    [ "${1:-}" = --all ] || [ "$f" -nt "$PUB/water/$(basename "$f")" ] || continue
    "$GLTFPACK" -i "$f" -o "$PUB/water/$(basename "$f")" -kn -km -ke -kv -noq -cc -ce ext >/dev/null
  done
fi
"$ROOT/tools/tiles.py" pull >&2        # the index needs every file; after the packing: a file from the store looks new
python3 - "$ROOT" <<'PY'
import glob, json, os, re, struct, sys

root = sys.argv[1]
pub = os.path.join(root, 'web', 'public')


def glb(path):
    with open(path, 'rb') as f:
        return json.loads(f.read(struct.unpack_from('<I', f.read(20), 12)[0]))


def extras(path, name):
    e = next((n['extras'] for n in glb(path)['nodes'] if n.get('name') == name), None)
    return json.loads(e['json']) if e else {}


doc = json.load(open(os.path.join(root, 'data', 'detail', 'water.json'), encoding='utf-8'))
wet = {f'{i},{j}' for i, j in doc['tiles']}
tiles, tris, size, twice = [], 0, 0, []
for path in sorted(glob.glob(os.path.join(pub, 'water', 'w_*.glb'))):
    key = ','.join(re.fullmatch(r'w_(\d+)_(\d+)\.glb', os.path.basename(path)).groups())
    if key not in wet:                               # the survey has no water there any more
        os.remove(path)
        continue
    tiles.append(key)
    size += os.path.getsize(path)
    g = glb(path)
    tris += sum(g['accessors'][p['indices']]['count'] // 3 for m in g.get('meshes', []) for p in m['primitives'])
    # a triangle of the base ground has one owner: the water or the detail layer
    other = os.path.join(pub, 'detail', f'd_{key.replace(",", "_")}.glb')
    if os.path.exists(other):
        a, b = extras(path, 'water_extras').get('cut', {}), extras(other, 'detail_extras').get('gcut', {})
        tris_of = lambda c: {t for q in range(0, len(c.get('r', ())), 2) for t in range(c['r'][q], c['r'][q] + c['r'][q + 1])} | set(c.get('t', ()))
        n = sum(len(tris_of(c) & tris_of(b[m])) for m, c in a.items() if m in b)
        if n:
            twice.append(f'{key} ({n})')
with open(os.path.join(pub, 'water.json.new'), 'w', encoding='utf-8') as f:
    json.dump(dict(tiles=tiles, bodies=sorted(p['at'] for b in doc['bodies'] for p in b['parts'])), f, separators=(',', ':'))
os.replace(os.path.join(pub, 'water.json.new'), os.path.join(pub, 'water.json'))
print(f'pack_water.sh: {len(tiles)} tiles, {tris} triangles, {size // 1024} KiB in water/')
if twice:
    sys.exit(f'pack_water.sh: ground triangles that the detail layer has too, in {", ".join(twice)}: build these tiles again (detail_water.py)')
PY
"$ROOT/tools/tiles.py" index >&2
