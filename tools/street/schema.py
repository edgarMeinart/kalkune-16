#!/usr/bin/env python3
"""The JSON schemas of the survey: `data/detail/spec/<bid>.json`, `data/detail/street/<i>_<j>.json`, `data/detail/blocks.json`,
`data/detail/road_blocks.json`, `data/detail/roads/<i>_<j>.json`, `data/detail/roads_photo/<i>_<j>.json`.

`*_ANSWER` are the parts that a model fills. `for_api` strips them to the keywords that structured outputs accept
(the ranges move into the descriptions). The files add the measured parts and are checked with the full ranges.
    uv run --no-project --with jsonschema python tools/street/schema.py [file ...]      default: all files of data/detail
"""
import copy, glob, json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DETAIL = os.path.join(ROOT, 'data', 'detail')

WALLS = ['brick_red', 'silicate', 'plaster', 'panel', 'boards_h', 'boards_v', 'log', 'sheet']
ROOFS = ['gable', 'hip', 'half_hip', 'flat', 'shed', 'arch']
ROOF_MATS = ['slate', 'tile', 'metal', 'felt']
SIDES = ['street', 'left', 'right', 'back']
KINDS = ['house', 'flats', 'public', 'industrial']
WINDOWS = ['one_sash', 'two_sash', 'three_sash', 'small_panes', 'plastic', 'attic', 'shop', 'glass_block', 'balcony_door']
DOORS = ['board', 'panel', 'padded', 'glazed', 'metal']
FEATURES = ['porch', 'veranda', 'dormer', 'lean_to', 'antenna', 'gas_pipe', 'meter_box', 'downpipe', 'number_plate',
            'woodpile', 'bench', 'letterbox', 'ladder', 'rain_barrel', 'shutters', 'steps', 'gate', 'stair_door', 'skylight']
PART_ROOFS = ['shed', 'gable', 'hip', 'flat', 'none']
CHIMNEYS = ['brick', 'plaster', 'pipe', 'brick_pipe']
RAILS = ['sheet', 'bars', 'wood']
FENCES = ['picket', 'sheet', 'chainlink', 'concrete', 'brick_posts']
PLANTS = ['lilac', 'rowan', 'shrub', 'hedge', 'fir', 'pine', 'birch', 'apple', 'flowers', 'vine']
SURFACES = ['asphalt', 'asphalt_patched', 'concrete_slab', 'gravel', 'dirt', 'dirt_grass', 'sett']
SHOULDERS = ['grass', 'gravel', 'dirt', 'curb']
MARKINGS = ['none', 'centre_dashed', 'centre_solid', 'edge_lines', 'zebra']
STREET_FEATURES = ['signal', 'km_post', 'switch', 'hut', 'wagon', 'bus_stop', 'bench', 'bin', 'road_sign', 'culvert',
                   'transformer', 'hydrant', 'well']
FIELDS = ['stubble', 'ploughed', 'meadow', 'hay', 'winter_crop', 'fallow', 'potato', 'orchard', 'wasteland']
PROPS = ['hay_roll', 'haystack', 'seeder', 'harrow', 'tractor_wreck', 'trailer_wreck', 'concrete_ring', 'hunting_tower',
         'silage_pit', 'old_pole', 'pasture_fence', 'trough', 'scarecrow', 'campfire', 'goal', 'apple_tree', 'foundation',
         'well', 'trig_sign']


def num(lo, hi, text=''):
    return {'type': 'number', 'minimum': lo, 'maximum': hi, 'description': f'{text} ({lo}..{hi})'.strip()}


def whole(lo, hi, text=''):
    return {**num(lo, hi, text), 'type': 'integer'}


def one(names, text=''):
    return {'type': 'string', 'enum': list(names), **({'description': text} if text else {})}


def many(item, most, text='', least=0):
    return {'type': 'array', 'items': item, 'maxItems': most, 'minItems': least, 'description': f'{text} (at most {most})'.strip()}


def maybe(s):
    return {'anyOf': [s, {'type': 'null'}]}


def obj(props, optional=()):
    return {'type': 'object', 'properties': props, 'required': [k for k in props if k not in optional], 'additionalProperties': False}


YES = {'type': 'boolean'}
TEXT = {'type': 'string'}
HEX = {'type': 'string', 'pattern': '^#[0-9a-f]{6}$', 'description': 'sRGB colour as "#rrggbb", lower case: the paint in neutral light, without shadow'}
UNIT = num(0, 1, 'centre along the facade seen from outside, 0 = left end, 1 = right end')

