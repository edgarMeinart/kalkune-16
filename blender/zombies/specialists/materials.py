"""Surface finishes for the extra geometry, baked into the same four maps as the body."""
import numpy as np

from .. import noise as N, paint


# Shaded and exposed colours in sRGB, roughness and height variation in mm.
FINISH = {
    'bronze': ('36210f', 'c98e43', .38, .36),
    'soot': ('070605', '25222a', .86, .51),
    'lens': ('060909', '385238', .13, .12),
    'iron': ('252628', 'aaa69b', .42, .49),
    'steel': ('494a4d', 'ddd5ba', .27, .16),
    'tar': ('111016', '544d44', .67, .34),
    'ochre': ('77380b', 'efaa29', .46, .22),
    'reflector': ('b3a873', 'eae89f', .38, .13),
    'enamel': ('724529', 'ffedbc', .33, .29),
    'horn': ('22131a', 'd4a875', .52, .85),
    'wattle': ('421a22', 'af6550', .39, .60),
    'mucus': ('687227', 'd9d766', .15, .41),
    'bracken': ('192317', '96a44f', .83, .67),
    'bark': ('241911', '967551', .78, 1.03),
    'frogskin': ('121819', '58613a', .37, .82),
    'pale': ('3c332a', 'ad985e', .46, .53),
    'sharkskin': ('101a23', '506474', .31, .45),
    'belly': ('837c69', 'ded3bb', .47, .24),
    'pupil': ('030305', '191416', .095, .03),
    'iris': ('5d2706', 'dc9939', .19, .16),
    'coal': ('440e09', 'ff6524', .22, .09),
    'gum': ('330d14', 'a1434b', .27, .42),
    'shade': ('190f16', '571b23', .31, .12),
    'membrane': ('2c111b', 'a73940', .52, .28),
    'leather': ('231923', '794137', .65, .49),
    'reed': ('433923', 'b7ad66', .62, .52),
    'verdigris': ('194044', '6aaf91', .46, .34),
}


def srgb(code):
    return np.frombuffer(bytes.fromhex(code), np.uint8).astype(np.float32) / 255


def detail(t, name):
    key = name.split('_')[0]
    dark, light, rough, mm = FINISH[key]
    p = t.p
    x, y, z = p.T
    bloom = N.fbm(p, 14, t.seed, 4)
    pit = N.fbm(p, 126, t.seed + 8, 3)
    mix = .54 + .25 * bloom + .22 * pit
    relief = .26 * bloom + .72 * pit
    if key in ('iron', 'steel', 'bronze', 'tar', 'ochre'):
        grain = N.fbm(p, (35, 29, 490), t.seed + 3, 3)
        mix += .23 * grain
        relief += .267 * grain
    elif key in ('horn', 'enamel', 'bark', 'reed'):
        flutes = N.fbm(p, (205, 190, 18), t.seed + 4, 3)
        band = np.sin(z * 320 + .5 * flutes + 4 * bloom)
        mix += .22 * flutes + .09 * band
        relief += .83 * flutes + .39 * band
    elif key in ('frogskin', 'pale', 'mucus', 'bracken'):
        spots = N.step(.17, .39, N.fbm(p, 47, t.seed + 7, 3) + .15 * pit)
        mix += .38 * spots - .17 * N.step(0., .35, bloom)
        relief += .98 * spots
    elif key == 'membrane':
        branch = np.abs(N.fbm(p, (37, 27, 16), t.seed + 2, 4))
        veins = N.step(.108, .016, branch)
        mix += .18 * np.sin(x * 27 + z * 48 + 1.5 * bloom) - .34 * veins
        relief += 1.33 * veins
    elif key in ('iris', 'coal'):
        mix += .23
    t.c = N.mix(srgb(dark), srgb(light), np.clip(mix, 0, 1))
    t.r[:] = rough + .09 * pit
    t.h += mm * .001 * relief
    if key in ('frogskin', 'pale', 'iris'):
        # Pebbled skin with dark pigment concentrated at the pores.
        near, far, seed = N.cells(p, 103 if key != 'iris' else 283, t.seed + 11)
        pore = N.step(.17, .029, far - near)
        t.h += .00061 * N.step(.56, .075, near)
        t.mix(srgb('15151a'), .39 * pore + .19 * seed)
        if key == 'frogskin':
            islands = N.fbm(p, 37, t.seed + 9, 3)
            t.mix(srgb('171713'), N.step(.28, .48, islands) * .79)
            t.mix(srgb('9e9561'), N.step(.55, .28, np.abs(islands + .45)) * .16)
            t.r -= .069
    if name == 'horn_tine':
        # Weathered growth rings, with dark pigment in the troughs.
        growth = np.sin(486 * z + 232 * y + 149 * np.abs(x) + 1.8 * bloom)
        band = N.step(-.29, .9, growth)
        t.mix(srgb('241917'), .35 + .47 * band)
        t.h += .0013 * band
    if key == 'wattle':
        vein = N.step(.063, .008, np.abs(N.fbm(p, (21, 21, 12), t.seed + 22, 3)))
        t.mix(srgb('3d211b'), .66 * vein)
        t.h += .00086 * vein
        t.r -= .096
    if key == 'sharkskin':
        # A few healing shallow scars, broken up by the pitted skin.
        scars = N.step(.04, .009, np.abs(N.fbm(p, (21, 12, 4), t.seed + 22, 3)))
        healed = scars * N.step(.11, .38, bloom)
        t.mix(srgb('be9489'), .81 * healed)
        t.h -= .00094 * healed
        t.mix(srgb('122031'), .4 * N.step(.33, .06, pit))
    if key in ('iron', 'ochre', 'steel'):
        wear = N.step(.16, .63, -.65 * bloom + .42 * pit + (1 - t.ao) * .67)
        t.mix(srgb('76381c' if key != 'ochre' else '3b302b'), wear * (.83 if key != 'steel' else .43))
        t.r += .29 * wear


def register():
    paint.PAINT['detail'] = detail
