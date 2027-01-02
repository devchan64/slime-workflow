import unittest

import numpy as np

from scripts import head_jaw_flow as flow


class JawFlowTest(unittest.TestCase):
    def test_direction_and_scale(self):
        y, x = np.indices((80, 80), dtype=float)
        valid = np.ones_like(x, bool)
        guide = ((20, 40), (60, 40))
        for field, angle in ((3 * x + 4, 0), (y, 90), (-x, 180)):
            stats = flow.compare(x, field, valid, guide)
            self.assertAlmostEqual(stats["meanDegrees"], angle)
            self.assertAlmostEqual(stats["medianSpacingRatio"], 1)
            self.assertEqual(stats["pixels"], stats["bandPixels"])

    def test_flat_surface_has_no_direction(self):
        field = np.ones((414, 414))
        with self.assertRaises(ValueError):
            flow.compare(field, field, field.astype(bool))

    def test_slope_sign(self):
        _, x = np.indices((414, 414), dtype=float)
        report = flow.sections(x, -x, np.ones_like(x, bool))
        self.assertGreater(min(report["referenceChangePp"]), 0)
        self.assertLess(max(report["meshChangePp"]), 0)

    def test_new_groove_is_separate_from_base_relief(self):
        _, x = np.indices((414, 414), dtype=float)
        valid = np.ones_like(x, bool)
        q = x + 2
        self.assertAlmostEqual(flow.stroke_residual(x, q, valid), 0)
        q[310, 220:260] -= 1
        self.assertGreater(flow.stroke_residual(x, q, valid), 0)

    def test_rebound_measures_whole_rise(self):
        depth = np.ones((414, 414))
        valid = np.ones_like(depth, bool)
        depth[260:263, 240] = [0.2, 0.4, 0.7]
        self.assertAlmostEqual(flow.cheek_rebound(depth, valid), 0.8)
        valid[261, 240] = False
        with self.assertRaises(ValueError):
            flow.cheek_rebound(depth, valid)
