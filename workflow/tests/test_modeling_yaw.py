import unittest

import numpy as np

from scripts import review_modeling_yaw as yaw


class TestYawReview(unittest.TestCase):
    def test_joint_selection_preserves_other_regions(self):
        fixed = dict(eyeRgb=20, lipRgb=10, nosePx=1, iou=0.98, earPx=13)
        joint = dict(fixed, earPx=6, nosePx=1.4, iou=0.9795)
        for loss in (
            dict(eyeRgb=21),
            dict(lipRgb=11),
            dict(nosePx=1.51),
            dict(iou=0.978),
        ):
            with self.subTest(loss=loss):
                risky = dict(fixed, earPx=3, **loss)
                self.assertEqual(yaw.select([fixed, risky]), 0)
                self.assertEqual(yaw.select([fixed, risky, joint]), 2)

    def test_mirrored_projection_matches_crop(self):
        point = np.array([67.0, 820.0, 10.0])
        for slot in yaw.SLOTS:
            sign, x, y = yaw.WINDOWS[slot]
            view = dict(
                yaw=45 * slot + 2, elevation=3, scale=1.02, offsetX=2, offsetY=-1
            )
            vertex = point * [sign, 1, 1] / 1000
            u, v = yaw.dc.project(vertex[None], slot, view)[0, :2]
            expected = [u - x + 50 if sign > 0 else x + 49 - u, v - y + 60]
            np.testing.assert_allclose(
                yaw.camera(slot, view) @ np.r_[point, 1], expected, atol=1e-6
            )
