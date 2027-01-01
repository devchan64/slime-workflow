import unittest
from unittest.mock import patch

import numpy as np

from scripts import review_jaw_depth as depth
from workflow.domains.modeling_studio import fresh_detail, replay_review


class JawDepthTests(unittest.TestCase):
    def test_slope_ignores_bias_but_detects_tilt(self):
        y, x = np.indices((24, 24))
        valid = x > 1
        self.assertEqual(depth.slope_error(x * 0 + 30, valid, valid), 0)
        self.assertEqual(depth.slope_error(3 * x + 4 * y, valid, valid), 5)
        self.assertIsNone(depth.slope_error(x, valid, x == 0))

    def test_fixed_calibration_excludes_jaw(self):
        y, x = np.indices((360, 160))
        baseline = x * 2 + 4
        candidate = baseline + (y > 240) * 3
        _, report = depth.compare(
            x, [baseline, candidate], x > 0, [(20, 270), (130, 280)]
        )
        before, after = report["measurements"]
        self.assertAlmostEqual(before["jaw"]["mae"], 0)
        self.assertAlmostEqual(after["jaw"]["mae"], 3)
        self.assertAlmostEqual(after["jaw"]["slopeError"], 0)

    def test_rebuild_stops_on_first_divergence(self):
        self.assertNotIn("freshDetail", replay_review.REVIEW_STAGES)
        rebuild, _ = replay_review.RECIPES["freshDetail"]
        with (
            patch.object(
                fresh_detail.fresh_balanced, "rebuild", return_value=(b"base", {})
            ),
            patch.object(
                fresh_detail.socket_tone, "apply_generated", return_value=(b"bad", {})
            ),
        ):
            with self.assertRaisesRegex(ValueError, "socketTone"):
                rebuild(None, None, camera=b"views")

    def test_discontinuity_in_one_candidate_excludes_both_sides(self):
        _, x = np.indices((32, 32))
        mask = depth.continuous_region(x >= 0, [x, (x >= 16) * 20])
        self.assertFalse(mask[:, 15:17].any())
        self.assertTrue(mask[12, 14])
        self.assertTrue(mask[12, 17])

    def test_neck_profile_preserves_midline_and_base(self):
        from workflow.domains.modeling_studio import neck_profile

        p = (
            np.array(
                [[-15, 727, 27], [15, 727, 27], [0, 714, 27], [0, 727, 68]], dtype=float
            )
            / 1000
        )
        q = neck_profile.shape(p, 1)
        np.testing.assert_array_equal(p[:, :2], q[:, :2])
        np.testing.assert_array_equal(p[2:], q[2:])
        self.assertAlmostEqual(q[0, 2], q[1, 2])
        self.assertGreater(q[0, 2], p[0, 2])
        for bad in (-1, True, 1.5, float("nan")):
            with self.assertRaises(ValueError):
                neck_profile.shape(p, bad)

    def test_plane_section_ignores_chin(self):
        p = (
            np.array(
                [[x, y, z] for z in (26, 68) for x in (-30, 30) for y in (710, 745)],
                dtype=float,
            )
            / 1000
        )
        faces = np.array([[0, 1, 2], [1, 2, 3], [4, 5, 6], [5, 6, 7]])
        for section in depth.neck_sections(p, faces):
            np.testing.assert_allclose(section["zMm"], 26)
        with self.assertRaises(ValueError):
            depth.neck_sections(p, faces[2:])
