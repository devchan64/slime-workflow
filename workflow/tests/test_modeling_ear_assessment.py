import unittest

from workflow.domains.modeling_studio import ear_assessment as ear


class EarAssessmentTests(unittest.TestCase):
    def setUp(self):
        self.rows = {
            name: {
                str(slot): {
                    "grade": "B",
                    "form": "mono",
                    "note": "원본에서 일치하고 확대 시 차이",
                }
                for slot in slots
            }
            for group in ear.REQUIRED.values()
            for name, slots in group.items()
        }

    def test_structure_grades_cannot_promote(self):
        result = ear.assess(self.rows)
        self.assertTrue(result["passed"])
        self.assertEqual(
            ear.restrict({"earOuter": "C", "earInner": "A"}, result),
            {"earOuter": "C", "earInner": "B"},
        )

    def test_occluded_rear_blocks_outer_only(self):
        del self.rows["rearVolume"]["4"]
        result = ear.assess(self.rows)
        self.assertFalse(result["passed"])
        self.assertEqual(result["grades"], {"earInner": "B"})
        self.assertEqual(result["pending"], {"rearVolume": [4]})

    def test_single_suspicion_needs_second_view_or_section(self):
        self.rows["tragus"]["2"]["grade"] = "C"
        self.assertNotIn("earInner", ear.assess(self.rows)["grades"])
        self.rows["tragus"]["2"]["form"] = "section"
        self.assertEqual(ear.assess(self.rows)["rework"], ["tragus"])
        self.rows["tragus"]["2"]["form"] = "mono"
        self.rows["tragus"]["1"]["grade"] = "C"
        self.assertEqual(ear.assess(self.rows)["grades"]["earInner"], "C")

    def test_contour_alone_cannot_pass_and_color_cannot_grade(self):
        for row in self.rows["concha"].values():
            row["form"] = "contour"
        self.assertFalse(ear.assess(self.rows)["passed"])
        self.rows["concha"]["2"]["form"] = "color"
        with self.assertRaises(ValueError):
            ear.assess(self.rows)

    def test_no_detail_keeps_existing_rework_only(self):
        self.assertEqual(
            ear.restrict({"earOuter": "B", "earInner": "C"}, ear.assess({})),
            {"earInner": "C"},
        )
