"""Recipes for the separate local siege pack. Importable without Blender for checks."""
from .performances import perform
from .shape import Details

# A source rig fixes the proportions, movement contracts and existing wall /
# vehicle clips. A source outfit supplies the MakeHuman body and clothing.
ROLES = {
    'sprinter': ('thin', 'thin_jaw'),
    'jumper': ('thin', 'thin_ribs'),
    'frog': ('thin', 'thin_lurker'),
    'vomit': ('fat', 'fat_shirt'),
    'gas': ('fat', 'fat_bare'),
    'sharkhead': ('thin', 'thin_jaw'),
    'chainsawhead': ('avg', 'avg_worker'),
    'pinhead': ('brute', 'brute'),
    'succubus': ('fem', 'fem_sport'),
    'incubus': ('avg', 'avg_jacket'),
    'witch': ('fem', 'fem_scream'),
}


def layout(role):
    from copy import deepcopy
    from .. import looks, sculpt
    from . import beasts, carriers, chain, fiends, iron, jaws

    source, outfit = ROLES[role]
    recipe = deepcopy(looks.LOOKS[outfit])
    assert recipe['rig'] == source
    recipe.update(id=role, kinds=[role], seed=1103 + 53 * list(ROLES).index(role))
    paint = recipe['paint']
    cloth = paint.get('cloth', {})
    budget = recipe['budget']
    pose = recipe.pop('posture', None)
    body = recipe['wound']
    if role == 'sprinter':
        body, finish = carriers.sprinter_body, carriers.sprinter
        recipe.update(age=.49, skin='young_caucasian_male',
                      targets={**looks.GAUNT, 'nose/nose-hump-incr': .66, 'nose/nose-width2-incr': .54,
                               'chin/chin-prominent-incr': .43, 'head/head-square': .52,
                               'eyebrows/eyebrows-angle-down': .7, 'asym/asym-jaw-1-l': .58})
        pose = (1.80, .052, 6, 9)
        paint.update(tone='grey', sores=.31, hair=dict(colour=(.14, .093, .06), rough=.82))
        cloth.update(top=(.7, .31, .073), legs=(.128, .15, .175), contrast=.73, grime=.86, safety=True)
        budget.update(body=6920, cloth=3470, shoes=860, locks=1220, teeth=740)
    elif role == 'jumper':
        finish = carriers.jumper
        pose = (1.78, .049, -6, -8)
        paint.update(tone='yellow', veins=.93, dirt=.82)
        cloth.update(top=(.275, .134, .092), legs=(.24, .216, .185))
        budget.update(body=7460, cloth=1650, locks=720, bone=850, teeth=510)
    elif role == 'frog':
        finish = beasts.frog
        recipe['secondary'] = jaws.coordinates
        pose = (1.78, .056, 1, 0)
        paint.update(tone='green', luminous=['iris'], dirt=.83, sores=.71, stubble=False)
        cloth.update(legs=(.164, .194, .074), mud=.78)
        budget.update(body=6960, cloth=1180, frogskin=2620, pale=125, pale_jaw=660)
    elif role == 'vomit':
        body, finish = carriers.vomit_body, carriers.vomit
        pose = (1.78, .029, 4, -5)
        paint.update(tone='yellow', sockets=.99)
        cloth.pop('bands')
        cloth.update(top=(.74, .706, .43), legs=(.233, .189, .13), grime=.94, acid=True)
        budget.update(body=5610, cloth=3110, locks=1010, shoes=750, teeth=750, wattle=730, mucus=700)
    elif role == 'gas':
        finish = carriers.gas
        pose = (1.76, .036, -6, -3)
        paint.update(tone='green', sores=.85, peel=.47)
        cloth.update(legs=(.215, .264, .28))
        budget.update(body=6650, cloth=1810, teeth=180, locks=350, flesh=450, frogskin=960)
    elif role == 'sharkhead':
        finish = beasts.sharkhead
        recipe['secondary'] = jaws.coordinates
        pose = (1.80, .049, -7, 0)
        paint.update(tone='drowned', dirt=.77)
        cloth.update(top=(.137, .202, .266), legs=(.129, .16, .225))
        budget.update(body=5830, cloth=2890, shoes=790, sharkskin=1550)
    elif role == 'chainsawhead':
        finish = iron.chainsawhead
        recipe["secondary"] = chain.coordinates
        pose = (1.80, .046, -9, 0)
        paint.update(tone='purple', dirt=.91, luminous=['coal'])
        cloth.update(top=(.405, .138, .076), legs=(.179, .173, .158))
        budget.update(body=4900, cloth=3600, shoes=730, iron=1020, steel=490, steel_cutter=780)
    elif role == 'pinhead':
        finish = iron.pinhead
        shafts = ('iron_pin', 'steel_pin')
        recipe['silhouette'] = (shafts + ('bronze_cap', 'iron_cap'), shafts)
        paint.update(tone='yellow')
        cloth.update(top=(.132, .19, .228), legs=(.278, .242, .171))
        budget.update(body=6220, cloth=1780, teeth=440, locks=430, bone=1380)
    elif role in ('succubus', 'incubus'):
        body, finish = fiends.fiend_body, fiends.fiend
        slender = role == 'succubus'
        pose = (1.72, .015, 4, 5) if slender else (1.79, .012, -5, -4)
        wings = ('membrane',) if slender else ('shade',)
        recipe['silhouette'] = (wings + ('horn_tine',), wings)
        paint.update(tone='purple' if slender else 'grey', veins=.84, sores=.57,
                     eyes=dict(colour=(.87, .35, .083), fog=.32), sockets=.95,
                     hair=dict(colour=(.089, .061, .055) if slender else (.21, .193, .162), rough=.84))
        cloth.update(top=(.29, .062, .10) if slender else (.175, .13, .142), legs=(.14, .119, .124))
        budget.update(body=5060, cloth=3040, shoes=750, teeth=619, locks=1400 if slender else 950, tongue=149)
    elif role == 'witch':
        finish = fiends.witch
        recipe['silhouette'] = (('bracken_tip',), ('bracken_tip',))
        pose = (1.70, .062, -9, 5)
        paint.update(tone='drowned', hair=dict(colour=(.245, .218, .171), rough=.73))
        paint['gown'].update(colour=(.184, .298, .213), grime=.86, mud=.69, damp=.89)
        budget.update(body=5460, gown=2270, locks=1760, teeth=710, verdigris=270)
    else:
        raise ValueError(role)

    def shape(st):
        body(st)
        if pose:
            sculpt.posture(st, *pose)
        detail = Details(st)
        finish(detail)
        detail.finish()

    recipe['wound'] = shape
    return recipe
