import unittest

import numpy as np

from workflow.common.management_gateway import resolve_management_command
from workflow.domains.modeling_studio import contour_warp as warp
from workflow.domains.modeling_studio import contract
from workflow.domains.modeling_studio import ear_warp_review as review


class ContourWarpTest(unittest.TestCase):
    def test_outline_does_not_follow_cheek(self):
        mask = np.zeros((25, 40), bool)
        mask[:, 30:] = True
        mask[4:21, 10:20] = True
        line = warp.exposed_outline(mask, 0, 24)
        np.testing.assert_array_equal(line[:, 0], 10)
        np.testing.assert_array_equal(line[:, 1], np.arange(4, 21))
        mask[10, 10:20] = False
        with self.assertRaises(ValueError):
            warp.exposed_outline(mask, 0, 24)

    def test_translation_and_scale(self):
        line = np.column_stack([np.arange(20) + 2, np.arange(20)])
        source = line * 2 + [4, 1]
        grid, jac = warp.inverse_strip(line, source, 3, 2)
        np.testing.assert_allclose(grid[:, 0], source)
        np.testing.assert_allclose(grid[:, 3, 0], source[:, 0] + 6)
        np.testing.assert_allclose(jac, 4)
        keep, error = warp.held_out(line, source, 2)
        np.testing.assert_allclose(error[keep], 0, atol=1e-8)
        with self.assertRaises(ValueError):
            warp.inverse_strip(line, source[::-1], 3, 2)

    def test_background_not_interpolated(self):
        field = np.arange(16, dtype=float).reshape(4, 4)
        field[1, 1] = np.nan
        values = warp.sample_depth(field, np.array([[[1.2, 1.5], [2.5, 2.5], [-1, 0]]]))
        self.assertTrue(np.isnan(values[0, 0]))
        self.assertTrue(np.isnan(values[0, 2]))
        self.assertEqual(values[0, 1], 12.5)

    def test_gateway_and_invalid_window(self):
        self.assertEqual(
            resolve_management_command(
                contract.STUDIO_SERVICE_NAME, contract.MAP_CONTOURS, {}
            ),
            ("POST", "/modeling-studio/studio-map-contours"),
        )
        with self.assertRaises(ValueError):
            review.run(None, {"searchRows": [True, 200]})