WINDOW = obj({'u': UNIT, 'floor': whole(0, 9, '0 = ground storey; the attic is the number above the last storey'),
              'w': num(0.3, 6, 'width, m'), 'h': num(0.3, 3.5, 'height, m'),
              'sill': num(0, 2.2, 'sill above the floor of its storey, m'), 'type': one(WINDOWS)})
PAINT = {**HEX, 'description': 'its paint, sRGB "#rrggbb"'}
DOOR = obj({'u': UNIT, 'style': one(DOORS), 'canopy': YES, 'colour': PAINT}, optional=('colour',))
COVER = obj({'mat': one(WALLS), 'colour': HEX})
FACADE = {'side': one(SIDES), 'win': many(WINDOW, 400), 'door': maybe(DOOR),
          'balcony': many(obj({'u': UNIT, 'floor': whole(0, 9), 'w': num(1, 9, 'width, m'), 'rail': one(RAILS, 'sheet = closed, bars = open ironwork'),
                                       'inside': {**YES, 'description': 'true: a loggia, an open room behind the wall line; nothing stands out from the wall'},
                                       'arches': whole(0, 6, 'only a loggia: arches over its opening, 0 = straight')}, optional=('w', 'rail', 'inside', 'arches')), 200)}
FENCE = obj({'type': one(FENCES), 'h': num(0.5, 2.6, 'height, m'), 'colour': HEX,
             'setback': num(0, 25, 'distance from the edge of the carriageway, m'),
             'gate_u': num(-1, 2, 'centre of the gate along the street facade; outside 0..1 = beside the house')})
PLANT = obj({'kind': one(PLANTS), 'u': num(-0.5, 1.5, 'along the street facade'), 'dist': num(0.3, 25, 'in front of the facade, m'),
             'h': num(0.2, 20, 'height, m')})
BAY = obj({'side': one(SIDES), 'u': UNIT, 'w': num(1.6, 6.5, 'outer width along the facade, m'), 'd': num(0.5, 3.2, 'how far it stands out, m'),
           'chamfer': num(0, 1.5, 'cut corners at 45 degrees, m along the facade; 0 = square'), 'storeys': whole(1, 9, 'from the ground')})
PART = obj({
    'side': one(SIDES, 'the facade of the main body that it stands at'), 'u': num(0, 1, 'its centre along that facade, 0 = left end seen from outside'),
    'w': num(1.2, 30, 'width along that facade, m'), 'd': num(0.8, 20, 'how far it stands out from that facade, m'), 'h': num(1.8, 12, 'height of its lowest eave above the floor of the house, m'),
    'inside': {**YES, 'description': 'true: it is a lower part WITHIN the measured rectangle; the main body gets shorter by `d` on that side, and `u` of the facades counts along the main body'},
    'open': {**YES, 'description': 'a roof on posts without walls'},
    'roof': obj({'shape': one(PART_ROOFS, 'shed = one slope away from the house; none = with `inside`: nothing stands on this part of the measured rectangle'), 'ridge': one(['out', 'along'], 'gable: out = its gable looks away from the house (a cross gable or a wing); along = parallel to the facade')}),
    'wall': maybe({**COVER, 'description': 'null = as the main wall'}), 'face': one(['out', 'street'], 'where its windows and its door are: out = the face away from the house; street = the face to the street of a part at the left or the right side'),
    'win': many(WINDOW, 12, 'on that face; `u` along it'),
    'door': maybe(obj({'u': UNIT, 'style': one(DOORS + ['gate'], 'gate = the two leaves of a garage'), 'colour': PAINT}))})
