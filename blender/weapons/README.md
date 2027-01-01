# Imported weapons

The weapons of the game come from Sketchfab models (CC BY, see `sources.json`). `blender/build_props.py` builds
`weapons.glb` (`w_pm`, `w_ak74m`, `w_svd`, `w_rpg7`, `pg7v`) and `arsenal.glb` (`w_tt`, `w_deagle`, `w_val`, `w_m16`,
`w_aks74u`, `w_mp5`, `w_rpk74m`, `w_pkp`, `w_m249`) from them: for each root it runs `prepare()` of
`blender/weapons/<root>.py`, gives all parts one new UV atlas, bakes the source materials into one texture set
(`blender/tex/props/<root>_color.jpg`, `_orm.png`, `_normal.png`) and exports the root with its parts and empties.

`PROPS_ONLY=w_ak74m PROPS_FAST=1 Blender -b -P blender/build_props.py` bakes one root at 512 px and writes the
preview `blender/previews/weapons_w_ak74m.png` (side view above, 3/4 view below). Without `PROPS_ONLY` the build writes
the raw files in `data/glb/`; `tools/pack_glb.sh` packs them into `web/public/`.

## Source files

`sources.json`: `{key: {uid, name, author, username, license, url, file}}`. The files are not in git:
`tools/fetch_assets.py` downloads them to `data/sketchfab/<key>/model.glb` (needs `SKETCHFAB_TOKEN`).

## prepare()

`prepare()` runs in a Blender scene that can hold other objects. It imports its source file(s), deletes what does not
belong to the weapon (arms, floors, extra magazines, rounds, cameras), poses a skinned source in its rest or idle
pose and applies the armature, and returns:

```python
dict(
    parts=dict(body=[...], mag=[...], bolt=[...]),   # mesh objects; mag and bolt optional
    muzzle=(x, y, z),          # the end of the barrel (the RPG-7: the front of the tube)
    sight=(x, y, z),           # the top of the front sight (scope: a point on the optical axis ahead of the lens)
    eye=(x, y, z),             # the eye on the line of the sights (x, z of `sight`), behind the rear sight
    lens=dict(pos=(x, y, z), r=0.014),   # SVD only: the centre and the radius of the eye lens of the PSO-1
    sight_iron=(x, y, z), eye_iron=(x, y, z),   # SVD only: the irons, for the rifle without its scope
    mounts=dict(sight=(x, y, z), muzzle=..., under=..., side=...),   # the origins of the module models, see below
    rail='dovetail',           # or 'picatinny': the base that the game shows under a sight
    extras=dict(bipod=dict(hinge=[x, y, z], fold=170.0)),   # extras of single parts
    grips=dict(grip_r=(pos, fwd, palm), grip_l=(pos, fwd, palm)),
    checks=[('length', measured_mm, real_mm), ...],
)
```

All values are in metres in the **weapon frame**: +Y forward along the bore, +Z up, +X to the right of the shooter;
origin on the bore axis vertically above the trigger (the RPG-7: above the trigger of the rear grip). The model has its
real size (check the length and the barrel with `checks`). The objects keep their source materials (Principled BSDF,
the glTF importer gives them) and their first UV map; `build_props.py` applies their world transforms.

- `body`: all static parts. `mag`: the magazine (the RPG-7: the PG-7V grenade in the tube). `bolt`: the part that moves
  at a shot (PM: the slide; AK-74M and SVD: the bolt carrier with its handle). In the game the mag and the bolt are
  nodes `<root>_mag`, `<root>_bolt` under the root, with the identity transform at rest.
- Optional parts: `bipod` (both legs, opened, one rigid part; extras `hinge` = a point on the hinge axis, which is
  parallel to X, and `fold` = the turn in degrees about +X, right-hand rule, from the opened to the folded legs along the
  barrel), `cover` (the feed cover of a belt-fed gun; extra `hinge`, it opens by a turn about X), `handle` (the carrying
  handle of the M16: the game hides it under another sight), `scope` (the PSO-1 of the SVD with its mount: the game
  shows it only with this sight).
- `mounts`: `sight` = the top centre of the receiver above the magazine (a pistol: the top of the slide, 25 mm before
  its rear end); `muzzle` = the end of the barrel (on the bore); `under` = the underside of the handguard at 60 % of its
  length; `side` = the left face of the handguard at 75 % of its length (a pistol: under the frame in front of the
  trigger guard). Only the mounts of the slots that `fit` of `web/src/arsenal.json` gives (and `muzzle` always).
  The module models are in `attachments.glb` (`blender/build_attachments.py`), origin = the mount point.
- `grip_r`, `grip_l`: the hands at rest (the first frame of the `idle` clip): `pos` = the centre of the palm surface,
  `fwd` = wrist → knuckle of the middle finger (unit), `palm` = the normal out of the palm (unit).
