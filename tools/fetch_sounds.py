"""Download free sound effects and write game-ready files into web/public/sfx/.

Sources: Kenney packs, OpenGameArt files, Freesound previews, parts of the Sonniss GameAudioGDC bundles and files
of the Soundly Free library (exported from the Soundly app into data/sfx/<key>/, not in git). The game is
non-commercial (AGENTS.md, decision 15): each source has one licence of `LICENSES`. LICENSE.txt in the output
folder lists the licence, the author and the source of each file. Output: mono Ogg Vorbis, 44.1 kHz, peak at
-3 dBFS, silence cut at both ends. A name that ends in `_loop` keeps its full length. index.json gives the number
of takes of each sound to web/src/audio.js, which also needs a row for each name in its table `MIX`.

The sounds of the dead (`z_*`, `boss_*`, `siege_*`, `amb_*`, `call_*`) are mixes: a take is a list of layers (`layer`), each a part of a
recording at another speed, with filters and distortion. `mix` adds them and gives all takes of a name one loudness.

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
    # ---- the siege: the zombies, the bosses, the drones
    555415: ('tonsil5', 8247784, 'Zombie Growl 2.wav'),
    555416: ('tonsil5', 8247784, 'Zombie Growl 1.wav'),
    555417: ('tonsil5', 8247784, 'Zombie Growl 5.wav'),
    163446: ('Under7dude', 2943714, 'Zombie 3'),
    634699: ('robert18productions', 5416081, 'Zombie Sound Effects (Raw).wav'),
    196723: ('PaulMorek', 172194, 'SZ_Zombies_05.wav'),
    196721: ('PaulMorek', 172194, 'SZ_Zombies_01.wav'),
    347349: ('mvVoiceActing', 3298571, 'rpg - zombie girl battle sounds.wav'),
    520274: ('hisoul', 1929421, 'Zisa, Pain to Death, Groan Long, Whisper, Hoarse, Bizarre_1.wav'),
    560592: ('angelkunev', 245685, 'Z-Fem 02b - Grunt.wav'),
    394941: ('giddster', 1738686, 'Zombie breathing'),
    582433: ('gabrielrendon96', 13122346, 'wheezing.wav'),
    396048: ('rezidentevil', 4530523, 'hard breath.wav'),
    736663: ('kanyonwyvern', 15125504, 'Skeleton Gasp / Final Breath / Death Breath'),
    514794: ('calmingcrunch', 11240973, 'Wheezing'),
    653103: ('roisin.gleeson', 12896641, 'human-suffocating-breaths-male-01.WAV'),
    163444: ('Under7dude', 2943714, 'Zombie 5'),
    144001: ('ArriGD', 2589543, 'Zombie Roar 1'),
    163440: ('Under7dude', 2943714, 'Zombie 1'),
    560594: ('angelkunev', 245685, 'Z-Roar 04a.wav'),
    555413: ('tonsil5', 8247784, 'Zombie Growl 4.wav'),
    560587: ('angelkunev', 245685, 'Z-Attack 03a.wav'),
    144003: ('ArriGD', 2589543, 'Zombie Roar 7'),
    144004: ('ArriGD', 2589543, 'Zombie Roar 6'),
    144005: ('ArriGD', 2589543, 'Zombie Roar 5'),
    445983: ('Breviceps', 9159316, 'Zombie gargles'),
    163445: ('Under7dude', 2943714, 'Zombie 4'),
    213509: ('soykevin', 3997324, 'Zombie Attack'),
    560590: ('angelkunev', 245685, 'Z-Fem 04b - Attack.wav'),
    560591: ('angelkunev', 245685, 'Z-Fem 03 - Roar.wav'),
    560585: ('angelkunev', 245685, 'Z-Fem 01 - Roar.wav'),
    179345: ('lolamadeus', 544580, 'Monster Zombie Scream.wav'),
    555420: ('tonsil5', 8247784, 'Zombie Hit 1.wav'),
    555419: ('tonsil5', 8247784, 'Zombie Hit 2.wav'),
    555425: ('tonsil5', 8247784, 'Zombie Pain 6.wav'),
    555426: ('tonsil5', 8247784, 'Zombie Pain 5.wav'),
    555423: ('tonsil5', 8247784, 'Zombie Pain 2.wav'),
    163447: ('Under7dude', 2943714, 'Zombie Hit'),
    555411: ('tonsil5', 8247784, 'Zombie Death 2.wav'),
    163442: ('Under7dude', 2943714, 'Man Dying'),
    851775: ('scorpion67890', 2389125, 'Decayed Zombie Death 3'),
    151710: ('scorpion67890', 2389125, 'Rotten Zombie Death'),
    534602: ('JollyGreenZ', 7178828, 'ZombieDeath.wav'),
    476437: ('shelbyshark', 8644110, 'ThroatCutGurgle.mp3'),
    516766: ('GentlemanWalrus', 3127488, 'Death Rattle.wav'),
    338267: ('mazlyn', 5412363, 'FemaleZombie1.wav'),
    505188: ('Darsycho', 2194110, 'ghoul-ish monster'),
    560593: ('angelkunev', 245685, 'Z-Running 01.wav'),
    319205: ('worthahep88', 3443504, 'Foot Drag Dirt 3.wav'),
    319204: ('worthahep88', 3443504, 'Foot Drag Dirt 4.wav'),
    319203: ('worthahep88', 3443504, 'Foot Drag Dirt 6.wav'),
    478381: ('elonen', 45914, 'pine-forest--ww2-soldier--crawl--grass.wav'),
    319210: ('worthahep88', 3443504, 'Foot Drags Dirt 2 .wav'),
    653098: ('roisin.gleeson', 12896641, 'Human-suffocating-breaths-female-01.WAV'),
    653100: ('roisin.gleeson', 12896641, 'human-laboured-suffocating-breathing-male.WAV'),
    724988: ('kanaizo', 9673991, 'Loud Witch Scream'),
    144002: ('ArriGD', 2589543, 'Zombie Roar 8'),
    416053: ('giddster', 1738686, 'Monster scream 4'),
    420682: ('SypherZent', 6544098, 'Monster / Banshee Scream'),
    850699: ('IENBA', 9616576, 'Female Scream'),
    439518: ('Volonda', 8053402, 'Girl_Screams_Raw_File_mp3_v1.mp3'),
    845164: ('DanJFilms', 11030713, 'Woman Screaming'),
    463721: ('EricsSoundschmiede', 1106446, 'Burp Monster Zombie groan moan'),
    452377: ('Zeemilo', 9387410, 'Gurgling.wav'),
    672941: ('rubberduck9999', 14687392, 'slimy burp'),
    547026: ('Alejandrodiaz17', 11735858, 'Monster Belching'),
    868793: ('Ben_0815', 9610226, 'Gargling Throat Cut'),
    196720: ('PaulMorek', 172194, 'SZ_Zombies_02.wav'),
    696405: ('SamanthaCastleberry', 15109036, 'Long intense stomach growl 10'),
    494688: ('EricsSoundschmiede', 1106446, 'Gore Bursting horror body tear disrupt break'),
    370710: ('Podsburgh', 4869300, 'Vomiting on the ground - Remixed'),
    196725: ('PaulMorek', 172194, 'SZ_Squish_12.wav'),
    338116: ('SpliceSound', 1480854, 'Vomit, puking spilling water onto grass splat.wav'),
    631895: ('Duasun', 5503971, 'Gore sounds'),
    448089: ('Breviceps', 9159316, 'Zombies eating'),
    236331: ('Sclolex', 985466, 'ZombieEatingFlesh.wav'),
    152949: ('satanicupsman', 1474788, 'wet smacking'),
    339191: ('shillsuqat', 3286123, 'Chewing Zombie_wav.wav'),
    655707: ('Zott820', 2558531, 'Wet Crunching 2'),
    530995: ('surrogatemedia', 1552375, 'Bite into flesh'),
    414505: ('renspiep', 5176501, 'Bone cracking(sound effect).wav'),
    427979: ('Kinoton', 2247456, 'Short Whoosh, 13x'),
    30931: ('aust_paul', 15696, 'rip_tear FLESH!.wav'),
    757513: ('greenlinker', 6812548, 'Ripping a grapefruit'),
    704771: ('Err0rC0de', 6012783, 'Tear/Skin Gore'),
    385965: ('minituffy', 4705955, 'Long Wet Pepper Crunch with Rip.wav'),
    875462: ('IENBA', 9616576, 'Whooshes'),
    869107: ('Robo9418', 15176424, 'Bone Crack!'),
    621977: ('rydra_wong', 13685159, 'Multiple Bones Cracking'),
    757507: ('greenlinker', 6812548, 'Bell Pepper Rip'),
    234235: ('ProductionNow', 3646900, 'Small Bones Breaking.wav'),
    530919: ('magnuswaker', 11537497, 'Gut Rip (Unbladed)'),
    147993: ('bewareofkites20', 2610233, 'Bone Cracking.wav'),
    574752: ('ericnorcross81', 6970469, 'Bone Breaks (celery snaps)'),
    207142: ('ahill86', 2568776, 'MudSquelch.wav'),
    547446: ('tiddles451', 9912277, 'squelching.mp3'),
    560953: ('Bricklover', 8919922, 'Water Squelch'),
    345985: ('clif_creates', 3530854, 'Blood Gush / Spray'),
    426618: ('mrh4hn', 8238671, 'Heavy Door Pounding.wav'),
    444701: ('shelbyshark', 8644110, 'SeriesofDoorPounding.mp3'),
    444700: ('shelbyshark', 8644110, 'DoorPoundOtherRoom.mp3'),
    438311: ('craigsmith', 2524442, 'G24-11-Single Body Fall on Wood.wav'),
    669457: ('EricsSoundschmiede', 1106446, 'SFX_wood_cracking.wav'),
    550427: ('danielthebanana4', 12327975, 'Banging On Door'),
    657774: ('Julibellule', 14184826, 'Door Knock Angry.mp3'),
    587930: ('robotortoise', 2658913, 'Knocking and banging on my apartment door (No Reverb)'),
    504626: ('leonelmail', 4437257, 'BODY FALL - V HVY - DIRT'),
    569745: ('Sheyvan', 3248005, 'Gravel Stone Dirt Debris Falling Small 1 12'),
    260130: ('SpliceSound', 1480854, 'Hand digging dirt, leaves crunch.wav'),
    222521: ('uagadugu', 255863, 'Cracking Earthquake (cracking soil, cracking stone)'),
    82722: ('prozaciswack', 122637, 'Digging.wav'),
    353907: ('dr19', 5984825, 'Shovel_dirt.wav'),
    382313: ('bottles', 460876, 'Sizzle / Acid Burn'),
    676316: ('rubberduck9999', 14687392, 'gross monster spitting / belching effect 01'),
    334676: ('Yoyodaman234', 2792951, 'Intense Sizzling 5'),
    202094: ('spookymodem', 3756348, 'Acid Bubbling.wav'),
    111044: ('GaryQ', 1931452, 'Zombie group 2 (small) .wav'),
    669845: ('SnowFightStudios', 12064174, 'Horde of Dragonkin or Zombies'),
    764250: ('ShangusBurger', 11744683, 'CREAHmn_Crowd Of Zombies Groaning, Increasing Intensity_ShaneVincent_GSC24_SpacedOmni-MK012.wav'),
    616999: ('perrybassin', 11610942, 'zombies walking dead hoard'),
    391552: ('gpag1', 3268195, 'Monster screams.wav'),
    620563: ('JSilverSound', 6566796, 'Monster Roars, Snarls, Grunts & Breaths.wav'),
    439280: ('schots', 954919, 'Angry tiger.wav'),
    487513: ('NicknameLarry', 10418401, 'Monster Roar'),
    339439: ('juansua990', 5037530, 'Monster Footsteps 01.wav'),
    721601: ('DasWaff', 2617407, 'Giant step'),
    479380: ('Breviceps', 9159316, 'Dragon: Several roars, growls and snarls'),
    172738: ('AlucardsBride', 3223507, 'crying woman.wav'),
    449439: ('purplereptar', 7769478, 'Woman Crying.wav'),
    699908: ('doctorsex', 14248622, 'long scream.mp3'),
    618111: ('NachtmahrTV', 5620304, 'Banshee Scream Monster 2'),
    234046: ('RaspberryTickle', 3795287, 'Some Weird Screams'),
    673427: ('courtneyeck', 13324371, 'Woman Scream Distorted'),
    575806: ('junkyard_001', 4443949, 'Banshee scream'),
    699909: ('doctorsex', 14248622, 'burstscream.mp3'),
    218193: ('mvVoiceActing', 3298571, 'Witch Death'),
    142932: ('Framefive', 707115, 'Burp_monster.wav'),
    734900: ('DeqstersLab', 189858, 'Monster Guttural Growl, Dry'),
    672378: ('KirbyTheSoundingMan', 14375924, 'vomit sound effect.wav'),
    232540: ('arnaump', 3615882, 'vomit.wav'),
    345731: ('noahpardo', 6246023, 'Deep Roar Burp.wav'),
    77637: ('lendrick', 237568, 'growl6.wav'),
    449820: ('DylanTheFish', 7482766, 'Monster Growl.wav'),
    607382: ('JalynCatbtg', 13349052, 'Long Air Raid Siren.wav'),
    382611: ('nooly', 1999691, 'Air raid siren (Prague)'),
    244796: ('JarredGibb', 4056007, 'War of the worlds Horn 1.wav'),
    347126: ('NovaSoundTechnology', 369949, 'Mystic Power Taiko Tiko Bass Kick Drum - Nova Sound'),
    679472: ('Johnnie_Holiday', 4819210, 'FX War Horn (JH).wav'),
    268084: ('LordHannes', 3812550, 'Bass Boom'),
    512490: ('DeVern', 2866779, 'Distant War Horn.wav'),
    827560: ('AudioPapkin', 8698658, 'Dark  Trailer Impact Sound Effect 002'),
    814048: ('qubodup', 71257, 'Horror Surprise'),
    329324: ('aoristos', 2060528, 'funeral bell-cloche funèbre.wav'),
    636194: ('MathewHenry', 5544184, 'Piano Stinger 3a'),
    871722: ('zawert', 413687, 'TRUBBLE - Horror Tension Drone'),
    728465: ('MieliTietty', 10486071, 'dark drone'),
    744080: ('Moulaythami', 10196790, 'Drone Horror, A'),
    533273: ('michael_lester1', 11842520, 'Bowed music stand'),
    577408: ('choomaque-crispydinner', 1939565, 'crdn_cinematic_heavy_drums - 14.wav'),
    767590: ('WickedWeed', 15251838, 'young man screaming, pillow on face'),
    640217: ('Hoxton_Freeman', 10879381, 'Zombie'),
    257358: ('Kodack', 2276808, 'Male Aggressive Growls'),
    173942: ('JohnsonBrandEditing', 3229685, 'human male scream small group torture panic.mp3'),
    845162: ('JacobMatthews00', 14990797, 'ScreamingManSounds'),
    325548: ('Archeos', 2826150, 'Man screaming.wav'),
    530471: ('martian', 84709, 'male scream pain torture.wav'),
    745201: ('Mastersoundboy2005', 13999124, 'Crowd screaming sound effect'),
    863801: ('qubodup', 71257, 'Moaning Howling Cringe Stammering'),
    333832: ('nick121087', 3840537, 'Demonic Woman Scream.wav'),
    688735: ('Cloud-10', 10403690, 'Heartbeat 97 BPM'),
    239498: ('mikewest', 109726, 'Hand cranked siren.wav'),
    203255: ('metrostock99', 1256155, 'OLD ARMY RADIO STATIC.WAV'),
    326071: ('deleted_user_2104797', 2104797, 'Megaphone feedback.wav'),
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
    # ---- the ambushes and the calls for help
    815100: ('Kinoton', 2247456, 'Low Wind Howling Indoor'),
    384979: ('chiu29', 7004598, 'WIND LOW.mp3'),
    796396: ('richwise', 1481531, 'Whistling wind at marina'),
    172407: ('EagleStealthTeam', 2915633, 'Creaking Metal - With Metallic Reverb'),
    166125: ('deleted_user_2104797', 2104797, 'Breathing_scared.wav'),
    554307: ('casiba842', 10081166, 'Scared Male Heavy Breathing'),
    572452: ('Vanalosswen', 11954823, 'Female Heavy Breathing - In Pain.wav'),
    419095: ('mmasonghi', 5501856, 'Scared Breath'),
    316797: ('dimbark1', 2814648, 'Ghostly Whispers'),
    730965: ('SoundBiterSFX', 15857333, 'Whisper Evil Little Nothings to Me'),
    194628: ('qubodup', 71257, 'Ghostly Whispering'),
    656439: ('IENBA', 9616576, 'Ghost Whispers'),
    763612: ('Joshua_van_Zyl', 16528747, 'WOODBrk-Int_Twig Snap high Freq_JvZ_OwSFX'),
    552006: ('ZoshP', 11786132, 'Twig being snapped (multiple takes)'),
    389519: ('APallot', 6088041, 'Snapping.wav'),
    367076: ('edzie777', 6709183, 'TWIG BREAKING.WAV'),
    452570: ('kyles', 612689, 'branch breaking forest twig snap crunch.wav'),
    164477: ('deleted_user_2104797', 2104797, 'Birds_flapping 1.wav'),
    386768: ('ken788', 5768130, 'Crows.wav'),
    515290: ('Breviceps', 9159316, 'Crows and other birds'),
    596521: ('EugeneEverett', 10974703, 'Wings flapping.wav'),
    680728: ('mnop-8', 14831089, 'Crows.m4a'),
    319341: ('monosfera', 3625175, 'jeczenie - groan 01.wav'),
    238250: ('LittleFinny', 4308579, 'women cry.wav'),
    556976: ('marc3122', 12497831, 'Male Screams [1]'),
    610998: ('unfa', 1038806, 'Medium Male Pain Grunts'),
    567310: ('magnuswaker', 11537497, 'Metal Suspense'),
    833487: ('SamsterBirdies', 5487341, 'Warm synth piano build up'),
    216531: ('Moondogg', 4042640, 'Car Not Starting'),
    218184: ('mvVoiceActing', 3298571, 'Girl Crying'),
    524205: ('JovianSounds', 9561949, 'Radio Sign Off / Squelch'),
    524204: ('JovianSounds', 9561949, 'Radio Static'),
    760245: ('LukaCafuka', 16236894, 'Walkie-talkie end of transmission'),
    154654: ('crcavol', 2592500, 'Walkie_Talkie_Static.aif'),
    47646: ('ReadeOnly', 545448, 'End radio transmission'),
    760335: ('LukaCafuka', 16236894, 'Radio static'),
    701326: ('SEF7', 15203576, 'Walkie Talkie famous beep'),
    675636: ('craigsmith', 2524442, 'S31-28 Flares gun fires; shells fall to floor.wav'),
    695731: ('Bryce835', 8779949, 'Bottle Rocket Launch #2.wav'),
    348767: ('frankelmedico', 299928, 'road flare ignite burns.wav'),
    348766: ('frankelmedico', 299928, 'ROAD FLARE.wav'),
    438572: ('craigsmith', 2524442, 'G35-08-Rifle Shots in Distance.wav'),
    431828: ('moosegravy', 6138164, 'Very distant shot.wav'),
    675658: ('craigsmith', 2524442, 'S05-19 Distant rifle shot with long reverb.wav'),
    345431: ('Artmasterrich', 4038846, 'Male_Heyyy_01'),
    557375: ('ValentinPetiteau', 10443988, 'Voice_Man_hey_calling_far_away_shout.wav'),
    634720: ('Mafon2', 1196472, 'Hey hey hey hey hey hey hey'),
    543778: ('bandooga', 2348457, 'Whoa! selection.aif'),
    737957: ('qubodup', 71257, 'Yaaaaah'),
    509882: ('slamaxu', 9238038, 'female_shout_01.wav'),
    464674: ('BranndyBottle', 7358035, 'FemaleGrunt2.wav'),
    536750: ('egomassive', 1415754, 'GruntF.ogg'),
    103072: ('iggy1345', 1045209, 'groans.wav'),
    344680: ('kentspublicdomain', 5583936, 'Pain part 3: groan, torture, suffering, despair, man, male'),
    203976: ('thatbennyguy', 2394085, 'female_hurt.wav'),
    849642: ('iamthecomet', 18664272, 'sobbing _042742586'),
    591527: ('Rudmer_Rotteveel', 4921277, 'Cloth Rip Even Long'),
    119081: ('domrodrig', 1550701, 'Duct tape; ripping_1-2.aif'),
    415202: ('Yin_Yang_Jake007', 7919598, 'Cloth Tearing.mp3'),
    390322: ('Lightnessko', 4551270, 'Duct tape unsticking'),
    389998: ('morganveilleux', 6987210, 'male long sigh- close'),
    171943: ('esperar', 377731, 'Phews.wav'),
    377736: ('BlueSiren', 6769439, 'Girl sighs'),
    318089: ('Drkvixn91', 5057106, 'Sigh_3_Female'),
    361684: ('TaranP', 6629901, 'horncall_strauss1_Eflatmajor.wav'),
}

# key -> (author, page, licence key) of the files in data/sfx/<key>/. The Soundly Free library has no download URL:
# export the file from the Soundly app. Its licence forbids to give the source files away: data/sfx/ is not in git.
LOCAL_SOURCES = {
    'soundly': ('Soundly', 'https://getsoundly.com/', 'soundly'),
}

# Loops without the `_loop` suffix (the car, plan step 12; the BTR).
LOOPS = {'car_idle', 'car_low', 'car_rev', 'car_horn', 'car_skid', 'btr_idle', 'btr_low', 'btr_high'}

# The length (s) of the mixed loops: a layer that goes on after the end adds to the start.
MIX_LOOPS = {'z_eat_loop': 14, 'z_horde_loop': 32, 'boss_siren_weep_loop': 17, 'siege_tension_loop': 48, 'siege_battle_loop': 48,
             'amb_fog_loop': 26, 'amb_lure_loop': 16.5, 'call_radio_loop': 8, 'call_flare_loop': 6, 'dig_rumble_loop': 14}

# The loops of the engine: the ignitions per second at the start and at the end of the take, and in the file. The speed
# of an engine is never steady in a recording: a loop of it sounds like an automatic gearbox that shifts all the time.
# `steady` plays the take faster and slower, so that the engine turns evenly. A 4-cylinder engine: rpm = 30 × this
# (`ENGINE_LOOPS` in web/src/vehicles.js has the rpm of the files). The 4th number: the ignitions of one engine cycle,
# 4 if not given. The V8 of the BTR: rpm = 15 × ignitions per second (`BTR_SOUNDS` in web/src/audio.js). `btr_high` is a
# 6-cylinder engine: its strongest line is taken for the ignitions, 3 of them are one turn.
FLAT = {'car_idle': (25.5, 25.6, 80 / 3), 'car_low': (82.0, 86.0, 80.0), 'car_rev': (153.0, 177.0, 160.0),
        'btr_idle': (45.6, 45.6, 136 / 3, 8), 'btr_low': (84.4, 84.6, 84.0, 8), 'btr_high': (113.0, 112.0, 112.0, 3)}

GUNS = 'Prepared SFX Library/'


def layer(key, start=0, length=None, at=0, db=0, rate=1, member=None, **fx):
    """A layer of a mixed take: `length` s of the source `key` from `start`, placed at `at` s of the take, `db` louder
    than the other layers (the layers have one loudness before). `rate` = the speed: under 1 the voice is deeper, its
    throat is larger and it takes longer; (a, b) glides from a to b. The key 'thud' is a made sine that falls from
    `start` Hz to a half of it in `length` s. `fx`, see `process`:
      stretch     the length x this, with the pitch kept (with `rate`: another throat, the same length)
      lo, hi      high-pass and low-pass (Hz)
      drive       distortion (1 = a little, 4 = much)
      growl       (Hz, depth 0..1): the flutter of a torn throat
      back        plays the layer backwards
      fade        (s in, s out)"""
    return {'key': key, 'start': start, 'length': length, 'at': at, 'db': db, 'rate': rate, 'member': member, **fx}


L = layer


def throats(*rows, **fx):
    """Many voices of a horde: a layer for each row (source, start, length, at, db, rate, s in, s out), all with `fx`."""
    return [layer(key, start, length, at, db, rate, fade=(a, b), **fx) for key, start, length, at, db, rate, a, b in rows]


H = throats

# Output name -> the takes of that sound. A take is (source, file in the archive, start, longest length, level): the
# source is a key of PACKS or LOCAL_SOURCES or a Freesound id, the times are in seconds, the level is in dB over the
# usual peak (a compressed recording is louder at the same peak than the other takes). The output files are
# <name>_<n>.ogg; a name with one take has no number. A `_loop` name with a length crossfades its end into its
# start (LOOP_FADE s). A take that is a list is a mix of layers (`layer`).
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
    # ---- the siege: the voices of the zombies. A walker: a man, deep and hoarse; `_f`: a woman; thin: a dry fast breath;
    # fat: wet, from a large belly
    'z_idle': [[L(555415, rate=0.94)], [L(555416, 0, 1.58, rate=0.88)], [L(555417, rate=0.82, growl=(31, 0.4))],
               [L(163446, rate=0.92), L(634699, 27.98, 2.6, db=-9, rate=0.7)],
               [L(634699, 42.95, 2.05, rate=0.88, drive=1)], [L(634699, 66.75, 1.6, rate=0.8, drive=1)],
               [L(196723, 0.04, 3.45, rate=(1.08, 0.9), hi=6000)], [L(196721, rate=0.86, drive=1.5)]],
    'z_idle_f': [[L(347349, 1.93, 1.05, rate=0.9, lo=150, drive=1.5, growl=(37, 0.4))], [L(347349, 3.69, 1.05, rate=0.82, lo=150, drive=1)],
                 [L(520274, 0.1, 3.0, rate=0.95, growl=(29, 0.45))], [L(560592, stretch=1.7, rate=1.06)],
                 [L(347349, 10.8, 0.95, stretch=1.5, rate=0.92, lo=150, drive=2)]],
    'z_thin': [[L(394941, 3.75, 1.55, rate=1.25, lo=400)], [L(582433, 17.88, 1.2, rate=1.3, lo=500, growl=(43, 0.25))],
               [L(396048, 0.33, 2.0, rate=1.45, lo=500)], [L(736663, 0.19, 2.0, rate=1.35, lo=600, growl=(27, 0.25))],
               [L(514794, 1.9, 1.1, rate=1.1, lo=600), L(514794, 1.9, 1.1, at=1.0, db=-2, rate=1.3, lo=600)],
               [L(653103, 31.5, 1.7, rate=1.3, lo=600)]],
    'z_alert': [[L(634699, 9.15, 1.3, rate=0.9, drive=2)], [L(163444, rate=0.9)], [L(144001, rate=(0.85, 1.0))], [L(163440, rate=0.94)],
                [L(560594)], [L(555413, 0, 1.9, rate=0.85, drive=1, fade=(0.004, 0.4)), L(555413, 0, 1.2, db=-8, rate=0.55)]],
    'z_attack': [[L(560587)], [L(144003, rate=1.05)], [L(144004)], [L(144005, rate=0.95, drive=1)],
                 [L(634699, 11.02, 1.3, rate=0.95, drive=2)], [L(445983), L(445983, db=-7, rate=0.7)],
                 [L(163445, 0, 1.6, rate=1.1)], [L(213509, 3.5, 1.25, rate=0.95, fade=(0.004, 0.2))]],
    'z_attack_f': [[L(560590)], [L(560591, rate=1.05)], [L(560585, rate=1.1)],
                   [L(347349, 9.31, 0.8, lo=150, drive=2.5), L(179345, 0.94, 0.84, db=-5, rate=0.95)]],
    'z_hurt': [[L(555420)], [L(555419, rate=0.95)], [L(555425)], [L(555426, rate=0.9)], [L(555423, 0, 0.75, rate=1.05)],
               [L(163447, rate=0.8), L(163447, db=-6, rate=0.6)]],
    'z_death': [[L(555411, stretch=1.3, rate=(1.0, 0.8))], [L(163442, rate=(1.0, 0.75))], [L(851775, rate=(1.0, 0.8))], [L(151710, rate=0.95)],
                [L(534602, 0.28, 2.7, rate=(0.95, 0.6), drive=2), L(476437, 3.4, 1.4, at=1.4, db=-7, rate=0.8)],
                [L(516766, 0, 1.05, stretch=1.2, rate=(0.85, 0.65), drive=1), L(476437, 3.4, 1.4, at=1.2, db=-9, rate=0.9)],
                [L(634699, 55.9, 2.1, rate=(0.95, 0.7), drive=1), L(476437, 3.4, 1.4, at=1.3, db=-8)]],
    'z_death_f': [[L(179345, 0.02, 0.86, rate=(1.05, 0.6)), L(476437, 3.4, 1.4, at=0.6, db=-8, rate=1.1)],
                  [L(560585, stretch=1.4, rate=(1.15, 0.75))], [L(338267, 1.13, 0.85, stretch=1.5, rate=(1.1, 0.7), lo=120)],
                  [L(347349, 6.94, 0.9, stretch=1.8, rate=(1.2, 0.75), lo=150, drive=2)]],
    'z_run': [[L(213509, 5.54, 1.05, rate=1.1)], [L(505188, 12.05, 0.65, rate=1.15), L(505188, 13.29, 0.6, at=0.55, rate=1.1)],
              [L(560593), L(560593, at=0.42, rate=0.88)], [L(634699, 16.93, 0.55, rate=1.05, drive=1.5), L(634699, 20.63, 0.4, at=0.5, drive=1.5)],
              [L(505188, 14.52, 0.55, rate=1.05), L(394941, 5.45, 1.0, at=0.4, db=-5, rate=1.3, lo=300)]],
    'z_crawl': [[L(319205, 10.15, 0.55, rate=0.8), L(582433, 13.42, 1.0, at=0.15, db=-1, rate=1.0)],
                [L(319204, 9.29, 0.4, rate=0.7), L(319204, 3.96, 0.4, at=0.75, rate=0.75), L(582433, 19.73, 1.45, at=0.1, db=-2, rate=0.95, drive=1)],
                [L(319203, 10.0, 0.45, rate=0.75), L(478381, 12.0, 1.4, db=-3), L(394941, 13.05, 1.8, at=0.15, lo=200)],
                [L(319210, 11.53, 0.88, rate=0.8), L(394941, 14.96, 1.7, at=0.1, rate=0.9, lo=200, growl=(33, 0.3))]],
    'z_lurk': [[L(394941, 7.34, 1.8, lo=800, hi=7000, fade=(0.25, 0.5))], [L(653098, 58.37, 2.2, lo=400, hi=5000, fade=(0.3, 0.5))],
               [L(736663, 0.19, 2.0, rate=0.95, lo=900, hi=6000, fade=(0.3, 0.7))],
               [L(653100, 18.9, 2.0, lo=700, hi=7000, fade=(0.2, 0.4)), L(394941, 11.74, 1.1, at=1.3, db=-5, rate=0.9, lo=800, hi=6000, fade=(0.3, 0.5))]],
    'z_leap': [[L(724988, rate=(0.85, 1.05), drive=1.5, fade=(0.004, 0.25)), L(144002, db=-5)], [L(416053, 0.04, 1.1, rate=(0.8, 1.0), drive=2), L(560587, db=-3)],
               [L(420682, 0.05, 1.25, rate=(1.0, 0.85), drive=1), L(505188, 17.46, 1.1, db=-2)]],
    'z_scream': [[L(850699, 0.05, 2.65, rate=(1.0, 0.92), drive=1), L(850699, 0.05, 1.4, db=-9, rate=0.5, drive=2)],
                 [L(439518, 47.15, 2.6, growl=(41, 0.35)), L(439518, 47.15, 1.95, db=-10, rate=0.75, drive=3)],
                 [L(845164, 0.36, 2.75, rate=1.06, drive=2, growl=(55, 0.4)), L(179345, 0.02, 1.75, db=-7, rate=0.8)]],
    'z_fat': [[L(463721, 0.15, 1.9, rate=0.72), L(452377, 6.0, 2.4, db=-8, rate=0.8, hi=3000)],
              [L(672941, 0.2, 2.3, rate=0.85)], [L(547026, 0.22, 1.7, rate=0.72)],
              [L(634699, 2.71, 0.7, stretch=1.6, rate=0.65, drive=1), L(868793, 14.1, 1.0, at=0.3, db=-3, rate=0.7)],
              [L(196720, stretch=1.2, rate=0.68), L(696405, 1.0, 2.0, db=-6, rate=0.9)]],
    'z_fat_burst': [[L(494688, 6.03, 1.5, rate=0.85), L('thud', 90, 0.5, db=2), L(370710, 2.55, 1.1, at=0.05, rate=0.8)],
                    [L(494688, 40.53, 2.3, rate=0.95, db=-2), L(196725, 0, 1.0, db=3, rate=0.7), L('thud', 75, 0.6, db=2), L(338116, 21.49, 0.6, at=0.25, rate=0.8)],
                    [L(494688, 26.13, 1.5, db=-2), L(631895, 11.55, 0.7, db=3, rate=0.7), L('thud', 100, 0.45, db=2), L(338116, 4.76, 0.65, at=0.2, rate=0.75)]],
    # ---- what the zombies do: bites, claws, torn limbs, steps, doors, the ground
    'z_eat_loop': [[L(631895, 2.7, 3.2, db=-2), L(448089, 0, 5.7, at=1.8, db=-5, rate=0.92), L(631895, 6.4, 3.6, at=4.0, db=-1),
                    L(236331, 0, 4.5, at=7.2, db=-1, rate=0.9), L(152949, 11.6, 1.75, at=8.4), L(339191, 3.6, 1.9, at=11.0, rate=0.95),
                    L(448089, 2.0, 3.7, at=11.2, db=-7, rate=0.8), L(152949, 22.18, 1.5, at=12.8, db=-2)]],
    'z_bite': [[L(655707, 6.92, 0.6, db=1), L(505188, 14.52, 0.5, db=-3)], [L(655707, 0.19, 0.57), L(555420, db=-4, rate=0.9)],
               [L(530995, 0.35, 0.8, lo=120), L(505188, 15.71, 0.5, db=-2, rate=0.9)],
               [L(655707, 9.4, 0.6, rate=0.9), L(445983, 0, 0.6, db=-3, rate=1.15), L(414505, 3.91, 0.35, at=0.12, db=-4)]],
    'z_claw': [[L(427979, 3.42, 0.25, db=-4, rate=0.85), L(399183, at=0.14), L(30931, 0, 0.4, at=0.15, db=-2, rate=1.1)],
               [L(427979, 10.27, 0.26, db=-4, rate=0.8), L('k-impact', member='Audio/impactPunch_heavy_001.ogg', at=0.17),
                L(757513, 10.46, 0.4, at=0.17, db=-1, rate=1.2)],
               [L(427979, 11.45, 0.24, db=-4, rate=0.9), L('k-impact', member='Audio/impactSoft_heavy_000.ogg', at=0.13), L(704771, 0.3, 0.45, at=0.14, db=-1)],
               [L(427979, 9.2, 0.24, db=-4, rate=0.75), L(631895, 11.59, 0.35, at=0.16, rate=1.1), L(399183, at=0.16, db=-2, rate=0.8)],
               [L(427979, 12.48, 0.26, db=-4), L(276600, 0.15, 0.5, at=0.12, rate=0.85), L(385965, 0.6, 0.4, at=0.13, db=-1, rate=1.2)]],
    'z_swing': [[L(427979, 0.2, 0.35, rate=0.7, lo=120)], [L(427979, 5.7, 0.35, rate=0.75, lo=200)], [L(427979, 13.5, 0.36, rate=0.8, lo=150)],
                [L(875462, 2.05, 0.36, rate=0.85, lo=200)]],
    'z_limb': [[L(30931, rate=0.8), L(869107, at=0.18, db=2, rate=0.8), L(196725, 0, 0.6, at=0.3, db=-3)],
               [L(385965, 0, 1.0, rate=0.95), L(621977, 0.01, 0.56, at=0.15, db=2, rate=0.75)],
               [L(757507, 12.18, 0.75, rate=0.8), L(234235, 3.58, 0.25, at=0.2, rate=0.7), L(530919, 0, 0.9, at=0.1, db=-5)],
               [L(494688, 11.95, 1.1), L(147993, at=0.22, db=2, rate=0.8)],
               [L(757513, 2.64, 0.95, rate=0.85), L(574752, 3.6, 0.52, at=0.12, db=1, rate=0.75), L(338116, 10.39, 0.4, at=0.5, db=-2)]],
    'z_gore': [[L(196725, 0, 0.75)], [L(631895, 11.58, 0.6, rate=0.85), L(207142, 2.65, 0.35, at=0.1, db=-4)],
               [L(338116, 21.49, 0.6, lo=100), L(547446, 6.6, 0.3, at=0.05)], [L(560953, 0.24, 0.35, lo=150), L(345985, 5.6, 0.4, at=0.08)],
               [L(560953, 2.68, 0.55, lo=200, rate=0.9), L(631895, 13.45, 0.3, at=0.2, db=-2), L(547446, 3.5, 0.25, at=0.05)]],
    'z_step': [[L(319210, 2.62, 0.7, rate=0.9)], [L(319205, 11.5, 0.5, rate=0.85), L(329600, 10.28, 0.4, at=0.1, db=-6)],
               [L(319204, 7.33, 0.55, rate=0.9)], [L(319203, 4.9, 0.45, rate=0.85), L(329600, 15.7, 0.4, at=0.05, db=-7)],
               [L(319205, 8.9, 0.45, rate=0.9)], [L(319204, 14.67, 0.55, rate=0.75), L(478381, 20.0, 0.5, at=0.05, db=-6)], [L(319210, 10.62, 0.45, rate=0.8),
                                                                                                                             L(329600, 10.28, 0.4, at=0.12, db=-7, rate=0.9)]],
    'z_door': [[L(426618, 0.05, 1.35, lo=70)], [L(444701, 0.62, 0.85, lo=110), L('thud', 80, 0.25, db=-5)],
               [L(444700, 1.42, 0.55, lo=100), L(438311, 2.62, 0.55, db=-1, rate=0.9), L(669457, 0.3, 0.6, at=0.05, db=-7)],
               [L(550427, 0.6, 0.45, lo=110), L(550427, 1.2, 0.55, at=0.42, lo=110)], [L(657774, 0.55, 0.85, rate=0.75, lo=90), L('thud', 85, 0.25, db=-5)],
               [L(587930, 0.235, 0.7, rate=0.85, lo=90), L(444701, 5.08, 0.4, at=0.5, lo=110), L(669457, 1.4, 0.5, at=0.55, db=-8)]],
    'z_dig': [[L(504626, 0.33, 0.95, rate=0.75), L(569745, 0.36, 2.0, at=0.1), L(260130, 8.99, 1.4, at=0.3, db=-3, rate=0.8), L(222521, 2.0, 1.8, db=1)],
              [L(222521, 0.16, 1.8, db=1, lo=90, drive=1), L(82722, 1.0, 1.6, at=0.1, lo=90), L(569745, 0.36, 0.6, at=0.05, db=-3)],
              [L(353907, 0.1, 0.6, rate=0.6), L(569745, 1.06, 1.9, at=0.15, rate=0.8), L(260130, 11.1, 1.2, at=0.4, rate=0.7), L(222521, 5.0, 2.0, db=2, rate=0.9)]],
    'z_acid': [[L(338116, 4.76, 0.65), L(382313, 0.33, 1.9, at=0.08, db=3, lo=800, hi=9000, fade=(0.05, 1.2))],
               [L(338116, 38.1, 0.55), L(382313, 28.12, 2.0, at=0.1, lo=600, hi=6500, fade=(0.05, 1.3))],
               [L(676316, 0.13, 0.6, rate=1.2), L(334676, 0.3, 2.2, at=0.05, lo=600, fade=(0.05, 1.5)), L(202094, 0.17, 1.3, at=0.3, db=-6)]],
    'z_horde_loop': [[L(111044, 4.0, 33.0, rate=0.94, lo=120, hi=2600, fade=(3, 3)), L(111044, 60.0, 30.0, at=14, rate=0.86, lo=120, hi=1800, fade=(3, 3)),
                      L(669845, 0.3, 29.0, at=7, db=-4, rate=0.84, lo=120, hi=1500, fade=(3, 3)),
                      L(764250, 11.5, 10.5, at=24, db=-2, rate=0.9, lo=120, hi=2200, fade=(2.5, 2.5)),
                      L(764250, 12.5, 9.5, at=5, db=-3, rate=0.8, lo=120, hi=1800, fade=(2.5, 2.5)),
                      L(616999, 4.2, 6.0, at=19, db=-3, rate=0.8, lo=120, hi=1600, fade=(1.5, 2))]],
    # ---- the bosses. The brute: a beast larger than a bear; the siren: a woman under 2 more voices; the glutton: a belly
    # ---- a door that they break: it tries the handle and scratches, the wood splits, a hinge tears out, the leaf falls; a steel one
    'door_try': [[L(637482, 1.80, 0.35, db=-4, rate=1.1), L(669457, 0.35, 0.5, at=0.18, db=-9, lo=700)], [L(114517, 3.55, 0.45, db=-3, rate=1.15), L(669457, 1.45, 0.45, at=0.15, db=-9, lo=700)],
                 [L(453970, 1.78, 0.4, db=-4, rate=1.2), L(669457, 0.9, 0.5, at=0.2, db=-9, lo=700)]],
    'door_split': [[L(139952, 1.1, 0.6, db=1, rate=1.15), L(669457, 0.3, 0.9, at=0.02, db=0), L(319226, db=-3, rate=0.7)], [L(867720, 1.25, 0.8, rate=1.2), L(669457, 1.4, 0.8, at=0.05, db=0), L(319228, db=-3, rate=0.65)],
                   [L(515313, 1.55, 0.7, db=1, rate=1.1), L(669457, 0.8, 0.8, at=0.04), L(319226, db=-3, rate=0.6)]],
    'door_hinge': [[L(475485, 0, 0.7, rate=0.8, drive=1), L(172407, 0.3, 0.6, at=0.05, db=-7, lo=400), L(515313, 1.2, 0.5, at=0.02, db=-3)], [L(813653, 0.5, 0.8, rate=0.75, drive=1), L(530486, 0, 0.5, db=-8), L(139952, 0.9, 0.5, db=-3)]],
    'door_bend': [[L(488589, 0, 0.9, rate=0.7), L(172407, 0.3, 1.0, at=0.05, db=-5), L('thud', 80, 0.3, db=-3)], [L(407349, 0.4, 1.0, rate=0.75), L(172407, 1.6, 1.0, at=0.05, db=-5), L('thud', 74, 0.3, db=-3)]],
    'door_fall': [[L(139952, 0.8, 0.8, db=0), L(669457, 0.3, 0.9, db=-2), L(438311, 2.62, 0.9, at=0.50, db=3, rate=0.8), L('thud', 72, 0.45, at=0.50, db=2), L(319228, at=0.52, db=-2, rate=0.6)],
                  [L(515313, 1.1, 0.9, db=0), L(669457, 1.4, 0.8, db=-2), L(438311, 2.62, 0.9, at=0.50, db=3, rate=0.72), L('thud', 66, 0.5, at=0.50, db=2), L(319226, at=0.53, db=-2, rate=0.55)]],
    'door_fall_steel': [[L(488589, 0, 0.8, rate=0.8), L(201094, 0, 1.6, at=0.50, db=1, rate=0.8), L(383458, 0, 1.0, at=0.52, db=-2), L('thud', 62, 0.5, at=0.50, db=3)],
                        [L(407349, 4.93, 0.8, rate=0.8), L(530486, 0, 1.4, at=0.50, db=1, rate=0.6), L(275441, 2.36, 1.4, at=0.52, db=-2), L('thud', 58, 0.5, at=0.50, db=3)]],
    'boss_brute_roar': [[L(391552, 10.41, 4.0, rate=0.85, drive=1), L(620563, 3.63, 3.2, db=-5, rate=0.7), L('thud', 50, 1.6, at=0.2, db=-8)],
                        [L(391552, 30.56, 3.6, rate=0.78, drive=1), L(439280, 20.0, 3.5, db=-6, rate=0.6)],
                        [L(391552, 55.4, 4.6, rate=0.9, drive=1), L(487513, 0.05, 2.0, at=0.3, db=-4, rate=0.65)]],
    'boss_brute_step': [[L(339439, 0.63, 0.7, rate=0.85), L('thud', 62, 0.45, db=3)], [L(339439, 1.93, 0.75, rate=0.8), L('thud', 55, 0.5, db=3),
                                                                                       L(319203, 7.15, 0.4, db=-8)],
                        [L(721601, 0.45, 0.85), L('thud', 68, 0.4, db=2)], [L(504626, 0.34, 0.8, rate=0.7), L('thud', 58, 0.5, db=3),
                                                                            L(569745, 0.36, 0.5, at=0.1, db=-9)]],
    'boss_brute_charge': [[L(620563, 7.29, 2.6, rate=(0.75, 1.0), lo=70, drive=2),
                           *[L(339439, 0.63, 0.5, at=0.25 + 0.34 * i, db=-3, rate=0.9 + 0.05 * (i % 2)) for i in range(7)]],
                          [L(479380, 36.8, 3.0, rate=(0.65, 0.85), drive=1.5),
                           *[L(721601, 0.45, 0.6, at=0.2 + 0.31 * i, db=-3, rate=0.95 + 0.06 * (i % 2)) for i in range(9)]]],
    # ---- the climb out of a burrow (Kalkune #121): the hum under the ground, the pushes from below, the crust by the ground (earth,
    # hard cover, loose), the palm on the rim, the first breath, the soil that runs, a slab that falls, a boss that lifts the ground
    'dig_rumble_loop': [[L(222521, 0.2, 11.6, rate=0.85, lo=70, hi=420, stretch=1.05), L(222521, 1.1, 10.5, at=1.5, rate=0.6, lo=60, hi=260, db=2), L(222521, 0.2, 11.0, at=2.0, rate=0.45, hi=90, db=-8),
                         L('thud', 190, 1.0, at=2.1, db=-6), L('thud', 170, 1.1, at=7.4, db=-7), L('thud', 205, 0.9, at=12.6, db=-6), L(260130, 3.0, 9.0, at=4.0, rate=0.5, hi=900, db=-10)]],
    'dig_push': [[L('thud', 92, 0.5, db=3), L(504626, 0.33, 0.7, rate=0.6, hi=900), L(222521, t, 0.9, at=0.05, db=-5, rate=0.8)] for t in (0.2, 2.1, 5.1, 7.4)],
    'dig_break_earth': [[L(504626, 0.33, 0.95, rate=r, db=1), L(669457, a, 0.6, at=0.02, db=-5, rate=0.8), L(82722, b, 1.4, at=0.1, db=-1, lo=80), L(569745, 0.36, 1.6, at=0.25, db=-7, rate=0.9), L(222521, c, 1.6, db=-1)]
                        for r, a, b, c in ((0.7, 0.2, 1.0, 2.0), (0.8, 1.1, 2.6, 0.16), (0.62, 0.7, 4.1, 5.0), (0.74, 1.9, 5.6, 7.2))],
    'dig_break_hard': [[L(222521, c, 1.8, db=3, lo=120, drive=1), L(321478, 0, 0.8, db=1, rate=r), L(569745, 0.36 + q, 1.6, at=0.12, db=0, rate=1.05), L('thud', 84, 0.4, db=0)]
                       for c, r, q in ((0.16, 0.7, 0), (2.0, 0.6, 0.7), (5.0, 0.8, 0.3), (7.2, 0.55, 1.0))],
    'dig_break_loose': [[L(165808, t, 2.4, db=2, lo=500, rate=1.15, fade=(0.05, 1.2)), L(353907, u, 0.6, rate=0.7, db=0), L('thud', 82, 0.35, db=-4), L(165808, t + 0.7, 1.8, at=0.3, db=-3, lo=1500, rate=1.4, fade=(0.1, 1.0))]
                        for t, u in ((9.4, 0.1), (11.2, 0.4), (12.6, 0.1), (10.3, 0.4))],
    'dig_hand': [[L(260130, t, 0.5, rate=0.85), L(504626, 0.33, 0.35, db=-3, rate=1.2)] for t in (8.99, 11.1, 3.2, 14.6)],
    'dig_gasp_m': [[L(169931, 0, 1.5, rate=0.72, drive=1), L(736663, 0.2, 1.6, at=0.1, rate=0.8, db=-2)], [L(389996, 0.95, 1.1, rate=0.65, drive=1), L(653103, 4.0, 1.4, at=0.2, rate=0.75, db=-4)],
                   [L(736663, 0.1, 2.2, rate=0.68, drive=2), L(169931, 0, 1.0, rate=0.6, db=-5)]],
    'dig_gasp_f': [[L(169931, 0, 1.5, rate=0.95, drive=1), L(653098, 12.0, 1.5, at=0.1, rate=0.9, db=-3)], [L(653098, 31.0, 1.8, rate=0.85, drive=1), L(389996, 0.95, 0.9, rate=0.95, db=-4)],
                   [L(169931, 0.1, 1.3, rate=0.85, drive=2), L(736663, 0.3, 1.5, rate=1.05, db=-4)]],
    'dig_gasp_fat': [[L(169931, 0, 1.6, rate=0.5, drive=2), L(394941, 3.0, 1.6, at=0.2, rate=0.6, db=-2)], [L(653100, 10.0, 2.0, rate=0.55, drive=2), L(389996, 0.95, 1.0, rate=0.5, db=-3)],
                     [L(736663, 0.1, 2.3, rate=0.5, drive=2), L(394941, 9.0, 1.6, rate=0.55, db=-3)]],
    'dig_soil_fall': [[L(165808, t, 2.2, lo=300, fade=(0.1, 1.0)), L(569745, 0.4 + q, 1.5, at=0.1, db=-6), L(82722, u, 1.0, at=0.2, db=-6)] for t, q, u in ((9.6, 0, 1.0), (11.0, 0.7, 2.6), (12.4, 0.3, 4.1), (13.2, 1.0, 5.6))],
    'dig_slab': [[L(321478, 0, 1.0, rate=r, db=2), L('thud', 88, 0.35, db=1), L(222521, c, 0.9, at=0.04, db=-4, lo=150), L(569745, 0.5, 1.2, at=0.15, db=-7)] for r, c in ((0.6, 0.2), (0.7, 5.0), (0.52, 7.2))],
    'dig_boss': [[L(867699, 0.8, 3.4, rate=0.5, db=-2), L(222521, 0.16, 6.5, rate=0.6, db=3), L('thud', 90, 1.4, at=0.1, db=4), L('thud', 82, 1.2, at=1.7, db=3), L(504626, 0.33, 0.9, at=1.7, rate=0.5, db=1), L(569745, 0.36, 2.6, at=2.0, rate=0.7, db=-3)],
                 [L(867720, 1.5, 3.6, rate=0.45, db=-2), L(222521, 4.8, 6.0, rate=0.55, db=3), L('thud', 94, 1.5, db=4), L('thud', 80, 1.2, at=1.4, db=3), L(504626, 0.33, 0.9, at=1.4, rate=0.55, db=1), L(165808, 9.4, 3.2, at=1.8, db=-4)]],
    'siege_first': [[L('thud', 82, 2.6, db=4), L('thud', 164, 1.8, db=-6), L(222521, 0.16, 5.0, rate=0.4, hi=700, db=-6, fade=(0.02, 3.0))]],
    'boss_brute_slam': [[L(721601, 0.45, 0.85, rate=0.7, db=2), L('thud', 65, 0.9, db=4), L(569745, 0.36, 2.0, at=0.08, db=-3, rate=0.85)],
                        [L(504626, 0.34, 0.9, rate=0.6, db=2), L('thud', 55, 1.0, db=4), L(222521, 0.3, 1.8, at=0.03, db=-3)],
                        [L(339439, 0.63, 0.8, rate=0.6, db=2), L('thud', 75, 0.8, db=4), L(569745, 1.06, 1.9, at=0.05, db=-3, rate=0.75),
                         L(353907, 0.1, 0.4, db=-3, rate=0.6)]],
    'boss_brute_hurt': [[L(391552, 42.96, 0.8, rate=0.9, lo=70, drive=1.5)], [L(620563, 40.08, 1.2, rate=0.8, lo=70, drive=1.5)],
                        [L(620563, 46.04, 0.9, rate=0.8, lo=70, drive=2)], [L(391552, 69.14, 1.3, rate=(0.95, 0.75))]],
    'boss_brute_death': [[L(391552, 46.96, 5.1, rate=(0.95, 0.5), drive=1), L(620563, 59.44, 5.5, at=0.4, db=-6, rate=(0.8, 0.5)),
                          L(476437, 3.4, 1.6, at=5.3, db=-8, rate=0.5), L(721601, 0.45, 0.9, at=6.9, db=1, rate=0.7), L('thud', 60, 0.8, at=6.9, db=4),
                          L(187136, at=7.0, db=-3, rate=0.7)]],
    'boss_siren_weep_loop': [[L(172738, 7.0, 17.6, rate=0.86, lo=150, fade=(1, 1.5)),
                              L(172738, 7.0, 17.6, at=0.06, db=-7, rate=0.8, lo=100, drive=2, growl=(23, 0.6), fade=(1.5, 2)),
                              L(449439, 9.0, 9.0, at=5, db=-9, rate=0.72, lo=150, hi=3500, back=True, fade=(2, 2))]],
    'boss_siren_scream': [[L(699908, 0.13, 3.6, rate=(0.95, 1.05), drive=1, fade=(0.004, 0.4)), L(618111, 0.16, 3.6, db=-4, fade=(0.004, 0.6)),
                           L(699908, 0.13, 1.9, db=-8, rate=0.5, drive=2)],
                          [L(234046, 3.61, 2.75, rate=(0.8, 0.95), drive=1.5), L(618111, 0.4, 3.0, db=-5, rate=1.12),
                           L(234046, 3.61, 2.0, db=-7, rate=0.55, drive=2)],
                          [L(439518, 17.44, 2.2, stretch=1.4, rate=(1.1, 0.9), growl=(47, 0.4)), L(673427, 0.95, 2.6, db=-4, rate=0.9, fade=(0.02, 0.6)),
                           L(575806, 3.2, 3.0, db=-9, rate=0.7)]],
    'boss_siren_hurt': [[L(439518, 16.2, 0.42, rate=0.9, drive=1.5), L(439518, 16.2, 0.42, db=-6, rate=0.5, drive=2)],
                        [L(699909, 1.53, 0.85, rate=(1.1, 0.85), drive=1), L(560590, db=-5, rate=0.8)],
                        [L(439518, 33.05, 0.8, rate=(0.95, 0.8), drive=2, growl=(39, 0.5)), L(439518, 33.05, 0.8, db=-7, rate=0.55)]],
    'boss_siren_death': [[L(218193, 0.37, 4.6, rate=(1.0, 0.7), drive=1), L(618111, 0.16, 4.8, db=-6, rate=(1.1, 0.5)),
                          L(218193, 0.37, 4.0, at=0.3, db=-7, rate=0.5, drive=2),
                          L(172738, 23.3, 1.9, at=4.8, db=-6, rate=(0.8, 0.5))]],
    'boss_glutton_idle': [[L(547026, 0.23, 1.6, rate=0.58), L(696405, 1.0, 2.6, db=-4, rate=0.75), L(476437, 3.4, 1.5, at=0.9, db=-3, rate=0.6)],
                          [L(142932, 0.4, 1.6, rate=0.7), L(452377, 3.0, 2.4, db=-2, rate=0.7, hi=4000)],
                          [L(734900, 0.55, 2.2, rate=0.75, drive=1.5, lo=50), L(696405, 6.0, 2.6, db=-3, rate=0.7)], [L(672941, 0.2, 2.4, rate=0.6),
                                                                                                                      L(868793, 14.1, 2.3, at=0.8, db=-1, rate=0.7)]],
    'boss_glutton_spit': [[L(672378, 4.25, 0.95, rate=0.62, drive=1), L(676316, 0.13, 0.8, at=0.7, db=1, rate=0.75)],
                          [L(672378, 11.32, 1.0, rate=0.58, drive=1), L(370710, 2.55, 1.0, at=0.9, db=1, rate=0.7)],
                          [L(232540, 4.66, 0.8, rate=0.65, drive=1), L(345731, 0.95, 0.8, db=-4, rate=0.8), L(338116, 21.49, 0.6, at=0.9, db=1, rate=0.65)]],
    'boss_glutton_hurt': [[L(445983, rate=0.6, drive=1)], [L(463721, 0.15, 0.95, rate=0.58, drive=1), L(142932, 0.4, 0.6, db=-4, rate=0.8)],
                          [L(77637, 0, 0.9, rate=0.65, lo=60, drive=1), L(452377, 9.0, 0.9, db=-3, rate=0.75)]],
    'boss_glutton_death': [[L(547026, 2.55, 2.1, rate=(0.7, 0.45)), L(449820, 0.3, 3.4, db=-3, rate=(0.9, 0.55)), L(494688, 6.03, 1.5, at=4.2, db=4, rate=0.65),
                            L('thud', 65, 0.9, at=4.3, db=3),
                            L(345985, 0.17, 3.2, at=4.4, db=-2, rate=0.75), L(370710, 2.55, 1.2, at=4.35, db=2, rate=0.6),
                            L(338116, 4.76, 0.65, at=5.4, db=-2, rate=0.6)]],
    # ---- the siege: the siren of the town (2 of them, not in tune), the hits of the waves, the drones
    'siege_start': [[L(607382, 1.6, 12.4, rate=1.1, drive=1, fade=(0.1, 2.0)),
                     L(382611, 0, 8.7, at=1.6, db=-5, rate=(0.8, 0.94), lo=150, hi=3000, fade=(0.1, 3.0))]],
    'siege_wave': [[L(244796, 0, 4.0, rate=0.85, fade=(0.01, 2.8)), L(347126, db=-2, rate=0.7)], [L(679472, 11.6, 4.6, fade=(0.01, 3)), L(268084, 0, 3.5, db=-3),
                                                                                                  L(512490, 9.6, 4.5, at=0.2, db=-9, rate=0.7, hi=1800, fade=(0.3, 2.5))]],
    'siege_boss': [[L(827560, 5.6, 10.5, fade=(1.0, 5)), L(814048, 0, 6.0, at=2.15, db=-3, rate=0.85, fade=(0.01, 4)), L(268084, 0, 4.0, at=2.15, db=-2)]],
    'siege_win': [[L(329324, 0, 6.0, db=-6, fade=(0.01, 4)), L(361684, 3.65, 7.2, at=0.6, rate=0.88, lo=60, hi=4000, fade=(0.03, 1.5)), L(329324, 0, 5.5, at=7.6, db=-7, fade=(0.01, 4))]],
    'siege_lose': [[L(636194, 0, 10.0, rate=0.8, fade=(0.01, 5)), L(382611, 38.0, 11.0, at=0.3, db=-6, rate=(0.9, 0.7), hi=2200, fade=(1, 4)),
                    L(268084, 0, 4.0, db=-4, rate=0.8)]],
    'siege_tension_loop': [[L(871722, 14.0, 52.0, fade=(4, 4)), L(728465, 40.0, 52.0, db=-6, rate=1.0, lo=80, fade=(4, 4)),
                            L(744080, 26.0, 26.0, at=11, db=-8, rate=0.75, fade=(6, 8)),
                            L(533273, 2.0, 9.0, at=34, db=-15, rate=0.5, lo=150, hi=2500, fade=(3, 4))]],
    # the end of the countdown: one throat far away, then the whole horde answers, a wall at 3-4 s, single cries at the end
    'siege_howl': [
        [*H((767590, 5.97, 4.65, 0, -7, (0.6, 0.72), 0.15, 1.5), (767590, 5.97, 2.4, 0.05, -11, (0.3, 0.38), 0.3, 1.5), hi=1500, growl=(19, 0.3)),
         L(767590, 5.97, 4.0, at=0.5, db=-14, rate=(0.6, 0.72), hi=800, fade=(0.3, 2)),
         *H((640217, 8.19, 2.6, 1.15, -8, 0.8, 0.4, 0.8), (534602, 0.28, 2.7, 1.4, -7, 0.85, 0.3, 0.6), (634699, 31.26, 3.4, 1.6, -7, 0.8, 0.5, 1),
            (505188, 5.1, 1.95, 1.8, -5, 0.8, 0.3, 0.8), (257358, 39.33, 1.6, 2.05, -4, 0.75, 0.2, 0.5), hi=2800),
         *H((173942, 0.5, 3.6, 2.4, -6, 0.58, 1.6, 2.2), (111044, 4, 5, 2, -5, 0.85, 2, 2.2), hi=4000, drive=1, growl=(29, 0.4)),
         *H((845162, 9.3, 2.5, 2.95, 0, 0.7, 0.6, 0.9), (325548, 24.48, 2.4, 3.2, 0, 0.75, 0.3, 0.7), (391552, 10.41, 4.6, 2.35, 2, 0.85, 1.4, 1.2),
            (530471, 22.83, 3.0, 2.75, -1, 0.7, 0.9, 1.2), (439280, 20.0, 3.0, 2.8, 0, 0.72, 0.7, 1.4), (850699, 0.05, 2.65, 3.15, 4, 0.88, 0.45, 0.8),
            (620563, 3.63, 3.2, 2.75, 1, 0.75, 0.9, 1.4), (618111, 0.16, 4.0, 2.95, -5, 0.8, 0.75, 1.5), drive=1, hi=7000, growl=(37, 0.3)),
         L(391552, 30.56, 2.3, at=2.1, db=-4, rate=0.45, hi=200, fade=(1.5, 2.5)), L('thud', 48, 2.2, at=3.1, db=3),
         *H((767590, 2.88, 1.9, 5.2, -1, 0.78, 0.1, 0.8), (347349, 1.93, 1.05, 5.9, -4, 0.8, 0.05, 0.4), (640217, 4.12, 1.9, 5.9, -4, 0.72, 0.2, 1.2),
            (555417, 0, 1.6, 6.4, -7, 0.8, 0.2, 1.2), hi=2800)],
        [*H((745201, 1.07, 5.5, 0, -7, (0.72, 0.85), 0.2, 2), (745201, 1.07, 2.6, 0.05, -12, (0.36, 0.42), 0.3, 1.5), hi=1500, growl=(23, 0.35)),
         *H((347349, 10.8, 0.95, 1.2, -9, 0.75, 0.1, 0.4), (640217, 0.7, 2.9, 1.3, -7, 0.75, 0.4, 0.8), (767590, 11.41, 2.6, 1.5, -7, 0.7, 0.4, 0.8),
            (505188, 2.41, 2.1, 1.75, -5, 0.75, 0.4, 0.8), (520274, 0.1, 3.0, 1.9, -6, 0.8, 0.5, 1), hi=2800),
         *H((173942, 4.8, 3.6, 2.7, -6, 0.52, 1.6, 2.2), (111044, 62, 5, 2.3, -5, 0.8, 2, 2.2), hi=4000, drive=1, growl=(29, 0.4)),
         *H((325548, 1.07, 1.85, 3.35, 0, 0.7, 0.45, 0.6), (530471, 11.81, 3.2, 3.15, 0, 0.72, 0.9, 1), (391552, 55.4, 5.2, 2.65, 2, 0.88, 1.4, 1.4),
            (257358, 18.19, 0.69, 4.05, 0, 0.6, 0.15, 0.4), (439518, 47.15, 2.6, 3.55, 4, 0.8, 0.6, 0.8), (699908, 0.13, 3.6, 3.45, 1, 0.75, 0.75, 1.5),
            (479380, 36.77, 3.3, 3.05, 1, 0.75, 0.9, 1.2), (505188, 17.46, 1.2, 3.7, 0, 0.6, 0.3, 0.7), (845162, 0.31, 2.2, 3.85, 0, 0.7, 0.45, 0.8), drive=1, hi=7000, growl=(37, 0.3)),
         L(391552, 46.96, 2.3, at=2.4, db=-4, rate=0.45, hi=200, fade=(1.5, 2.5)), L('thud', 45, 2.4, at=3.6, db=3),
         *H((325548, 10.32, 1.7, 5.8, -3, 0.7, 0.1, 0.7), (767590, 0.01, 1.6, 6.5, -3, 0.68, 0.1, 0.9), (634699, 27.98, 2.0, 6.6, -6, 0.8, 0.3, 1.2), hi=2800)],
        [*H((845162, 9.45, 2.35, 0, -7, (0.5, 0.62), 0.2, 1), (863801, 0, 4.9, 0.1, -9, (0.7, 0.9), 0.6, 1.5), hi=1600, growl=(27, 0.3)),
         L(845162, 9.45, 2.35, at=0.55, db=-14, rate=(0.5, 0.62), hi=800, fade=(0.3, 2)),
         *H((347349, 6.94, 0.9, 1.1, -9, 0.7, 0.05, 0.4), (257358, 29.97, 1.5, 1.35, -7, 0.7, 0.2, 0.5), (767590, 2.88, 1.96, 1.6, -7, 0.72, 0.2, 0.7),
            (534602, 0.28, 2.7, 1.7, -6, 0.7, 0.5, 0.8), (640217, 4.12, 2.49, 1.95, -4, 0.85, 0.4, 0.8), hi=2800),
         *H((173942, 2.4, 3.6, 2.4, -6, 0.64, 1.6, 2.2), (616999, 4.2, 5, 2, -5, 0.8, 2, 2.2), hi=4000, drive=1, growl=(29, 0.4)),
         *H((325548, 19.17, 2.5, 3.05, 0, 0.72, 0.45, 0.8), (530471, 2.97, 2.2, 2.95, 0, 0.68, 0.6, 0.8), (391552, 30.56, 3.6, 2.45, 2, 0.8, 1.2, 1.4),
            (845164, 0.36, 2.75, 3.25, 4, 0.78, 0.6, 0.8), (234046, 3.61, 2.75, 3.15, 1, 0.7, 0.6, 0.9), (620563, 7.29, 3.9, 2.55, 1, 0.8, 1.2, 1.4),
            (487513, 0.05, 2.0, 3.55, 0, 0.8, 0.45, 0.8), (439280, 40.0, 3.0, 3.0, 0, 0.78, 0.7, 1.4), (257358, 10.31, 1.07, 3.85, -1, 0.65, 0.15, 0.5), drive=1, hi=7000, growl=(37, 0.3)),
         L(391552, 10.41, 2.3, at=2.2, db=-4, rate=0.45, hi=200, fade=(1.5, 2.5)), L('thud', 50, 2.2, at=3.3, db=3),
         *H((325548, 14.09, 2.2, 5.6, -3, 0.68, 0.1, 0.9), (640217, 8.19, 1.8, 6.0, -3, 0.72, 0.2, 1.2), (347349, 3.69, 1.05, 7.0, -6, 0.75, 0.05, 0.5), hi=2800)]],
    'siege_howl_near': [
        [*H((767590, 11.41, 2.6, 0, -4, 0.72, 0.05, 0.8), (640217, 8.19, 2.6, 0.4, -2, 0.88, 0.2, 0.5), (257358, 39.33, 1.6, 0.55, 0, 0.8, 0.1, 0.4), drive=1),
         *H((325548, 24.48, 2.4, 0.75, 0, 0.8, 0.1, 0.6), (845162, 9.3, 2.5, 0.8, 0, 0.75, 0.3, 0.8), (530471, 22.83, 2.4, 0.7, -1, 0.75, 0.3, 0.8),
            (391552, 30.56, 2.6, 0.45, 2, 0.95, 0.5, 0.8), (505188, 5.1, 1.95, 0.9, 1, 0.85, 0.2, 0.6), (850699, 0.05, 2.3, 1.0, -3, 0.9, 0.2, 0.8),
            (333832, 0, 2.7, 0.8, -1, 0.95, 0.3, 1), (163445, 0, 2.0, 1.1, 0, 0.9, 0.1, 0.6), drive=2, growl=(41, 0.35)),
         L(173942, 1.0, 2.2, at=0.6, db=-7, rate=0.66, drive=2, growl=(31, 0.5), fade=(0.6, 1.2)), L('thud', 60, 1.2, at=0.95, db=0), L(505188, 19.51, 1.6, at=2.2, db=-6, rate=0.8)],
        [*H((845162, 0.31, 2.2, 0, -4, 0.72, 0.05, 0.6), (640217, 0.7, 2.9, 0.35, -2, 0.85, 0.2, 0.6), (534602, 0.28, 2.7, 0.5, -1, 0.9, 0.2, 0.6), drive=1),
         *H((325548, 1.07, 1.85, 0.8, 0, 0.75, 0.1, 0.5), (767590, 0.01, 1.6, 0.9, -1, 0.75, 0.1, 0.6), (530471, 11.81, 2.6, 0.7, 0, 0.8, 0.3, 0.9),
            (391552, 64.12, 2.25, 0.5, 2, 0.88, 0.4, 0.8), (257358, 25.5, 1.37, 1.1, 1, 0.75, 0.1, 0.5), (699908, 0.13, 2.2, 1.0, -4, 0.85, 0.2, 0.8),
            (620563, 47.15, 2.2, 0.8, 1, 0.85, 0.3, 0.8), (333832, 0.8, 2.6, 0.9, -1, 0.8, 0.3, 1), drive=2, growl=(41, 0.35)),
         L(173942, 6.0, 2.1, at=0.6, db=-7, rate=0.62, drive=2, growl=(35, 0.5), fade=(0.6, 1.2)), L('thud', 55, 1.3, at=1.0, db=0), L(634699, 11.02, 1.3, at=2.3, db=-6, rate=0.8, drive=1)]],
    'siege_heart': [[L(688735, 1.24, 0.55, rate=0.8, drive=1), L('thud', 62, 0.3, db=5), L('thud', 52, 0.38, at=0.4, db=4)],
                    [L(688735, 3.72, 0.55, rate=0.68, drive=2), L('thud', 56, 0.34, db=5), L('thud', 46, 0.42, at=0.465, db=4)]],
    'siege_warn': [[L(239498, 3.6, 5.1, at=0.35, rate=0.95, lo=350, hi=2600, drive=2.5, fade=(0.1, 1.2)), L(203255, 4.0, 5.7, db=-11, lo=300, hi=3500, drive=1, fade=(0.02, 0.6)),
                    L(326071, 2.45, 0.4, at=0.1, db=-10, rate=0.8), L(203255, 12.0, 0.12, db=-5, hi=2500), L(203255, 14.0, 0.09, at=0.2, db=-6, hi=2500)]],
    # 80 beats per minute, 16 bars
    'siege_battle_loop': [[L(728465, 60.0, 52.0, db=-5, fade=(4, 4)), L(871722, 20.0, 50.0, db=-4, hi=900, fade=(2, 2)),
                           *[L(347126, 0, 3.0, at=3 * bar, db=4, rate=0.75, drive=0.6) for bar in range(16)],
                           *[L(577408, at=3 * bar + 0.75 * beat, db=db, rate=rate) for bar in range(16)
                             for beat, db, rate in ((1.5, 0, 1), (2, 3, 0.85), (3, 0, 1), *(((3.5, 1, 0.95),) if bar % 2 else ()),
                                                    *(((2.5, -1, 1.1), (3.25, 0, 1.1), (3.75, 2, 0.8)) if bar % 4 == 3 else ()))],
                           *[L(533273, 14.0, 4.0, at=12 * i + 7.5, db=-9, rate=0.5, lo=120, hi=3000, fade=(0.5, 2.5)) for i in range(4)],
                           *[L(54850, 1.45, 1.0, at=6 * i + 4.5, db=-7, rate=0.5, lo=150, hi=4000) for i in range(8)]]],
    # ---- an ambush on the road (`amb_*`): the omen in the fog, the lure, the attack, the relief
    'amb_fog_loop': [[L(815100, 6.0, 28.0, rate=0.9, hi=700, fade=(3, 3)), L(384979, 13.3, 3.7, at=5, db=-9, stretch=1.8, rate=0.7, hi=900, fade=(1.5, 2.5)),
                      L(796396, 8.0, 20.0, at=9, db=-13, rate=0.7, lo=300, hi=1500, fade=(4, 5)), L(172407, 0.2, 5.0, at=11, db=-14, rate=0.45, lo=120, hi=1200, fade=(1.5, 5)),
                      L(533273, 2.0, 4.0, at=19.5, db=-17, rate=0.4, lo=120, hi=1000, fade=(2, 4)), L(54850, 1.45, 1.0, at=3.2, db=-17, rate=0.4, lo=100, hi=800, fade=(0.02, 1.5))]],
    'amb_breath': [[L(166125, 11.42, 1.3, lo=150, fade=(0.05, 0.2))], [L(554307, 9.8, 2.5, rate=0.95, lo=150, fade=(0.1, 0.3))],
                   [L(572452, 11.1, 1.45, rate=0.9, lo=150, fade=(0.05, 0.25))], [L(166125, 7.55, 1.0, rate=0.85, lo=150, fade=(0.05, 0.2)), L(419095, 0.1, 2.2, at=1.1, db=-6, lo=150, fade=(0.05, 0.4))]],
    # played backwards: no word of any language is left
    'amb_whisper': [[L(316797, 2.0, 2.2, rate=0.9, lo=400, back=True, fade=(0.3, 0.5))], [L(730965, 8.0, 2.4, rate=0.9, lo=400, back=True, fade=(0.3, 0.5))],
                    [L(194628, 20.0, 2.0, rate=0.95, lo=400, back=True, fade=(0.3, 0.5)), L(194628, 41.0, 2.0, at=0.3, db=-5, rate=0.75, lo=400, back=True, fade=(0.4, 0.5))],
                    [L(656439, 20.0, 2.1, rate=0.85, lo=400, back=True, fade=(0.3, 0.5)), L(316797, 9.0, 1.8, at=0.4, db=-6, rate=0.8, lo=400, back=True, fade=(0.4, 0.5))]],
    'amb_twig': [[L(854489, 11.8, 0.5, db=-5), L(763612, 2.05, 0.45, at=0.18, db=2)], [L(329600, 10.28, 0.45, db=-6), L(552006, 0.18, 0.45, at=0.2, db=2)],
                 [L(854489, 7.34, 0.5, rate=0.9, db=-5), L(389519, 20.7, 0.5, at=0.14, db=2), L(367076, 5.2, 0.7, at=0.4, db=-3)], [L(329600, 15.7, 0.45, db=-6), L(452570, at=0.16, db=2), L(854489, 9.5, 0.4, at=0.5, db=-7)]],
    'amb_crows': [[*[L(164477, 0.5, 1.9, at=0.17 * i, db=-3 - i, rate=r, lo=120, fade=(0.02, 0.6)) for i, r in enumerate((1, 1.16, 0.88, 1.08))],
                   L(386768, 20.0, 3.6, at=0.1, db=1, lo=250, fade=(0.05, 1.8)), L(515290, 2.3, 3.4, at=0.35, db=-1, lo=250, rate=1.05, fade=(0.1, 1.8))],
                  [*[L(596521, 0, 1.6, at=0.2 * i, db=-3 - i, rate=r, lo=120, fade=(0.02, 0.6)) for i, r in enumerate((1.1, 0.95, 1.25, 1.02))],
                   L(386768, 60.0, 3.8, db=1, lo=250, fade=(0.05, 2)), L(680728, 6.0, 3.2, at=0.4, db=-2, lo=250, fade=(0.1, 1.8))]],
    # one voice far away, one more answers from another side
    'amb_howl': [[L(319341, 5.27, 3.3, rate=(0.72, 0.8), lo=120, hi=1700, drive=1, growl=(21, 0.3), fade=(0.3, 1.2)), L(319341, 5.27, 3.3, at=0.4, db=-10, rate=(0.72, 0.8), hi=700, fade=(0.4, 1.8)),
                  L(238250, 0.7, 2.2, at=4.2, db=-6, rate=0.62, lo=150, hi=1500, drive=1, fade=(0.3, 1.2))],
                 [L(556976, 4.05, 2.2, stretch=1.4, rate=(0.62, 0.7), lo=120, hi=1700, growl=(25, 0.35), fade=(0.25, 1)), L(556976, 4.05, 2.2, at=0.4, db=-10, stretch=1.4, rate=(0.62, 0.7), hi=700, fade=(0.4, 1.8)),
                  L(319341, 1.68, 1.75, at=4.4, db=-6, stretch=1.5, rate=0.85, lo=150, hi=1400, drive=1, fade=(0.3, 1))],
                 [L(610998, 16.17, 1.2, stretch=2.2, rate=(0.6, 0.72), lo=120, hi=1700, drive=1, growl=(18, 0.35), fade=(0.25, 0.9)), L(610998, 16.17, 1.2, at=0.4, db=-10, stretch=2.2, rate=(0.6, 0.72), hi=700, fade=(0.4, 1.6)),
                  L(556976, 0.65, 2.3, at=4.0, db=-6, stretch=1.3, rate=0.6, lo=150, hi=1400, growl=(29, 0.3), fade=(0.3, 1.2))]],
    'amb_sting': [[L(567310, 0.2, 1.6, db=-5, rate=1.1, back=True, fade=(0.5, 0.01)), L(268084, 0, 3.0, at=1.42, db=2, fade=(0.003, 1.8)), L(814048, 0, 2.8, at=1.42, rate=0.9, lo=120, fade=(0.003, 2)),
                   L(850699, 0.3, 2.0, at=1.45, db=-7, rate=0.6, drive=2, hi=4000, fade=(0.01, 1.8)), L('thud', 70, 0.8, at=1.42, db=3)],
                  [L(172407, 1.0, 1.4, db=-7, back=True, lo=200, fade=(0.6, 0.01)), L(347126, at=1.37, db=2, rate=0.8), L(567310, 0.2, 3.0, at=1.37, rate=0.85, fade=(0.003, 2)),
                   L(618111, 0.4, 2.2, at=1.4, db=-7, rate=0.7, drive=2, hi=4000, fade=(0.01, 1.8)), L('thud', 62, 0.9, at=1.37, db=3)]],
    'amb_lift': [[L(384979, 0.8, 5.5, db=-4, rate=0.95, hi=3000, fade=(0.5, 3.5)), L(833487, 30.0, 6.5, db=-1, rate=0.9, hi=3000, fade=(1.8, 3.5)),
                  L(329324, 0, 5.0, at=1.3, db=-8, hi=2500, fade=(0.01, 3.5))]],
    # the idle of our car (`car_idle`) loses ignitions, a bang in the exhaust, it catches itself or not
    'amb_engine': [[L(141240, 26.9, 0.9, rate=(1.05, 0.7), growl=(9, 0.95)), L(243375, 0, 0.4, at=1.0, db=-1, rate=0.6, hi=2500), L(141240, 27.6, 0.45, at=1.12, db=-2, rate=0.75, growl=(6, 0.95)),
                    L(243375, 0, 0.4, at=1.62, db=-4, rate=0.5, hi=2000), L(141240, 27.0, 1.3, at=1.75, rate=(0.7, 1.1), growl=(5, 0.7), fade=(0.05, 0.3))],
                   [L(141240, 27.2, 0.6, rate=(1, 0.8), growl=(12, 0.95)), L(141240, 27.9, 0.35, at=0.85, rate=0.7, growl=(7, 0.95)), L(243375, 0, 0.4, at=1.2, rate=0.55, hi=2500),
                    L(141240, 28.2, 1.2, at=1.35, rate=(0.8, 0.4), growl=(8, 0.95), fade=(0.03, 0.4)), L(216531, 1.5, 1.1, at=2.5, db=-4, fade=(0.05, 0.1))]],
    'amb_lure_loop': [[L(218184, 0, 7.3, rate=0.93, lo=120, fade=(0.4, 0.4)), L(218184, 16.7, 8.7, at=7.4, rate=0.93, lo=120, fade=(0.4, 0.4))]],
    # ---- a call for help (`call_*`): the radio, the signal rocket, the fight far away, the people
    'call_radio': [[L(524205, 0, 0.25), L(524204, 0.5, 0.7, at=0.12, db=-4, lo=300, hi=3400, fade=(0.01, 0.25))],
                   [L(760245), L(154654, 0.98, 0.9, at=0.1, db=-3, lo=300, hi=3400, fade=(0.02, 0.3))],
                   [L(47646), L(760335, 4.0, 0.9, at=0.1, db=-1, lo=300, hi=3400, fade=(0.02, 0.2)), L(701326, 0, 0.42, at=0.55, db=-7, lo=300, hi=3400)]],
    'call_radio_loop': [[L(760335, 0.5, 9.0, lo=300, hi=3400, fade=(1, 1)), L(203255, 4.0, 9.0, db=-8, lo=300, hi=3400, fade=(1, 1))]],
    'call_flare': [[L(675636, 3.45, 0.6, db=-1, rate=0.8, hi=3500), L(695731, 0.07, 2.35, at=0.1, lo=300, fade=(0.02, 0.8)), L(243375, 0, 0.5, at=2.6, db=1, rate=0.7, hi=5000), L(348767, 0.6, 2.0, at=2.65, db=-7, fade=(0.02, 1.6))],
                   [L(675636, 3.45, 0.6, db=-1, rate=0.7, hi=3000), L(695731, 0.07, 2.35, at=0.08, rate=(1.0, 0.72), lo=250, hi=6000, fade=(0.02, 0.9)), L(695731, 2.85, 0.3, at=2.9, db=2, rate=0.6),
                    L(348766, 2.6, 2.2, at=2.95, db=-7, fade=(0.02, 1.8))]],
    'call_flare_loop': [[L(348767, 0.4, 5.6, hi=6000, fade=(0.6, 0.6)), L(348766, 2.5, 4.4, at=2.9, db=-3, hi=6000, fade=(0.6, 0.6))]],
    # single shots of rifles, 600-1000 m away: no high tones, a long echo
    'call_fight_far': [[*[L(876006, 0, 2.2, at=t, db=db, rate=r, hi=1600, fade=(0.004, 1)) for t, db, r in ((0, 0, 1), (2.1, -2, 0.92))], L(438572, 11.1, 1.9, at=0.7, db=-3, hi=1500),
                        L(431828, 1.38, 1.6, at=1.0, db=-3, rate=1.05, hi=1400), L(675658, 0.12, 2.5, at=2.5, db=-5, hi=1300, fade=(0.004, 1))],
                       [*[L(438572, s, 1.9, at=t, db=db, rate=r, hi=1500) for s, t, db, r in ((5.0, 0, 0, 0.85), (8.08, 1.3, -4, 0.95), (20.74, 1.62, -2, 0.85), (5.0, 3.1, -3, 0.8))], L(431828, 1.38, 1.6, at=2.35, db=-4, hi=1300)],
                       [*[L(876004, 0, 2.2, at=t, db=db, rate=r, hi=1500, fade=(0.004, 1)) for t, db, r in ((0, 0, 0.95), (1.7, -3, 1.05))], L(675658, 0.12, 2.5, at=0.55, db=-3, rate=0.9, hi=1300, fade=(0.004, 1)),
                        L(384716, at=1.15, db=-4, hi=1400), L(384715, at=2.7, db=-2, rate=0.9, hi=1500)]],
    'call_shout_m': [[L(345431)], [L(557375, 4.1, 0.9, rate=1.03, drive=0.6)], [L(634720, 4.52, 0.45), L(634720, 21.7, 0.45, at=0.62)], [L(543778, 11.9, 0.65, rate=0.93)]],
    'call_shout_f': [[L(737957)], [L(509882, 0, 0.6)], [L(464674)], [L(536750, 0.34, 0.7)]],
    'call_pain_m': [[L(103072, 0.92, 1.05)], [L(344680, 4.32, 1.25)]],
    'call_pain_f': [[L(203976)], [L(849642, 9.0, 0.9)]],
    'call_bandage': [[L(591527, 0.1, 1.5, fade=(0.01, 0.2)), L(119081, 0.8, 0.35, at=1.65)], [L(415202, 1.1, 0.35), L(390322, 9.5, 0.7, at=0.45), L(390322, 11.8, 0.35, at=1.25)]],
    'call_relief_m': [[L(389998, 0.3, 2.2, lo=150, fade=(0.02, 0.8))], [L(171943, 4.8, 0.6, lo=100)]],
    'call_relief_f': [[L(377736, 0.88, 0.9, lo=150, fade=(0.02, 0.4))], [L(318089, 0.05, 1.2, lo=150, fade=(0.02, 0.5))]],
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


RATE = 44100
# the highest peak of a mix (dBFS), the quality of the encoder, how far a louder take falls (dB, see `family`)
CEILING, QUALITY, FALL = -3, 3, 3
# the loudest sounds of the siege; many voices at one time need more bits
LOUD = {'siege_howl': (-1.5, 6, 0), 'siege_howl_near': (-1.5, 6, 0)}


def samples(src, start, length):
    """`length` s of `src` from `start`: mono, RATE."""
    cut = ['-ss', str(start)] + (['-t', str(length)] if length else [])
    raw = subprocess.run(['ffmpeg', '-v', 'error', *cut, '-i', src, '-af', 'aformat=sample_fmts=flt:channel_layouts=mono',
                          '-ar', str(RATE), '-f', 'f32le', '-'], check=True, capture_output=True).stdout
    x = np.frombuffer(raw, np.float32).astype(float)
    if not len(x):
        raise SystemExit(f'{src}: no sound at {start} s')
    return x


def spectral(x, gain):
    """`x` through a filter without a phase shift: `gain(f)` = the gain at the frequencies f (Hz)."""
    n = len(x) + RATE // 10
    return np.fft.irfft(np.fft.rfft(x, n) * gain(np.fft.rfftfreq(n, 1 / RATE)), n)[:len(x)]


def k_weight(f):
    """The gain of the K weighting of ITU-R BS.1770 (its 2 filters at 48 kHz)."""
    z = np.exp(-2j * np.pi * f / 48000)
    shelf = (1.53512485958697 - 2.69169618940638 * z + 1.19839281085285 * z * z) / (1 - 1.69065929318241 * z + 0.73248077421585 * z * z)
    return np.abs(shelf * (1 - z) ** 2 / (1 - 1.99004745483398 * z + 0.99007225036621 * z * z))


def loudness(x):
    """The integrated loudness of `x` (LUFS). A sound shorter than one block (0.4 s) counts as one block."""
    y = np.cumsum(np.pad(spectral(x, k_weight) ** 2, (1, max(0, int(0.4 * RATE) - len(x)))))
    size = int(0.4 * RATE)
    at = np.arange(0, len(y) - size, RATE // 10)
    power = (y[at + size] - y[at]) / size if len(at) else np.array([y[-1] / size])
    power = power[power > 10 ** ((-70 + 0.691) / 10)]
    if not len(power):
        return -70.0
    return -0.691 + 10 * np.log10(power[power >= power.mean() / 10].mean())


def stretched(x, factor):
    """`x` with the length x `factor` and the same pitch: windows of 60 ms that overlap where they match best."""
    size = int(0.06 * RATE)
    hop, seek = size // 2, size // 4
    x = np.pad(x, (seek, size + 2 * seek))
    count = max(2, int((len(x) - size - 2 * seek) * factor / hop))
    window = np.hanning(size + 1)[:-1]
    out, pos = np.zeros((count + 1) * hop), seek
    for i in range(count):
        want = seek + int(i * hop / factor)
        if i:
            tail = x[pos + hop:pos + hop + hop]         # what would come next in the recording
            near = x[want - seek:want + seek + hop]
            fit = np.correlate(near, tail, 'valid') / np.sqrt(np.convolve(near ** 2, np.ones(hop), 'valid') + 1e-9)
            pos = want - seek + int(np.argmax(fit))
        out[i * hop:i * hop + size] += x[pos:pos + size] * window
    return out


def respeed(x, rate):
    """`x` at another speed (cubic interpolation); a pair glides from the first speed to the second one."""
    a, b = rate if isinstance(rate, tuple) else (rate, rate)
    if max(a, b) > 1:
        x = spectral(x, lambda f: 1 / np.sqrt(1 + (f * max(a, b) / 20000) ** 16))
    n = int(len(x) * 2 / (a + b))
    where = np.cumsum(np.linspace(a, b, n))
    i = np.clip(where.astype(int), 1, len(x) - 3)
    u = np.clip(where - i, 0, 1)
    p, q, r, s = x[i - 1], x[i], x[i + 1], x[i + 2]
    return q + 0.5 * u * (r - p + u * (2 * p - 5 * q + 4 * r - s + u * (3 * (q - r) + s - p)))


def process(part):
    """The samples of a layer (see `layer`) with a loudness of -20 LUFS + its `db`."""
    if part['key'] == 'thud':
        t = np.arange(int(part['length'] * RATE)) / RATE / part['length']
        x = np.sin(2 * np.pi * part['start'] * part['length'] * (t - t * t / 4)) * (1 - t) ** 2 * np.minimum(1, t * part['length'] / 0.004)
        return x * 10 ** ((part['db'] - 9) / 20)        # the ears hear little of it: the level is that of its peak
    x = samples(source(part['key'], part['member']), part['start'], part['length'])
    if part.get('back'):
        x = x[::-1]
    if 'stretch' in part:
        x = stretched(x, part['stretch'])
    if part['rate'] != 1:
        x = respeed(x, part['rate'])
    lo, hi = part.get('lo', 25), part.get('hi', 20000)
    band = lambda f: 1 / np.sqrt((1 + (lo / np.maximum(f, 1)) ** 4) * (1 + (f / hi) ** 4))
    x = spectral(x, band)
    if drive := part.get('drive'):
        x = spectral(np.tanh(x / np.sqrt(np.mean(x * x)) * drive * 0.6), band)
    if growl := part.get('growl'):
        t = np.arange(len(x)) / RATE
        turn = growl[0] * (t + 0.02 * np.sin(2 * np.pi * 2.3 * t) + 0.007 * np.sin(2 * np.pi * 7.1 * t))
        x = x * (1 - growl[1] * (0.5 + 0.5 * np.sin(2 * np.pi * turn)))
    for end, s in enumerate(part.get('fade', (0.004, 0.05))):
        n = min(len(x), int(s * RATE))
        if n:
            x[(slice(n), slice(-1, -n - 1, -1))[end]] *= np.sin(np.linspace(0, np.pi / 2, n))
    # a click in a recording of small sounds: at most 20 dB over the loudness
    return limited(x * 10 ** ((-20 - loudness(x)) / 20), 1.0) * 10 ** (part['db'] / 20)


def limited(x, ceiling, loop=None):
    """`x` with no peak over `ceiling`: the gain falls 4 ms before a peak and comes back after it."""
    size = int(0.004 * RATE)
    peaks = np.pad(np.abs(x), 2 * size, 'wrap' if loop else 'constant')
    view = np.lib.stride_tricks.sliding_window_view(peaks, 2 * size + 1)
    gain = np.minimum(1, ceiling / np.maximum(view.max(1), 1e-9))
    window = np.hanning(2 * size + 3)[1:-1]
    return x * np.convolve(gain, window / window.sum(), 'valid')


def mix(parts, length=None):
    """The sum of the layers `parts`. With `length` it is a loop: what goes on after its end adds to its start."""
    sounds = [(int(p['at'] * RATE), process(p)) for p in parts]
    n = max(at + len(x) for at, x in sounds)
    if length:
        size = round(length * RATE)
        out = np.zeros(-(-n // size) * size)
        for at, x in sounds:
            out[at:at + len(x)] += x
        out = out.reshape(-1, size).sum(0)
        # the file starts at the quietest 10 ms: the encoder changes the samples at both ends a little
        power = np.cumsum(np.pad(out * out, RATE // 200, 'wrap'))
        return np.roll(out, -int(np.argmin(power[RATE // 100:] - power[:-(RATE // 100)])))
    out = np.zeros(n)
    for at, x in sounds:
        out[at:at + len(x)] += x
    # without the silence before and after the sound
    loud = np.abs(out) / np.abs(out).max()
    first = max(0, np.argmax(loud > 10 ** (-26 / 20)) - RATE // 100)
    last = n - np.argmax(loud[::-1] > 10 ** (-42 / 20))
    out = out[first:last]
    a, b = RATE // 500, min(len(out) // 4, RATE // 20)
    out[:a] *= np.linspace(0, 1, a)
    out[-b:] *= np.linspace(1, 0, b)
    return out


def family(takes, loop, ceiling, fall):
    """The mixes of the takes of one name at one loudness: the middle one of the takes that peak at `ceiling` (dBFS), but
    at least -24 LUFS and at most 5.5 dB under the loudest take, which falls `fall` dB at most. The limiter holds the peaks of
    the quieter takes."""
    ceiling = 10 ** (ceiling / 20)
    mixes = [mix(parts, loop) for parts in takes]
    mixes = [x * ceiling / np.abs(x).max() for x in mixes]
    loud = [loudness(x) for x in mixes]
    goal = max(float(np.median(loud)), max(loud) - 5.5, -24)
    done = []
    for x in mixes:
        y = x
        for _ in range(6):
            miss = goal - loudness(y)
            if abs(miss) < 0.3:
                break
            x = x * 10 ** (miss / 20)
            y = limited(x, ceiling, loop)
        floor = ceiling * 10 ** (-fall / 20) / np.abs(y).max()
        done.append(y * max(1, floor))
    return done


def save(x, dst, quality):
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'f32le', '-ar', str(RATE), '-ac', '1', '-i', '-', '-c:a', 'libvorbis',
                    '-q:a', str(quality), '-map_metadata', '-1', '-fflags', '+bitexact', '-flags:a', '+bitexact', dst],
                   check=True, input=x.astype(np.float32).tobytes())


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
        files = [f'{name}_{n + 1}.ogg' if len(takes) > 1 else f'{name}.ogg' for n in range(len(takes))]
        if isinstance(takes[0], list):
            if not only or name in only:
                ceiling, quality, fall = LOUD.get(name, (CEILING, QUALITY, FALL))
                for out, x in zip(files, family(takes, MIX_LOOPS.get(name), ceiling, fall)):
                    save(x, os.path.join(OUT, out), quality)
            for out, parts in zip(files, takes):
                for text, licence in dict.fromkeys(credit(p['key'], p['member']) for p in parts if p['key'] != 'thud'):
                    lines.append(f'{out:24s}{LICENSES[licence][0]:14s}{text}')
                    used.add(licence)
            continue
        for out, (key, member, start, length, level) in zip(files, (take + (None, 0, None, 0)[len(take) - 1:] for take in takes)):
            text, licence = credit(key, member)
            if not only or name in only:
                convert(source(key, member), os.path.join(OUT, out), start, length, name.endswith('_loop') or name in LOOPS, level, FLAT.get(name))
            lines.append(f'{out:24s}{LICENSES[licence][0]:14s}{text}')
            used.add(licence)
    head = ''.join(f'{LICENSES[k][0]:14s}{LICENSES[k][1]}\n' for k in LICENSES if k in used)
    with open(os.path.join(OUT, 'LICENSE.txt'), 'w', encoding='utf-8') as fh:
        fh.write('tools/fetch_sounds.py made the files of this folder from these sources (cut, mono, level). A file with\n'
                 'more than one line is a mix of these sources (cut, other speed, filters, distortion).\n'
                 'The game is non-commercial. The licences of the files:\n\n' + head + '\n' + '\n'.join(lines) + '\n')
    with open(os.path.join(OUT, 'index.json'), 'w', encoding='utf-8') as fh:
        json.dump({name: len(takes) for name, takes in SOUNDS.items()}, fh, separators=(',', ':'))
    print(f'{sum(map(len, SOUNDS.values()))} files in {os.path.relpath(OUT, ROOT)}')


if __name__ == '__main__':
    main(sys.argv[1:])