HOUSE = {
    'visible': YES, 'confidence': num(0, 1), 'kind': one(KINDS), 'storeys': whole(1, 9, 'full storeys, without the attic'), 'attic': YES,
    'wall': obj({'mat': one(WALLS), 'colour': HEX, 'colour2': maybe(HEX), 'wear': whole(0, 3),
                 'low': {**obj({'h': num(0.3, 9, 'up to this height above the floor, m'), 'mat': one(WALLS), 'colour': HEX}), 'description': 'only when the lower wall is of another material or colour'}}, optional=('low',)),
    'gable': maybe({**COVER, 'description': 'the wall under the roof at the ends of the house, when it is of another material or colour than the wall below; null = as the wall'}),
    'plinth_h': num(0, 1.6, 'visible height of the plinth, m'),
    'roof': obj({'shape': one(ROOFS), 'mat': one(ROOF_MATS), 'colour': HEX,
                 'ridge': maybe(one(['along', 'across'], 'along = parallel to the street facade')), 'chimneys': whole(0, 6),
                 'fall': one(SIDES, 'only a shed roof: the side with the low eave'),
                 'peak': num(0.2, 0.8, 'only a gable or a half hip with a ridge out of the middle: its place across the house, 0 = at the street or the left wall, 1 = at the back or the right wall'),
                 'top': num(2.5, 25, 'only when the scanned height is wrong (a tree, an antenna): the ridge above the floor of the house, m'),
                 'chimney': obj({'kind': one(CHIMNEYS, 'pipe = a metal pipe alone, brick_pipe = brick with a metal pipe on top'), 'colour': HEX})}, optional=('fall', 'peak', 'top', 'chimney')),
    'parts': {**many(PART, 4, 'annexes, wings, verandas, garages and lower parts that the photos show'), 'uniqueItems': True},
    'bare': many(one(SIDES), 4, 'sides where the photos show clearly that nothing is built against the house'),
    'frame_colour': HEX, 'nalichnik': YES,
    'features': {**many(obj({'kind': one(FEATURES), 'side': one(SIDES), 'u': UNIT,
                          'w': num(0.8, 8, 'a dormer (from 2 m on its wall stands on the wall of the facade) or a gate: width, m'),
                          'roof': one(['shed', 'gable'], 'only a dormer'),
                          'colour': {**HEX, 'description': 'shutters, gate, stair_door: their paint, sRGB "#rrggbb"'}}, optional=('w', 'roof', 'colour')), 16), 'uniqueItems': True},
    'fence': maybe(FENCE), 'plants': many(PLANT, 16), 'entrances': whole(1, 12, 'street doors of stair halls; 1 for a house'),
}
HOUSE_ANSWER = obj({**HOUSE, 'facades': many(obj(FACADE), 4, 'only the facades that the photos show')})
PHOTO = obj({'file': TEXT, 'date': TEXT, 'pano': TEXT, 'dist': num(0, 400)})
ROOMS = ['kitchen', 'living', 'bed', 'hall', 'bath', 'corridor', 'stair', 'office', 'store', 'shop', 'workshop']
LAYOUT_ROOM = obj({'name': {'type': 'string', 'description': 'Russian name for the HUD'}, 'kind': one(ROOMS),
                   'u0': num(0, 400), 'v0': num(0, 400), 'u1': num(0, 400), 'v1': num(0, 400),
                   'flat': whole(-1, 200, '-1 = common parts, else the number of the flat on this floor'),
                   'section': whole(0, 11, 'number of the entrance, 0 from the left')})
LAYOUT_DOOR = {'type': 'array', 'items': {'type': 'integer'}, 'minItems': 2, 'maxItems': 2,
               'description': 'the two room numbers (positions in `rooms`) that the door joins; -1 = the street'}
HERO_ANSWER = obj({'floors': many(obj({'levels': many(whole(0, 9), 9, 'the storeys with this plan'), 'rooms': many(LAYOUT_ROOM, 120),
                                       'doors': many(LAYOUT_DOOR, 160)}), 4)})
LAYOUT = obj({'floors': many(obj({'level': whole(0, 9), 'rooms': many(LAYOUT_ROOM, 120, least=1), 'doors': many(LAYOUT_DOOR, 160)}), 9, least=1)})
COATING = {'type': 'array', 'items': TEXT, 'minItems': 2, 'maxItems': 2, 'description': 'a material of blender/detail_tex.py and its colour'}
TYPICAL = obj({
    'balconies': many({'type': 'array', 'items': whole(0, 1), 'minItems': 2, 'maxItems': 2}, 12, 'for each section from the left: a stack of balconies at its left | right end of the entrance facade', least=1),
    'rear': many(whole(1, 2), 2, 'the stacks of the rear facade: 1 = the 1-room flat, 2 = the 3-room flat'),
    'ends': {'type': 'array', 'items': whole(0, 1), 'minItems': 2, 'maxItems': 2, 'description': 'a column of windows in the left | right end wall'},
    'stair': obj({'w': num(0.6, 2.4), 'type': one(WINDOWS + ['louvre']), 'flank': maybe(one(['insert', 'relief'])), 'flank_w': num(0.3, 1.2), 'sill': num(0, 1.4, 'over the half landing, m'), 'head': num(0.8, 2.75)},
                 optional=('flank', 'flank_w', 'sill', 'head')),
    'skin': obj({**{k: COATING for k in ('wall', 'end', 'gate', 'paint')}, 'plinth': HEX, 'joint': HEX, 'relief': HEX, 'insert': {'anyOf': [HEX, COATING]}, 'fill': YES,
                 'band': obj({'a0': num(0, 8), 'y0': num(0, 2.8), 'y1': num(0, 2.8), 'back': YES}, optional=('back',))},
                optional=('wall', 'end', 'gate', 'paint', 'plinth', 'joint', 'relief', 'insert', 'fill', 'band')),
    'fins': obj({'mat': COATING, 'dep': num(0.3, 2)}), 'screens': many(HEX, 12, 'the colours of the balcony screens'), 'pvc': num(0, 1, 'the part of the flats with new windows'), 'hoods': num(0, 1),
    'storey': num(2.5, 3.2),
    'entrance': obj({'door': HEX, 'frame': HEX, 'canopy': HEX, 'post': HEX, 'dep': num(0.8, 3), 'posts': YES}, optional=('door', 'frame', 'canopy', 'post', 'dep', 'posts')),
}, optional=('rear', 'ends', 'stair', 'skin', 'fins', 'screens', 'pvc', 'hoods', 'storey', 'entrance'))
SPEC = obj({
    'id': whole(0, 99999), 'addr': maybe(TEXT), 'inferred': {**YES, 'description': 'true: no usable photo, made by rule'},
    'road': maybe({'type': 'integer', 'description': 'id of the road in town.json that the street facade faces'}),
    'street_normal': {'type': 'array', 'items': num(-1, 1), 'minItems': 2, 'maxItems': 2,
                      'description': 'outward normal (x, z) of the street facade in the game frame'},
    'length': num(1, 600, 'length of the street facade (rect), m'), 'width': num(1, 600, 'depth of the house (rect), m'),
    **HOUSE,
    'facades': many(obj({**FACADE, 'inferred': YES}), 4, least=4),
    'photos': many(PHOTO, 12), 'notes': many(TEXT, 20, 'what the code changed against the answer'),
    'bays': many(BAY, 4, 'parts of a facade that stand out with windows and a roof of their own; the windows of `facades` in their width belong to them'),
    'needs_review': YES, 'layout': {**LAYOUT, 'description': 'hero.py: explicit rooms, passes detail_plans.validate'},
    'typical': {**TYPICAL, 'description': 'the typical project of Kalkūnes iela 16 (blender/detail_typical.py); `facades` and `layout` do not count then'},
}, optional=('typical', 'bays', 'needs_review', 'layout', 'gable', 'parts', 'bare'))

