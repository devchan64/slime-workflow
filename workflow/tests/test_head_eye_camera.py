import unittest

import numpy as np

from scripts import head_eye_camera as camera


class CameraTests(unittest.TestCase):
    def test_translation_direction(self):
        actual = np.zeros((80, 80), bool)
        actual[20:30, 30:50] = True
        target = np.roll(actual, (5, -7), axis=(0, 1))
        scores = camera.translation_scores(actual, target)
        shift = (
            np.array(np.unravel_index(scores.argmax(), scores.shape)) - camera.RADIUS
        )
        self.assertEqual(shift.tolist(), [5, -7])
        self.assertAlmostEqual(scores.max(), 1)

    def test_broken_outline(self):
        mask = np.ones((12, 9), bool)
        mask[:, 4] = False
        with self.assertRaises(ValueError):
            camera.boundary(mask, 9)

    def test_unmapped_oblique_scores_do_not_select_shape(self):
        from scripts.head_lid_refit import quality

        base = np.full((6, 3), 0.6)
        candidate = base.copy()
        candidate[2:] = 1
        self.assertEqual(quality(candidate, base), 0)
        candidate[0, 0] = 0.5
        self.assertLess(quality(candidate, base), 0)

    def test_held_points_are_never_fit(self):
        dst = np.random.default_rng(7).uniform(0, 300, (86, 2))
        src = dst + [3.0, 1.0]
        _, accepted = camera.validated_warp(src, dst)
        self.assertTrue(accepted["accepted"])
        held = accepted["heldIndices"]
        self.assertEqual(len(held), 16)
        src[held[:8]] = dst[held[:8]]
        warp, rejected = camera.validated_warp(src, dst)
        self.assertFalse(rejected["accepted"])
        self.assertEqual(accepted["smoothing"], rejected["smoothing"])
        np.testing.assert_array_equal(warp(dst), np.zeros_like(dst))

    def test_mirrored_canthus(self):
        from scripts.head_canthus import indentation, measure
        from workflow.domains.modeling_studio import eye_opening

        mask = eye_opening.reference(0)
        np.testing.assert_allclose(measure(mask, 0), measure(mask[:, ::-1], 1))
        self.assertAlmostEqual(measure(mask, 0)[2], 82.103, places=3)
        self.assertEqual(indentation(mask, 0), 0)
        with self.assertRaises(ValueError):
            measure(np.zeros_like(mask), 0)

    def test_depth_only_locks_root_and_front(self):
        from scripts.head_lash_depth import coefficients
        from scripts.head_liner_fit import STRIP_SIZE, reshape

        points = np.ones((10 * STRIP_SIZE, 3), float)
        shifted = reshape(points, coefficients(1.6))
        np.testing.assert_array_equal(shifted[:, :2], points[:, :2])
        np.testing.assert_array_equal(shifted[::STRIP_SIZE], points[::STRIP_SIZE])
        np.testing.assert_array_equal(shifted[:STRIP_SIZE], points[:STRIP_SIZE])
        self.assertAlmostEqual(shifted[:, 2].min(), 0.9984)

    def test_changed_mapping_is_not_a_liner_gain(self):
        from scripts.head_lash_depth import compare_reports

        sample = {
            "validation": {"accepted": True},
            "source": [[1, 2]],
            "target": [[2, 2]],
            "validated": [{"liner": 0.4}, {"liner": 0.6}],
        }
        before = {1: sample, 7: sample}
        after = {
            1: {**sample, "source": [[2, 2]]},
            7: {**sample, "validation": {"accepted": False}},
        }
        for row in compare_reports(before, after):
            self.assertFalse(row["comparable"])
            self.assertNotIn("after", row)

    def test_corner_arc_preserves_angle_anchor(self):
        from scripts import head_corner_arc as corner

        points = np.zeros((corner.arc.LID_END, 3))
        layers = corner.rim(points)
        for i, column in enumerate(corner.COLUMNS):
            layers[:, :, column, 0] = 0.02 + i * 0.0007
            layers[:, :, column, 1] = 0.823 - 0.00015 * i + (0.0003 if i == 8 else 0)
        moved = corner.move(points, 0.3)
        self.assertLess(
            corner.bending(moved)["maximumDegrees"],
            corner.bending(points)["maximumDegrees"],
        )
        result = corner.rim(moved)
        np.testing.assert_array_equal(
            result[:, :, [101, 96, 19, 18]], layers[:, :, [101, 96, 19, 18]]
        )
        np.testing.assert_array_equal(result[:, [0, -1]], layers[:, [0, -1]])
        np.testing.assert_array_equal(result[0], result[1])

    def test_canthus_columns_do_not_drive_fit(self):
        dst = np.random.default_rng(265).uniform(0, 300, (86, 2))
        src = dst + [2.0, 3.0]
        warp, record = camera.validated_warp(src, dst, exclude_canthus=True)
        self.assertTrue(record["accepted"])
        self.assertEqual(record["excludedIndices"], list(range(64, 72)))
        src[64:72] += 100
        changed, other = camera.validated_warp(src, dst, exclude_canthus=True)
        self.assertEqual(record, other)
        np.testing.assert_allclose(warp(dst), changed(dst))
