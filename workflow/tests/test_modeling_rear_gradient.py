import unittest

import numpy as np
from scipy.ndimage import gaussian_filter

from scripts import head_rear_gradient as rear


class RearGradientTests(unittest.TestCase):
    def test_masked_gradient_matches_directional_difference(self):
        rng = np.random.default_rng(10)
        depth = rng.normal(size=(20, 25))
        mask = rng.random(depth.shape) > 0.2
        support = gaussian_filter(mask.astype(float), 1.5)
        zone = np.zeros_like(mask)
        zone[4:-4, 4:-4] = True
        args = depth, mask, support, zone, rng.normal(size=(*mask.shape, 2))
        delta = rng.normal(size=mask.size)
        direction = rng.normal(size=mask.size)
        _, gradient = rear.slope_loss(delta, *args)
        step = 1e-6
        before, after = [
            rear.slope_loss(delta + k * direction, *args)[0] for k in (-step, step)
        ]
        self.assertAlmostEqual(
            (after - before) / (2 * step), gradient @ direction, places=5
        )

    def test_flat_reference_rejected(self):
        field = np.zeros((414, 414))
        with self.assertRaises(ValueError):
            rear.rear_field(field, field, np.ones_like(field, bool))

    def test_ripple_correction_excludes_background(self):
        mask = np.zeros((80, 80), bool)
        mask[8:72, 8:72] = True
        depth = np.where(mask, 40.0, np.nan)
        np.testing.assert_allclose(rear.rear_ripple_delta(depth, mask), 0, atol=1e-10)
        depth[40, 8:72] += 2
        shift = rear.rear_ripple_delta(depth, mask)
        self.assertLess(shift[40, 40], -1)
        np.testing.assert_array_equal(shift[~mask], 0)
        depth[42, 42] = np.nan
        with self.assertRaises(ValueError):
            rear.rear_ripple_delta(depth, mask)
