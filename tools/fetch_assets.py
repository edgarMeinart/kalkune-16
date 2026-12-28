"""Download the CC0 assets of the build scripts.

data/polyhaven/: Poly Haven textures of the entrance and the site (1k JPG colour and OpenGL normal maps), models
(1k glTF), and the textures of the vest (2k colour, normal, AO/roughness/metal).
web/public/soil/: Poly Haven soil layers (1k JPG colour and OpenGL normal maps); the game loads them at run time.
data/ual/: Quaternius Universal Animation Library 1 and 2 (glTF), the character animations.
data/mpfb/: the MPFB2 Blender extension and the MakeHuman system assets (characters, clothes); not in git.
data/sketchfab/: the Sketchfab models of the weapons and the car (blender/weapons/sources.json,
blender/vehicles/sources.json, CC BY); not in git. A download
needs a Sketchfab API token in SKETCHFAB_TOKEN (https://sketchfab.com/settings/password).
The build scripts read them from there. Files that exist are kept.
tools/assets.lock.json (in git) pins the URL and the sha256 of each file: a file that exists must match its lock, a
missing file is downloaded from the URL of the lock. Delete an entry to take the newest file of the API.
"""
import functools
import hashlib
import io
import json
import os
import sys
import time
import urllib.error
import urllib.request
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOCK = os.path.join(ROOT, 'tools', 'assets.lock.json')
lock = {}
OUT = os.path.join(ROOT, 'data', 'polyhaven')
API = 'https://api.polyhaven.com/files/'
UA = {'User-Agent': 'k16-build (Kalkunes iela 16 game)'}

# id -> what it is in the model (owner's photo of entrance, 2024)
TEXTURES = {
    'brick_wall_09': 'orange brick round the two street doors',
    'white_planks_clean': 'painted vertical boards of the street doors (tinted beige)',
    'concrete_floor_worn_001': 'porch slab, canopy underside',
    'concrete_moss': 'moss on the canopy',
    'asphalt_01': 'drive and the pads in front of the porches',
    'brushed_concrete': 'curb stones, bench blocks, light-well rims',
    'rough_pine_door': 'bench boards (tinted red-brown)',
    'leafy_grass': 'lawn',
    # the water tower of Randene (blender/build_randene.py), tinted after the owner's photos and the package
    'stony_dirt_path': 'the dirt track to the water tower',
    'concrete_wall_008': 'the concrete pylons of the water tower',
    'rusty_metal_02': 'painted steel with rust: the tanks, the equipment booth, the steel doors',
    'rust_coarse_01': 'rusty steel: the fence posts, the gate frame, beams and pipes',
    'worn_corrugated_iron': 'the galvanized arched roof of the equipment booth',
    # the pond in the yard of house 16 and its willows (blender/build_pond.py), after the owner's photo
    'bark_willow': 'the bark of the willows, the stump and the logs at the pond',
    'brown_mud_leaves_01': 'the floor and the low banks of the pond basin: mud with fallen leaves',
    # the park behind house 16 (blender/build_park.py)
    'forest_leaves_03': 'the leaf litter of the park behind house 16 under the closed canopy',
    # the bark of the trees (blender/build_trees.py)
    'sakura_bark': 'the bark of the birch (recoloured white)',
    'bark_brown_01': 'the bark of the maple and of the lilac',
    'bark_brown_02': 'the bark of the linden',
    'bark_platanus': 'the bark of the rowan',
    'knotted_pine_bark': 'the bark of the spruce',
    'pine_bark': 'the bark of the pine',
    # the territory (blender/build_town.py): the placeholder houses and the fence
    'brick_wall_006': 'pale silicate brick of the placeholder houses',
    'painted_plaster_wall': 'plastered walls of the placeholder houses',
    'concrete_wall_006': 'the concrete panels of the fence on the polygon',
    'aerial_sand': 'the sand pit of the sands, with the tracks of tyres',
    'gravelly_sand': 'the sand and gravel roads at the sands',
    'gravel_stones': 'the ballast of the railways',
    # the detailed houses and streets (blender/build_detail.py)
    'brown_planks_03': 'board walls and floors of the detailed houses',
    'weathered_plank_siding': 'log walls',
    'weathered_peeling_timber': 'boards with peeling paint',
    'green_rough_planks': 'green painted boards',
    'rough_plaster_broken': 'worn plaster of the detailed houses',
    'yellow_plaster': 'plaster of the rooms',
    'ceramic_roof_01': 'tile roofs',
    'rusty_corrugated_iron': 'metal roofs',
    'green_metal_rust': 'painted metal with rust',
    'old_wooden_floor_01': 'parquet',
    'linoleum_brown': 'brown linoleum',
    'square_tiles': 'floor tiles',
    'gravel_road': 'dirt roads and mud',
    'asphalt_02': 'old asphalt',
    'cobblestone_square': 'sett paving',
    # the sandbag walls (blender/build_sacks.py)
    'hessian_230': 'the burlap of the sacks',
}
# 2k maps of the vest (blender/build_chars.py)
PROP_TEXTURES = {
    'rough_linen': 'Cordura weave of the vest',
}
# soil layers under the yard, from the top down (web/src/terrain.js, SOIL_LAYERS)
SOIL_TEXTURES = {
    'farm_soil': 'humus topsoil, 0 .. 0.3 m',
    'excavated_soil_wall': 'brown loam, 0.3 .. 1.2 m',
    'dense_sand': 'glacial sand, 1.2 .. 2.5 m',
    'red_mud_stones': 'red-brown moraine loam with stones, below 2.5 m',
}
UAL = 'https://raw.githubusercontent.com/J-Ponzo/gltf-universal-animation-library/main/glTF/'
UAL_FILES = ('AnimationLibrary_Godot_Standard.gltf', 'AnimationLibrary_Godot_Standard.bin')
# Universal Animation Library 2 Standard (the zombies): a mirror of the free pack of https://quaternius.itch.io
UAL2 = ('https://github.com/Code430Packs/Art-Sources/releases/download/ual2-standard-v1/'
        'universal-animation-library-2-standard.zip')