- `pg7v.py` (the rocket in flight): forward +Y, origin at mid-length, fins open; parts body only; no empties.
- Triangles: keep the source mesh (the game makes its levels of detail). Remove hidden insides that are larger than
  1000 triangles (rounds inside a magazine, the inner parts of a receiver).

## The guns that are modelled by us: `arsenal2.glb`

АКМ, СКС, винтовка Мосина with the PU, ТОЗ-34, Сайга-12, ППШ-41, ДП-27, РГ-6 (`w_akm`, `w_sks`, `w_mosin`, `w_toz34`, `w_saiga12`, `w_ppsh`, `w_dp27`,
`w_gl6`) have no outside model. `<root>.py` has `model()`, which builds the gun in mm with the tools of `gun_kit.py`; `blender/build_guns.py` makes the
atlas, bakes the maps and writes `data/glb/arsenal2.glb` with the same nodes as above (its head comment has the switches for a fast
preview and for close-ups).

More roles of parts: `barrels` (the barrels of the ТОЗ-34, the front of the РГ-6), `trigger`, `trigger2`, `selector`, and `clip` and `round` (a stripper
clip, one round or grenade), which the game shows only in the times `show` of a clip. Extras: `hinge` (a point in m, Blender axes), `axis`
(default X), `travel` (degrees about it; of a `bolt` m to the rear; of a `clip` and a `round` m of its way into the gun), `lift` (the turn of a bolt
about Y before it goes back), `step` (degrees of a cylinder or a pan at a shot).

The arms on these guns: `tools/gun_moves.mjs` has the places of the hands and the keys of the clips, `tools/gun_clips.mjs` makes the poses and the
clips from them, in the run of `bun tools/build_anims.mjs` (it writes `anims_*.glb`, and adds rows to `weapon_anims.json` and `chars_meta.json`). АКМ and
Сайга-12 use the clips of the АК-74М.

## First-person clips: `<root>_fp.json`

The arm and part motion of the first-person animations of the source, written by `<root>_fp.py`
(`Blender -b -P blender/weapons/<root>_fp.py`). `blender/build_chars.py` puts it on the arms of each character with
inverse kinematics; the same clips play on the other players.

```json
{
  "fps": 30,
  "source": "<key of sources.json>",
  "camera": [16 numbers],
  "clips": {
    "idle":   {"loop": true,  "frames": [FRAME, ...], "events": []},
    "fire":   {"loop": false, "frames": [...], "events": []},
    "reload": {"loop": false, "frames": [...], "events": [[0.42, "mag_out"], [1.31, "mag_in"]]},
    "reload_empty": {"loop": false, "frames": [...], "events": [[0.4, "mag_out"], [1.2, "mag_in"], [1.7, "bolt"]]},
    "draw":   {"loop": false, "frames": [...], "events": []}
  }
}
```

`FRAME`:

```json
{
  "w": [16 numbers],            // the weapon root in the frame of the rig root, row-major 4 x 4 (Blender axes, metres)
  "l": [[px, py, pz], [fx, fy, fz], [nx, ny, nz]],   // left hand in the weapon frame: palm centre, fwd, palm normal
  "r": [[...], [...], [...]],   // right hand, the same (the game keeps the right hand on grip_r)
  "lf": {"thumb": [a1, a2, a3], "index": [...], "middle": [...], "ring": [...], "pinky": [...]},
  "rf": {...},                  // the bend of each phalanx toward the palm, degrees (0 = straight)
  "mag": [16 numbers],          // the transform of the mag part in the weapon frame (identity at rest), row-major
  "bolt": [16 numbers],         // the same for the bolt; omit both when the weapon has no such part
  "cover": [16 numbers]         // the same for the feed cover (pkp, m249), only in the clips that move it
}
```

- `camera`: the eye of the source rig in the frame of `w` (row-major; Blender camera axes: it looks along its local
  −Z, +Y up, +X right). The game holds the weapon at the hip where the source holds it before this camera
  (`fp_place` in `build_chars.py`); then the motion of `w` relative to the first frame of `idle` moves it.
- `reload` starts with a part-full magazine, `reload_empty` with an empty one (it also works the bolt). One clip may
  serve both. `draw` is optional (the game raises the weapon by itself without it). `fire` is one shot.
- The hands follow the source hands. The hand frame is the same as `hand_frame` in `blender/build_chars.py`: `fwd` from
  the head of the hand bone to the head of the middle-finger bone, the palm normal from `fwd` × (index − pinky),
  turned to the side where the fingers curl, the palm centre on the palm surface halfway between the wrist and the
  middle knuckle.
- Event names: `mag_out`, `mag_in`, `bolt`, `round_in` (RPG-7), `cover_open`, `belt`, `cover_close` (pkp, m249), times in seconds from the start of the clip.