ROAD = {
    'surface': maybe(one(SURFACES)), 'width': maybe(num(1.5, 16, 'carriageway, m')), 'wear': maybe(whole(0, 3)),
    'potholes': maybe(whole(0, 3)),
    'ruts': maybe(obj({'depth': num(0.01, 0.12, 'm'), 'gauge': num(1.2, 2.2, 'between the two ruts, m'), 'grass_mid': YES})),
    'puddles': maybe(whole(0, 3)), 'shoulder': maybe(one(SHOULDERS)), 'loose_stone': maybe(whole(0, 3)), 'marking': maybe(one(MARKINGS)),
}
SIDE_FEATURE = {'kind': one(STREET_FEATURES), 'side': one(['left', 'right']), 'd': num(0, 40, 'from the axis of the road, m')}
STREET_ANSWER = obj({'segments': many(obj({
    'n': whole(0, 200, 'number of the point, as in the caption of its photos'), 'road': obj(ROAD), 'manholes': whole(0, 3),
    'features': many(obj({**SIDE_FEATURE, 'ahead': num(-13, 13, 'along the axis from the point, forward positive, m')}), 8)}), 12)})
SEGMENT = obj({'id': {'type': 'integer', 'description': 'id of the road in town.json'},
               's0': num(0, 99999, 'arc length along the road, m'), 's1': num(0, 99999), 'road': obj(ROAD), 'manholes': maybe(whole(0, 3)),
               'features': maybe(many(obj({**SIDE_FEATURE, 's': num(0, 99999)}), 16)), 'photos': many(PHOTO, 4)}, optional=('photos',))

POINT = {'type': 'array', 'items': {'type': 'number'}, 'minItems': 2, 'maxItems': 2}
PX = {'type': 'array', 'items': num(0, 1000), 'minItems': 2, 'maxItems': 2, 'description': '[right, down] in the picture'}
FIELD_ANSWER = obj({'fields': many(obj({
    'ring': many(PX, 24, 'outline inside the red line'), 'kind': one(FIELDS),
    'rows': num(0, 180, 'direction of the rows or of the mowing, degrees clockwise from the top of the picture'),
    'tracks': many(many(PX, 16), 6, 'wheel tracks and foot paths'), 'ditches': many(many(PX, 16), 4),
    'shrubs': many(obj({'at': PX, 'r': num(0.5, 15, 'radius, m')}), 40, 'groups of shrubs and trees'),
    'props': many(obj({'kind': one(PROPS), 'at': PX, 'yaw': num(0, 360, 'clockwise from the top of the picture')}), 14, 'invented'),
    'story': {'type': 'string', 'description': 'one line in Russian'}}), 4)})
