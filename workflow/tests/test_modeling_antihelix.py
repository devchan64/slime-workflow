import unittest
from unittest.mock import patch

import numpy as np

from workflow.domains.modeling_studio import antihelix_arch as arch
from workflow.domains.modeling_studio import silhouette_guard as guard


class AntihelixTests(unittest.TestCase):
    def test_mirror_and_protect_face(self):
        right = (
            np.array([[78, 821, -27], [75, 813, -19], [72, 826, -22], [42, 768, 10]])
            / 1000
        )
        p = np.vstack([right, right * [-1, 1, 1]])
        f = np.array([[0, 1, 2], [4, 6, 5]])
        q = arch.shape(p, f, 1)
        np.testing.assert_allclose(q[:4] * [-1, 1, 1], q[4:])
        np.testing.assert_array_equal(p[[3, 7]], q[[3, 7]])
        np.testing.assert_array_equal(arch.shape(p, f, 0), p)
        self.assertGreater(np.linalg.norm(q - p), 0)
        with self.assertRaises(ValueError):
            arch.shape(right, f[:1], 1)
        with self.assertRaises(ValueError):
            arch.apply_generated(b"wrong", 1, [])

    def test_guard_uses_nearest_boundary_for_both_sides(self):
        p = np.array([[1.0, 0, 0], [-1.0, 0, 0]])
        mask = np.zeros((24, 24), bool)
        mask[1:-1, 1:-1] = True
        projects = [np.array([[12.0, 12.0, 0], [12.0, 12.0, 0]]) for _ in range(8)]
        projects[6][0, 0] = 1
        with (
            patch.object(guard.depth_contours, "project", side_effect=projects),
            patch.object(guard.depth_contours, "rasterize", return_value=(None, mask)),
        ):
            result = guard.protect(p, 2 * p, [], [{}] * 8)
        np.testing.assert_array_equal(result, p)
        with self.assertRaises(ValueError):
            guard.protect(p, 2 * p, [], [{}] * 7)
        with self.assertRaises(ValueError):
            guard.protect(p, [[2.0, 0, 0], [-1.0, 0, 0]], [], [{}] * 8)

    def test_section_prefers_outer_surface_and_marks_missing(self):
        from scripts.review_ear_landmarks import ear_sections

        plane = (
            np.array([[80, 800, -5], [80, 840, -5], [80, 800, -28], [80, 840, -28]])
            / 1000
        )
        points = np.vstack([plane, plane - [0.012, 0, 0]])
        faces = np.array([[0, 1, 2], [1, 2, 3], [4, 5, 6], [5, 6, 7]])
        report = ear_sections(points, faces)
        for row in report["rows"]:
            self.assertAlmostEqual(row["outerXmm"][0], 80)
            self.assertIsNone(row["outerXmm"][-1])
