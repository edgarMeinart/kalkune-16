#!/usr/bin/env bash
# Packs the GLBs of the Blender build (data/glb/, not in git) into the GLBs of the game (web/public/): KTX2 textures
# (BasisU: ETC1S for colour maps, UASTC for normal and data maps, power-of-2 sizes) and meshopt-compressed buffers,
# without quantization. Run it after each Blender build that writes data/glb/.
# Names as arguments pack only those files (tools/pack_glb.sh car.glb chars_m.glb); without arguments all files.
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd)
RAW="$ROOT/data/glb"
PUB="$ROOT/web/public"
GLTFPACK=${GLTFPACK:-$(command -v gltfpack || echo "$HOME/.local/bin/gltfpack")}
PACK_VERSION="gltfpack 1.3"
have=$("$GLTFPACK" -h 2>&1 | head -n 1 || true)
[ "$have" = "$PACK_VERSION" ] || { echo "pack_glb.sh: need '$PACK_VERSION', found '$have' ($GLTFPACK)" >&2; exit 1; }
# -kn node names are the game data (cells, doors, panes, props, weapon roles), -km material names (weather, surfaces,
# small parts), -ke extras (door data, weapon roles, tints), -kv all vertex attributes, -noq no quantization (the
# liners clone the materials and make their own UVs; the characters compare vertices in metres), -cc meshopt
# compression, -ce ext the EXT_meshopt_compression extension (three.js GLTFLoader), -tc KTX2, -tp power-of-2 sizes
KEEP=(-kn -km -ke -kv -noq -cc -ce ext -tc -tp)
ONLY=("$@")
pack() {
  local name=$1; shift
  if [ ${#ONLY[@]} -gt 0 ] && [[ ! " ${ONLY[*]} " == *" $name "* ]]; then return 0; fi
  [ -f "$RAW/$name" ] || { echo "pack_glb.sh: missing $RAW/$name (run the Blender build)" >&2; exit 1; }
  "$GLTFPACK" -i "$RAW/$name" -o "$PUB/$name" "${KEEP[@]}" "$@"
  # Use a smaller lossless encoding when Bun has Zstandard support.
  # Keep the existing shared gore file byte-identical.
  if [[ "$name" == zombies_*.glb && "$name" != zombies_gore.glb ]] && command -v bun >/dev/null; then
    bun "$ROOT/tools/pack_zombie_normals.mjs" "$PUB/$name"
  fi
}
# Specialists have their own output tree. Even a full ordinary pack skips them.
if [[ ${1:-} == --specialists ]]; then
  shift
  RAW="$RAW/specialists"
  PUB="$RAW/pack"
  mkdir -p "$PUB"
  ONLY=()
  for role in "$@"; do
    [[ "$role" =~ ^[a-z]+$ ]] || exit 1
    pack "zombies_$role.glb" -tu normal -tq normal 6 -ac -af 30 -ar 14
  done
  exit 0
fi
pack k16.glb     -tu normal,attrib
pack kvartal.glb -tu normal,attrib
pack lights.glb  -tu normal,attrib
pack c4.glb      -tu color,normal,attrib
pack weapons.glb -tu color,normal,attrib
pack arsenal.glb -tu color,normal,attrib
pack arsenal2.glb -tu color,normal,attrib
pack attachments.glb -tu color,normal,attrib
# the tools of the professions (blender/build_job_kit.py)
pack job_kit.glb -tu color,normal,attrib
# their clothes (blender/build_job_outfits.py)
pack job_outfits.glb -tu normal,attrib
pack car.glb     -tu normal,attrib
pack btr.glb     -tu normal
# the vehicles made from numbers (blender/build_fleet.py)
for car in mtz80 vaz2106 uaz452 gaz53; do pack veh_$car.glb -tu normal -ts normal,attrib 0.5; done
for car in vaz2107 vaz2121; do pack veh_$car.glb -ts normal,attrib 0.5; done
for car in gaz24 raf2203; do pack veh_$car.glb -tu normal,attrib -tl normal 1024 -tl attrib 1024; done
for car in audi80 golf2; do pack veh_$car.glb -tl normal,attrib 1024; done
pack trees.glb   -tu normal
pack sacks.glb   -tu normal
# the small life of the map (blender/build_life_props.py, build_life_animals.py)
pack life_props.glb -tu normal,attrib
pack life_animals.glb
pack nest.glb    -tu normal
# characters: keep the constant tracks, the frame rate of the export (FPS = 30 in build_chars.py), 16-bit rotations
pack chars_m.glb -tu normal,attrib -ac -af 30 -ar 16
pack chars_f.glb -tu normal,attrib -ac -af 30 -ar 16
# the clips of the other actions (tools/build_anims.mjs): bones and tracks only
pack anims_m.glb -ac -af 30 -ar 16
pack anims_f.glb -ac -af 30 -ar 16
# zombies (blender/build_zombies.py): UASTC only for the normal maps, the clips at 30 frames per second
for rig in thin avg fat fem brute siren glutton; do pack zombies_$rig.glb -tu normal -tq normal 6 -ac -af 30 -ar 14; done
pack zombies_gore.glb -tu normal -tq normal 6
# the city on the other bank (tools/build_city.py): no textures, the normals and the colours in 8 bits
if [ ${#ONLY[@]} -eq 0 ] || [[ " ${ONLY[*]} " == *" city.glb "* ]]; then
  "$GLTFPACK" -i "$RAW/city.glb" -o "$PUB/city.glb" -kn -km -ke -kv -cc -ce ext -vpf -vtf -vn 8
fi
