import unittest

import numpy as np

from scripts.ear_cross_section import crossings, section_lines


class EarCrossSectionTest(unittest.TestCase):
    def test_hidden_layers_and_ambiguous_hits(self):
        triangles = np.array(
            [[[x, 0, -36], [x, 2, -36], [x, 2, -48]] for x in (91, 69, 79)]
        )
        lines = section_lines(triangles, 1)
        result = crossings(lines, 40)
        self.assertEqual(result["hitsXmm"], [69, 79, 91])
        self.assertEqual(result["gapXmm"], 10)
        self.assertEqual(result["outerSpanXmm"], 12)
        self.assertIsNone(crossings(lines[:2], 40)["gapXmm"])
        self.assertIsNone(crossings(lines[[0, 0, 1]], 40)["gapXmm"])
        self.assertEqual(crossings(lines, 45)["hitsXmm"], [])

    def test_section_loss_is_not_zero_error(self):
        from scripts.ear_cross_section import compare_sections

        lines = np.array([[[x, 36], [x, 48]] for x in (69, 79, 91)])
        before = [dict(heightMm=825, samples=[crossings(lines, 40)])]
        after = [dict(heightMm=825, samples=[crossings(lines[:1], 40)])]
        result = compare_sections(before, after)
        self.assertEqual(result["lost"], [dict(heightMm=825, backMm=40)])
        self.assertIsNone(result["largestGapChange"])
        self.assertEqual(compare_sections(after, before)["gained"], result["lost"])
        self.assertEqual(
            compare_sections(before, before)["largestGapChange"]["gapChangeMm"], 0
        )

    def test_upper_profile_clips_scalp_at_section_boundary(self):
        from scripts.ear_cross_section import upper_profile

        points = np.array(
            [[0.070, 0.850, -0.009], [0.090, 0.830, -0.009], [0.070, 0.850, -0.013]]
        )
        profile = upper_profile(points, np.array([[0, 1, 2]]))
        self.assertAlmostEqual(profile["topMm"][0], 840)
        self.assertIsNone(profile["topMm"][1])