RING = many(POINT, 400, least=3)
FIELD = obj({'ring': RING, 'holes': many(RING, 40), 'kind': one(FIELDS),
             'rows_deg': num(0, 180, 'direction of the rows from +x toward +z'),
             'tracks': many(many(POINT, 40, least=2), 20), 'ditches': many(many(POINT, 40, least=2), 20),
             'shrubs': many({'type': 'array', 'items': {'type': 'number'}, 'minItems': 3, 'maxItems': 3}, 60),
             'props': many(obj({'kind': one(PROPS), 'x': {'type': 'number'}, 'z': {'type': 'number'},
                                'yaw': num(-7, 7, 'rotation.y, rad')}), 20),
             'story': {'type': 'string', 'minLength': 8}, 'inferred': YES})
STREET = obj({'tile': many(whole(0, 99), 2, least=2), 'segments': many(SEGMENT, 400), 'fields': many(FIELD, 40)})

# ---- the yard of a plot (plots.json), its borders and its greenery (greenery/<i>_<j>.json)
TREE_KINDS = ['apple', 'birch', 'spruce', 'thuja', 'pine', 'linden', 'maple', 'willow', 'rowan', 'broadleaf']
BUSH_KINDS = ['lilac', 'currant', 'shrub', 'conifer', 'flowers', 'vine']
YARD_FENCES = FENCES + ['wire', 'rail', 'wall', 'hedge', 'none']
AREAS = ['vegetables', 'flowerbed', 'lawn', 'gravel', 'concrete', 'dirt', 'orchard', 'tall_grass']
YARD_LINES = ['path_dirt', 'path_slabs', 'path_concrete', 'drive_gravel', 'drive_concrete', 'drive_dirt']
YARD_THINGS = ['greenhouse', 'cold_frame', 'shed_small', 'outhouse', 'well', 'woodpile', 'compost', 'barrel', 'dog_house', 'bench', 'table', 'swing', 'clothes_line',
               'sandpit', 'car_lada', 'car_old', 'trailer', 'boat', 'tractor', 'concrete_rings', 'brick_pile', 'timber_pile', 'gas_tank', 'antenna_mast', 'arbour', 'carport',
               'cellar', 'beehive', 'rabbit_hutch', 'scrap', 'bath_tub', 'grill', 'flower_tyre', 'bird_house']
BORDER = obj({'id': whole(0, 99999, 'number of the border'), 'type': one(YARD_FENCES), 'h': num(0, 2.6, 'height, m'), 'colour': HEX,
              'gate': maybe(UNIT), 'wicket': maybe(UNIT), 'gap': maybe(many(UNIT, 2, 'from, to: here the fence is missing', least=2)), 'inferred': YES})
YARD = obj({
    'plot': TEXT, 'fences': many(BORDER, 60),
    'areas': many(obj({'kind': one(AREAS), 'ring': many(POINT, 24, least=3)}), 16),
    'lines': many(obj({'kind': one(YARD_LINES), 'pts': many(POINT, 16, least=2), 'w': num(0.4, 5, 'width, m')}), 12),
    'things': many(obj({'kind': one(YARD_THINGS), 'x': {'type': 'number'}, 'z': {'type': 'number'}, 'yaw': num(-7, 7, 'rotation.y, rad'),
                        'l': num(0.2, 20, 'length along its own x, m'), 'w': num(0.2, 12, 'm'), 'colour': maybe(HEX), 'inferred': YES}), 40),
    'trees': many(obj({'x': {'type': 'number'}, 'z': {'type': 'number'}, 'h': num(0.3, 45), 'r': num(0.2, 8), 'kind': one(TREE_KINDS + BUSH_KINDS)}), 200),
    'hedges': many(obj({'line': many(POINT, 8, least=2), 'h': num(0.4, 4), 'w': num(0.3, 3), 'kind': one(['hedge', 'lilac', 'thuja'])}), 12),
    'drop': many(many({'type': 'number'}, 2, least=2), 60, 'points of greenery/ that are no plants (a wire, a roof, a car)'),
    'photos': many(TEXT, 24), 'inferred': YES})

