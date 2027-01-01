import unittest
import numpy as np
from workflow.domains.modeling_studio import jaw_depth_fit as fit


class JawDepthFitTests(unittest.TestCase):
    def test_only_depth_changes_with_symmetric_falloff(self):
        p = (
            np.array(
                [
                    [20, 738, 31],
                    [-20, 738, 31],
                    [0, 714, 31],
                    [0, 740, 65],
                    [41, 740, 23],
                ]
            )
            / 1000
        )
        q = fit.shape(p, 1)
        np.testing.assert_array_equal(q[:, :2], p[:, :2])
        np.testing.assert_array_equal(q[2:4], p[2:4])
        self.assertEqual(q[0, 2], q[1, 2])
        self.assertGreater(q[0, 2], p[0, 2])
        self.assertLess(q[4, 2], p[4, 2])
        np.testing.assert_allclose(fit.shape(p, 0.5), (p + q) / 2)

    def test_reject_wrong_source_and_strength(self):
        with self.assertRaises(ValueError):
            fit.apply_generated(b"wrong", 1)
        for value in (True, -1, 1.1, np.nan):
            with self.assertRaises(ValueError):
                fit.shape(np.zeros((1, 3)), value)

    def test_peak_records_foreground_bottom_independently(self):
        from scripts.review_jaw_depth import peak_errors

        mask = np.indices((50, 12))[0] <= 25
        body = mask.copy()
        body[26:28, 5] = True
        rgb = np.zeros((50, 12, 3))
        peaks = peak_errors(rgb, mask, body.astype(float), body, [(0, 25), (11, 25)])
        self.assertEqual(len(peaks), 1)
        self.assertEqual(peaks[0]["x"], 5)
        self.assertEqual(peaks[0]["signedErrorPx"], 2)
        self.assertEqual(peaks[0]["meshBottom"], 27)
        self.assertEqual(peaks[0]["referenceBottom"], 25)


class JawFairingTests(unittest.TestCase):
    def test_protect_lower_neck_and_internal_vertices(self):
        from unittest.mock import patch
        from workflow.domains.modeling_studio import jaw_fairing as fair

        right = np.array([[21, 738, 30], [23, 739, 32], [22, 723, 31]]) / 1000
        points = np.vstack([right, right * [-1, 1, 1], right + [0, 0, 0.001]])
        faces = np.array([[0, 1, 2], [3, 5, 4], [6, 7, 8]])
        with patch.object(fair.replay_lashes, "SOCKET_START", 6):
            changed = fair.shape(points, faces, 1)
        np.testing.assert_array_equal(changed[6:], points[6:])
        np.testing.assert_array_equal(changed[[2, 5]], points[[2, 5]])
        np.testing.assert_allclose(changed[:3] * [-1, 1, 1], changed[3:6])
        self.assertGreater(np.linalg.norm(changed - points), 0)
        np.testing.assert_array_equal(fair.shape(points, faces, 0), points)

    def test_batch_rejects_bad_candidates_before_reading_inputs(self):
        from workflow.domains.modeling_studio import replay_jaw

        p = np.zeros((3, 3))
        for group in ([], [p, p[:2]], [p, p + np.nan]):
            with self.assertRaises(ValueError):
                replay_jaw.measure_batch(group, np.array([[0, 1, 2]]), None)
