import unittest

import numpy as np

from workflow.domains.modeling_studio import lip_profile as lips


class LipProfileTests(unittest.TestCase):
    def test_invalid_settings(self):
        for raw in [
            None,
            {},
            {"depth": 1},
            *({"upperDepthMm": x} for x in [True, "1", float("nan"), -1.01, 2]),
        ]:
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                lips.Profile.parse(raw)

    def test_independent_lips_and_locked_contact(self):
        grid, rows, _ = lips.profile_grid()
        points = np.zeros((grid.max() + 1, 3))
        for name, sign in [("upperDepthMm", -1), ("lowerDepthMm", 1)]:
            result = lips.shape(points, lips.Profile.parse({name: 1}))
            active = grid[rows[:, 0] * sign > 1]
            self.assertTrue((result[active, 2] > 0).all())
            np.testing.assert_array_equal(result[active], result[active[:, ::-1]])
            result[active, 2] = 0
            np.testing.assert_array_equal(result, points)

    def test_bow_and_roll(self):
        grid, rows, _ = lips.profile_grid()
        points = np.zeros((grid.max() + 1, 3))
        result = lips.shape(points, lips.Profile(cupidBowMm=1, lowerRollMm=1))
        bow = result[grid[rows[:, 0] == -5], 1].ravel()
        self.assertLess(bow[len(bow) // 2], 0)
        self.assertGreater(bow.max(), 0)
        self.assertTrue((result[grid[rows[:, 0] == 3], 2] > 0).all())
        self.assertTrue((result[grid[rows[:, 0] == 7], 2] < 0).all())

    def test_reject_flip_collapse_and_stretch(self):
        base = np.array([[0.0, 0, 0], [1, 0, 0], [0, 1, 0]])
        for height in [-1, 0, 5]:
            changed = base.copy()
            changed[2, 1] = height
            with self.assertRaises(ValueError):
                lips.deformation_report(base, changed, np.array([[0, 1, 2]]))


class LipSideTests(unittest.TestCase):
    def test_outward_error_has_same_sign_on_both_sides(self):
        from scripts.compare_lip_sides import edge

        masks = np.array([[False, True, True, False], [True, True, True, True]])
        for sign in (-1, 1):
            boundary = edge(masks, np.arange(2), sign)
            self.assertEqual(boundary[1] - boundary[0], 1)
            with self.assertRaises(ValueError):
                edge(~masks, np.arange(2), sign)
            with self.assertRaises(ValueError):
                edge(masks, np.array([-1]), sign)
