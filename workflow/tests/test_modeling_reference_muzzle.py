import unittest

import numpy as np

from scripts import head_reference_muzzle as face


class NoseMouthTest(unittest.TestCase):
    def test_nostril_is_inward_of_wing(self):
        wing, opening = face.nasal_profile(
            np.array([7.8, 11.0]), np.array([790.2, 791.5])
        )
        self.assertGreater(wing[1], wing[0])
        self.assertGreater(opening[0], opening[1])

    def test_rejects_different_mouth_topology(self):
        with self.assertRaises(ValueError):
            face.build(b"")

    def test_philtrum_quadratic_patch_removes_spike_only_inside_window(self):
        x, y = np.meshgrid(
            np.arange(-6, 7, dtype=float), np.arange(774, 791, dtype=float)
        )
        z = 91 + 0.01 * x**2 + 0.1 * (y - 782)
        p = np.column_stack([x.ravel(), y.ravel(), z.ravel()])
        np.testing.assert_allclose(face.fair_nose(p), p, atol=1e-10)
        center = len(p) // 2
        p[center, 2] += 1
        q = face.fair_nose(p)
        self.assertLess(q[center, 2], 91.5)
        np.testing.assert_array_equal(q[:, :2], p[:, :2])
        np.testing.assert_array_equal(q[0], p[0])

    def test_side_edges_and_missing_rows(self):
        mask = np.zeros((414, 414), bool)
        mask[:, 30:80] = True
        wider = mask.copy()
        wider[272:300, 80:82] = True
        self.assertEqual(face.profile_errors(mask, wider, True)["lips"], 2)
        self.assertEqual(face.profile_errors(mask, wider, False)["lips"], 0)
        wider[240] = False
        with self.assertRaises(ValueError):
            face.profile_errors(mask, wider, True)

    def test_profile_is_symmetric_and_preserves_deep_mouth(self):
        p = (
            np.array(
                [
                    [2, 775, 90],
                    [-2, 775, 90],
                    [30, 775, 90],
                    [2, 775, 59],
                    [2, 820, 90],
                ],
                float,
            )
            * 0.001
        )
        q = face.fit_profile(p)
        np.testing.assert_array_equal(q[2:], p[2:])
        np.testing.assert_allclose(q[0] * [-1, 1, 1], q[1])
        self.assertGreater(q[0, 2], p[0, 2])

    def test_paired_angles_use_original_regions(self):
        p = (
            np.array([[10.0, 763, 80], [11, 763, 80], [10, 764, 80], [10, 763, 81]])
            * 0.001
        )
        points = np.vstack([p, p + [0, 0.027, 0.01]])
        f = np.array([[0, 2, 1], [0, 1, 3], [0, 3, 2], [1, 2, 3]])
        faces = np.vstack([f, f + 4])
        report = face.paired_angles(points, points + 0.1, faces)
        for key in ("nose", "lipSurround"):
            self.assertEqual(report["after"][key]["edges"], 6)
            self.assertAlmostEqual(
                report["before"][key]["p95Deg"], report["after"][key]["p95Deg"]
            )
        with self.assertRaises(ValueError):
            face.paired_angles(points, points, faces[:-2])

    def test_transfer_preserves_weight_sums_and_locked_vertices(self):
        from scipy.sparse import csr_matrix

        weights = np.array([[1.0, 0.0], [0.5, 0.5], [0.0, 1.0]])
        steps = [(np.array([0]), csr_matrix([[0.0, 0.5, 0.5]]), np.array([[0.4]]))]
        result = face.transfer(weights, steps)
        np.testing.assert_allclose(result[0], [0.7, 0.3])
        np.testing.assert_allclose(result.sum(1), 1.0)
        np.testing.assert_array_equal(result[1:], weights[1:])
