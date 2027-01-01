import unittest
import numpy as np
from workflow.domains.modeling_studio.concha import shape_concha, adjust_relief


class ConchaTest(unittest.TestCase):
    def test_bilateral_falloff_and_no_mutation(self):
        points = np.array(
            [
                [76, 807, -10],
                [-76, 807, -10],
                [0, 807, -10],
                [76, 839, -12],
                [76, 812, 16],
                [98, 812, -12],
            ],
            float,
        )
        original = points.copy()
        kwargs = dict(center_mm=[76, 812, -12], front_mm=3, rear_mm=2, depth_mm=4)
        result = shape_concha(points, **kwargs)
        np.testing.assert_array_equal(points, original)
        np.testing.assert_array_equal(result[2:], points[2:])
        np.testing.assert_array_equal(result[0] * [-1, 1, 1], result[1])
        self.assertLess(result[0, 0], points[0, 0])
        self.assertGreater(result[0, 2], points[0, 2])
        for invalid in (
            dict(depth_mm=np.nan),
            dict(front_mm=-1),
            dict(rear_mm=11),
            dict(center_mm=[1, 2, 3]),
        ):
            with self.assertRaises(ValueError):
                shape_concha(points, **(kwargs | invalid))

    def test_relief_preserves_projection_and_hidden_surface(self):
        points = np.array(
            [[86, 812, -21], [-86, 812, -21], [71, 812, -21], [75, 815, -10]], float
        )
        kwargs = dict(center_yz_mm=(813, -16), floor_mm=4, rim_mm=2)
        result = adjust_relief(points, weights=[1, 1, 0, 1], **kwargs)
        np.testing.assert_array_equal(result[:, 1:], points[:, 1:])
        np.testing.assert_array_equal(result[2], points[2])
        self.assertEqual(result[0, 0], -result[1, 0])
        self.assertLess(result[0, 0], points[0, 0])
        self.assertGreater(result[3, 0], points[3, 0])
        for invalid in ([1], [1, 1, np.nan, 0], [2, 1, 1, 1]):
            with self.assertRaises(ValueError):
                adjust_relief(points, weights=invalid, **kwargs)
