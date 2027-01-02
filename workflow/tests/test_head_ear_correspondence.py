import unittest

import numpy as np

from scripts import head_ear_correspondence as ear


class EarCorrespondenceTest(unittest.TestCase):
    def test_root_moves_inward_symmetrically_without_moving_center_or_neck(self):
        views = [
            None,
            None,
            {"yaw": 90, "elevation": 0, "scale": 4.36, "offsetX": 0, "offsetY": 0},
        ]
        views[0] = {**views[2], "yaw": 0}
        origin, axes = ear.head.review.camera(ear.head.SIDE, views)
        points = (
            np.array([[205, 208, 82], [205, 208, -82], [205, 208, 0], [205, 365, 82]])
            - origin
        ) @ np.linalg.inv(axes).T
        points[2, 0] = 0.0
        lines = ear.anchors(np.ones((414, 414), bool))
        result = ear.remap(points, views, lines)
        self.assertLess(abs(result[0, 0]), abs(points[0, 0]))
        self.assertAlmostEqual(result[0, 0], -result[1, 0])
        np.testing.assert_array_equal(result[2:], points[2:])
        np.testing.assert_array_equal(result[:, 1:], points[:, 1:])

    def test_flat_side_depth_rejected(self):
        field = np.ones((414, 414))
        with self.assertRaises(ValueError):
            ear.restore_inner_depth(None, (field.astype(bool), field, None), None, None)
