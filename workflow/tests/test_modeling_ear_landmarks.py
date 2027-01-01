import unittest
import numpy as np
from scripts.review_ear_landmarks import edge
from workflow.domains.modeling_studio import ear_landmarks as ear


class LandmarkTests(unittest.TestCase):
    def test_bilateral_relief_and_protected_jaw(self):
        p = (
            np.array(
                [[73, 812, -12], [-73, 812, -12], [90, 826, -36], [60, 772, 4]],
                dtype=float,
            )
            / 1000
        )
        q = ear.shape(p, 1)
        np.testing.assert_allclose(q[0] * [-1, 1, 1], q[1])
        np.testing.assert_array_equal(p[:, 1], q[:, 1])
        np.testing.assert_array_equal(p[-1], q[-1])
        self.assertGreater(q[0, 0], p[0, 0])
        self.assertGreater(q[2, 2], p[2, 2])
        np.testing.assert_allclose(ear.shape(p, 0.5), (p + q) / 2)

    def test_direction_and_empty_row(self):
        mask = np.zeros((414, 414), bool)
        mask[:, 20:351] = True
        np.testing.assert_array_equal(edge(mask, 1), 393)
        np.testing.assert_array_equal(edge(mask, 7), 350)
        mask[190] = False
        with self.assertRaises(ValueError):
            edge(mask, 1)

    def test_invalid_inputs(self):
        with self.assertRaisesRegex(ValueError, "기준본"):
            ear.apply_generated(b"wrong", 1)
        for value in (True, -1, 1.1, np.nan):
            with self.assertRaises(ValueError):
                ear.shape(np.zeros((1, 3)), value)

    def test_common_depth_keeps_original_target_order(self):
        from scripts.review_auricle_turn import common_regions

        mask = np.ones((4, 4), bool)
        mask[0, 0] = False
        image = np.zeros_like(mask, dtype=float)
        image[0, 2] = -np.inf
        regions = [(0, mask, np.arange(15))]
        result, lost = common_regions(regions, [[image]])
        self.assertEqual(lost, [1])
        np.testing.assert_array_equal(result[0][2], np.delete(np.arange(15), 1))
        self.assertTrue(mask[0, 2])
        image[:] = -np.inf
        with self.assertRaises(ValueError):
            common_regions(regions, [[image]])


class HelixCrownTests(unittest.TestCase):
    def test_mirror_and_protected_concha(self):
        from workflow.domains.modeling_studio import helix_crown as crown

        right = np.array([[84, 838, -21], [85, 837, -22], [78, 812, -18]]) / 1000
        points = np.vstack([right, right * [-1, 1, 1]])
        faces = np.array([[0, 1, 2], [3, 5, 4]])
        result = crown.shape(points, faces, 1)
        np.testing.assert_allclose(result[:3] * [-1, 1, 1], result[3:])
        np.testing.assert_array_equal(result[[2, 5]], points[[2, 5]])
        self.assertGreater(np.linalg.norm(points - result), 0)
        np.testing.assert_allclose(
            crown.shape(points, faces, 0.5), (points + result) / 2
        )
        with self.assertRaises(ValueError):
            crown.shape(right, faces[:1], 1)
        for value in (True, -1, 1.1, np.nan):
            with self.assertRaises(ValueError):
                crown.shape(points, faces, value)
        with self.assertRaises(ValueError):
            crown.apply_generated(b"wrong", 1)
