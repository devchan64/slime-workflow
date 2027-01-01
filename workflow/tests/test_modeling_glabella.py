import unittest
import numpy as np
from workflow.domains.modeling_studio import (
    replay_glabella_fit as glabella,
    replay_review,
)


class GlabellaTest(unittest.TestCase):
    def test_symmetric_profile_preserves_center_and_boundary(self):
        x, y = np.mgrid[-25:26, 796:877]
        points = (
            np.column_stack((x.ravel(), y.ravel(), (84 + 0.05 * np.cos(x)).ravel()))
            * 0.001
        )
        before = points.copy()
        fitted = glabella.shape(points)
        np.testing.assert_array_equal(points, before)
        np.testing.assert_array_equal(points[:, :2], fitted[:, :2])
        fixed = ((x == 0) | (abs(x) >= 14) | (y <= 817) | (y >= 859)).ravel()
        np.testing.assert_array_equal(points[fixed], fitted[fixed])
        z = fitted[:, 2].reshape(x.shape)
        np.testing.assert_array_equal(z, z[::-1])
        self.assertGreater(np.max(abs(points - fitted)), 0.00001)
        np.testing.assert_allclose(glabella.shape(points, 0.5), (points + fitted) / 2)
        np.testing.assert_array_equal(glabella.shape(points, 0), points)

    def test_stage_rejects_invalid_strength_and_incomplete_skin(self):
        self.assertIs(replay_review.RECIPES["glabellaFit"][0], glabella.from_reviews)
        for strength in (-1, True, 1.1, float("nan")):
            with self.assertRaises(ValueError):
                glabella.from_reviews(None, strength)
        with self.assertRaisesRegex(ValueError, "외피"):
            glabella.shape(
                np.array([[0, 0.83, 0.08], [0.003, 0.835, 0.08], [-0.003, 0.835, 0.08]])
            )

    def test_ripple_preserves_center_and_mirror(self):
        from workflow.domains.modeling_studio import replay_brow_ripple as ripple

        self.assertIs(replay_review.RECIPES["browRipple"][0], ripple.from_reviews)
        x, y = np.mgrid[-25:26, 796:877]
        points = (
            np.column_stack((x.ravel(), y.ravel(), (84 + 0.12 * np.cos(x)).ravel()))
            * 0.001
        )
        before = points.copy()
        fitted = ripple.shape(points)
        np.testing.assert_array_equal(points, before)
        fixed = ((x == 0) | (abs(x) >= 21) | (y <= 811) | (y >= 865)).ravel()
        np.testing.assert_array_equal(points[fixed], fitted[fixed])
        np.testing.assert_array_equal(points[:, :2], fitted[:, :2])
        z = fitted[:, 2].reshape(x.shape)
        np.testing.assert_array_equal(z, z[::-1])
        self.assertLess(
            np.ptp(z[25:32, 45]), np.ptp(points[:, 2].reshape(x.shape)[25:32, 45])
        )
        np.testing.assert_allclose(ripple.shape(points, 0.5), (points + fitted) / 2)

    def test_stripe_contrast_distinguishes_a_groove_from_uniform_shading(self):
        from workflow.domains.modeling_studio import brow_lighting

        grey = np.full((40, 100), 170, dtype=np.uint8)
        area = np.zeros_like(grey, dtype=bool)
        area[:, 35:65] = True
        self.assertAlmostEqual(brow_lighting.stripe_contrast(grey, area), 0)
        grey[:, 48:52] = 150
        self.assertGreater(brow_lighting.stripe_contrast(grey, area), 10)

    def test_volume_adjusts_depth_but_preserves_axis_and_socket(self):
        from workflow.domains.modeling_studio import replay_glabella_volume as volume
        from unittest.mock import patch

        self.assertIs(replay_review.RECIPES["glabellaVolume"][0], volume.from_reviews)
        self.assertIn("glabellaVolume", replay_review.REVIEW_STAGES)
        points = np.array([[x, 837, 85] for x in (0, -6, 6, 21, 0)]) * 0.001
        with patch.object(volume.replay_lashes, "SOCKET_START", 4):
            fitted = volume.shape(points)
            np.testing.assert_array_equal(fitted[:, :2], points[:, :2])
            np.testing.assert_array_equal(fitted[3:], points[3:])
            self.assertEqual(fitted[1, 2], fitted[2, 2])
            self.assertNotEqual(fitted[0, 2], points[0, 2])
            np.testing.assert_allclose(volume.shape(points, 0.5), (points + fitted) / 2)
            np.testing.assert_array_equal(volume.shape(points, 0), points)
            with self.assertRaises(ValueError):
                volume.shape(points, float("nan"))

    def test_upper_brow_smooths_both_sides_at_equal_strength(self):
        from workflow.domains.modeling_studio import replay_upper_brow as upper

        self.assertIs(replay_review.RECIPES["upperBrow"][0], upper.from_reviews)
        self.assertIn("upperBrow", replay_review.REVIEW_STAGES)
        x, y = np.mgrid[-25:26, 796:877]
        points = np.column_stack(
            (x.ravel(), y.ravel(), (84 + 0.18 * np.cos(x)).ravel())
        ) * 0.001
        original = points.copy()
        fitted = upper.shape(points)
        np.testing.assert_array_equal(points, original)
        np.testing.assert_array_equal(fitted[:, :2], points[:, :2])
        depth = fitted[:, 2].reshape(x.shape)
        np.testing.assert_array_equal(depth, depth[::-1])
        fixed = ((abs(x) >= 21) | (y <= 811) | (y >= 870)).ravel()
        np.testing.assert_array_equal(fitted[fixed], points[fixed])
        self.assertLess(np.ptp(depth[20:31, 59]), 0.0003)
        np.testing.assert_allclose(upper.shape(points, 0.5), (points + fitted) / 2)
        with self.assertRaisesRegex(ValueError, "단면"):
            upper.shape(points[x.ravel() < 0])

    def test_brow_split_keeps_center_and_orbit_locked(self):
        from workflow.domains.modeling_studio import replay_brow_slope as slope
        from unittest.mock import patch

        self.assertIs(replay_review.RECIPES["browSplit"][0], slope.split_from_reviews)
        self.assertIn("browSplit", replay_review.REVIEW_STAGES)
        points = np.array([[x, 845, 80] for x in (0, -13, 13, 35, 20, -20, 20)]) * .001
        with patch.object(slope.replay_lashes, "SOCKET_START", 6):
            for offsets in (slope.OFFSETS_MM, slope.SPLIT_OFFSETS_MM):
                fitted = slope.shape(points, offsets=offsets)
                np.testing.assert_array_equal(fitted[:, :2], points[:, :2])
                np.testing.assert_array_equal(fitted[:4], points[:4])
                np.testing.assert_array_equal(fitted[6], points[6])
                self.assertEqual(fitted[4, 2], fitted[5, 2])
                self.assertNotEqual(fitted[4, 2], points[4, 2])
                np.testing.assert_array_equal(slope.shape(points, 0, offsets=offsets), points)

    def test_skin_smoothing_excludes_hidden_surfaces(self):
        from workflow.domains.modeling_studio import replay_bridge_fit as bridge

        valid = np.ones((32, 32), dtype=bool)
        valid[:, 12:20] = False
        depth = np.where(valid, 2., -500.)
        residual, gradient = bridge._skin_residual(depth, valid)
        np.testing.assert_allclose(residual[valid], 2.)
        np.testing.assert_allclose(gradient[valid], 0., atol=1e-8)
