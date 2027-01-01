import unittest
import numpy as np
from scripts import review_modeling_blind as blind
from workflow.domains.modeling_studio import replay_ear_position as ear, replay_review


class EarPositionTest(unittest.TestCase):
    def test_symmetric_depth_field_preserves_order_and_center(self):
        z = np.linspace(-0.08, 0.08, 321)
        points = np.column_stack((np.full_like(z, 0.075), np.full_like(z, 0.81), z))
        before = points.copy()
        fitted = ear.shape(points)
        np.testing.assert_array_equal(points, before)
        np.testing.assert_array_equal(fitted[:, :2], before[:, :2])
        self.assertTrue(np.all(np.diff(fitted[:, 2]) > 0))
        self.assertAlmostEqual(np.max(points[:, 2] - fitted[:, 2]), 0.006)
        mirror = np.array([-1, 1, 1])
        np.testing.assert_array_equal(ear.shape(points * mirror), fitted * mirror)
        points[:, 0] = 0.05
        np.testing.assert_array_equal(ear.shape(points), points)

    def test_options_do_not_leak_to_other_stages(self):
        self.assertIs(replay_review.RECIPES["earPosition"][0], ear.from_reviews)
        for value in (True, -0.1, 6.01, float("nan")):
            with self.assertRaises(ValueError):
                ear.shape(np.empty((0, 3)), value)
        with self.assertRaisesRegex(ValueError, "귀 이동량"):
            replay_review.run(None, dict(stage="browRipple", earDepthMm=2))

    def test_blind_reference_order_and_mismatch(self):
        images = np.zeros((2, 8, 1, 3, 1, 3), dtype=np.uint8)
        images[0, :, :, 1:] = 12
        images[1, :, :, 1:] = 30
        rows = dict(blind.blinded_rows(images, [1, 0]))
        self.assertEqual(len(rows), 16)
        for row in rows.values():
            np.testing.assert_array_equal(row[0, :, 0], [0, 30, 12])
        with self.assertRaises(ValueError):
            list(blind.blinded_rows(images, [1, 1]))
        images[1, 5, 0, 0] = 1
        with self.assertRaises(ValueError):
            list(blind.blinded_rows(images, [1, 0]))

    def test_attachment_distinguishes_rotation_and_rear_depth(self):
        from workflow.domains.modeling_studio import replay_ear_attachment as attachment

        points = np.array(
            [
                [0.085, 0.811, -0.031],
                [0.085, 0.811, -0.020],
                [0.040, 0.811, -0.031],
                [0.085, 0.9, -0.031],
            ]
        )
        before = points.copy()
        neutral = attachment.shape(points, 0, 0)
        rotated = attachment.shape(points, 2, 0)
        thickened = attachment.shape(points, 0, 1)
        np.testing.assert_array_equal(points, before)
        np.testing.assert_array_equal(neutral[2:], points[2:])
        np.testing.assert_array_equal(thickened[1:], neutral[1:])
        np.testing.assert_allclose(thickened[0] - neutral[0], [0, 0, -0.001])
        self.assertGreater(rotated[1, 0], neutral[1, 0])
        mirror = np.array([-1, 1, 1])
        np.testing.assert_allclose(
            attachment.shape(points * mirror), attachment.shape(points) * mirror
        )

    def test_attachment_stage_options(self):
        from workflow.domains.modeling_studio import replay_ear_attachment as attachment

        self.assertIs(
            replay_review.RECIPES["earAttachment"][0], attachment.from_reviews
        )
        for value in (True, None, float("inf"), float("nan"), 3.01, -3.01):
            with self.assertRaises(ValueError):
                replay_review.run(None, dict(stage="earAttachment", earAngleDeg=value))
        for value in (-1.1, 1.1, False, "0"):
            with self.assertRaises(ValueError):
                replay_review.run(None, dict(stage="earAttachment", earRearMm=value))
        with self.assertRaisesRegex(ValueError, "부착각"):
            replay_review.run(None, dict(stage="earPosition", earAngleDeg=0))
