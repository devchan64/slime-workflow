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
            self.assertEqual(stats["pixels"], stats["bandPixels"])

    def test_flat_surface_has_no_direction(self):
        field = np.ones((414, 414))
        with self.assertRaises(ValueError):
            flow.compare(field, field, field.astype(bool))
