import unittest

import numpy as np

from scripts.review_ear_landmarks import posterior_indent, side_posterior
from workflow.domains.modeling_studio import helix_span, replay_review


class HelixSpanTest(unittest.TestCase):
    def test_side_measurement(self):
        mask = np.zeros((414, 414), bool)
        xyz = np.full((414, 414, 3), np.inf)
        self.assertIsNone(side_posterior((None, mask, xyz))["meanAbsPx"])
        mask[173, 115:141] = True
        xyz[173, 115:139, 0] = 73
        xyz[173, 139:141, 0] = 82
        row = side_posterior((None, mask, xyz))
        self.assertEqual((row["count"], row["missing"], row["meanAbsPx"]), (1, 9, 1))

    def test_front_preserved(self):
        self.assertIs(
            replay_review.RECIPES[helix_span.STAGE][0], helix_span.from_reviews
        )
        p = np.array([[-90, 824, -33], [90, 824, -33], [60, 825, -20]], float) * 0.001
        m = helix_span.shape(p, 1)
        np.testing.assert_array_equal(m[:, :2], p[:, :2])
        self.assertLess(m[0, 2], p[0, 2])
        self.assertEqual(m[0, 2], m[1, 2])
        self.assertEqual(m[2, 2], p[2, 2])
        with self.assertRaises(ValueError):
            helix_span.shape(p, float("nan"))

    def test_concavity_skips_hidden_rows_and_detects_inward_edge(self):
        edge = np.arange(17, dtype=float)
        self.assertIsNone(posterior_indent(edge, 50, 8)["row"])
        edge[8] += 3.5
        info = posterior_indent(edge, 50, 8)
        self.assertEqual((info["maxInsetPx"], info["row"]), (3.5, 58))
        edge[2] = np.nan
        self.assertIsNone(posterior_indent(edge, 50, 8)["maxInsetPx"])