YARD_ANSWER = obj({
    'borders': many(obj({'n': whole(0, 99999, 'number of the line on the numbered picture'), 'seen': {**YES, 'description': 'a photo or the picture shows it; false = your judgement by the neighbours'},
                         'type': one(YARD_FENCES), 'h': num(0, 2.6, 'height, m'), 'colour': HEX, 'gate': maybe(PX), 'wicket': maybe(PX), 'gap': maybe(many(PX, 2, 'the two ends of the part without a fence'))}), 60),
    'areas': many(obj({'kind': one(AREAS), 'ring': many(PX, 16)}), 30),
    'lines': many(obj({'kind': one(YARD_LINES), 'pts': many(PX, 12), 'w': num(0.4, 5, 'm')}), 24),
    'things': many(obj({'kind': one(YARD_THINGS), 'at': PX, 'axis': maybe({**PX, 'description': 'a second point on its long axis'}), 'l': num(0.2, 20, 'length along the axis, m'), 'w': num(0.2, 12, 'width, m'),
                        'colour': maybe(HEX), 'seen': YES}), 80),
    'plants': many(obj({'n': whole(0, 9999, 'number of the circle'), 'kind': one(TREE_KINDS + BUSH_KINDS + ['no_plant'])}), 400),
    'more_plants': many(obj({'at': PX, 'h': num(0.3, 25), 'r': num(0.2, 7, 'radius of the crown, m'), 'kind': one(TREE_KINDS + BUSH_KINDS)}), 60, 'plants without a circle'),
    'hedges': many(obj({'pts': many(PX, 6), 'h': num(0.4, 4), 'w': num(0.3, 3), 'kind': one(['hedge', 'lilac', 'thuja'])}), 12)})

# ---- the roads of a tile (roads.py): one map without overlaps
ROAD_SURFACES = SURFACES + ['paver', 'paver_red', 'grass', 'flowerbed']
ROAD_AREAS = ['carriage', 'sidewalk', 'path', 'parking', 'island', 'driveway']
ROAD_EDGES = ['curb', 'curb_low', 'flush', 'ragged', 'slab']
ROAD_MARKS = ['centre_dash', 'centre_solid', 'edge', 'lane', 'zebra', 'stop_line', 'give_way', 'arrow', 'bus', 'parking']
ROAD_THINGS = ['lamp', 'pole', 'sign', 'signal', 'barrier', 'guardrail', 'railing', 'bollard', 'bus_shelter', 'bin', 'bench', 'manhole', 'drain', 'hydrant', 'cabinet', 'advert']
ROAD_SOURCES = ['lidar', 'cadastre', 'ortho', 'osm', 'photo', 'rule']
FROM = one(ROAD_SOURCES, 'the best evidence for it')
FILES = many(TEXT, 8, 'names of the photos that were used')
XZ = {'type': 'array', 'items': {'type': 'number'}, 'minItems': 2, 'maxItems': 2}
AXIS = many(XZ, 2000, 'the driving axis, m', least=2)
ROAD_AREA = obj({
    'id': TEXT, 'road': maybe({'type': 'integer', 'description': 'id of the road in town.json'}), 'kind': one(ROAD_AREAS), 'surface': one(ROAD_SURFACES),
    'ring': many(XZ, 6000, 'outline, the last point is not the first one', least=3), 'holes': many(many(XZ, 3000, least=3), 60), 'wear': whole(0, 3),
    'source': FROM, 'colour': HEX, 'h': num(0, 0.4, 'only an island: how far it stands above the road, m'), 'level': whole(-1, 2, 'a bridge 1, a tunnel -1; areas of one level never overlap'),
    'axis': AXIS, 'axes': many(AXIS, 40, 'only a junction: the axes of its arms'), 'width': num(0.3, 40, 'm'), 'photos': FILES},
    optional=('colour', 'h', 'level', 'axis', 'axes', 'width', 'photos'))
ROAD_EDGE = obj({'a': TEXT, 'b': maybe(TEXT), 'kind': one(ROAD_EDGES), 'h': num(0, 0.4, 'height of the side b above the side a, m'), 'pts': many(XZ, 6000, least=2)})
ROAD_MARK = obj({'kind': one(ROAD_MARKS), 'pts': many(XZ, 2000, least=2), 'ring': many(XZ, 60, 'zebra: 4 points, the first side along the driving direction', least=3),
                 'w': num(0.05, 1.5, 'width of a line, m'), 'wear': whole(0, 3), 'source': FROM, 'arrow': one(['straight', 'left', 'right', 'straight_left', 'straight_right'])}, optional=('pts', 'ring', 'w', 'arrow'))
