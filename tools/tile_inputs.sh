#!/bin/bash
# Uploads the inputs of .github/workflows/tiles.yml that are not in git: the ground of the tiles (../.street/tiles/g_*.json, s_*.json) and the heads of
# the published tiles (the list of their houses). Run it after each release of tiles.
set -e
ROOT="$(cd "$(dirname "$0")/.." && pwd)"; T=$(mktemp -d /var/tmp/inputs.XXXX); mkdir -p "$T/detail"
python3 - "$ROOT/web/public/detail" "$T/detail" <<'P'
import os, struct, sys
for n in os.listdir(sys.argv[1]):
    if n.startswith('d_') and n.endswith('.glb'):
        with open(os.path.join(sys.argv[1], n), 'rb') as f:
            head = f.read(20); data = head + f.read(struct.unpack_from('<I', head, 12)[0])
        open(os.path.join(sys.argv[2], n), 'wb').write(data)
P
tar -C "$T" -c detail | zstd -6 -q -o "$T/heads.tar.zst"
[ "$1" = heads ] || tar -C "$ROOT/../.street" -c $(cd "$ROOT/../.street" && ls tiles/g_*.json tiles/s_*.json) | zstd -T4 -6 -q -o "$T/inputs.tar.zst"
gh release upload tile-inputs -R edgarMeinart/kalkune-16 --clobber "$T"/*.zst; ls -la "$T"/*.zst; rm -rf "$T"
