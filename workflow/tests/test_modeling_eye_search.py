import unittest

import numpy as np

from scripts import head_eye_search as search


class EyeSearchTests(unittest.TestCase):
    def test_front_loss_outweighs_equal_oblique_loss(self):
        base = np.ones(16)
        front = base.copy()
        front[0] -= 0.01
        side = base.copy()
        side[4] -= 0.01
        self.assertGreater(search.cost(front, base), search.cost(side, base))
        self.assertEqual(search.cost(base, base), 0)
        self.assertTrue(np.isinf(search.cost(None, base)))

    def test_opposed_changes_are_not_canceled(self):
        base = np.ones(16)
        row = base.copy()
        row[-2:] += [0.25, -0.25]
        self.assertGreater(search.cost(row, base), 0)

    def test_lower_rotation_and_first_tip_stay_fixed(self):
        c = search.expand(np.ones(30))
        np.testing.assert_array_equal(c[5:10], 0)
        np.testing.assert_array_equal(c[15:20], 0)
        np.testing.assert_array_equal(c[24::6], 0)
        self.assertEqual(c.shape, (42,))

    def test_full_check_rejects_regression_and_empty_change(self):
        base = np.ones(16)
        row = base.copy()
        self.assertFalse(search.dominates(row, base))
        row[-1] -= 0.3
        self.assertTrue(search.dominates(row, base))
        row[0] -= 0.001
        self.assertFalse(search.dominates(row, base))
        row[0] = np.nan
        self.assertFalse(search.dominates(row, base))