YAW = num(0, 360, 'where the face or the arm points to: 0 = +z, 90 = +x')
ROAD_THING = obj({
    'id': TEXT, 'kind': one(ROAD_THINGS), 'x': {'type': 'number'}, 'z': {'type': 'number'}, 'yaw': YAW, 'h': num(0, 40, 'm'), 'source': FROM, 'photos': FILES,
    'post': one(['concrete', 'steel', 'wood', 'lamp', 'signal']), 'arms': whole(0, 4), 'reach': num(0, 4, 'length of the arm, m'), 'head': one(['led', 'sodium', 'none']), 'lit': YES,
    'wires': many(TEXT, 12, 'ids of the poles that a wire goes to'), 'code': {'type': 'string', 'pattern': '^[0-9]{3}[a-z]?$', 'description': 'number of the sign in the Latvian road traffic rules'},
    'dir': one(['l', 'r'], 'only a plate with an arrow or stripes (906): the way that it points to'),
    'text': TEXT, 'second': {'type': 'string', 'description': 'a second plate below'}, 'heads': whole(1, 4), 'arm': num(0, 8, 'm'), 'pts': many(XZ, 2000, 'a guardrail or a railing', least=2),
    'colour': HEX, 'name': TEXT, 'l': num(0.2, 12, 'm'), 'w': num(0.1, 6, 'm')},
    optional=('photos', 'post', 'arms', 'reach', 'head', 'lit', 'wires', 'code', 'dir', 'text', 'second', 'heads', 'arm', 'pts', 'colour', 'name', 'l', 'w'))
ROAD_QUALITY = obj({
    'id': TEXT, 'at': XZ, 'road': {'type': 'integer'}, 's0': num(0, 99999, 'arc length along the road, m'), 's1': num(0, 99999), 'measured': YES, 'photo': YES, 'why': TEXT, 'photos': FILES,
    'surface': one(SURFACES), **{k: ROAD[k]['anyOf'][0] for k in ('wear', 'potholes', 'ruts', 'puddles', 'shoulder', 'loose_stone')},
    'verges': many(one(SHOULDERS), 2, 'beside the asphalt, left and right of the direction of the road; `shoulder` is their common word, else grass', least=2)},
    optional=('verges', 'id', 'at', 'road', 's0', 's1', 'why', 'photos', 'surface', 'wear', 'potholes', 'ruts', 'puddles', 'shoulder', 'loose_stone'))
SIDEWALK = maybe(one(['none', 'asphalt', 'paver', 'gravel', 'dirt']))
ROADS_PHOTO = obj({
    'tile': many(whole(0, 99), 2, least=2),
    'segments': many(obj({'id': {'type': 'integer', 'description': 'id of the road in town.json'}, 's0': num(0, 99999), 's1': num(0, 99999), 'road': obj(ROAD),
                          'centre': maybe(one(['none', 'dashed', 'solid'], 'the painted line in the middle')), 'edges': maybe(one(['none', 'left', 'right', 'both'], 'the painted lines at the edges')),
                          'curb': maybe(one(['high', 'low', 'none'])), 'rail': maybe(one(['none', 'left', 'right', 'both'])), 'left': SIDEWALK, 'right': SIDEWALK, 'photos': many(PHOTO, 4)},
                         optional=('centre', 'edges')), 900),
    'junctions': many(obj({'id': TEXT, 'at': XZ, 'marks': many(TEXT, 7), 'photos': FILES}), 200),
    'things': many(ROAD_THING, 900), 'drop': many(XZ, 900, 'places of the scan where the photo shows a tree or nothing')})
ROADS = obj({'tile': many(whole(0, 99), 2, least=2), 'areas': many(ROAD_AREA, 900), 'edges': many(ROAD_EDGE, 6000), 'marks': many(ROAD_MARK, 900),
             'things': many(ROAD_THING, 1500), 'quality': many(ROAD_QUALITY, 900)})

AREA = obj({'tile': many(whole(0, 99), 2, least=2), 'area': num(1, 70000), 'ring': RING, 'holes': many(RING, 40)})
BLOCK = obj({'id': {'type': 'string', 'pattern': '^z[1-6]-[hfr][0-9]{2,3}$'}, 'zone': whole(1, 6), 'kind': one(['houses', 'fields', 'roads']),
             'tiles': many(many(whole(0, 99), 2, least=2), 40, least=1), 'houses': many(whole(0, 99999), 25),
             'fields': many(AREA, 60), 'status': one(['todo', 'done']), 'pr': maybe({'type': 'integer'}), 'cost': num(0, 12)})
ROAD_BLOCKS = obj({'blocks': many(BLOCK, 400)})
BLOCKS = obj({'zones': many(obj({'n': whole(1, 6), 'name': TEXT, 'houses': whole(0, 9999), 'flats': whole(0, 999),
                                 'blocks': whole(0, 999), 'fields': whole(0, 9999), 'field_ha': num(0, 2000)}), 6, least=6),
              'blocks': many(BLOCK, 900), 'rest': {'type': 'object', 'description': 'dwellings in no zone of the owner or with no road near: reason -> ids',
                                                  'additionalProperties': many(whole(0, 99999), 9999)}})