MPFB = {
    'add-on-mpfb-v2.0.18.zip': [
        'https://extensions.blender.org/download/sha256:c075b3e9b94b8e5556a5f03f4653602d02ea306de08126e8f55ed6dee28a2dad'
        '/add-on-mpfb-v2.0.18.zip'
    ],
    'makehuman_system_assets_cc0.zip': [
        'https://files.makehumancommunity.org/asset_packs/makehuman_system_assets/makehuman_system_assets_cc0.zip',
        'https://files2.makehumancommunity.org/asset_packs/makehuman_system_assets/makehuman_system_assets_cc0.zip',
    ],
}
MODELS = {
    'water_manhole_cover': 'manhole on the pad',
    'shrub_04': 'bush east of the bench',
    'nettle_plant': 'nettles west of the porch',
    'dry_branches_medium_01': 'the brush pile under the big willow at the pond',
    # the detailed houses and streets (blender/build_detail.py)
    'Television_01': 'tube TV in the rooms',
    'wall_clock': 'clock on the kitchen walls',
    'utility_box_01': 'electric box on the facades',
    'shrub_02': 'bush along the streets',
    'wooden_bucket_01': 'bucket in the yards',
    'painted_wooden_bench': 'bench at the houses',
}
# plants whose 1k JPG colour map has no alpha: the alpha map (1k PNG) next to it
MODEL_ALPHA = ('shrub_02',)


def get(url):
    return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=600).read()


@functools.lru_cache(None)
def api(tid):
    """The file list of a Poly Haven asset (asked only for a file that is not in the lock)."""
    return json.loads(get(API + tid))


def save(url, path):
    """`url`: a string or a function without arguments (asked only when the lock has no URL for `path`)."""
    rel = os.path.relpath(path, ROOT)
    entry = lock.get(rel)
    src = entry['url'] if entry else (url() if callable(url) else url)
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        data = get(src)
        with open(path, 'wb') as fh:
            fh.write(data)
        print(f'{len(data) // 1024:6d} KiB  {rel}')
    with open(path, 'rb') as fh:
        digest = hashlib.sha256(fh.read()).hexdigest()
    if entry and entry['sha256'] != digest:
        raise SystemExit(f'{rel}: sha256 {digest}, lock {entry["sha256"]}')
    lock[rel] = dict(url=src, sha256=digest)


def sketchfab(key, src):
    """A model of blender/weapons/sources.json or blender/vehicles/sources.json: the lock pins its sha256; the
    download URL of the API is new each time. With `member` it is this file of the archive that the author uploaded,
    not the GLB that Sketchfab made of it."""
    path = os.path.join(ROOT, src['file'])
    rel = os.path.relpath(path, ROOT)
    if not os.path.exists(path):
        token = os.environ.get('SKETCHFAB_TOKEN')
        if not token:
            raise SystemExit(f'{rel}: set SKETCHFAB_TOKEN (https://sketchfab.com/settings/password) to download it')
        req = urllib.request.Request(f'https://api.sketchfab.com/v3/models/{src["uid"]}/download',
                                     headers={**UA, 'Authorization': f'Token {token}'})
        for wait in (30, 60, 120, 240, None):       # HTTP 429: the API limits the downloads
            try:
                url = json.loads(urllib.request.urlopen(req, timeout=60).read())['source' if 'member' in src else 'glb']['url']
                break
            except urllib.error.HTTPError as e:
                if e.code != 429 or wait is None:
                    raise
                print(f'{rel}: HTTP 429, next try in {wait} s', flush=True)
                time.sleep(wait)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        data = get(url)
        if 'member' in src:
            data = zipfile.ZipFile(io.BytesIO(data)).read(src['member'])
        with open(path, 'wb') as fh:
            fh.write(data)
        print(f'{len(data) // 1024:6d} KiB  {rel}')
    with open(path, 'rb') as fh:
        digest = hashlib.sha256(fh.read()).hexdigest()
    entry = lock.get(rel)
    if entry and entry['sha256'] != digest:
        raise SystemExit(f'{rel}: sha256 {digest}, lock {entry["sha256"]}')
    lock[rel] = dict(url=src['url'], sha256=digest)


