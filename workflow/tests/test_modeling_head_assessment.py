import unittest
from workflow.domains.modeling_studio import head_assessment as review


class HeadAssessmentTest(unittest.TestCase):
    def setUp(self):
        self.checks = dict.fromkeys(review.CHECKS, True)
        self.grades = dict.fromkeys(review.PARTS, "B")

    def test_mean_does_not_hide_jaw_regression(self):
        result = review.compare_errors(
            {0: 2.96, 1: 0.667, 7: 0.704}, {0: 1.48, 1: 1.214, 7: 1.169}
        )
        self.assertTrue(result["mixed"])
        self.assertEqual(result["regressed"], [1, 7])

    def test_eye_color_improvement_does_not_supply_shape_grade(self):
        self.assertEqual(review.compare_errors({0: 22.15}, {0: 19.92})["improved"], [0])
        del self.grades["eyes"]
        self.assertFalse(
            review.assess([0.97] * 8, self.checks, self.grades)["meetsGoal"]
        )

    def test_visual_and_geometry_requirements(self):
        scores = [0.94, 0.98] + [0.96] * 6
        result = review.assess(scores, self.checks, self.grades)
        self.assertTrue(result["meetsGoal"])
        self.assertEqual(result["reviewViews"], [0])
        self.assertFalse(
            review.assess([0.959999] * 8, self.checks, self.grades)["meetsGoal"]
        )
        self.assertFalse(review.assess(scores, {}, self.grades)["meetsGoal"])
        self.grades["earInner"] = "C"
        self.assertFalse(review.assess([1] * 8, self.checks, self.grades)["meetsGoal"])

    def test_invalid_measurements(self):
        for scores in ([0.99] * 7, [float("nan")] * 8):
            with self.assertRaises(ValueError):
                review.assess(scores, {}, {})
        for other in ({1: 1}, {0: float("nan")}):
            with self.assertRaises(ValueError):
                review.compare_errors({0: 1}, other)