DEFECTS = ['roof_shape', 'storeys', 'windows', 'door', 'wall_material', 'wall_colour', 'roof_colour', 'chimney', 'porch_or_annex', 'fence', 'trim', 'missing_part', 'extra_part', 'model_error']
REVIEW_ANSWER = obj({
    'score': whole(0, 10, '10 = the same house, 7 = a neighbour would recognise it'),
    'defects': many(obj({'what': one(DEFECTS), 'where': {'type': 'string', 'description': 'side and place on the house, in Russian, short'},
                         'photo': {'type': 'string', 'description': 'what the photo shows there, in Russian, short'},
                         'render': {'type': 'string', 'description': 'what the render shows there, in Russian, short'},
                         'weight': one(['blocker', 'visible', 'minor'], 'blocker = another house or a broken model; visible = a player who knows the street sees it from the road; minor = only side by side'),
                         'fixes': many(obj({'op': one(['replace', 'add', 'remove']), 'path': {'type': 'string', 'description': 'JSON pointer into the spec, as /wall/colour'},
                                            'value': {'type': 'string', 'description': 'the new value as JSON text; "null" for remove'}}), 8, 'changes of the spec that cure this defect; empty when the spec cannot say it')}), 10)})
PROP_ANSWER = obj({'code': {'type': 'string', 'description': 'Python source of `def build(g, k):`'}})

DROP = {'uniqueItems', 'minimum', 'maximum', 'minItems', 'maxItems', 'pattern', 'minLength'}


def for_api(s):
    """The schema without the keywords that structured outputs refuse."""
    if isinstance(s, list):
        return [for_api(v) for v in s]
    if not isinstance(s, dict):
        return s
    return {k: ({n: for_api(p) for n, p in v.items()} if k == 'properties' else for_api(v)) for k, v in s.items() if k not in DROP}


UNIONS, OPTIONS = 16, 24                    # what the API takes in one schema: values of more than one type, properties that may be missing


def load(s):
    """(values of more than one type, properties that may be missing) of a schema."""
    if isinstance(s, list):
        rows = [load(v) for v in s]
    elif isinstance(s, dict):
        rows = [load(v) for v in s.values()]
        rows.append((int('anyOf' in s or isinstance(s.get('type'), list)), len(s['properties']) - len(s.get('required', [])) if isinstance(s.get('properties'), dict) else 0))
    else:
        return 0, 0
    return sum(a for a, _ in rows), sum(b for _, b in rows)


def clamp(value, s):
    """The answer with its numbers inside the ranges and its lists cut: the API does not enforce them."""
    if 'anyOf' in s:
        return None if value is None else clamp(value, s['anyOf'][0])
    t = s.get('type')
    if t == 'object':
        return {k: clamp(v, s['properties'][k]) for k, v in value.items()}
    if t == 'array':
        return [clamp(v, s['items']) for v in value[:s.get('maxItems')]]
    if t in ('number', 'integer') and 'minimum' in s:
        value = min(s['maximum'], max(s['minimum'], value))
        return int(round(value)) if t == 'integer' else value
    if s is HEX or s.get('pattern') == HEX['pattern']:
        digits = ''.join(c for c in value.lower() if c in '0123456789abcdef')       # "#5a5card": one slip must not lose the paid block
        return '#' + (digits[:6] if len(digits) >= 6 else (digits + '888888')[:6])
    if len(value) < s.get('minLength', 0) if isinstance(value, str) else False:
        return value.ljust(s['minLength'], '.')
    return copy.copy(value)


def errors(value, s):
    import jsonschema
    v = jsonschema.Draft202012Validator(s)
    return [f'{"/".join(str(p) for p in e.absolute_path)}: {e.message[:200]}' for e in v.iter_errors(value)]


def schema_of(path):
    if os.path.basename(path) == 'blocks.json':
        return BLOCKS
    if os.path.basename(path) == 'road_blocks.json':
        return ROAD_BLOCKS
    return {'spec': SPEC, 'street': STREET, 'yards': YARD, 'roads': ROADS, 'roads_photo': ROADS_PHOTO}[os.path.basename(os.path.dirname(os.path.abspath(path)))]


def main():
    files = sys.argv[1:] or sorted(glob.glob(os.path.join(DETAIL, '*blocks.json')) + glob.glob(os.path.join(DETAIL, 'spec', '*.json'))
                                   + glob.glob(os.path.join(DETAIL, 'street', '*.json')) + glob.glob(os.path.join(DETAIL, 'yards', '*.json')) + glob.glob(os.path.join(DETAIL, 'roads*', '*.json')))
    bad = 0
    for f in files:
        for e in errors(json.load(open(f, encoding='utf-8')), schema_of(f)):
            bad += 1
            print(f'{os.path.relpath(f, ROOT)}: {e}')
    print(f'{len(files)} files, {bad} errors')
    sys.exit(bad > 0)


if __name__ == '__main__':
    main()
