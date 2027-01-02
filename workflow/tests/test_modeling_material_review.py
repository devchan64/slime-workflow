import unittest
from unittest.mock import patch

import numpy as np

from scripts import head_material_review as review


class MaterialReviewTest(unittest.TestCase):
    def test_only_visible_reversed_skin_is_marked(self):
        p = np.array([[10, 10, 1], [30, 10, 1], [10, 30, 1]], float)
        n = np.tile([0.0, 0.0, 1.0], (3, 1))
        with patch.object(
            review.blink.ear.review, "camera", return_value=(np.zeros(3), np.eye(3))
        ):
            for face, label, expected in [
                ([0, 1, 2], 0, False),
                ([0, 2, 1], 0, True),
                ([0, 2, 1], 1, False),
            ]:
                mesh = p, np.array([face]), n, np.full_like(p, 130), np.array([label])
                gray, tint, diag, back, _ = review.render(mesh, [], 0)
                self.assertEqual(bool(back[15, 15]), expected)
                self.assertFalse(back[0, 0])
                np.testing.assert_array_equal(
                    diag[15, 15], review.BACK if expected else gray[15, 15]
                )
                self.assertTrue(tint[15, 15].all())

    def test_rim_excludes_diagonal_and_background(self):
        parts = np.array([[1, 0], [-1, 0]])
        points = np.zeros((2, 2, 3))
        points[0, 1, 2] = 21
        result = review.rim_report(parts, points, [(np.zeros(3), 19)])
        self.assertEqual(result, [{"part": 1, "count": 1, "medianMm": 2, "p95Mm": 2}])
