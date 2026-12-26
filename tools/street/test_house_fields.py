"""The parts, gables and ridges of a house: what a photo says stays, what the scan sees better wins. No request leaves."""
import copy
import json
import os
import sys
import types
import unittest

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import review, scan_roof, schema, survey  # noqa: E402

FACADE = {'win': [], 'door': None, 'balcony': [], 'inferred': True}
SPEC = {'id': 1, 'addr': None, 'inferred': False, 'road': 1, 'street_normal': [0, 1], 'length': 10, 'width': 8, 'visible': True, 'confidence': 1,
        'kind': 'house', 'storeys': 1, 'attic': True, 'wall': {'mat': 'silicate', 'colour': '#c9c5ba', 'colour2': None, 'wear': 1}, 'plinth_h': 0.4,
        'roof': {'shape': 'gable', 'mat': 'slate', 'colour': '#83847f', 'ridge': 'along', 'chimneys': 1}, 'frame_colour': '#e8e6df', 'nalichnik': False,
        'features': [], 'fence': None, 'plants': [], 'entrances': 1, 'facades': [{**FACADE, 'side': s} for s in schema.SIDES], 'photos': [], 'notes': []}
PART = {'side': 'left', 'u': 0.5, 'w': 4, 'd': 2.5, 'h': 2.3, 'inside': False, 'open': False, 'roof': {'shape': 'shed', 'ridge': 'along'},
        'wall': None, 'face': 'out', 'win': [], 'door': None}
ATTIC = {'u': 0.5, 'floor': 1, 'w': 0.9, 'h': 1.0, 'sill': 0.8, 'type': 'attic'}


def fix(op, path, value=None):
    return {'op': op, 'path': path, 'value': json.dumps(value)}


class Fields(unittest.TestCase):
    def test_a_correction_adds_what_an_old_spec_does_not_have(self):
        self.assertEqual(schema.errors(SPEC, schema.SPEC), [])
        q, bad = review.patch(SPEC, [fix('add', '/parts/-', PART), fix('add', '/gable', {'mat': 'boards_v', 'colour': '#7a4a35'}), fix('add', '/bare/-', 'right'),
                                     fix('replace', '/facades/0/door'), fix('add', '/parts/-', {**PART, 'side': 'up'}), fix('add', '/parts/-', PART)])      # the last one is there already
        self.assertEqual((len(bad), len(q['parts']), q['bare'], q['gable']['mat']), (2, 1, ['right'], 'boards_v'))
        self.assertFalse(q['facades'][0]['inferred'])               # seen without a door: no plan may put one there

    def test_the_scan_turns_the_ridge_but_not_against_an_attic_window_of_a_photo(self):
        h = types.SimpleNamespace(L=10, W=8, bid=1, roof=dict(ridge='across', peak=0.3, top=6, eaves=(3, 3), error=0.05, rise=1.8, other=0))
        s = {**copy.deepcopy(SPEC), 'parts': []}
        s['facades'][1]['win'] = [dict(ATTIC)]
        seen = copy.deepcopy(s)
        seen['facades'][1]['inferred'] = False
        survey.scan_ridge(h, s, [])
        self.assertEqual((s['roof']['ridge'], s['roof']['peak'], [len(f['win']) for f in s['facades']]), ('across', 0.3, [1, 0, 0, 1]))
        survey.scan_ridge(h, seen, [])
        self.assertEqual(seen['roof'], SPEC['roof'])
        h.roof['rise'] = 3                                          # a strong scan: the window was seen in the end wall, at an angle
        survey.scan_ridge(h, seen, [])
        self.assertEqual((seen['roof']['ridge'], [len(f['win']) for f in seen['facades']]), ('across', [1, 0, 0, 1]))

    def test_a_tent_out_of_the_middle(self):
        x = np.linspace(0, 1, 25)
        e, peak, top, a, b = scan_roof.Scan.tent(np.where(x < 0.3, 3 + 10 * x, 6 - 2 * (x - 0.3)))
        self.assertLess(e, 0.05)
        self.assertAlmostEqual(peak, 0.3, delta=0.03)
        self.assertAlmostEqual(top, 6, delta=0.1)


if __name__ == '__main__':
    unittest.main()
