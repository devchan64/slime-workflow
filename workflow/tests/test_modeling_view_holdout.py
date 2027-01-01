import unittest

import numpy as np

from scripts import head_view_holdout as view


class ViewHoldoutTests(unittest.TestCase):
    def test_camera_translation_without_ear_landmarks(self):
        mask = np.zeros((414, 414), bool)
        mask[40:360, 40:370] = True
        target = np.roll(mask, (2, -3), axis=(0, 1))
        params = view.fit_outline(mask, target)
        np.testing.assert_allclose(params, [1, 2, -3], atol=0.01)
        depth, visible = view.resample(mask * 25.0, mask, params)
        np.testing.assert_array_equal(visible, target)
        np.testing.assert_allclose(depth[visible], 25)
        mask[190:220, 120:155] = False
        np.testing.assert_allclose(view.fit_outline(mask, target), params)

    def test_missing_outline(self):
        empty = np.zeros((414, 414), bool)
        with self.assertRaises(ValueError):
            view.fit_outline(empty, empty)