def main():
    """`fetch_assets.py polyhaven` takes only the Poly Haven files (no Sketchfab token, no large downloads)."""
    if os.path.exists(LOCK):
        with open(LOCK, encoding='utf-8') as fh:
            lock.update(json.load(fh))
    try:
        polyhaven()
        if sys.argv[1:] != ['polyhaven']:
            fetch()
    finally:
        with open(LOCK, 'w', encoding='utf-8') as fh:
            json.dump(dict(sorted(lock.items())), fh, indent=1)
            fh.write('\n')


def polyhaven():
    for tid in TEXTURES:
        for key, suffix in (('Diffuse', 'diff'), ('nor_gl', 'nor_gl'), ('Rough', 'rough')):
            save(lambda tid=tid, key=key: api(tid)[key]['1k']['jpg']['url'], os.path.join(OUT, 'textures', f'{tid}_{suffix}_1k.jpg'))
    for mid in MODELS:
        pre = os.path.relpath(os.path.join(OUT, 'models', mid), ROOT) + os.sep
        locked = [rel for rel in lock if rel.startswith(pre)]
        if locked:          # the files of the lock: no API call
            for rel in locked:
                save(None, os.path.join(ROOT, rel))
            continue
        g = api(mid)['gltf']['1k']['gltf']
        save(g['url'], os.path.join(OUT, 'models', mid, os.path.basename(g['url'])))
        for rel, info in g['include'].items():
            save(info['url'], os.path.join(OUT, 'models', mid, rel))
    for mid in MODEL_ALPHA:
        save(lambda mid=mid: api(mid)['Alpha']['1k']['png']['url'], os.path.join(OUT, 'models', mid, 'textures', f'{mid}_alpha_1k.png'))
    for tid in PROP_TEXTURES:
        for key, suffix in (('Diffuse', 'diff'), ('nor_gl', 'nor_gl'), ('arm', 'arm')):
            save(lambda tid=tid, key=key: api(tid)[key]['2k']['jpg']['url'], os.path.join(OUT, 'textures', f'{tid}_{suffix}_2k.jpg'))
    with open(os.path.join(OUT, 'LICENSE.txt'), 'w', encoding='utf-8') as fh:
        fh.write('All files in this folder come from https://polyhaven.com and are CC0 (public domain).\n')


def fetch():
    soil = os.path.join(ROOT, 'web', 'public', 'soil')
    for tid in SOIL_TEXTURES:
        for key, suffix in (('Diffuse', 'diff'), ('nor_gl', 'nor_gl')):
            save(lambda tid=tid, key=key: api(tid)[key]['1k']['jpg']['url'], os.path.join(soil, f'{tid}_{suffix}_1k.jpg'))
    with open(os.path.join(soil, 'LICENSE.txt'), 'w', encoding='utf-8') as fh:
        fh.write('All files in this folder come from https://polyhaven.com and are CC0 (public domain).\n')

    ual = os.path.join(ROOT, 'data', 'ual')
    for name in UAL_FILES:
        save(UAL + name, os.path.join(ual, name))
    pack = os.path.join(ual, os.path.basename(UAL2))
    save(UAL2, pack)
    with zipfile.ZipFile(pack) as z:
        z.extract('UAL2_Standard.glb', ual)
    with open(os.path.join(ual, 'LICENSE.txt'), 'w', encoding='utf-8') as fh:
        fh.write('Quaternius Universal Animation Library (https://quaternius.com), CC0 (public domain).\n'
                 f'glTF conversion: {UAL}\n'
                 f'Quaternius Universal Animation Library 2 Standard, CC0 (public domain), mirror: {UAL2}\n')

    for name, urls in MPFB.items():
        path = os.path.join(ROOT, 'data', 'mpfb', name)
        for url in urls:
            try:
                save(url, path)
                break
            except OSError as e:
                print(f'failed: {url}: {e}')
        else:
            raise SystemExit(f'cannot download {name}')

    sources = {}
    for kind in ('weapons', 'vehicles'):
        with open(os.path.join(ROOT, 'blender', kind, 'sources.json'), encoding='utf-8') as fh:
            sources.update(json.load(fh))
    for key, src in sources.items():
        sketchfab(key, src)
    with open(os.path.join(ROOT, 'data', 'sketchfab', 'LICENSE.txt'), 'w', encoding='utf-8') as fh:
        fh.write('Sketchfab models (blender/weapons/sources.json, blender/vehicles/sources.json):\n')
        for key, src in sources.items():
            fh.write(f'{key}: "{src["name"]}" by {src["author"]} ({src["url"]}), {src["license"]}\n')


if __name__ == '__main__':
    main()
