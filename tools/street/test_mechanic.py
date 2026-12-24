"""The mechanic: what the queue of the machine says must not look like a fault of the model."""
import os, subprocess, sys, unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mechanic  # noqa: E402


def answers(*rows):
    return mock.patch.object(mechanic.subprocess, 'run', side_effect=[subprocess.CompletedProcess([], c, t, '') for c, t in rows])


class Check(unittest.TestCase):
    def test_waits_in_the_queue(self):
        with answers((75, 'QUEUED heavy, place 1'), (75, 'QUEUED heavy, place 1'), (0, 'check_detail: 0 faults\n')) as run:
            self.assertEqual(mechanic.check('1,2')[0], True)
            self.assertEqual(run.call_count, 3)

    def test_no_place_is_not_a_fault(self):
        for code in (69, 73):
            with answers((code, 'No heavy in 60 min')), self.assertRaises(mechanic.Busy):
                mechanic.check('1,2')
        with answers(*[(75, 'QUEUED')] * 14), self.assertRaises(mechanic.Busy):
            mechanic.check('1,2')

    def test_a_real_fault_stays_one(self):
        with answers((1, 'gaps: 1\n    house 7: a gap\ncheck_detail: 1 faults\n')):
            ok, text = mechanic.check('1,2')
        self.assertFalse(ok)
        self.assertIn('house 7: a gap', text)


if __name__ == '__main__':
    unittest.main()
