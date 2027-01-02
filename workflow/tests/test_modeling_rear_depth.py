import unittest

import numpy as np

from workflow.domains.modeling_studio import rear_depth


class RearDepthTest(unittest.TestCase):
    def test_level_follows_curve_and_stops_at_missing_rows(self):
        y, x = np.indices((90, 120), dtype=float)
        depth = x + (y - 60)**2 / 100
        depth[30:33] = np.nan
        points = np.asarray(rear_depth.trace(depth, 30, 60, 60))
        self.assertEqual(points[0].tolist(), [30, 60])
        self.assertGreaterEqual(points[:, 1].min(), 33)
        self.assertLess(points[-1, 0], 25)
        np.testing.assert_allclose(points[:, 0] + (points[:, 1]-60)**2/100, 30, atol=.004)

    def test_absent_depth_has_no_fallback(self):
        self.assertEqual(rear_depth.trace(None, 0, 0, 2), [])
        self.assertEqual(rear_depth.trace(np.full((5, 5), np.nan), 1, 1, 2), [])
