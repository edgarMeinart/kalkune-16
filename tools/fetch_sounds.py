"""Download free sound effects and write game-ready files into web/public/sfx/.

Sources: Kenney packs, OpenGameArt files, Freesound previews, parts of the Sonniss GameAudioGDC bundles and files
of the Soundly Free library (exported from the Soundly app into data/sfx/<key>/, not in git). The game is
non-commercial (AGENTS.md, decision 15): each source has one licence of `LICENSES`. LICENSE.txt in the output
folder lists the licence, the author and the source of each file. Output: mono Ogg Vorbis, 44.1 kHz, peak at
-3 dBFS, silence cut at both ends. A name that ends in `_loop` keeps its full length. index.json gives the number
of takes of each sound to web/src/audio.js, which also needs a row for each name in its table `MIX`.

Needs `ffmpeg`, numpy and a `tar` that reads 7z (bsdtar, the `tar` of macOS). The downloads (about 230 MB) stay in
~/.cache/k16-sfx; set K16_SFX_CACHE for another folder.

`python3 tools/fetch_sounds.py swim gasp` makes only the files of these names; the other files stay as they are.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.request
import zipfile

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'web', 'public', 'sfx')
CACHE = os.environ.get('K16_SFX_CACHE') or os.path.expanduser('~/.cache/k16-sfx')
UA = {'User-Agent': 'Mozilla/5.0 (k16-build; Kalkunes iela 16 game)'}
KENNEY = 'https://kenney.nl/assets/'
OGA = 'https://opengameart.org/content/'
OGA_FILES = 'https://opengameart.org/sites/default/files/'
LOCAL = os.path.join(ROOT, 'data', 'sfx')

# Licence key -> (short name, URL). Only these licences are permitted (AGENTS.md, decision 15). CC BY and CC BY-NC
# need the author and the link of each file: LICENSE.txt has them.
LICENSES = {
    'cc0': ('CC0 1.0', 'https://creativecommons.org/publicdomain/zero/1.0/'),
    'by-3.0': ('CC BY 3.0', 'https://creativecommons.org/licenses/by/3.0/'),
    'by-4.0': ('CC BY 4.0', 'https://creativecommons.org/licenses/by/4.0/'),
    'by-nc-3.0': ('CC BY-NC 3.0', 'https://creativecommons.org/licenses/by-nc/3.0/'),
    'by-nc-4.0': ('CC BY-NC 4.0', 'https://creativecommons.org/licenses/by-nc/4.0/'),
    'sonniss': ('Sonniss GDC', 'https://sonniss.com/gdc-bundle-license/'),
    'soundly': ('Soundly Free', 'https://getsoundly.com/faq/how-can-i-use-the-sounds/'),
}

# key -> (author, page, download URL[, licence key]); the licence is 'cc0' if not given. A Kenney pack has no fixed
# URL: the site signs a new link for each download, and only for a request that comes from the page of the pack.
# A part of a Sonniss bundle is a zip of 2-3 GB (the links and the track list are on https://sonniss.com/gameaudiogdc/):
#   'gdc24-3': ('Sonniss GameAudioGDC 2024', 'https://sonniss.com/gameaudiogdc/',
#               'https://downloads.sonniss.com/Sonniss.com-GDC2024-GameAudioBundle3of9.zip', 'sonniss'),
PACKS = {
    'k-impact': ('Kenney', KENNEY + 'impact-sounds', None),
    'k-ui': ('Kenney', KENNEY + 'interface-sounds', None),
    'firearm': ('Ben Jaszczak et al., The Free Firearm Sound Library', OGA + 'the-free-firearm-sound-library', OGA_FILES + 'Prepared%20SFX%20Library.7z'),
    'impact': ('qubodup', OGA + 'impact', OGA_FILES + 'qubodupImpact.7z'),
    'breaking': ('rubberduck', OGA + '75-cc0-breaking-falling-hit-sfx', OGA_FILES + 'sfx_breaking_and_falling.zip'),
    'bang': ('rubberduck', OGA + '25-cc0-bang-firework-sfx', OGA_FILES + '25-CC0-bang-sfx.zip'),
    'glass': ('Till Behrend', OGA + 'glass-break', OGA_FILES + 'glass_breaking.wav'),
    'chunky': ('Joth', OGA + 'chunky-explosion', OGA_FILES + 'Chunky%20Explosion.mp3'),
}

# Freesound id -> (user, number of the user in the preview URL, title). All are CC0. The original files need a
# login; the previews (Ogg, quality 6) do not.
FREESOUND = {
    392975: ('morganpurkis', 5937039, 'Ricochet 2.wav'),
    345413: ('Artmasterrich', 4038846, 'Bullet_Ricochet_01'),
    394187: ('saturdaysoundguy', 7280678, 'Ricochet 4.wav'),
    138480: ('JustInvoke', 758593, 'Bullet Blood 3'),
    660769: ('MadPanCake', 5334162, 'Headshot sound'),
    321478: ('dslrguide', 5485024, 'Concrete Hit 2'),
    867699: ('ozymandias37', 11162537, 'Dead tree cracking & falling to the ground in forest #1'),
    867720: ('ozymandias37', 11162537, 'Dead tree cracking & falling to ground in forest #2'),
    869103: ('ozymandias37', 11162537, 'Tall dead tree splintering then falling to ground with crashing Impact'),
    515313: ('matt_beer', 3205651, 'timber tree falling 1'),
    139952: ('ecfike', 2337290, 'A Tree Falling Down.wav'),
    704670: ('hadescolossus', 8385093, 'Cutting down a tree, falling to the ground.wav'),
    319226: ('worthahep88', 3443504, 'Single rock hitting wood.wav'),
    319228: ('worthahep88', 3443504, 'Single Rock hitting wood 2.wav'),
    221528: ('unfa', 1038806, 'Glass Break'),
    389804: ('krnash', 6136319, 'Shattering Glass.wav'),
    778608: ('BlondPanda', 8927049, 'Glass_Shards_Impact_05'),
    778603: ('BlondPanda', 8927049, 'Glass_Shards_Crunching_10'),
    351371: ('wilhellboy', 4603244, 'HeavyBulletPing.mp3'),
    267893: ('coolguy244e', 4657534, 'Bullet Hit Metal'),
    789222: ('modusmogulus', 15956618, 'Fly-by whiz SFX (subsonic)'),
    342229: ('Christopherderp', 3908740, 'Hurt 1 - (Male)'),
    342230: ('Christopherderp', 3908740, 'Hurt 2 - (Male)'),
    342231: ('Christopherderp', 3908740, 'Hurt 3 - (Male)'),
    719053: ('unfa', 1038806, 'Oof (original)'),
    173126: ('Replix', 3230525, 'Death sound (male)'),
    554443: ('Blankened', 6512859, 'Male Death Sound'),
    187136: ('000600', 2524193, 'BodyFall.wav'),
    808213: ('arther1974', 17002826, 'jump_grunt_01'),
    808215: ('arther1974', 17002826, 'jump_grunt_02'),
    808216: ('arther1974', 17002826, 'jump_grunt_03'),
    364690: ('alegemaate', 2531187, 'Human Impact on Ground'),
    399183: ('janbezouska', 3287894, 'Major punch'),
    347603: ('NicJonesAudio', 3511792, 'Shell Casing 7.wav'),
    674568: ('serøutōnin--deprivəd', 7157894, '9mm Handgun Being Dry Fired'),
    725402: ('serøutōnin--deprivəd', 7157894, 'A rifle being dry fired once'),
    464529: ('pcmac', 7890039, 'Gun_Pickup.wav'),
    405538: ('nebulasnails', 2723982, 'Pistol Cock.wav'),
    521377: ('Jarusca', 10847299, 'Rocket Launch'),
    235968: ('tommccann', 4265427, 'Explosion_01.wav'),
    396470: ('kev_durr', 5415774, 'Electric Sparks.wav'),
    855248: ('qubodup', 71257, 'Real Bullet Flyby Sound'),
    386854: ('morganpurkis', 5937039, 'Bullet Crack.wav'),
    730351: ('GO_s0unds123', 15855556, 'Bullet Fly By'),
    505238: ('Daleonfire', 150886, 'Whizzby'),
    138680: ('haydensayshi123', 2536305, 'Bullet Fly Bys'),
    148840: ('cedarstudios', 2676248, 'ricochet.mp3'),
    886465: ('harrisonlace', 9839964, 'BLLTBy_Bullet Fly By with Ricochet x 4'),
    201094: ('BlenderDiplom', 2780645, 'Deep metal clang'),
    530486: ('Rickplayer', 2532248, 'Metal Impact'),
    54850: ('qubodup', 71257, 'Rubber Metal Wood Impact Collision Bang'),
    321488: ('dslrguide', 5485024, 'Scraping Stone'),
    # ---- shots heard from far away, explosions, the rocket motor
    384714: ('morganpurkis', 5937039, 'Distant Gunshot 4 (Mono).wav'),
    384715: ('morganpurkis', 5937039, 'Distant Gunshot 3.wav'),
    384716: ('morganpurkis', 5937039, 'Distant Gunshot 2 (Mono).wav'),
    384717: ('morganpurkis', 5937039, 'Distant Gunshot 1.wav'),
    876004: ('SignatureSoundsOrg', 19205925, 'Gun_Shot_85'),
    876006: ('SignatureSoundsOrg', 19205925, 'Gun_Shot_87'),
    372086: ('Mr_KeybOred', 6417448, 'Distant Explosion'),
    255527: ('Opticreep', 4731953, 'verydistantexplosion.wav'),
    517747: ('danlucaz', 9996727, 'Distant Explosion'),
    132861: ('ecfike', 2337290, 'Distant Explosion.wav'),
    324277: ('Kostrava', 1134415, 'distant explosion'),
    516914: ('Kinoton', 2247456, 'Explosion, Medium Blast'),
    563010: ('florianreichelt', 6253486, 'Explosion.mp3'),
    840511: ('qubodup', 71257, 'Rocket Launch'),
    774245: ('TheLittleCrow', 5672786, 'Rocket Launch Boost and Burning (Version A)'),
    365956: ('dbdarby', 3131006, 'Ear Ringing (After explosion)'),
    # ---- the magazines and the actions of the weapons
    693124: ('serøutōnin--deprivəd', 7157894, 'Makarov 9mm Handgun being reloaded while empty. Full sequence'),
    871580: ('Russian_Man', 18608169, 'PM (Makarov pistol) magazine'),
    719243: ('serøutōnin--deprivəd', 7157894, "A small pistol's magazine being removed"),
    854486: ('serøutōnin--deprivəd', 7157894, "A small pistol's slide being released \\\\ bright sounding"),
    674742: ('serøutōnin--deprivəd', 7157894, 'AK-47 Assault Rifle being unloaded and reloaded'),
    675008: ('serøutōnin--deprivəd', 7157894, 'AK-47 assault rifle being cocked 3x'),
    719244: ('serøutōnin--deprivəd', 7157894, "A gun's magazine being hit once"),
    725401: ('serøutōnin--deprivəd', 7157894, 'Inserting a rocket into an RPG-7 rocket launcher; full sequence'),
    210102: ('GrayJoy', 3278936, 'Brass bullet shell casing drop onto concrete, multiple takes'),
    # ---- the arsenal: suppressed shots, the M60 and M16 actions, the light switch, the bolt of a heavy gun
    714330: ('Astronaut77890', 15374533, '1911- Suppressed Gunshot', 'by-4.0'),
    714331: ('Astronaut77890', 15374533, '92FS- Suppressed Gunshot', 'by-4.0'),
    714332: ('Astronaut77890', 15374533, 'P226- Suppressed Gunshot', 'by-4.0'),
    380185: ('morganpurkis', 5937039, 'Silenced Gunshot 2.wav'),
    384685: ('morganpurkis', 5937039, 'Silenced Gunshot 3.wav'),
    381569: ('morganpurkis', 5937039, 'Silenced Gunshot 3.wav'),
    769636: ('Sabacky', 16544389, 'Silenced Rifle Carabine Shot', 'by-4.0'),
    882745: ('serøutōnin--deprivəd', 7157894, 'An M60 machine gun being shot once with clangy bolt and bullet chain sounds'),
    725397: ('serøutōnin--deprivəd', 7157894, 'An M16 Rifle being reloaded while empty; full sequence'),
    770346: ('quetum', 16217353, 'flashlightClick'),
    855598: ('qubodup', 71257, 'Pulling and Releasing Barrett M82A1 Charging Handle to Load Round 1'),
    # ---- the car (Moskvich-2140): no CC0 recording of a Lada or a Moskvich exists; old European 4-cylinder cars
    141240: ('lovretta', 581937, 'Renault 19 underhood acceleration'),
    250009: ('launemax', 389377, 'old car engine start and stop'),
    260078: ('supersnd', 3877322, 'car door opening5'),
    842579: ('AardsReal', 13307919, 'Car Door Close 1'),
    706221: ('aisselles', 3200333, 'very long car horn in NYC'),
    71739: ('audible-edge', 995351, 'Chrysler LHS tire squeal 04 (04-25-2009).wav'),
    237375: ('squareal', 1502374, 'Car Crash'),
    807438: ('Logicogonist', 3797507, 'car crash short 1'),
    592388: ('magnuswaker', 11537497, 'Car Crash (with Glass)'),
    243375: ('JohnsonBrandEditing', 3229685, 'Tire Puncture Pop Hit Punch'),
    563765: ('florianreichelt', 6253486, 'Fire Auto - car on fire'),
    # ---- the house: doors, steps, switches, rubble, the rain (replace the game packs, 2026-12-22)
    637482: ('kyles', 612689, 'door wood apartment interior open close fast slam.flac'),
    453970: ('kyles', 612689, 'door wood apartment open close with stairwell echo.flac'),
    126044: ('mhtaylor67', 2258946, 'Office Door Closing', 'by-4.0'),
    114517: ('matucha', 739478, 'DOOR Apartment Wood INT open close soft near MG.wav', 'by-4.0'),
    460542: ('coosemek', 9023730, 'Door Creak', 'by-3.0'),
    475485: ('o_ciz', 7009965, 'Door_wood_creak_1.wav'),
    813653: ('Wavewire', 17559721, 'WoodDoor_Creak_04', 'by-4.0'),
    459964: ('florianreichelt', 6253486, 'Footsteps on concrete'),
    119914: ('ftpalad', 1990698, 'Footsteps on Wooden Floor.aif'),
    318888: ('el-bee', 1194189, 'Footsteps on wooden floor.wav', 'by-4.0'),
    329600: ('InspectorJ', 5121236, 'Footsteps, Dry Leaves, D.wav', 'by-4.0'),
    854489: ('serøutōnin--deprivəd', 7157894, 'Isolated footstep sounds on extremely wet grass // Walking on wet grass w/ extremely wet rustling sounds'),
    833456: ('darceyprodanovic', 16837934, 'Boot footstep on grass and leaves', 'by-4.0'),
    722318: ('redjamie7', 14157871, 'footsteps while raining concrete', 'by-4.0'),
    531566: ('patchytherat', 5911297, 'puddle footsteps.wav'),
    553238: ('NachtmahrTV', 5620304, 'Walking through puddle'),
    462598: ('Eelke', 670687, 'boots on aluminum ladder 01', 'by-4.0'),
    50637: ('cbakos', 103482, 'OldWallSwitchON.wav', 'by-4.0'),
    383842: ('deleted_user_7146007', 7146007, 'Old Light Switch'),
    571213: ('TRP', 97550, '181115 Light switches clicks chains on off old house foley LONDON ON.flac'),
    536421: ('Rudmer_Rotteveel', 4921277, 'Setting Electronic Timer Multiple Beeps'),
    567249: ('iwanPlays', 7108319, 'Bricks/Stones/Rocks/Gravel Falling'),
    77086: ('Benboncan', 634166, 'Bricks Falling 2.wav', 'by-4.0'),
    692099: ('newlocknew', 5828667, 'DESTRClpse_House Wall Collapse.With And Without Demolition Ball.Close Up_EM.mp3', 'by-nc-4.0'),
    752629: ('modusmogulus', 15956618, 'Grenade Open Field High Quality 2'),
    324677: ('140084', 5586339, 'HittingBoxingBag.wav', 'by-nc-4.0'),
    366475: ('Genevieve_Lupke', 6731073, 'Punching Bag_01.wav', 'by-nc-3.0'),
    276600: ('insanity54', 464940, 'body_hit.wav'),
    463643: ('alec_mackay', 6551032, 'buckles straps velcro.wav'),
    536231: ('Rudmer_Rotteveel', 4921277, 'Velcro Pull 01'),
    334219: ('WasabiWielder', 4290188, 'Clothes Rustling 1'),
    641387: ('WhiteFire43', 14113815, 'Clothing Ruffle 04.wav'),
    669487: ('xkeril', 13504080, 'Rain on roofs'),
    # ---- the ambience: trees, birds, wind, dogs and traffic far away
    361431: ('klankbeeld', 1648170, 'wind in trees 4-5 bft 160929_0994.wav', 'by-4.0'),
    553733: ('Globofonia', 4905159, 'wind open field'),
    404687: ('straget', 7707368, 'Hooded crow.wav'),
    75162: ('nigelcoop', 1088850, 'crow.wav'),
    33193: ('dobroide', 8043, '20070325.jackdaw.mono.03.wav', 'by-4.0'),
    24586: ('acclivity', 37876, 'Jackdaws.flac', 'by-nc-4.0'),
    19925: ('acclivity', 37876, 'Magpie.flac', 'by-nc-4.0'),
    555096: ('naturenotesuk', 7455632, 'Eurasian Magpie Calling'),
    626298: ('klankbeeld', 1648170, 'Great Tit Koolmees.wav', 'by-4.0'),
    509707: ('acclivity', 37876, 'BlueTit.mp3', 'by-nc-4.0'),
    53702: ('inchadney', 28867, 'great tit.WAV', 'by-4.0'),
    24789: ('ermine', 15220, '061101_7-30_sparrow_chirp.wav', 'by-nc-3.0'),
    30338: ('ERH', 215874, 'sparrows.wav', 'by-4.0'),
    628949: ('Kimskell', 3311539, 'Sparrows01.wav'),
    202917: ('sean.townsend', 1635617, 'Tawny Owl - Male', 'by-3.0'),
    202918: ('sean.townsend', 1635617, 'Tawny Owl - Female', 'by-3.0'),
    518976: ('andersmmg', 5408716, 'Distant Dog Barks', 'by-4.0'),
    653983: ('Garuda1982', 2061858, 'distant dog barking at night forest lake in summer', 'by-4.0'),
    360616: ('klankbeeld', 1648170, 'Dogs night village 01 160823_00.wav', 'by-4.0'),
    219877: ('klankbeeld', 1648170, 'city hum 3am winter 140217_0090.wav', 'by-4.0'),
    505374: ('klankbeeld', 1648170, 'car passing 40km 004.wav', 'by-4.0'),
    553259: ('NachtmahrTV', 5620304, 'passing car'),
    441881: ('brunobegot', 1933193, 'car passing by.wav'),
    # ---- the flats: TV, music, voices, household
    725654: ('newlocknew', 5828667, 'AMBHome_TV.Apartment On The Floor above.Reinforced Concrete Floors 1_EM', 'by-nc-4.0'),
    198285: ('unfa', 1038806, 'Party behind the wall (bass musical noises)'),
    688038: ('tonijsstrods', 7993693, 'People chatting in a house party'),
    179776: ('Zabuhailo', 2580450, 'peopleTalks2.flac', 'by-4.0'),
    177411: ('klankbeeld', 1648170, 'room-tone talking next room SHORT 130104_01.wav', 'by-4.0'),
    15294: ('Ch0cchi', 33253, 'SMALL GROUP LAUGHTER.wav', 'by-3.0'),
    337001: ('tim.kahn', 7037, 'laughter 01.wav', 'by-4.0'),
    319492: ('YleArkisto', 4415905, 'Naurua, ryhmä / Laughter, group of people laughing, increasing, interior', 'by-4.0'),
    740207: ('ShaharDavis', 3256267, 'neighbors shouting'),
    803535: ('clod111', 36474, 'baby daughter crying', 'by-4.0'),
    442655: ('josephvm', 6940680, 'baby girl crying'),
    105088: ('Benboncan', 634166, 'Dog Barking 2.wav', 'by-4.0'),
    376394: ('wjoojoo', 93137, 'family001.wav', 'by-4.0'),
    33986: ('moxobna', 43834, 'dishes.wav'),
    209009: ('OwlStorm', 140737, 'Kitchen Dish Clank'),
    404329: ('InspectorJ', 5121236, 'Toilet Flush, European, Distant, Lid Up.wav', 'by-4.0'),
    451241: ('wlabarron', 3782735, 'Thumping/fighting from upstairs'),
    210592: ('Yuval', 770707, "neighbour's footsteps"),
    266019: ('joedeshon', 1218676, 'double_cough_01.wav', 'by-4.0'),
    743360: ('qubodup', 71257, 'Strong Double Cough'),
    637928: ('kyles', 612689, 'vacuum cleaner nasty hum heard through ceiling.flac'),
    27166: ('dobroide', 8043, '20061205.washing.machine.spinning.flac', 'by-4.0'),
    # ---- the water: a lake, a pool, a bathtub; the car in the water
    637823: ('kyles', 612689, 'splash body dive into water pool.flac'),
    628350: ('Urkki69', 12244617, 'Jump into water'),
    280220: ('yurkobb', 2023784, 'jump-into-water-02.flac'),
    438845: ('craigsmith', 2524442, 'G54-26-Person Swimming.wav'),
    861369: ('ChristopherJngs', 8154783, 'Splashing Footsteps Shallow Water'),
    221764: ('Motion_S', 3299593, 'Water Wading.wav', 'by-4.0'),
    366159: ('DCSFX', 6725579, 'Underwater [Loop] AMB.wav'),
    398808: ('InspectorJ', 5121236, 'Bubbling, Large, A.wav', 'by-4.0'),
    119915: ('ftpalad', 1990698, 'Gargling Underwater.aif'),
    169931: ('u3190', 1316584, 'Gasp Inhale'),
    389996: ('morganveilleux', 6987210, 'man holds breath- gasp'),
    675947: ('craigsmith', 2524442, 'S31-17 Bullets hitting water.wav'),
    519008: ('Sheyvan', 3248005, 'Water Explosion'),
    147879: ('ZeSoundResearchInc.', 2101444, 'DepthBomb_06.aif'),
    442773: ('qubodup', 71257, 'Big Water Splash'),
    529794: ('bruno.auzet', 11519060, '5 meters dive.wav'),
    273834: ('darcydunes', 5215237, 'Big Splash.wav', 'by-4.0'),
    453676: ('kyles', 612689, 'water waterfall small or pipe spray gushing3.flac'),
    382639: ('bbrocer', 4297074, 'Bathtub Water Run and Fill Up.wav'),
    267223: ('gkillhour', 3112522, 'Sinking_Submarine.wav', 'by-4.0'),
    90794: ('kMoon', 1437582, 'Water_Bubbles_Bassy.wav', 'by-3.0'),
    67884: ('Benboncan', 634166, 'Lake Waves 2.wav', 'by-4.0'),
    425141: ('gis_sweden', 1391542, 'Small Brook Loopable (field recording walk with daughter - rec 4).wav'),
    # ---- the hand grenades: a dummy grenade with its pin, the lever, the bounces, blasts of hand grenades and of
    # mine clearing (no recording of a war), a road flare for the hiss of the smoke grenade
    876008: ('loganzsound', 16682330, 'Grenade with Pin Handling'),
    259553: ('nicktermer', 2316086, 'small metal object fall'),
    495390: ('Nox_Sound', 9250976, 'Foley_Clothes_Jacket_Whoosh_Sequence_Stereo.wav'),
    383458: ('deleted_user_7146007', 7146007, 'Dropping Metal on Concrete'),
    835169: ('Mihacappy', 10594370, 'pipewrenchdrop.wav'),
    711443: ('F3ather', 6401406, 'object falling on grass'),
    570976: ('dichardson', 7987826, 'Stone Drop on Grass 3.wav'),
    319229: ('worthahep88', 3443504, 'Single Rock hit dirt 2.wav'),
    256300: ('YleArkisto', 4415905, 'Räjähdys, käsikranaatti / Explosion, hand grenade, an echoing explosion, exterior', 'by-4.0'),
    674893: ('craigsmith', 2524442, 'S16-24 Hand grenade; 3 explosions.wav'),
    165808: ('sidohzen', 2872744, 'Explosion with debris - authentic. 4kg TNT'),
    584594: ('tosha73', 10725617, 'Explosive works.wav', 'by-4.0'),
    251401: ('felix.blume', 1661766, 'Dynamite explosion in the mountain'),
    855247: ('qubodup', 71257, 'Explosion and Shockwave 2'),
    569745: ('Sheyvan', 3248005, 'Gravel Stone Dirt Debris Falling Small 1 12'),
    317833: ('wchrapcynski', 8335, 'Road flare - lighting1', 'by-4.0'),
    317834: ('wchrapcynski', 8335, 'Road Flare1', 'by-4.0'),
    # ---- the BTR: .50 calibre guns (the nearest free recordings to 14.5 mm), the belt, the turret, the hull, V8 diesels
    239138: ('qubodup', 71257, '50 Cal MG'),
    82459: ('Threetails', 1310462, '50BMG.wav', 'by-3.0'),
    387477: ('CosmicEmbers', 2895542, 'Distent gunshot', 'by-3.0'),
    541164: ('Resaural', 9662992, 'Distant Gunshot'),
    431826: ('moosegravy', 6138164, 'Medium distance rifle shot with echo.wav'),
    881369: ('serøutōnin--deprivəd', 7157894, 'An M60 machine gun being fully reloaded with the chain being replaced and top clamped shut // one take'),
    683806: ('mpuffenbarger', 4257513, 'SFX Electric ACtuator Under Load 1.mp3'),
    488589: ('ronnyver', 7015196, 'Hard metal impact'),
    407349: ('ForTheHorde68', 7113943, 'FX_Metallic_hit.wav', 'by-nc-3.0'),
    675944: ('craigsmith', 2524442, 'S20-47 50 cal Browning machine gun bullet impacts.wav'),
    273975: ('magedu', 4877562, 'hammer_on_metal_plate_02.wav', 'by-4.0'),
    276477: ('vanishing_points', 5296250, 'Diesel V8 Engine Start.wav', 'by-nc-4.0'),
    637914: ('kyles', 612689, 'truck big diesel engine work up a hill sustained rev and pass by2.flac'),
    368672: ('nicStage', 1198, 'Abbot Tank driving', 'by-4.0'),
    477825: ('klankbeeld', 1648170, 'inside car 50 km asphalt electric most 190710_0056.wav', 'by-4.0'),
    160357: ('qubodup', 71257, 'Humvee - Truck Driving Inside Convoy Assault Ops (P1U5o3hkt1o)'),
    438732: ('craigsmith', 2524442, 'G45-30-Submarine Hatch Opening.wav'),
    407323: ('kyles', 612689, 'metal heavy dungeon prison door unlatch open close thud rattle and hatch open close slide squeak various ext perspective on offmic +bg hostel kitchen sounds2.wav'),
    406197: ('kyles', 612689, 'door metal big heavy close kinda slam thud echo offmic.wav'),
    275441: ('Sandermotions', 1402315, 'Heavy steal door closing and locking.WAV'),
    # ---- the shop
    201159: ('kiddpark', 3659362, 'Cash Register', 'by-4.0'),
    540372: ('eldiariosonoro_', 11961848, 'Cajon_Trabado_G5  Locked_Drawer'),
}

# key -> (author, page, licence key) of the files in data/sfx/<key>/. The Soundly Free library has no download URL:
# export the file from the Soundly app. Its licence forbids to give the source files away: data/sfx/ is not in git.
LOCAL_SOURCES = {
    'soundly': ('Soundly', 'https://getsoundly.com/', 'soundly'),
}

# Loops without the `_loop` suffix (the car, plan step 12; the BTR).
LOOPS = {'car_idle', 'car_low', 'car_rev', 'car_horn', 'car_skid', 'btr_idle', 'btr_low', 'btr_high'}

# The loops of the engine: the ignitions per second at the start and at the end of the take, and in the file. The speed
# of an engine is never steady in a recording: a loop of it sounds like an automatic gearbox that shifts all the time.
# `steady` plays the take faster and slower, so that the engine turns evenly. A 4-cylinder engine: rpm = 30 × this
# (`ENGINE_LOOPS` in web/src/vehicles.js has the rpm of the files). The 4th number: the ignitions of one engine cycle,
# 4 if not given. The V8 of the BTR: rpm = 15 × ignitions per second (`BTR_SOUNDS` in web/src/audio.js). `btr_high` is a
# 6-cylinder engine: its strongest line is taken for the ignitions, 3 of them are one turn.
FLAT = {'car_idle': (25.5, 25.6, 80 / 3), 'car_low': (82.0, 86.0, 80.0), 'car_rev': (153.0, 177.0, 160.0),
        'btr_idle': (45.6, 45.6, 136 / 3, 8), 'btr_low': (84.4, 84.6, 84.0, 8), 'btr_high': (113.0, 112.0, 112.0, 3)}

GUNS = 'Prepared SFX Library/'

# Output name -> the takes of that sound. A take is (source, file in the archive, start, longest length, level): the
# source is a key of PACKS or LOCAL_SOURCES or a Freesound id, the times are in seconds, the level is in dB over the
# usual peak (a compressed recording is louder at the same peak than the other takes). The output files are
# <name>_<n>.ogg; a name with one take has no number. A `_loop` name with a length crossfades its end into its
# start (LOOP_FADE s).
SOUNDS = {
    # ---- weapons: one shot each. Three layers that web/src/audio.js blends by the distance to the shooter: the shot
    # recorded near the shooter (also the own shot), the shot recorded in front of the shooter at mid distance
    # (`_mid`), and shots recorded far away (`shot_far`). PM: a 9 mm and a .380 blowback pistol (the 9x18 is between);
    # AK-74M: AK-47, from far SKS (the same action); SVD, PKP: Mosin Nagant (the same 7.62x54R round); M16A4, M249: AR-15;
    # MP5: Carl Gustav M45 (9 mm); TT: PPSh (the same 7.62x25 round); Desert Eagle: a .45 pistol, played slower.
    'pistol': [('firearm', GUNS + 'Walther PPQ/X_39P.wav', t, 1.2) for t in (1.39, 6.42, 10.64)]
              + [('firearm', GUNS + 'Bersa/F_47P.wav', t, 1.2) for t in (0.28, 4.35)],
    # The near takes of one automatic gun come from one recording: another one in a burst sounds like a second gun.
    'ak': [('firearm', GUNS + 'AK-47/C_28P.wav', t, 1.0) for t in (0.59, 3.24, 6.00, 9.14)],
    'rifle': [('firearm', GUNS + 'Mosin Nagant/M_21P.wav', t, 2.0) for t in (1.01, 5.00, 9.14, 14.08)],
    'ar': [('firearm', GUNS + 'AR-15/D_32P.wav', t, 1.1) for t in (0.67, 5.61)],
    'smg': [('firearm', GUNS + 'Carl Gustav M45/G_31P.wav', t, 1.0) for t in (0.28, 3.47, 6.69)],
    'tt': [('firearm', GUNS + 'PPSh/P_30P.wav', t, 1.0) for t in (0.93, 4.35, 8.21, 11.39, 15.06)],
    'magnum': [('firearm', GUNS + '1911/A_42P.wav', t, 1.2) for t in (0.91, 4.97)],
    'pistol_mid': [('firearm', GUNS + 'Walther PPQ/X_31P.wav', t, 2.5) for t in (1.03, 5.19)]
                  + [('firearm', GUNS + 'Bersa/F_41P.wav', t, 2.5) for t in (0.38, 4.75)],
    'ak_mid': [('firearm', GUNS + 'AK-47/C_31P.wav', t, 2.5) for t in (0.28, 4.35)]
              + [('firearm', GUNS + 'SKS/U_19P.wav', t, 3.0) for t in (2.56, 7.96, 12.73)],
    'rifle_mid': [('firearm', GUNS + 'Mosin Nagant/M_26P.wav', t, 3.5) for t in (1.08, 6.05, 10.69)],
    'ar_mid': [('firearm', GUNS + 'AR-15/D_24P.wav', t, 2.5) for t in (0.51, 3.88)],
    'smg_mid': [('firearm', GUNS + 'Carl Gustav M45/G_20P.wav', t, d) for t, d in ((0.31, 1.85), (2.22, 2.5), (5.23, 2.5))],
    'tt_mid': [('firearm', GUNS + 'PPSh/P_16P.wav', t, 2.5) for t in (0.26, 5.22, 9.01, 12.97)],
    'magnum_mid': [('firearm', GUNS + '1911/A_34P.wav', t, 0.95) for t in (1.51, 6.62)],      # an echo comes after 1 s
    # shots with a suppressor (one recording for all distances), and the bolt and the belt of a machine gun
    'supp_pistol': [(714330, None, 0.25, 0.5), (714331, None, 0.34, 0.45), (714332, None, 0.43, 0.45, -5),
                    (380185, None, 0, None, -9), (384685, None, 0, None, -7)],
    'supp_rifle': [(769636, None, 0.04, 0.6), (381569, None, 0, None, -9)],
    'lmg_clank': [(882745, None, 0, 0.095)],
    'shot_far': [(384714,), (384715,), (384716,), (384717,), (876004,), (876006, None, 0, 4.5)],
    'rocket_launch': [(521377,), (840511,)],
    'rocket_fly_loop': [(774245, None, 6.0, 3.0)],
    'explosion': [('chunky', None, 0, 3.5), (235968, None, 0, 4.0), ('bang', 'cannon_02.ogg'), (516914,), (563010,)],
    'explosion_far': [(372086,), (255527,), (517747,), (132861,), (324277,)],
    'ear_ring': [(365956, None, 4.5, 4.0)],
    # ---- the magazines and the actions (the events of the first-person clips)
    'pm_mag_out': [(693124, None, 0.0, 0.5), (719243,)],
    'pm_mag_in': [(693124, None, 0.75, 0.55), (871580,)],
    'pm_slide': [(693124, None, 1.4, 0.65), (854486,)],
    'ak_mag_out': [(674742, None, 0.1, 0.55)],
    'ak_mag_in': [(674742, None, 0.95, 0.6), (719244,)],
    'ak_bolt': [(675008, None, t, 0.75) for t in (0.12, 2.2, 4.36)],
    'ar_mag_out': [(725397, None, 0.15, 0.6)],
    'ar_mag_in': [(725397, None, 2.12, 0.7)],
    'ar_bolt': [(725397, None, 4.81, 0.45)],
    'lmg_bolt': [(855598, None, 0.32, 0.5)],
    'bipod': [(855598, None, 0.08, 0.2)],
    'light_click': [(770346, None, 0, 0.12), (770346, None, 0.18, 0.2)],
    'rpg_round_in': [(725401, None, t, 0.45) for t in (3.7, 4.08)],
    'rpg_seat': [(725401, None, 6.45, 0.5), (725401, None, 7.4, 0.6)],
    'c4_blast': [(752629, None, 0, 4.0)],
    'c4_beep': [(536421, None, 1.5, 0.15)],
    'collapse': [(567249, None, 0, 3.7), (77086,), (692099, None, 1.5, 4.0)],
    'dry_fire': [(674568, None, 0.04, None), (725402,)],
    'shell': [(347603,)] + [(210102, None, t, 0.6) for t in (2.25, 4.0, 7.5, 10.1)],
    'weapon_pickup': [(464529,)],
    'weapon_switch': [(405538,)],
    'armor_pickup': [(463643, None, 6.78, 2.0), (536231,)],
    # ---- the hand grenades. `nade_pin` .. `nade_throw`: the own hands (`throwEvent` in web/src/audio.js)
    'nade_grab': [(876008, None, 3.35, 0.95), (876008, None, 4.6, 0.95)],
    'nade_pin': [(876008, None, 2.08, 0.6), (876008, None, 6.3, 0.45), (876008, None, 7.4, 0.45)],
    'nade_lever': [(259553, None, 0.13, 0.24), (259553, None, 0.38, 0.6)],
    'nade_throw': [(495390, None, t, 0.6) for t in (1.38, 2.75, 3.95, 5.08)],
    'nade_bounce_hard': [(383458, None, 1.18, 0.48), (383458, None, 1.66, 0.6), (835169, None, 0, 0.46), (835169, None, 0.48, 0.48)],
    'nade_bounce_soft': [(711443,), (570976, None, 0, 0.25), (319229,)],
    'nade_blast': [(256300, None, 0.95, 4.0), (674893, None, 1.57, 1.95), (165808, None, 2.12, 3.5)],
    'nade_blast_far': [(584594, None, 50.13, 2.4, -4), (251401, None, 0, 5.0), (855247, None, 1.93, 2.6)],
    'dirt_rain': [(569745,), (165808, None, 9.4, 3.2), (165808, None, 12.6, 3.0)],
    'smoke_start': [(317833, None, 0.12, 2.2)],      # after the snap of the strike
    'smoke_loop': [(317834, None, 1.0, 8.0)],
    # ---- the BTR-80. KPVT 14.5 mm: near = the last shots of 3 bursts of one .50 calibre machine gun (only they have a
    # tail), mid = a .50 BMG rifle, far = rifles far away with their echo; `SHOT_LAYERS` plays them slower
    'kpvt': [(239138, None, 0.456, 0.66), (239138, None, 1.736, 0.93), (239138, None, 3.23, 0.47)],
    'kpvt_mid': [(82459, None, 1.55, 1.6), (82459, None, 8.7, 1.3)],
    'kpvt_far': [(387477,), (541164,), (431826, None, 0, 2.6)],
    'kpvt_belt': [(881369, None, 1.27, 0.75), (881369, None, 2.42, 1.45)],
    'kpvt_cover': [(881369, None, 5.3, 0.3), (881369, None, 6.1, 0.6)],
    'kpvt_bolt': [(855598,)],
    'kpvt_dry': [(855598, None, 0.32, 0.22)],
    'turret_loop': [(683806, None, 3.5, 6.0)],
    'turret_stop': [(683806, None, 13.95, 0.45)],
    'heavy_hit_metal': [(488589,), (407349, None, 0.4, 1.1), (407349, None, 4.93, 1.0)],
    'heavy_hit_earth': [(675944, None, t, d) for t, d in ((3.83, 0.5), (5.18, 0.42), (6.18, 0.55), (6.76, 0.7))],
    'armor_hit': [(273975, None, t, 1.3) for t in (0.53, 4.84, 8.95, 15.73)],
    'btr_idle': [(276477, None, 27.0, 4.0)],
    'btr_low': [(637914, None, 11.0, 3.5)],
    'btr_high': [(368672, None, 48.0, 3.5)],
    'btr_start': [(276477, None, 0.3, 3.8)],
    'btr_stop': [(276477, None, 105.9, 2.4)],
    'btr_roll_loop': [(477825, None, 3.0, 10.0)],
    'btr_inside_loop': [(160357, None, 51.5, 10.0)],
    'hatch_open': [(438732, None, 2.45, 1.8), (407323, None, 4.85, 0.9)],
    'hatch_close': [(406197, None, 0.28, 1.7, -5), (275441, None, 2.36, 2.2)],
    # ---- the shop: the drawer and the bell of an old till; a small locked drawer that does not open
    'shop_buy': [(201159,)],
    'shop_no': [(540372, None, 0.95, 0.65)],
    # ---- what a bullet hits
    'hit_flesh': [('impact', 'qubodupImpact/qubodupImpactMeat01.flac'), ('impact', 'qubodupImpact/qubodupImpactMeat02.flac'), (138480,), (660769,)],
    'hit_armor': [(324677, None, 0.15, 0.3), (366475, None, 2.08, 0.35), (276600, None, 0.15, 0.5)],
    'hit_wall': [('impact', 'qubodupImpact/qubodupImpactStone.flac'), (321478,), ('k-impact', 'Audio/impactMining_000.ogg'), ('k-impact', 'Audio/impactMining_001.ogg')],
    'wall_debris': [('breaking', f'bfh1_rock_falling_0{i}.ogg') for i in (1, 3)],
    # ---- a tree: its trunk breaks, it comes down, a thin stem or a branch breaks
    'tree_crack': [(867720, None, 1.2, 1.7), (515313, None, 1.1, 2.0), (139952, None, 0.8, 1.6)],
    'tree_fall': [(869103, None, 7.2, 2.6), (867720, None, 4.4, 2.4), (867699, None, 3.4, 2.4)],
    'tree_snap': [(704670, None, 0.3, 0.8), (515313, None, 1.55, 0.7), (139952, None, 1.1, 0.6)],
    'hit_wood': [(319226,), (319228,), ('impact', 'qubodupImpact/qubodupImpactWood.flac'), ('k-impact', 'Audio/impactWood_medium_000.ogg'), ('k-impact', 'Audio/impactPlank_medium_000.ogg')],
    'hit_glass': [('k-impact', f'Audio/impactGlass_medium_00{i}.ogg') for i in range(3)] + [('breaking', 'bfh1_glass_hit_01.ogg')],
    'glass_break': [(221528,), ('glass',), (389804,)],
    'glass_shards': [(778608,), ('breaking', 'bfh1_glass_falling_02.ogg'), ('breaking', 'bfh1_glass_falling_04.ogg')],
    'glass_crunch': [(778603,)],
    'hit_metal': [(351371,), (267893,), ('k-impact', 'Audio/impactMetal_medium_000.ogg')],
    'ricochet': [(392975,), (345413,), (394187,), (148840, None, 0.0, 0.42), (148840, None, 0.42, 0.45), (886465, None, 1.3, 0.5)],
    # ---- a bullet that passes the ears: the whiz of the bullet and the crack of its shock wave
    'bullet_whiz': [(789222,), (505238,), (138680, None, 1.88, 0.25), (138680, None, 3.81, 0.25)],
    'bullet_crack': [(855248,), (386854,), (730351, None, 5.18, 0.4), (730351, None, 6.75, 0.4)],
    # ---- a rocket that glances off a surface: a clang and a scrape
    'rocket_glance': [(201094,), (530486,), (54850, None, 1.45, 1.0), (54850, None, 2.88, 1.0)],
    'scrape': [(321488,)],
    # ---- the player
    'step_concrete': [(459964, None, t, 0.4) for t in (8.7, 12.66, 14.98, 15.94, 18.14)],
    'step_wood': [(119914, None, t, 0.45) for t in (1.7, 2.26, 2.8)] + [(318888, None, t, 0.5) for t in (2.06, 2.98)],
    'step_grass': [(329600, None, 10.28, 0.45), (329600, None, 15.7, 0.45), (854489, None, 11.8, 0.5), (854489, None, 7.34, 0.5), (833456,)],
    'step_wet': [(722318, None, 3.06, 0.45), (722318, None, 7.36, 0.45), (531566, None, 7.26, 0.55), (553238, None, 5.96, 0.45)],
    'step_ladder': [(462598, None, t, 0.5) for t in (0.62, 1.32, 2.04, 4.12)],
    'jump': [(808213,), (808215,), (808216,)],
    'land': [(364690,), ('k-impact', 'Audio/impactSoft_heavy_000.ogg')],
    'cloth': [(334219, None, 0, 0.68), (334219, None, 0.84, 0.75), (641387, None, 3.2, 0.5)],
    'punch': [('k-impact', f'Audio/impactPunch_heavy_00{i}.ogg') for i in range(3)] + [(399183,)],
    'hurt': [(342229, None, 0.22, None), (342230,), (342231,), (719053,)],
    'death': [(173126,), (554443,)],
    'body_fall': [(187136,)],
    # ---- the car
    'car_idle': [(141240, None, 26.9, 2.6)],
    'car_low': [(141240, None, 59.0, 6.0)],
    'car_rev': [(141240, None, 46.2, 1.6)],
    'car_start': [(250009, None, 0.4, 3.5)],
    'car_door_open': [(260078,)],
    'car_door_close': [(842579,)],
    'car_horn': [(706221, None, 6.0, 3.0)],
    'car_skid': [(71739, None, 11.5, 3.0)],
    'car_crash': [(237375,), (807438,), (592388,)],
    'tire_burst': [(243375, None, 0, 0.5)],
    'car_fire_loop': [(563765, None, 2.0, 10.0)],
    # ---- the house
    'door_open': [(637482, None, 0, 0.9), (453970, None, 0.05, 1.2), (126044, None, 0.25, 1.2)],
    'door_close': [(637482, None, 1.82, 0.9), (453970, None, 1.78, 1.25), (453970, None, 13.76, 1.3), (114517, None, 3.58, 1.2)],
    'door_creak': [(460542,), (475485,), (813653, None, 0.5, 1.25)],
    'rain_loop': [(669487, None, 20.0, 18.0)],
    'switch': [(50637, None, 0.04, 0.3), (383842, None, 0.26, 0.25), (571213, None, 4.96, 0.25)],
    'spark': [(396470, None, t, d) for t, d in ((1.0, 0.45), (4.2, 0.8), (7.6, 1.2))],
    # ---- the ambience (web/src/ambience.js): trees, birds, the open air, the roads far away
    'wind_trees_loop': [(361431, None, 10.0, 18.0)],
    'wind_loop': [(553733, None, 40.0, 16.0)],
    'bird_crow': [(404687, None, t, 0.8) for t in (4.05, 15.05, 55.2)] + [(75162, None, 0, 1.0)],
    'bird_jackdaw': [(33193, None, 0.45, 0.75), (33193, None, 3.1, 0.8), (33193, None, 5.7, 0.9), (24586, None, 2.85, 0.9)],
    'bird_magpie': [(19925, None, 2.45, 2.65), (19925, None, 9.0, 2.0), (555096, None, 14.3, 1.1)],
    'bird_tit': [(626298,), (509707, None, 5.05, 0.9), (53702, None, 8.8, 1.5)],
    'bird_sparrow': [(24789, None, 5.0, 4.0), (30338, None, 12.75, 2.2), (628949, None, 3.1, 1.1)],
    'owl': [(202917, None, 6.6, 2.3), (202918, None, 4.2, 0.75)],
    'dog_far': [(518976,), (653983, None, 5.8, 1.7), (360616, None, 18.4, 2.9)],
    'traffic_far_loop': [(219877, None, 241.0, 18.0)],
    'car_pass': [(505374, None, 3.0, 5.0), (553259, None, 1.0, 5.0), (441881, None, 41.3, 5.5)],
    # ---- the flats: through a flat door in the stair hall, through a window from the yard (ambience.js)
    'flat_tv_loop': [(725654, None, 20.0, 15.0)],
    'flat_music_loop': [(198285, None, 45.0, 15.0)],
    'flat_vacuum_loop': [(637928, None, 52.0, 12.0)],
    'flat_wash_loop': [(27166, None, 100.0, 12.0)],
    'flat_talk': [(688038, None, 71.0, 3.3), (688038, None, 79.0, 3.5), (179776, None, 16.0, 3.5), (177411, None, 89.5, 3.5)],
    'flat_laugh': [(15294, None, 0.6, 3.4), (337001, None, 0.2, 3.4), (319492, None, 7.9, 2.8)],
    'flat_argue': [(740207, None, 190.4, 3.8), (740207, None, 205.0, 3.8)],
    'flat_baby': [(803535, None, 1.45, 3.0), (803535, None, 14.4, 1.8), (442655, None, 4.4, 2.9)],
    'flat_dog': [(105088, None, 0.75, 0.7), (105088, None, 7.5, 0.7), (105088, None, 13.9, 1.2)],
    'flat_kids': [(376394, None, 892.9, 3.2), (376394, None, 829.6, 2.3), (376394, None, 501.4, 2.8)],
    'flat_dishes': [(33986, None, 0.28, 0.6), (33986, None, 3.3, 0.5), (33986, None, 6.2, 1.15), (209009,)],
    'flat_flush': [(404329, None, 0.3, 4.7)],
    'flat_thump': [(451241, None, 2.35, 0.6), (451241, None, 8.15, 0.6), (210592, None, 12.4, 2.4)],
    'flat_cough': [(266019,), (743360,)],
    # ---- the water: a jump into it, the strokes of a swimmer, steps in water over the ankles, the ears and the breath
    # under water, a bullet and a blast in it, the waves at a shore
    'water_in': [(637823, None, 0.5, 2.2), (628350, None, 0.75, 1.6), (280220, None, 0.3, 2.0)],
    'swim': [(438845, None, t, d) for t, d in ((8.7, 1.1), (15.2, 1.0), (21.9, 1.3), (35.3, 0.7), (38.3, 0.7))],
    'step_wade': [(861369, None, t, 0.45) for t in (0.75, 1.25, 3.5)] + [(221764, None, 9.4, 0.6), (221764, None, 11.1, 0.7)],
    'under_loop': [(366159, None, 20.0, 18.0)],
    'bubbles': [(398808, None, 0.45, 1.3), (398808, None, 1.75, 1.2), (398808, None, 3.55, 1.2)],
    'gasp': [(169931, None, 0, 0.85), (389996, None, 1.05, 0.65)],
    'choke': [(119915, None, 0.7, 1.4), (119915, None, 2.9, 1.1), (119915, None, 4.0, 1.4)],
    'bullet_water': [(675947, None, t, 0.6) for t in (0.85, 2.65, 4.1, 5.5, 8.4, 11.0, 13.55, 15.1)],
    'blast_water': [(519008,), (147879, None, 0, 3.5)],
    'shore_loop': [(67884, None, 8.0, 18.0)],
    'stream_loop': [(425141, None, 6.0, 16.0)],
    # ---- the car in the water: it falls in, drives through it, fills, sinks; its air comes up
    'car_splash': [(442773,), (529794, None, 0.1, 2.4), (273834, None, 0.05, 2.0)],
    'car_wade_loop': [(453676, None, 10.0, 8.0)],
    'car_fill_loop': [(382639, None, 10.0, 12.0)],
    'car_sink_loop': [(267223, None, 4.0, 7.5)],
    'air_up_loop': [(90794, None, 1.0, 3.9)],
    # ---- HUD
    'ui_hit': [('k-ui', 'Audio/tick_001.ogg')],
    'ui_kill': [('k-ui', 'Audio/confirmation_001.ogg')],
    'ui_click': [('k-ui', 'Audio/click_001.ogg')],
}


def get(url, **headers):
    return urllib.request.urlopen(urllib.request.Request(url, headers={**UA, **headers}), timeout=120)


def cached(name, make):
    """Path of `name` in the cache. `make(path)` writes it; a part that an error left behind is not used."""
    path = os.path.join(CACHE, name)
    if not os.path.exists(path):
        os.makedirs(CACHE, exist_ok=True)
        make(path + '.part')
        os.rename(path + '.part', path)
    return path


def kenney_link(page):
    slug = 'assets/' + page.rsplit('/', 1)[1]
    return json.load(get('https://kenney.nl/download-link/' + slug.encode().hex(), Referer=page))['url']


def download(name, url, page=None):
    def make(part):
        link = url or kenney_link(page)
        print(f'download {link}')
        with get(link) as res, open(part, 'wb') as fh:
            while chunk := res.read(1 << 20):
                fh.write(chunk)
    return cached(name, make)


def unpack(archive, folder):
    shutil.rmtree(folder, ignore_errors=True)       # the part of a run that stopped here
    os.makedirs(folder)
    if archive.endswith('.zip'):
        zipfile.ZipFile(archive).extractall(folder)
    else:
        subprocess.run(['tar', '-xf', archive, '-C', folder], check=True)


def source(key, member=None):
    """Path of the source file of a take."""
    if key in FREESOUND:
        uid = FREESOUND[key][1]
        return download(f'freesound-{key}.ogg', f'https://cdn.freesound.org/previews/{key // 1000}/{key}_{uid}-hq.ogg')
    if key in LOCAL_SOURCES:
        path = os.path.join(LOCAL, key, member)
        if not os.path.exists(path):
            raise SystemExit(f'{path} is missing: export it from {LOCAL_SOURCES[key][1]}')
        return path
    page, url = PACKS[key][1:3]
    path = download(key + (os.path.splitext(url)[1] if url else '.zip'), url, page)
    if member:
        path = os.path.join(cached(key, lambda part: unpack(path, part)), member)
    return path


def credit(key, member=None):
    """The line of a take for LICENSE.txt and its licence key."""
    if key in FREESOUND:
        user, _, title, *licence = FREESOUND[key]
        return f'{user}, "{title}", https://freesound.org/s/{key}/', licence[0] if licence else 'cc0'
    if key in LOCAL_SOURCES:
        author, page, licence = LOCAL_SOURCES[key]
        return f'{author}, {page} ({os.path.basename(member)})', licence
    author, page, _, *licence = PACKS[key]
    return f'{author}, {page}' + (f' ({os.path.basename(member)})' if member else ''), licence[0] if licence else 'cc0'


def ffmpeg(*args):
    return subprocess.run(['ffmpeg', '-hide_banner', '-nostats', '-y', *args], check=True, capture_output=True, text=True).stderr


LOOP_FADE = 0.5     # s: a loop with a length fades the sound after its end in over its start


def seamless(src, start, length, tmp):
    """`length` s of `src` from `start` that loop without a click: the LOOP_FADE s after the end fade in over the
    start while the start fades in (equal power)."""
    x = LOOP_FADE
    ffmpeg('-ss', str(start), '-t', str(length + x), '-i', src, '-filter_complex',
           '[0:a]aformat=sample_fmts=flt:channel_layouts=mono,asplit=2[a][b];'
           f'[a]atrim=0:{length},asetpts=PTS-STARTPTS,afade=t=in:d={x}:curve=qsin[m];'
           f'[b]atrim={length}:{length + x},asetpts=PTS-STARTPTS,afade=t=out:d={x}:curve=qsin[t];'
           '[m][t]amix=inputs=2:duration=first:normalize=0', '-c:a', 'pcm_f32le', tmp)
    return tmp


def steady(src, start, length, tmp, first, last, to, cycle=4):
    """`length` s of the engine recording `src` from `start` at an even engine speed: the ignitions per second go from
    about `first` to about `last` in the recording and are `to` in the result, a loop of whole engine cycles (`cycle`
    ignitions each)."""
    rate = 44100
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-ss', str(start), '-t', str(length), '-i', src, '-ac', '1',
                          '-ar', str(rate), '-f', 'f32le', '-'], check=True, capture_output=True).stdout
    x = np.frombuffer(raw, np.float32).astype(float)
    # the ignitions per second of each window: the best sum of the first harmonics near the expected line
    size = int(rate * max(0.25, 10 / first))
    at = np.arange(0, len(x) - size, rate // 50)
    pad, window, track = 8 * size, np.hanning(size), []
    for a in at:
        s = np.abs(np.fft.rfft(x[a:a + size] * window, pad))
        guess = first + (last - first) * (a + size / 2) / len(x)
        f = np.linspace(0.88 * guess, 1.12 * guess, 241)
        level = sum(np.interp(k * f, np.arange(len(s)) * rate / pad, np.sqrt(s)) for k in (1, 2, 3, 4))
        track.append(f[np.argmax(level)])
    mid, track = (at + size / 2) / rate, np.array(track)
    fit = np.polyfit(mid, track, 4)
    for _ in range(3):                                      # without the windows that found another tone
        off = np.abs(np.polyval(fit, mid) - track) / track
        ok = off <= max(0.01, np.median(off) * 2)
        fit = np.polyfit(mid[ok], track[ok], 4)
    t = np.arange(len(x)) / rate
    turns = np.cumsum(np.polyval(fit, np.clip(t, mid[0], mid[-1]))) / rate      # ignitions since the start
    # the fade is a whole number of engine cycles too, so the two sounds add up in phase
    fade = cycle * round(LOOP_FADE * to / cycle)
    count = cycle * int((turns[-1] - fade) / cycle)
    where = np.interp(np.arange(round((count + fade) * rate / to)) * to / rate, turns, np.arange(len(x)))
    i = np.clip(where.astype(int), 1, len(x) - 3)
    u = where - i
    a, b, c, d = x[i - 1], x[i], x[i + 1], x[i + 2]
    y = b + 0.5 * u * (c - a + u * (2 * a - 5 * b + 4 * c - d + u * (3 * (b - c) + d - a)))
    n = round(count * rate / to)
    # an even level too: the loudness of the recording changes with the load
    m = rate // 5
    loud = np.sqrt(np.convolve(np.pad(y * y, m, 'reflect'), np.ones(m) / m, 'same')[m:-m])
    y = y / loud
    w = np.linspace(0, 1, len(y) - n)
    y[:len(w)] = y[:len(w)] * w + y[n:] * (1 - w)
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'f32le', '-ar', str(rate), '-ac', '1', '-i', '-', '-c:a', 'pcm_f32le', tmp],
                   check=True, input=(0.1 * y[:n]).astype(np.float32).tobytes())
    print(f'{os.path.basename(tmp)[:-8]}: {track[0]:.1f}..{track[-1]:.1f} -> {to:.1f} ignitions/s, {n / rate:.2f} s')
    return tmp


def convert(src, dst, start, length, loop, level=0, flat=None):
    if flat:
        src, start, length = steady(src, start, length, dst + '.wav', *flat), 0, None
    elif loop and length:
        src, start, length = seamless(src, start, length, dst + '.wav'), 0, None
    cut = ['-ss', str(start)] + (['-t', str(length)] if length else []) + ['-i', src]
    # Float samples in both runs: the mix to mono of integer samples has another level.
    mono = 'aformat=sample_fmts=flt:channel_layouts=mono'
    stats = ffmpeg(*cut, '-af', mono + ',astats=measure_overall=Peak_level:measure_perchannel=none', '-f', 'null', '-')
    peak = float(re.search(r'Peak level dB: (-?[\d.]+)', stats).group(1))
    chain = [mono, f'volume={level - 3 - peak:.2f}dB']
    if not loop:
        # Cut the silence and the noise before the sound (10 ms stay), and the silence after it. The detection by
        # peak keeps the attack: the default (RMS of 20 ms) cuts into a click or a shot. Where `length` cuts a
        # tail, fade the end.
        chain += ['silenceremove=start_periods=1:start_threshold=-30dB:start_silence=0.01:detection=peak', 'areverse',
                  'silenceremove=start_periods=1:start_threshold=-50dB:detection=peak',
                  *(['afade=d=0.03'] if length else []), 'areverse']
    ffmpeg(*cut, '-af', ','.join(chain), '-ar', '44100', '-c:a', 'libvorbis', '-q:a', '4',
           '-map_metadata', '-1', '-fflags', '+bitexact', '-flags:a', '+bitexact', dst)
    if src == dst + '.wav':
        os.remove(src)


def main(only=()):
    if unknown := set(only) - set(SOUNDS):
        raise SystemExit(f'not in SOUNDS: {", ".join(sorted(unknown))}')
    os.makedirs(OUT, exist_ok=True)
    lines = []
    used = set()
    for name, takes in SOUNDS.items():
        for n, (key, member, start, length, level) in enumerate(take + (None, 0, None, 0)[len(take) - 1:] for take in takes):
            out = f'{name}_{n + 1}.ogg' if len(takes) > 1 else f'{name}.ogg'
            text, licence = credit(key, member)
            if not only or name in only:
                convert(source(key, member), os.path.join(OUT, out), start, length, name.endswith('_loop') or name in LOOPS, level, FLAT.get(name))
            lines.append(f'{out:24s}{LICENSES[licence][0]:14s}{text}')
            used.add(licence)
    head = ''.join(f'{LICENSES[k][0]:14s}{LICENSES[k][1]}\n' for k in LICENSES if k in used)
    with open(os.path.join(OUT, 'LICENSE.txt'), 'w', encoding='utf-8') as fh:
        fh.write('tools/fetch_sounds.py made the files of this folder from these sources (cut, mono, level).\n'
                 'The game is non-commercial. The licences of the files:\n\n' + head + '\n' + '\n'.join(lines) + '\n')
    with open(os.path.join(OUT, 'index.json'), 'w', encoding='utf-8') as fh:
        json.dump({name: len(takes) for name, takes in SOUNDS.items()}, fh, separators=(',', ':'))
    print(f'{len(lines)} files in {os.path.relpath(OUT, ROOT)}')


if __name__ == '__main__':
    main(sys.argv[1:])
