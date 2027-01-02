import unittest
from unittest.mock import patch

import numpy as np

from scripts import head_jaw_match as match


class JawMatchTest(unittest.TestCase):
    def test_bilateral_width_only(self):
        points = np.array([[40, 300, 210], [-40, 300, 210], [45, 250, 210]]) / 1000
        camera = np.zeros(3), np.eye(3)[[2, 1, 0]]
        target = np.full(len(range(*match.COLUMNS)), 304)
        result = match.adjust(points, camera, target, 1.5, 4)
        np.testing.assert_array_equal(points[:, 1:], result[:, 1:])
        self.assertAlmostEqual(result[0, 0], 0.0415)
        self.assertEqual(result[0, 0], -result[1, 0])
        np.testing.assert_array_equal(result[2], points[2])

    def test_no_front_improvement_rejected(self):
        target = np.full(len(range(*match.COLUMNS)), 304)
        front = np.ones((1, 1), bool)
        with (
            patch.object(match.ear.review, "camera"),
            patch.object(match.ear, "render", return_value=(None, front)),
            patch.object(match, "trace", return_value=target),
            patch.object(match, "adjust"),
            self.assertRaisesRegex(ValueError, "정면"),
        ):
            match.choose(None, None, None, target, front)

    def test_sloping_surface_is_not_a_boundary(self):
        y, x = np.indices((414, 414))
        depth = 0.3 * x + 0.2 * y
        mask = np.ones_like(depth, bool)
        self.assertLess(match.under_lobe_relief(depth, mask), 1e-10)
        depth[280:290, 185:190] -= 2
        self.assertGreater(match.under_lobe_relief(depth, mask), 0.1)
        mask[289, 194] = False
        with self.assertRaises(ValueError):
            match.under_lobe_relief(depth, mask)

    def test_review_without_path_never_deforms(self):
        from pathlib import Path

        with (
            patch.object(match.cache, "load", return_value={}),
            patch.object(Path, "read_bytes", return_value=b"head"),
            patch.object(Path, "read_text", return_value="[]"),
            patch.object(match.ear.cut, "aligned_views", return_value=[]),
            patch.object(match.cache.warp.rim, "read_skin", return_value=(None, None)),
            patch.object(match, "review_contours") as review,
            patch.object(match.jaw.neck, "build") as build,
            patch.object(match, "choose") as choose,
        ):
            match.run(*([Path(".")] * 5), workers=1)
            review.assert_called_once()
            build.assert_not_called()
            choose.assert_not_called()
