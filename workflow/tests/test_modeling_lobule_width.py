import unittest
import numpy as np
from workflow.domains.modeling_studio import lobule_width as width


class WidthTests(unittest.TestCase):
    def test_symmetric_lateral_change_only(self):
        points = (
            np.array(
                [[61, 791, -10], [-61, 791, -10], [60, 753, 0], [72, 822, -10]],
                dtype=float,
            )
            / 1000
        )
        full = width.shape(points, 1)
        self.assertNotEqual(full[0, 0], points[0, 0])
        self.assertEqual(full[0, 0], -full[1, 0])
        np.testing.assert_array_equal(full[:, 1:], points[:, 1:])
        np.testing.assert_array_equal(full[2:], points[2:])
        np.testing.assert_allclose(width.shape(points, 0.5), (full + points) / 2)
        np.testing.assert_array_equal(width.shape(points, 0), points)

    def test_reject_wrong_model_and_strength(self):
        with self.assertRaisesRegex(ValueError, "기준본"):
            width.apply_generated(b"wrong", 1)
        for value in (True, -1, 1.01, np.nan):
            with self.assertRaises(ValueError):
                width.shape(np.zeros((1, 3)), value)
