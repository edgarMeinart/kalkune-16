#!/usr/bin/env bash
# Packs the GLBs of the detail layer (blender/build_detail.py, data/glb/detail/, not in git) into web/public/:
# detail_parts.glb (KTX2 textures, meshopt), detail/d_<i>_<j>.glb and detail/n_<bid>_<c>.glb (meshopt, no textures).
# A tile that is packed again loses the chunks that its houses no longer have. Then it writes web/public/detail.json
# from the files that are in web/public/detail/. Without arguments it packs the raw files that are newer than their packed ones
# (--all: all of them); `--index` only writes the index.
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd)
RAW="$ROOT/data/glb/detail"
PUB="$ROOT/web/public"
GLTFPACK=${GLTFPACK:-$(command -v gltfpack || echo "$HOME/.local/bin/gltfpack")}
PACK_VERSION="gltfpack 1.3"
have=$("$GLTFPACK" -h 2>&1 | head -n 1 || true)
[ "$have" = "$PACK_VERSION" ] || { echo "pack_detail.sh: need '$PACK_VERSION', found '$have' ($GLTFPACK)" >&2; exit 1; }
KEEP=(-kn -km -ke -kv -noq -cc -ce ext)
mkdir -p "$PUB/detail"
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT
if [ "${1:-}" != "--index" ]; then
  if [ -f "$RAW/detail_parts.glb" ] && { [ "${1:-}" = --all ] || [ "$RAW/detail_parts.glb" -nt "$PUB/detail_parts.glb" ]; }; then
    "$GLTFPACK" -i "$RAW/detail_parts.glb" -o "$PUB/detail_parts.glb" "${KEEP[@]}" -tc -tp -tu normal,attrib
  fi
  # the roads of the site go with k16.glb in the page: the game starts with them
  if [ -f "$RAW/site.glb" ] && { [ "${1:-}" = --all ] || [ "$RAW/site.glb" -nt "$PUB/site_roads.glb" ]; }; then
    cp "$RAW/site.glb" "$TMP/raw.glb"
    "$ROOT/tools/round_glb.py" "$TMP/raw.glb"
    "$GLTFPACK" -i "$TMP/raw.glb" -o "$PUB/site_roads.glb" "${KEEP[@]}" >/dev/null
  fi
  for f in "$RAW"/d_*.glb "$RAW"/n_*.glb; do
    [ -f "$f" ] || continue
    [ "${1:-}" = --all ] || [ "$f" -nt "$PUB/detail/$(basename "$f")" ] || continue
    cp "$f" "$TMP/raw.glb"
    "$ROOT/tools/round_glb.py" "$TMP/raw.glb"
    "$GLTFPACK" -i "$TMP/raw.glb" -o "$PUB/detail/$(basename "$f")" "${KEEP[@]}" >/dev/null
  done
fi
"$ROOT/tools/tiles.py" pull >&2        # the index needs every file; after the packing: a file from the store looks new
python3 - "$PUB" <<'PY'
import glob, json, os, re, struct, sys

pub = sys.argv[1]
tiles, chunks, houses, tris, size = {}, {}, {}, 0, 0


def glb(path):
    with open(path, 'rb') as f:
        head = f.read(20)
        return json.loads(f.read(struct.unpack_from('<I', head, 12)[0]))


placeholders = {h['i'] for h in json.load(open(os.path.join(pub, 'town_meta.json')))['houses']}
for path in sorted(glob.glob(os.path.join(pub, 'detail', 'd_*.glb'))):
    i, j = re.fullmatch(r'd_(\d+)_(\d+)\.glb', os.path.basename(path)).groups()
    ex = json.loads(next(n for n in glb(path)['nodes'] if n.get('name') == 'detail_extras')['extras']['json'])
    tiles[f'{i},{j}'] = dict(drop=[h['id'] for h in ex['houses']] + [b for b in ex.get('gone', []) if b in placeholders], clear=ex['clear'])
    for h in ex['houses']:
        if h['id'] not in placeholders:
            sys.exit(f'pack_detail.sh: house {h["id"]} is not in the tiles any more: take it out of the block')
        if str(h['id']) in houses:
            sys.exit(f'pack_detail.sh: house {h["id"]} is in two tiles')
        houses[str(h['id'])] = [len(h['rooms']), len(h['panes'])]
        for c in h['chunks']:
            name = f'n_{h["id"]}_{c["c"]}'
            if not os.path.exists(os.path.join(pub, 'detail', name + '.glb')):
                sys.exit(f'pack_detail.sh: {name}.glb is missing')
            chunks[name] = 1
for path in glob.glob(os.path.join(pub, 'detail', '*.glb')):
    name = os.path.basename(path)[:-4]
    if name.startswith('n_') and name not in chunks:
        os.remove(path)
        continue
    g = glb(path)
    tris += sum(g['accessors'][p['indices']]['count'] // 3 for m in g.get('meshes', []) for p in m['primitives'])
    size += os.path.getsize(path)
rooms, panes = (sum(h[q] for h in houses.values()) for q in (0, 1))
if rooms > 65000 or panes > 260000:
    sys.exit(f'pack_detail.sh: {rooms} rooms, {panes} panes: over the limits 65000 and 260000 of the client')
with open(os.path.join(pub, 'detail.json.new'), 'w', encoding='utf-8') as f:
    site = dict(site=1) if os.path.exists(os.path.join(pub, 'site_roads.glb')) else {}          # the roads of the site (build_site_roads.py)
    json.dump(dict(tiles=tiles, chunks=chunks, houses=houses, **site), f, separators=(',', ':'))
os.replace(os.path.join(pub, 'detail.json.new'), os.path.join(pub, 'detail.json'))         # a game that loads now reads a whole file
print(f'pack_detail.sh: {len(tiles)} tiles, {len(houses)} houses, {len(chunks)} chunks, {rooms} rooms, {panes} panes, {tris} triangles, '
      f'{size // 1024} KiB in detail/, {os.path.getsize(os.path.join(pub, "detail_parts.glb")) // 1024 if os.path.exists(os.path.join(pub, "detail_parts.glb")) else 0} KiB parts')
PY
"$ROOT/tools/tiles.py" index >&2
