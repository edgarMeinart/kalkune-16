#!/bin/sh
# The page that sends the players to the new game (https://github.com/edgarMeinart/Kalkune): moved/ -> moved/dist.
# tiles.json and detail.json stay online: `tools/tiles.py clean` and the release of the street harness read them there.
set -eu
cd "$(dirname "$0")/.."
rm -rf moved/dist
mkdir moved/dist
cp moved/index.html web/public/ui/wall.webp web/src/font/*.woff2 web/src/font/OFL.txt web/tiles.json web/public/detail.json moved/dist/
