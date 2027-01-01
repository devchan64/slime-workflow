import unittest
import numpy as np
from workflow.domains.modeling_studio import (
    replay_brow,
    replay_lid_color,
    replay_lashes,
)


class BrowTest(unittest.TestCase):
    def test_face_edge_ignores_occiput(self):
        ref = np.array([[0, 1, 1, 1, 1, 0]], bool)
        sample = np.array([[0, 0, 0, 1, 1, 0]], bool)
        self.assertEqual(replay_brow.profile_error(ref, sample, 1), 0)
        self.assertEqual(replay_brow.profile_error(ref, sample, -1), 2)
        with self.assertRaises(ValueError):
            replay_brow.profile_error(ref, ~np.ones_like(ref), 1)

    def test_color_preserves_surrounding_skin_and_first_rows(self):
        count = replay_lashes.RING_SIZE * replay_lashes.LID_ROWS
        start = replay_lashes.LID_START
        colors = np.full((start + 2 * count + 2, 3), 0.6)
        result = replay_lid_color.clean(colors)
        np.testing.assert_array_equal(result[:start], colors[:start])
        np.testing.assert_array_equal(result[-2:], colors[-2:])
        for i in (start, start + count):
            np.testing.assert_array_equal(result[i : i + 122], colors[i : i + 122])
            self.assertFalse(
                np.array_equal(result[i : i + count], colors[i : i + count])
            )

    def test_glabella_mirrors_and_excludes_eye_socket(self):
        from workflow.domains.modeling_studio import replay_glabella

        points = np.array(
            [
                [0.0, 0.843, 0.087],
                [0.012, 0.836, 0.082],
                [-0.012, 0.836, 0.082],
                [0.018, 0.836, 0.064],
                [0.0, 0.796, 0.103],
            ]
        )
        updated = replay_glabella.shape(points, replay_glabella.STRENGTH_MM)
        np.testing.assert_array_equal(updated[:, :2], points[:, :2])
        np.testing.assert_array_equal(updated[3:], points[3:])
        self.assertAlmostEqual(updated[1, 2], updated[2, 2], places=12)
        self.assertLess(abs(updated[0, 2] - points[0, 2]), 1e-7)
        self.assertLess(updated[1, 2], points[1, 2])
        with self.assertRaises(ValueError):
            replay_glabella.build(b"unverified", 1.9)

    def test_bridge_fit_preserves_axis_and_limits_depth_to_skin(self):
        from workflow.domains.modeling_studio import replay_bridge_fit
        from unittest.mock import patch

        reference = (
            np.array(
                [
                    [0, 836, 85],
                    [13, 836, 82],
                    [-13, 836, 82],
                    [13, 836, 64],
                    [13, 795, 82],
                    [13, 836, 82],
                ]
            )
            / 1000
        )
        current = reference.copy()
        current[:, 2] -= 0.001
        with patch.object(replay_lashes, "SOCKET_START", 5):
            fitted = replay_bridge_fit.adjust(reference, current)
        np.testing.assert_array_equal(fitted[:, :2], current[:, :2])
        np.testing.assert_array_equal(fitted[[0, 3, 4, 5]], current[[0, 3, 4, 5]])
        self.assertEqual(fitted[1, 2], fitted[2, 2])
        self.assertNotEqual(fitted[1, 2], current[1, 2])

    def test_nasion_softens_a_symmetric_notch_and_preserves_other_skin(self):
        from workflow.domains.modeling_studio import replay_nasion

        x, y = np.meshgrid(np.arange(-28, 29), np.arange(796, 877))
        depth = 84 + 0.28 * abs(y - 830) - 0.01 * x**2
        points = np.column_stack((x.ravel(), y.ravel(), depth.ravel())) / 1000
        fitted = replay_nasion.fit_profile(points, replay_nasion.adjust(points))
        self.assertLess(
            replay_nasion.bend(fitted, 100), replay_nasion.bend(points, 100)
        )
        np.testing.assert_array_equal(fitted[:, :2], points[:, :2])
        outer = (abs(x.ravel()) >= 27) | (y.ravel() <= 809)
        np.testing.assert_array_equal(fitted[outer], points[outer])
        result = fitted[:, 2].reshape(x.shape)
        np.testing.assert_array_equal(result, result[:, ::-1])
