import unittest

import numpy as np

from workflow.domains.modeling_studio import guide_angles as angles


class GuideAngleTest(unittest.TestCase):
    def test_quarters_are_independent_and_include_half_degrees(self):
        for target, low in [(41.5, 0), (137.5, 90), (28., 0), (148., 90)]:
            result = angles.search(lambda a: (1 - abs(a-target) * .01, -2), low)
            self.assertEqual(result["angle"], target)
            self.assertEqual(result["offsetPx"], -2)
            self.assertFalse(result["uncertain"])

    def test_equal_scores_do_not_claim_unique_angle(self):
        result = angles.search(lambda a: (.98, 0), 90)
        self.assertTrue(result["uncertain"])
        self.assertEqual(result["nearDegrees"], [90, 180])

    def test_translation_is_permitted_for_quarters_only(self):
        target = np.zeros((60, 140), bool)
        target[10:44, 56:72] = True
        model = np.roll(target, -7, axis=1)
        self.assertEqual(angles.score(model, target, 35), (1., -7))
        self.assertLess(angles.score(model, target, 0)[0], 1)

    def test_model_rotation_uses_renderer_direction_and_keeps_gaps(self):
        points = np.array([[1, 0, 3], [4, 0, 3], [4, 4, 6], [1, 4, 6]], float)
        vertices = np.vstack((points, points + [8, 0, 8]))
        triangles = np.array([[0, 1, 2], [0, 2, 3], [4, 5, 6], [4, 6, 7]])
        lines = angles.scanlines(vertices, triangles, 1., 4, 4)
        front = angles.project(lines, 0, 15, (4, 32))
        self.assertEqual(front.sum(), 24)
        self.assertFalse(front[:, 20:23].any())
        rear = angles.project(lines, 180, 15, (4, 32))
        self.assertTrue(rear[:, :15].any())
        self.assertFalse(rear[:, 15:].any())
