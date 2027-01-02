import unittest
from unittest.mock import patch

import numpy as np

from scripts import head_paired_eyes as paired


class PairedEyesTests(unittest.TestCase):
    def test_inverted_crop_and_camera_translation(self):
        y, x = np.indices((110, 110))
        upper = x // 5 + 20
        opening = (y > upper) & (y < 90)
        line = (y <= upper) & (y > upper - 12)
        view = {"scale": 4, "elevation": 0, "offsetY": 0}
        ref = paired.profiles(opening, line, False, view, 4)
        shifted = [np.roll(a[:, ::-1], 8, axis=0) for a in [opening, line]]
        actual = paired.profiles(*shifted, True, dict(view, offsetY=2), 4)
        np.testing.assert_allclose(ref, actual)
        with self.assertRaises(ValueError):
            paired.profiles(opening, line, False, dict(view, elevation=3), 4)

    def test_opposed_residuals(self):
        rows = np.array([[0, 0], [4, 4], [1, 1], [1, 1]], dtype=float)
        report = paired.summarize(rows)
        self.assertEqual(report["pairedMaePx"], 2)
        self.assertEqual(report["sharedShiftBoundPx"], 2)
        rows[1, 1] = np.nan
        with self.assertRaises(ValueError):
            paired.summarize(rows)

    def test_yaw_control_leaves_camera_unchanged(self):
        views = [{"yaw": 0} for _ in range(8)]
        views[1]["yaw"] = 33
        views[7]["yaw"] = 325
        with patch.object(paired, "compare", return_value=({}, [])) as compare:
            result, _ = paired.evaluate(b"", views)
        self.assertEqual(result["controlYaw"], 327)
        self.assertEqual(compare.call_args.args[1][7]["yaw"], 327)
        self.assertEqual(views[7]["yaw"], 325)
